"""Liquidity levels and sweeps.

RULE liquidity_levels v0.1.0
  Every confirmed swing high is a BSL level, every swing low an SSL level.
  Consecutive swings of the same kind within params.equal_tolerance are merged into ONE
  "equal" level (equal highs/lows) at the extreme price. Usable only after the last member is confirmed.

RULE liquidity_sweep v0.1.0
  For each level, look at the first candle after it becomes available that trades beyond it:
    - wick beyond, close back on the original side      -> SWEEP, status confirmed
    - close beyond, then a close back inside within
      params.sweep_reclaim_window candles               -> SWEEP, status confirmed (with reclaim)
    - close beyond, reclaim window not finished yet      -> SWEEP, status possible
    - close beyond, no reclaim in the window             -> breakout, nothing emitted
  BSL sweep is bearish-leaning (direction "bearish"); SSL sweep is "bullish".
  Only the first interaction with a level is evaluated.
"""
from __future__ import annotations

from app.config import EngineParams
from app.models import Candle, Detection, Level, Swing

LEVEL_RULE = "liquidity_levels"
SWEEP_RULE = "liquidity_sweep"


def build_levels(swings: list[Swing], equal_tolerance: float = 0.0) -> list[Level]:
    levels: list[Level] = []
    for kind, lk in (("high", "BSL"), ("low", "SSL")):
        group = [s for s in swings if s.kind == kind]
        clusters: list[list[Swing]] = []
        for s in group:
            if clusters and abs(s.price - clusters[-1][-1].price) <= equal_tolerance:
                clusters[-1].append(s)
            else:
                clusters.append([s])
        for cl in clusters:
            prices = [s.price for s in cl]
            price = max(prices) if lk == "BSL" else min(prices)
            levels.append(Level(
                price=price, kind=lk, source="equal" if len(cl) > 1 else "swing",
                index=cl[0].index, available_from_index=cl[-1].confirmed_index, members=len(cl),
            ))
    levels.sort(key=lambda l: (l.available_from_index, l.kind))
    return levels


def detect_sweeps(
    candles: list[Candle], levels: list[Level], instrument: str, timeframe: str, params: EngineParams,
) -> list[Detection]:
    n = len(candles)
    window = params.sweep_reclaim_window
    out: list[Detection] = []

    for lv in levels:
        bsl = lv.kind == "BSL"
        for j in range(lv.available_from_index + 1, n):
            c = candles[j]
            pierced = c.high > lv.price if bsl else c.low < lv.price
            if not pierced:
                continue
            closed_beyond = c.close > lv.price if bsl else c.close < lv.price
            label = "equal highs" if (bsl and lv.source == "equal") else \
                    "equal lows" if lv.source == "equal" else ("swing high" if bsl else "swing low")
            direction = "bearish" if bsl else "bullish"

            def make(time: int, status: str, text: str, extra: dict) -> Detection:
                return Detection(
                    type="SWEEP", instrument=instrument, timeframe=timeframe, time=time,
                    direction=direction, status=status, rule=SWEEP_RULE,
                    rule_version=params.rule_version, level=lv.price, evidence=text,
                    meta={"level_kind": lv.kind, "level_source": lv.source,
                          "level_members": lv.members, "swept_at_time": c.time, **extra},
                )

            if not closed_beyond:
                out.append(make(
                    c.time, "confirmed",
                    f"Price wicked {'above' if bsl else 'below'} {label} {lv.price} "
                    f"(extreme {c.high if bsl else c.low}) and closed back at {c.close}.",
                    {"mode": "wick"}))
            else:
                reclaim = None
                for k in range(j + 1, min(j + 1 + window, n)):
                    back = candles[k].close <= lv.price if bsl else candles[k].close >= lv.price
                    if back:
                        reclaim = k
                        break
                if reclaim is not None:
                    out.append(make(
                        candles[reclaim].time, "confirmed",
                        f"Price closed {'above' if bsl else 'below'} {label} {lv.price}, then reclaimed "
                        f"it {reclaim - j} candle(s) later (close {candles[reclaim].close}).",
                        {"mode": "reclaim", "reclaim_candles": reclaim - j}))
                elif j + window > n - 1:
                    out.append(make(
                        c.time, "possible",
                        f"Price closed {'above' if bsl else 'below'} {label} {lv.price} (close {c.close}); "
                        f"reclaim window of {window} candles is not finished, so this may still be a breakout.",
                        {"mode": "pending"}))
                # else: genuine breakout, no sweep
            break
    out.sort(key=lambda d: d.time)
    return out

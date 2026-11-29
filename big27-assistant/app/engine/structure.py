"""Market structure: BOS and MSS.

RULE structure_close_break v0.1.0
  Track the most recent confirmed, unbroken swing high and swing low.
  A break happens when a candle CLOSES beyond that swing (wicks do not count).
  - Close above the last swing high:
        trend was bearish  -> MSS (bullish)   [structure flips]
        trend was bullish or unknown -> BOS (bullish)  [continuation / first break]
  - Close below the last swing low: mirror image.
  A broken swing is consumed and cannot be broken again.
  Swings become usable only at their confirmed_index (no lookahead).
"""
from __future__ import annotations

from app.config import EngineParams
from app.models import Candle, Detection, Swing

RULE = "structure_close_break"


def detect_structure(
    candles: list[Candle], swings: list[Swing], instrument: str, timeframe: str,
    params: EngineParams,
) -> tuple[list[Detection], str | None]:
    by_confirm: dict[int, list[Swing]] = {}
    for s in swings:
        by_confirm.setdefault(s.confirmed_index, []).append(s)

    last_high: Swing | None = None
    last_low: Swing | None = None
    trend: str | None = None
    out: list[Detection] = []

    for j, c in enumerate(candles):
        # 1) test breaks against swings known BEFORE this candle
        if last_high is not None and c.close > last_high.price:
            flip = trend == "bearish"
            out.append(Detection(
                type="MSS" if flip else "BOS", instrument=instrument, timeframe=timeframe,
                time=c.time, direction="bullish", status="confirmed", rule=RULE,
                rule_version=params.rule_version, level=last_high.price,
                evidence=(f"Close {c.close} above swing high {last_high.price} "
                          f"(swing at candle {last_high.index}); prior trend: {trend or 'unknown'}."),
                meta={"swing_time": last_high.time, "prior_trend": trend},
            ))
            trend = "bullish"
            last_high = None
        elif last_low is not None and c.close < last_low.price:
            flip = trend == "bullish"
            out.append(Detection(
                type="MSS" if flip else "BOS", instrument=instrument, timeframe=timeframe,
                time=c.time, direction="bearish", status="confirmed", rule=RULE,
                rule_version=params.rule_version, level=last_low.price,
                evidence=(f"Close {c.close} below swing low {last_low.price} "
                          f"(swing at candle {last_low.index}); prior trend: {trend or 'unknown'}."),
                meta={"swing_time": last_low.time, "prior_trend": trend},
            ))
            trend = "bearish"
            last_low = None

        # 2) then register swings that become known at this candle
        for s in by_confirm.get(j, []):
            if s.kind == "high":
                last_high = s
            else:
                last_low = s
    return out, trend

"""Fair Value Gaps.

RULE fvg_three_candle v0.1.0
  Bullish FVG at candle i:  low[i] > high[i-2]   -> zone = (high[i-2], low[i])
  Bearish FVG at candle i:  high[i] < low[i-2]   -> zone = (high[i], low[i-2])
  Gap must be >= params.fvg_min_size.
  Detection time = candle i (the third candle).
  Status from later candles:
    open              - price has not traded into the zone
    partially_filled  - price entered the zone but did not cross its far edge
    filled            - price traded through the whole zone
"""
from __future__ import annotations

from app.config import EngineParams
from app.models import Candle, Detection

RULE = "fvg_three_candle"


def detect_fvgs(candles: list[Candle], instrument: str, timeframe: str, params: EngineParams) -> list[Detection]:
    out: list[Detection] = []
    for i in range(2, len(candles)):
        a, c = candles[i - 2], candles[i]
        if c.low > a.high and (c.low - a.high) >= params.fvg_min_size:
            direction, lo, hi = "bullish", a.high, c.low
        elif c.high < a.low and (a.low - c.high) >= params.fvg_min_size:
            direction, lo, hi = "bearish", c.high, a.low
        else:
            continue

        status = "open"
        for later in candles[i + 1:]:
            if direction == "bullish":
                if later.low <= lo:
                    status = "filled"
                    break
                if later.low < hi:
                    status = "partially_filled"
            else:
                if later.high >= hi:
                    status = "filled"
                    break
                if later.high > lo:
                    status = "partially_filled"

        out.append(Detection(
            type="FVG", instrument=instrument, timeframe=timeframe, time=c.time,
            direction=direction, status=status, rule=RULE, rule_version=params.rule_version,
            zone_low=lo, zone_high=hi,
            evidence=(f"{direction.capitalize()} gap between candle {i - 2} and candle {i}: "
                      f"{lo} to {hi} (size {round(hi - lo, 5)})."),
        ))
    return out

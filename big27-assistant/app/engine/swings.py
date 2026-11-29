"""Swing high/low detection.

RULE swing_fractal v0.1.0
  Swing HIGH at candle i: high[i] is strictly greater than the highs of the `lookback` candles
  on its left AND greater-or-equal to the highs of the `lookback` candles on its right.
  Swing LOW is the mirror image.
  The >= on the right side means that of two equal highs inside one window, only the first counts.
  A swing is only KNOWN `lookback` candles later (confirmed_index) - never used before that.
"""
from __future__ import annotations

from app.models import Candle, Swing


def find_swings(candles: list[Candle], lookback: int = 2) -> list[Swing]:
    if lookback < 1:
        raise ValueError("lookback must be >= 1")
    swings: list[Swing] = []
    for i in range(lookback, len(candles) - lookback):
        c = candles[i]
        left = candles[i - lookback:i]
        right = candles[i + 1:i + 1 + lookback]
        if all(c.high > x.high for x in left) and all(c.high >= x.high for x in right):
            swings.append(Swing(i, c.time, c.high, "high", i + lookback))
        if all(c.low < x.low for x in left) and all(c.low <= x.low for x in right):
            swings.append(Swing(i, c.time, c.low, "low", i + lookback))
    swings.sort(key=lambda s: (s.index, s.kind))
    return swings

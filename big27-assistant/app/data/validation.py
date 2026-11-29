"""Candle sanity checks. The engine should never silently analyse broken data."""
from __future__ import annotations

from dataclasses import dataclass

from app.config import TIMEFRAME_SECONDS
from app.models import Candle


@dataclass(frozen=True)
class Issue:
    kind: str       # invalid_ohlc | out_of_order | duplicate | gap
    severity: str   # error | info
    index: int
    message: str


def validate_candles(candles: list[Candle], timeframe: str) -> list[Issue]:
    step = TIMEFRAME_SECONDS[timeframe]
    issues: list[Issue] = []
    for i, c in enumerate(candles):
        if c.high < c.low or c.high < max(c.open, c.close) or c.low > min(c.open, c.close):
            issues.append(Issue("invalid_ohlc", "error", i, f"Inconsistent OHLC at index {i}"))
        if i == 0:
            continue
        diff = c.time - candles[i - 1].time
        if diff < 0:
            issues.append(Issue("out_of_order", "error", i, f"Time goes backwards at index {i}"))
        elif diff == 0:
            issues.append(Issue("duplicate", "error", i, f"Duplicate candle time at index {i}"))
        elif diff > step and timeframe not in ("D1", "W1"):
            # Weekends and daily breaks are expected; reported as info only.
            issues.append(Issue("gap", "info", i, f"{diff // step - 1} candle(s) missing before index {i}"))
    return issues

"""Plays saved candles back one at a time, as if they were arriving live.
Used for tests and for demo mode (scripts/run_live.py --replay). Ignores timeframe."""
from __future__ import annotations

from app.config import TIMEFRAME_SECONDS
from app.data.provider import DataProvider
from app.models import Candle, Quote


class ReplayProvider(DataProvider):
    name = "replay"

    def __init__(self, candles: list[Candle], start: int, step_seconds: int = 300):
        self._candles = candles
        self.visible = start
        self._step = step_seconds

    def advance(self, n: int = 1) -> bool:
        self.visible = min(len(self._candles), self.visible + n)
        return self.visible < len(self._candles)

    @property
    def exhausted(self) -> bool:
        return self.visible >= len(self._candles)

    def get_candles(self, symbol: str, timeframe: str, count: int) -> list[Candle]:
        return self._candles[max(0, self.visible - count):self.visible]

    def get_quote(self, symbol: str) -> Quote | None:
        last = self._candles[self.visible - 1]
        return Quote(time=last.time + self._step, bid=last.close, ask=last.close)

from __future__ import annotations

from abc import ABC, abstractmethod

from app.models import Candle, Quote, SymbolInfo


class DataProvider(ABC):
    """Every market-data source implements this, so the engine never knows where candles came from."""

    name: str = "unknown"

    @abstractmethod
    def get_candles(self, symbol: str, timeframe: str, count: int) -> list[Candle]:
        """Return up to `count` CLOSED candles, oldest first."""

    def get_quote(self, symbol: str) -> Quote | None:
        """Latest bid/ask tick, or None if the provider has no tick data."""
        return None

    def get_live_candle(self, symbol: str, timeframe: str) -> Candle | None:
        """The still-forming (current) candle, or None. Display only: analysis never uses it."""
        return None

    def list_symbols(self) -> list[SymbolInfo]:
        """Every instrument this source offers (used by the search box)."""
        return []

    def connect(self) -> None:
        """Open the connection if the source needs one."""

    @property
    def connected(self) -> bool:
        return True

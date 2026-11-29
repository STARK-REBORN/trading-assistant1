"""MetaTrader 5 provider. Windows only; the MT5 terminal must be installed and running.
Not exercised by the automated tests (needs a live terminal) - verify with scripts/fetch_candles.py."""
from __future__ import annotations

from app.config import Mt5Settings, TIMEFRAME_SECONDS
from app.data.provider import DataProvider
from app.models import Candle, Quote, SymbolInfo


class Mt5Provider(DataProvider):
    name = "mt5"

    def __init__(self, settings: Mt5Settings | None = None):
        self.settings = settings or Mt5Settings()
        self._mt5 = None

    def connect(self) -> None:
        import MetaTrader5 as mt5  # imported lazily so the engine/tests run on any OS

        kwargs = {}
        s = self.settings
        if s.path:
            kwargs["path"] = s.path
        if s.login:
            kwargs.update(login=int(s.login), password=s.password, server=s.server)
        if not mt5.initialize(**kwargs):
            raise ConnectionError(f"MT5 initialize failed: {mt5.last_error()}")
        self._mt5 = mt5

    def shutdown(self) -> None:
        if self._mt5 is not None:
            self._mt5.shutdown()
            self._mt5 = None

    def get_candles(self, symbol: str, timeframe: str, count: int) -> list[Candle]:
        if timeframe not in TIMEFRAME_SECONDS:
            raise ValueError(f"Unsupported timeframe: {timeframe}")
        if self._mt5 is None:
            self.connect()
        mt5 = self._mt5
        if not mt5.symbol_select(symbol, True):
            raise ValueError(f"Symbol not available in this MT5 account: {symbol} ({mt5.last_error()})")
        tf = getattr(mt5, f"TIMEFRAME_{timeframe}")
        # start_pos=1 skips candle 0, the still-forming candle => closed candles only
        rates = mt5.copy_rates_from_pos(symbol, tf, 1, count)
        if rates is None or len(rates) == 0:
            raise RuntimeError(f"No candles returned for {symbol} {timeframe}: {mt5.last_error()}")
        return [
            Candle(
                time=int(r["time"]), open=float(r["open"]), high=float(r["high"]),
                low=float(r["low"]), close=float(r["close"]), volume=float(r["tick_volume"]),
            )
            for r in rates
        ]

    def get_quote(self, symbol: str) -> Quote | None:
        if self._mt5 is None:
            self.connect()
        t = self._mt5.symbol_info_tick(symbol)
        if t is None:
            return None
        return Quote(time=int(t.time), bid=float(t.bid), ask=float(t.ask))

    def get_live_candle(self, symbol: str, timeframe: str) -> Candle | None:
        if self._mt5 is None:
            self.connect()
        tf = getattr(self._mt5, f"TIMEFRAME_{timeframe}")
        rates = self._mt5.copy_rates_from_pos(symbol, tf, 0, 1)   # position 0 = forming candle
        if rates is None or len(rates) == 0:
            return None
        r = rates[0]
        return Candle(time=int(r["time"]), open=float(r["open"]), high=float(r["high"]),
                      low=float(r["low"]), close=float(r["close"]), volume=float(r["tick_volume"]))

    @property
    def connected(self) -> bool:
        return self._mt5 is not None

    def list_symbols(self) -> list[SymbolInfo]:
        if self._mt5 is None:
            self.connect()
        syms = self._mt5.symbols_get() or []
        return [SymbolInfo(s.name, getattr(s, "description", "") or "", getattr(s, "path", "") or "")
                for s in syms]

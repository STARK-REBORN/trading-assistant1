"""Simulated multi-symbol market for demos and tests (random walk with drifting regimes).
NOT real prices. Every call to tick() closes one new candle on every symbol. Ignores timeframe."""
from __future__ import annotations

import random
import zlib

from app.data.provider import DataProvider
from app.models import Candle, Quote, SymbolInfo

# name: (start price, per-candle volatility, description)
SYMBOLS = {
    "BTCUSD": (90000.0, 90.0, "Bitcoin vs US Dollar (simulated)"),
    "ETHUSD": (3000.0, 6.0, "Ethereum vs US Dollar (simulated)"),
    "XAUUSD": (2650.0, 1.4, "Gold vs US Dollar (simulated)"),
    "EURUSD": (1.0500, 0.0004, "Euro vs US Dollar (simulated)"),
    "GBPUSD": (1.2700, 0.0005, "Great Britain Pound vs US Dollar (simulated)"),
    "USDJPY": (150.00, 0.07, "US Dollar vs Japanese Yen (simulated)"),
}


class _Walk:
    def __init__(self, name: str, price: float, vol: float):
        self.rng = random.Random(zlib.crc32(name.encode()))
        self.price, self.vol, self.drift, self.left = price, vol, 0.0, 0

    def next(self, t: int) -> Candle:
        if self.left <= 0:
            self.drift = self.rng.choice([-1, 0, 1]) * self.vol * 0.35
            self.left = self.rng.randint(15, 45)
        self.left -= 1
        o = self.price
        c = o + self.rng.gauss(self.drift, self.vol)
        h = max(o, c) + abs(self.rng.gauss(0, self.vol * 0.4))
        l = min(o, c) - abs(self.rng.gauss(0, self.vol * 0.4))
        self.price = c
        return Candle(t, round(o, 5), round(h, 5), round(l, 5), round(c, 5), 100.0)


class SimProvider(DataProvider):
    name = "demo"

    def __init__(self, history: int = 600, step_seconds: int = 300, start_time: int = 1_700_000_000):
        self._step = step_seconds
        self._walks = {n: _Walk(n, p, v) for n, (p, v, _) in SYMBOLS.items()}
        self._buf: dict[str, list[Candle]] = {n: [] for n in SYMBOLS}
        self._t = start_time
        self._forming: dict[str, Candle] = {}
        self._jit = random.Random(7)
        self._ticks = 0
        for _ in range(history):
            self.tick()

    def tick(self) -> None:
        for n, w in self._walks.items():
            self._buf[n].append(w.next(self._t))
        self._t += self._step

    def list_symbols(self) -> list[SymbolInfo]:
        return [SymbolInfo(n, d, "Demo\\" + n) for n, (_, _, d) in SYMBOLS.items()]

    def get_candles(self, symbol: str, timeframe: str, count: int) -> list[Candle]:
        if symbol not in self._buf:
            raise ValueError(f"Unknown demo symbol: {symbol}")
        return list(self._buf[symbol][-count:])

    def get_live_candle(self, symbol: str, timeframe: str) -> Candle | None:
        last = self._buf[symbol][-1]
        t = last.time + self._step
        f = self._forming.get(symbol)
        if f is None or f.time != t:
            f = Candle(t, last.close, last.close, last.close, last.close)
        px = round(f.close + self._jit.gauss(0, self._walks[symbol].vol * 0.15), 5)
        f = Candle(t, f.open, max(f.high, px), min(f.low, px), px, f.volume)
        self._forming[symbol] = f
        return f

    def get_quote(self, symbol: str) -> Quote | None:
        f = self._forming.get(symbol)
        px = f.close if f else self._buf[symbol][-1].close
        half = abs(px) * 0.00002
        self._ticks += 1
        return Quote(time=self._buf[symbol][-1].time + self._step + self._ticks,
                     bid=round(px - half, 5), ask=round(px + half, 5))

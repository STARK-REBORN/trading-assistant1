"""Core data types shared by every module. Plain dataclasses, no I/O."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class Candle:
    time: int  # candle OPEN time, epoch seconds (broker server time as delivered)
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass(frozen=True)
class Swing:
    index: int           # candle index of the swing extreme
    time: int
    price: float
    kind: str            # "high" | "low"
    confirmed_index: int  # first candle index at which the swing is known (index + lookback)


@dataclass(frozen=True)
class Level:
    """A liquidity level: resting orders above swing highs (BSL) / below swing lows (SSL)."""
    price: float
    kind: str                 # "BSL" | "SSL"
    source: str               # "swing" | "equal"
    index: int                # candle index where the level originated
    available_from_index: int  # level is only usable AFTER this candle index (no lookahead)
    members: int = 1          # number of swings merged (equal highs/lows => >= 2)


@dataclass(frozen=True)
class Detection:
    type: str                 # BOS | MSS | FVG | SWEEP
    instrument: str
    timeframe: str
    time: int                 # open time of the candle that completed/confirmed the detection
    direction: str            # bullish | bearish
    status: str               # confirmed | possible | open | partially_filled | filled
    rule: str
    rule_version: str
    evidence: str
    level: Optional[float] = None
    zone_low: Optional[float] = None
    zone_high: Optional[float] = None
    meta: dict = field(default_factory=dict)

    @property
    def id(self) -> str:
        """Deterministic id: same detection on the same candle => same id (dedup, alerts, journal).
        Status is deliberately excluded because it can change over time."""
        parts = [
            self.instrument, self.timeframe, self.type, str(self.time), self.direction,
            "" if self.level is None else f"{self.level:.5f}",
            "" if self.zone_low is None else f"{self.zone_low:.5f}",
            "" if self.zone_high is None else f"{self.zone_high:.5f}",
        ]
        return hashlib.sha1("|".join(parts).encode()).hexdigest()[:12]


@dataclass(frozen=True)
class Quote:
    time: int      # tick time as delivered by the feed (broker server time)
    bid: float
    ask: float

    @property
    def spread(self) -> float:
        return round(self.ask - self.bid, 10)


@dataclass(frozen=True)
class SymbolInfo:
    name: str
    description: str = ""
    path: str = ""

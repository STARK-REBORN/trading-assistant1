"""Live monitor: polls a DataProvider, re-analyses only when a NEW CLOSED candle appears,
and emits events only for detections that are new or changed status.

Rules
  - First poll per (symbol, timeframe) is a silent BASELINE: existing history never alerts.
  - "new"     = detection id not seen before AND detection time is later than the previous last candle
                (stops old detections from re-alerting when the history window slides).
  - "updated" = a known detection changed status (e.g. FVG open -> filled).
  - Provider errors or invalid candles never crash the loop; they are recorded in health.
  - Feed staleness = the tick time has not changed for `stale_seconds` of local monotonic time.
    (It cannot tell 'feed dead' from 'market closed' - it reports STALE either way.)
  - Targets can be added/removed while running (search-and-pick interface).
"""
from __future__ import annotations

import time as _time
from collections import deque
from dataclasses import dataclass, field
from typing import Callable

from app.config import EngineParams
from app.data.provider import DataProvider
from app.data.validation import validate_candles
from app.engine import AnalysisResult, analyze
from app.models import Candle, Detection, Quote


@dataclass(frozen=True)
class Event:
    kind: str                       # "new" | "updated"
    detection: Detection
    previous_status: str | None = None


@dataclass(frozen=True)
class LoggedEvent:
    seq: int
    received_at: float              # wall-clock epoch seconds
    event: Event


@dataclass
class Snapshot:
    candles: list[Candle]
    result: AnalysisResult


@dataclass
class _TargetState:
    last_time: int
    statuses: dict[str, str] = field(default_factory=dict)


@dataclass
class _SymbolHealth:
    quote: Quote | None = None
    last_tick_time: int | None = None
    last_tick_change_clock: float | None = None
    last_error: str | None = None


class Monitor:
    def __init__(self, provider: DataProvider, targets: list[tuple[str, str]] | None = None,
                 params: EngineParams | None = None, sinks: list[Callable[[Event], None]] | None = None,
                 history: int = 500, stale_seconds: float = 60.0,
                 clock: Callable[[], float] = _time.monotonic,
                 adapt: Callable[[list[Candle], EngineParams], EngineParams] | None = None):
        self.provider = provider
        self.targets: list[tuple[str, str]] = list(targets or [])
        self.params = params or EngineParams()
        self.sinks = sinks or []
        self.history = history
        self.stale_seconds = stale_seconds
        self._clock = clock
        self._adapt = adapt
        self._state: dict[tuple[str, str], _TargetState] = {}
        self._health: dict[str, _SymbolHealth] = {}
        self.trends: dict[tuple[str, str], str | None] = {}
        self.snapshots: dict[tuple[str, str], Snapshot] = {}
        self.live: dict[tuple[str, str], Candle] = {}   # forming candles (display only)
        self.log: deque[LoggedEvent] = deque(maxlen=300)
        self._seq = 0

    # ---- targets ---------------------------------------------------------------------
    def add_target(self, symbol: str, tf: str) -> None:
        if (symbol, tf) not in self.targets:
            self.targets.append((symbol, tf))

    def remove_symbol(self, symbol: str) -> None:
        self.targets = [t for t in self.targets if t[0] != symbol]
        for d in (self._state, self.trends, self.snapshots, self.live):
            for k in [k for k in d if k[0] == symbol]:
                del d[k]
        self._health.pop(symbol, None)

    # ---- main step -------------------------------------------------------------------
    def poll_once(self) -> list[Event]:
        events: list[Event] = []
        targets = list(self.targets)
        for symbol in {s for s, _ in targets}:
            self._poll_quote(symbol)
        for symbol, tf in targets:
            events.extend(self._poll_target(symbol, tf))
        for e in events:
            self._seq += 1
            self.log.append(LoggedEvent(self._seq, _time.time(), e))
            for sink in self.sinks:
                sink(e)
        return events

    def _poll_quote(self, symbol: str) -> None:
        h = self._health.setdefault(symbol, _SymbolHealth())
        try:
            q = self.provider.get_quote(symbol)
        except Exception as exc:  # noqa: BLE001 - feed problems must not kill the loop
            h.last_error = f"quote error: {exc}"
            return
        if q is None:
            return
        h.quote = q
        if q.time != h.last_tick_time:
            h.last_tick_time = q.time
            h.last_tick_change_clock = self._clock()
        if h.last_error and h.last_error.startswith("quote"):
            h.last_error = None

    def _poll_forming(self, symbol: str, tf: str) -> None:
        try:
            c = self.provider.get_live_candle(symbol, tf)
        except Exception:  # noqa: BLE001 - display-only data, never fatal
            return
        if c is not None:
            self.live[(symbol, tf)] = c

    def _poll_target(self, symbol: str, tf: str) -> list[Event]:
        h = self._health.setdefault(symbol, _SymbolHealth())
        key = (symbol, tf)
        state = self._state.get(key)
        try:
            tail = self.provider.get_candles(symbol, tf, 2)          # cheap "is there a new candle?" check
            if tail and state is not None and tail[-1].time == state.last_time:
                self._poll_forming(symbol, tf)
                if h.last_error and h.last_error.startswith(tf):
                    h.last_error = None
                return []                                            # nothing new -> no recompute
            candles = self.provider.get_candles(symbol, tf, self.history)
        except Exception as exc:  # noqa: BLE001
            h.last_error = f"{tf} candles error: {exc}"
            return []
        if not candles:
            h.last_error = f"{tf}: no candles returned"
            return []
        errors = [i for i in validate_candles(candles, tf) if i.severity == "error"]
        if errors:
            h.last_error = f"{tf}: invalid data ({errors[0].message})"
            return []
        h.last_error = None
        self._poll_forming(symbol, tf)

        last_time = candles[-1].time
        state = self._state.get(key)
        params = self._adapt(candles, self.params) if self._adapt else self.params
        result = analyze(candles, symbol, tf, params)
        self.trends[key] = result.trend
        self.snapshots[key] = Snapshot(candles, result)
        current = {d.id: d for d in result.detections}

        if state is None:  # silent baseline
            self._state[key] = _TargetState(last_time, {i: d.status for i, d in current.items()})
            return []

        events: list[Event] = []
        for det_id, d in current.items():
            old = state.statuses.get(det_id)
            if old is None:
                if d.time > state.last_time:
                    events.append(Event("new", d))
            elif old != d.status:
                events.append(Event("updated", d, previous_status=old))
        self._state[key] = _TargetState(last_time, {i: d.status for i, d in current.items()})
        events.sort(key=lambda e: (e.detection.time, e.detection.type))
        return events

    # ---- health ----------------------------------------------------------------------
    def feed_status(self, symbol: str) -> str:
        h = self._health.get(symbol)
        if h is None or h.last_tick_change_clock is None:
            return "NO TICKS"
        return "LIVE" if self._clock() - h.last_tick_change_clock < self.stale_seconds else "STALE"

    def symbol_status(self, symbol: str) -> dict:
        h = self._health.get(symbol, _SymbolHealth())
        q = h.quote
        age = None if h.last_tick_change_clock is None else round(self._clock() - h.last_tick_change_clock, 1)
        return {"feed": self.feed_status(symbol), "error": h.last_error, "tick_age": age,
                "bid": q.bid if q else None, "ask": q.ask if q else None,
                "spread": q.spread if q else None}

    def heartbeat(self) -> list[str]:
        lines = []
        for symbol in sorted({s for s, _ in self.targets}):
            h = self._health.get(symbol, _SymbolHealth())
            q = h.quote
            price = f"bid {q.bid} ask {q.ask} spread {q.spread}" if q else "no quote"
            trends = ", ".join(f"{tf}:{self.trends.get((symbol, tf)) or '?'}"
                               for s, tf in self.targets if s == symbol)
            err = f" | PROBLEM: {h.last_error}" if h.last_error else ""
            lines.append(f"{symbol} [{self.feed_status(symbol)}] {price} | trend {trends}{err}")
        return lines

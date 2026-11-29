"""Local web dashboard (standard library only).

Threading model: ONE poller thread owns the data provider (MT5 is called only from it).
HTTP handlers never touch the provider; they read snapshots and enqueue commands.
Security: binds to 127.0.0.1 only, rejects unexpected Host headers (DNS rebinding),
and requires JSON content-type on POST. Analysis only - nothing here can place a trade.
"""
from __future__ import annotations

import json
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from app.config import EngineParams, TIMEFRAME_SECONDS
from app.data.provider import DataProvider
from app.engine.adapt import adapt_params, atr
from app.live.monitor import Monitor
from app.models import SymbolInfo

ALLOWED_TFS = ["M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1"]
STATIC = Path(__file__).parent / "static"
CHART_CANDLES = 150


class AppState:
    def __init__(self, provider: DataProvider, params: EngineParams, sinks=None,
                 interval: float = 1.0, demo_tick_every: float | None = None, stale_seconds: float = 60.0):
        self.provider = provider
        self.interval = interval
        self.demo_tick_every = demo_tick_every
        self._last_demo_tick = 0.0
        self.lock = threading.RLock()
        self.monitor = Monitor(provider, [], params, sinks or [], stale_seconds=stale_seconds,
                               adapt=adapt_params)
        self.commands: "queue.Queue[tuple]" = queue.Queue()
        self.symbols: list[SymbolInfo] = []
        self.provider_error: str | None = None
        self.watch_tfs: dict[str, list[str]] = {}
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="poller", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)

    # ---- poller thread ---------------------------------------------------------------
    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                if not self.provider.connected:
                    self.provider.connect()
                    self.symbols = self.provider.list_symbols()
                    self.provider_error = None
                elif not self.symbols:
                    self.symbols = self.provider.list_symbols()
                self._drain_commands()
                if self.demo_tick_every is not None and hasattr(self.provider, "tick"):
                    now = time.monotonic()
                    if now - self._last_demo_tick >= self.demo_tick_every:
                        self.provider.tick()
                        self._last_demo_tick = now
                with self.lock:
                    self.monitor.poll_once()
            except Exception as exc:  # noqa: BLE001 - keep the loop alive, show the problem in the UI
                self.provider_error = f"{type(exc).__name__}: {exc}"
            self._stop.wait(self.interval)

    def _drain_commands(self) -> None:
        while True:
            try:
                cmd = self.commands.get_nowait()
            except queue.Empty:
                return
            with self.lock:
                if cmd[0] == "watch":
                    _, symbol, tfs = cmd
                    self.monitor.remove_symbol(symbol)
                    for tf in tfs:
                        self.monitor.add_target(symbol, tf)
                    self.watch_tfs[symbol] = tfs
                elif cmd[0] == "unwatch":
                    self.monitor.remove_symbol(cmd[1])
                    self.watch_tfs.pop(cmd[1], None)

    # ---- read side (called from HTTP threads) ----------------------------------------
    def search(self, q: str, limit: int = 40) -> list[dict]:
        q = q.strip().lower()
        if not q:
            return []
        hits = []
        for s in self.symbols:
            name, hay = s.name.lower(), f"{s.name} {s.description} {s.path}".lower()
            if q in hay:
                hits.append((0 if name.startswith(q) else 1 if q in name else 2, len(s.name), s))
        hits.sort(key=lambda h: h[:2])
        return [{"name": s.name, "description": s.description, "path": s.path} for _, _, s in hits[:limit]]

    def state(self) -> dict:
        with self.lock:
            watching = []
            for symbol, tfs in self.watch_tfs.items():
                st = self.monitor.symbol_status(symbol)
                st.update(symbol=symbol, timeframes=tfs,
                          trends={tf: self.monitor.trends.get((symbol, tf)) for tf in tfs},
                          ready={tf: (symbol, tf) in self.monitor.snapshots for tf in tfs})
                watching.append(st)
            events = []
            for le in list(self.monitor.log)[-60:][::-1]:
                d = le.event.detection
                events.append(self._det_json(d) | {
                    "seq": le.seq, "received": le.received_at, "kind": le.event.kind,
                    "previous_status": le.event.previous_status})
        return {"provider": self.provider.name, "connected": self.provider.connected,
                "provider_error": self.provider_error, "symbol_count": len(self.symbols),
                "watching": watching, "events": events}

    @staticmethod
    def _det_json(d) -> dict:
        return {"id": d.id, "symbol": d.instrument, "timeframe": d.timeframe, "type": d.type,
                "direction": d.direction, "status": d.status, "time": d.time, "level": d.level,
                "zone_low": d.zone_low, "zone_high": d.zone_high, "evidence": d.evidence}

    def chart(self, symbol: str, tf: str) -> dict:
        with self.lock:
            snap = self.monitor.snapshots.get((symbol, tf))
            if snap is None:
                return {"ready": False}
            candles, result = snap.candles, snap.result
            shown = candles[-CHART_CANDLES:]
            first_time = shown[0].time
            lo, hi = min(c.low for c in shown), max(c.high for c in shown)
            margin = (hi - lo) * 0.5
            last_close = candles[-1].close

            fvgs = [self._det_json(d) for d in result.detections
                    if d.type == "FVG" and d.status != "filled" and d.time >= first_time]
            markers = [self._det_json(d) for d in result.detections
                       if d.type in ("BOS", "MSS", "SWEEP") and d.time >= first_time]
            levels = []
            for lv in result.levels:
                after = candles[lv.available_from_index + 1:]
                swept = any(c.high > lv.price for c in after) if lv.kind == "BSL" \
                    else any(c.low < lv.price for c in after)
                if not swept and lo - margin <= lv.price <= hi + margin:
                    levels.append({"price": lv.price, "kind": lv.kind, "source": lv.source,
                                   "members": lv.members})
            levels.sort(key=lambda l: abs(l["price"] - last_close))
            table = [self._det_json(d) for d in result.detections[-25:][::-1]]
            return {
                "ready": True, "symbol": symbol, "timeframe": tf, "trend": result.trend,
                "closed_time": candles[-1].time,
                "last_close": last_close, "atr": round(atr(candles), 8),
                "candles": [[c.time, c.open, c.high, c.low, c.close] for c in shown],
                "fvgs": fvgs, "markers": markers, "levels": levels[:12], "table": table,
            }

    def live(self, symbol: str, tf: str) -> dict:
        """Tiny, fast payload: quote + forming candle. The page calls this about once a second."""
        with self.lock:
            st = self.monitor.symbol_status(symbol)
            snap = self.monitor.snapshots.get((symbol, tf))
            fc = self.monitor.live.get((symbol, tf))
            return {"ready": snap is not None, "symbol": symbol, "timeframe": tf,
                    "feed": st["feed"], "bid": st["bid"], "ask": st["ask"], "spread": st["spread"],
                    "tick_age": st["tick_age"],
                    "forming": [fc.time, fc.open, fc.high, fc.low, fc.close] if fc else None,
                    "closed_time": snap.candles[-1].time if snap else None}

    # ---- write side ------------------------------------------------------------------
    def watch(self, symbol: str, tfs: list[str]) -> None:
        self.commands.put(("watch", symbol, tfs))

    def unwatch(self, symbol: str) -> None:
        self.commands.put(("unwatch", symbol))


def make_handler(app: AppState, port_getter):
    class Handler(BaseHTTPRequestHandler):
        server_version = "BIG27/0.2"

        def log_message(self, *a):  # keep the console clean
            pass

        def _host_ok(self) -> bool:
            host = (self.headers.get("Host") or "").lower()
            p = port_getter()
            return host in (f"127.0.0.1:{p}", f"localhost:{p}")

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code: int = 200) -> None:
            self._send(code, json.dumps(obj).encode(), "application/json")

        def do_GET(self):  # noqa: N802
            if not self._host_ok():
                return self._json({"error": "bad host"}, 403)
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            try:
                if u.path == "/":
                    return self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
                if u.path == "/api/symbols":
                    return self._json({"results": app.search(q.get("q", "")), "total": len(app.symbols)})
                if u.path == "/api/state":
                    return self._json(app.state())
                if u.path == "/api/live":
                    sym, tf = q.get("symbol", ""), q.get("tf", "")
                    if tf not in ALLOWED_TFS:
                        return self._json({"error": "bad timeframe"}, 400)
                    return self._json(app.live(sym, tf))
                if u.path == "/api/chart":
                    sym, tf = q.get("symbol", ""), q.get("tf", "")
                    if tf not in ALLOWED_TFS:
                        return self._json({"error": "bad timeframe"}, 400)
                    return self._json(app.chart(sym, tf))
                return self._json({"error": "not found"}, 404)
            except Exception as exc:  # noqa: BLE001
                return self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)

        def do_POST(self):  # noqa: N802
            if not self._host_ok():
                return self._json({"error": "bad host"}, 403)
            if "application/json" not in (self.headers.get("Content-Type") or ""):
                return self._json({"error": "JSON required"}, 415)
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 10_000:
                    return self._json({"error": "body too large"}, 413)
                body = json.loads(self.rfile.read(n) or b"{}")
                path = urlparse(self.path).path
                if path == "/api/watch":
                    symbol = str(body.get("symbol", "")).strip()
                    wanted = body.get("timeframes", [])
                    tfs = [t for t in ALLOWED_TFS if t in wanted]
                    if not symbol or len(symbol) > 40:
                        return self._json({"error": "symbol required"}, 400)
                    if not tfs:
                        return self._json({"error": "pick at least one valid timeframe"}, 400)
                    known = {s.name for s in app.symbols}
                    if known and symbol not in known:
                        return self._json({"error": f"{symbol} is not offered by this data source"}, 400)
                    app.watch(symbol, tfs)
                    return self._json({"ok": True})
                if path == "/api/unwatch":
                    app.unwatch(str(body.get("symbol", "")))
                    return self._json({"ok": True})
                return self._json({"error": "not found"}, 404)
            except json.JSONDecodeError:
                return self._json({"error": "invalid JSON"}, 400)
            except Exception as exc:  # noqa: BLE001
                return self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)

    return Handler


def create_server(app: AppState, port: int = 8000) -> ThreadingHTTPServer:
    holder: dict = {}
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app, lambda: holder["srv"].server_address[1]))
    holder["srv"] = srv
    return srv

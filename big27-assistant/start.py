"""BIG 27 Trading Assistant - start the dashboard.
    python start.py            -> real MT5 data (MetaTrader 5 must be open and logged in)
    python start.py --demo     -> simulated markets (BTCUSD, ETHUSD, XAUUSD, EURUSD, GBPUSD, USDJPY)
Then open http://127.0.0.1:8000 (it opens by itself). Stop with Ctrl+C."""
import argparse
import threading
import webbrowser

from app.config import EngineParams, load_mt5_settings
from app.data.mt5_adapter import Mt5Provider
from app.data.sim_provider import SimProvider
from app.live.sinks import JsonlJournalSink
from app.web.server import AppState, create_server


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true", help="simulated data, no MT5 needed")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--interval", type=float, default=1.0, help="seconds between data polls (live price + new-candle check)")
    ap.add_argument("--demo-speed", type=float, default=3.0, help="demo only: seconds per new candle")
    ap.add_argument("--lookback", type=int, default=2)
    ap.add_argument("--equal-atr", type=float, default=0.10, help="equal highs/lows tolerance, in ATRs")
    ap.add_argument("--fvg-atr", type=float, default=0.15, help="minimum FVG size, in ATRs")
    ap.add_argument("--stale", type=float, default=60.0)
    ap.add_argument("--journal", default="data/journal.jsonl")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()

    params = EngineParams(swing_lookback=a.lookback, equal_tolerance_atr=a.equal_atr, fvg_min_atr=a.fvg_atr)
    provider = SimProvider() if a.demo else Mt5Provider(load_mt5_settings())
    app = AppState(provider, params, sinks=[JsonlJournalSink(a.journal)],
                   interval=a.interval, demo_tick_every=a.demo_speed if a.demo else None,
                   stale_seconds=a.stale)
    app.start()
    server = create_server(app, a.port)
    url = f"http://127.0.0.1:{a.port}"
    print(f"BIG 27 Trading Assistant running at {url}  ({'DEMO data' if a.demo else 'MT5 data'})  - Ctrl+C to stop")
    if not a.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        server.shutdown()
        app.stop()
        if not a.demo:
            provider.shutdown()


if __name__ == "__main__":
    main()

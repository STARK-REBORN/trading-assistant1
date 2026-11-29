"""Live market monitor.
Real MT5:  python -m scripts.run_live XAUUSD --tf M5 M15 H1 --interval 5 --equal-tol 0.3 --fvg-min 0.2
Demo:      python -m scripts.run_live XAUUSD --tf M5 --replay data/candles/XAUUSD_M5.csv --interval 1
Stop with Ctrl+C. Detections are printed and appended to data/journal.jsonl."""
import argparse
import time

from app.config import EngineParams, load_mt5_settings
from app.data.csv_store import read_candles
from app.data.mt5_adapter import Mt5Provider
from app.data.replay_provider import ReplayProvider
from app.live.monitor import Monitor
from app.live.sinks import ConsoleSink, JsonlJournalSink


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("symbols", nargs="+")
    ap.add_argument("--tf", nargs="+", default=["M5"])
    ap.add_argument("--interval", type=float, default=5.0, help="seconds between polls")
    ap.add_argument("--heartbeat", type=float, default=60.0, help="seconds between status lines")
    ap.add_argument("--stale", type=float, default=60.0, help="seconds without a new tick => STALE")
    ap.add_argument("--lookback", type=int, default=2)
    ap.add_argument("--fvg-min", type=float, default=0.0)
    ap.add_argument("--equal-tol", type=float, default=0.0)
    ap.add_argument("--window", type=int, default=3)
    ap.add_argument("--journal", default="data/journal.jsonl")
    ap.add_argument("--replay", help="CSV to play back as fake live data (demo mode)")
    ap.add_argument("--replay-start", type=int, default=300, help="candles visible at start of replay")
    a = ap.parse_args()

    params = EngineParams(swing_lookback=a.lookback, fvg_min_size=a.fvg_min,
                          equal_tolerance=a.equal_tol, sweep_reclaim_window=a.window)
    if a.replay:
        provider = ReplayProvider(read_candles(a.replay), start=a.replay_start)
    else:
        provider = Mt5Provider(load_mt5_settings())
        provider.connect()

    targets = [(s, tf.upper()) for s in a.symbols for tf in a.tf]
    mon = Monitor(provider, targets, params, [ConsoleSink(), JsonlJournalSink(a.journal)],
                  stale_seconds=a.stale)
    print(f"Monitoring {', '.join(f'{s} {tf}' for s, tf in targets)} | poll {a.interval}s | "
          f"history baselined silently, alerts start with the next closed candle.", flush=True)

    last_hb = 0.0
    try:
        while True:
            mon.poll_once()
            now = time.monotonic()
            if now - last_hb >= a.heartbeat:
                for line in mon.heartbeat():
                    print("STATUS  " + line, flush=True)
                last_hb = now
            if a.replay:
                if provider.exhausted:
                    print("Replay finished.")
                    break
                provider.advance(1)
            time.sleep(a.interval)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        if not a.replay:
            provider.shutdown()


if __name__ == "__main__":
    main()

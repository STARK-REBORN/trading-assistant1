"""Run the engine on a saved CSV and print what it found.
Usage:  python -m scripts.analyze_csv data/candles/XAUUSD_M5.csv XAUUSD M5 [--lookback 2] [--fvg-min 0.2] [--equal-tol 0.3] [--last 30]"""
import argparse
from datetime import datetime, timezone

from app.config import EngineParams
from app.data.csv_store import read_candles
from app.data.validation import validate_candles
from app.engine import analyze


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("instrument")
    ap.add_argument("timeframe")
    ap.add_argument("--lookback", type=int, default=2)
    ap.add_argument("--fvg-min", type=float, default=0.0)
    ap.add_argument("--equal-tol", type=float, default=0.0)
    ap.add_argument("--window", type=int, default=3)
    ap.add_argument("--last", type=int, default=30, help="show only the last N detections")
    a = ap.parse_args()

    candles = read_candles(a.csv)
    errors = [i for i in validate_candles(candles, a.timeframe) if i.severity == "error"]
    if errors:
        raise SystemExit(f"Data has {len(errors)} error(s), first: {errors[0].message}")

    params = EngineParams(swing_lookback=a.lookback, fvg_min_size=a.fvg_min,
                          equal_tolerance=a.equal_tol, sweep_reclaim_window=a.window)
    r = analyze(candles, a.instrument, a.timeframe, params)
    print(f"{a.instrument} {a.timeframe}: {len(candles)} candles | trend: {r.trend or 'undetermined'} | "
          f"swings: {len(r.swings)} | detections: {len(r.detections)} | rules v{params.rule_version}")
    for d in r.detections[-a.last:]:
        t = datetime.fromtimestamp(d.time, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
        where = f"{d.zone_low}-{d.zone_high}" if d.zone_low is not None else d.level
        print(f"{t}  {d.type:<5} {d.direction:<8} {d.status:<16} @ {where}  [{d.id}]")
        print(f"    {d.evidence}")


if __name__ == "__main__":
    main()

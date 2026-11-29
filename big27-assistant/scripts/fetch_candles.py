"""Pull closed candles from MT5 and save to CSV.
Usage:  python -m scripts.fetch_candles XAUUSD M5 500
Symbol must match your broker's name exactly (Exness may use suffixes, e.g. XAUUSDm)."""
import sys

from app.config import load_mt5_settings
from app.data.csv_store import write_candles
from app.data.mt5_adapter import Mt5Provider
from app.data.validation import validate_candles


def main() -> None:
    if len(sys.argv) != 4:
        sys.exit("Usage: python -m scripts.fetch_candles SYMBOL TIMEFRAME COUNT")
    symbol, tf, count = sys.argv[1], sys.argv[2].upper(), int(sys.argv[3])
    provider = Mt5Provider(load_mt5_settings())
    try:
        candles = provider.get_candles(symbol, tf, count)
    finally:
        provider.shutdown()
    issues = validate_candles(candles, tf)
    errors = [i for i in issues if i.severity == "error"]
    path = f"data/candles/{symbol}_{tf}.csv"
    write_candles(path, candles)
    print(f"Saved {len(candles)} candles to {path}")
    print(f"Data checks: {len(errors)} error(s), {len(issues) - len(errors)} info note(s) (gaps)")
    for i in errors[:10]:
        print("  ERROR:", i.message)


if __name__ == "__main__":
    main()

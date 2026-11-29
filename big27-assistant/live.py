"""Shortcut: run the live market monitor.
    python live.py XAUUSD --tf M5 M15 --interval 5 --equal-tol 0.3 --fvg-min 0.2
All options are the same as scripts/run_live.py (add --help to see them)."""
from scripts.run_live import main

if __name__ == "__main__":
    main()

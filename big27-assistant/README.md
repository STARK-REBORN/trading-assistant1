# BIG 27 Trading Assistant

## START HERE (dashboard: search any market, pick it, analyse in real time)
    python start.py            # real MT5 data - MetaTrader 5 open and logged in
    python start.py --demo     # simulated markets, no MT5 needed
Opens http://127.0.0.1:8000 : search any symbol your broker offers (btc, gold, eurusd...), tick timeframes,
press Start analysis. Watch several markets at once. Rule thresholds scale with ATR, so any pair works.
Timeframes: M1 M5 M15 M30 H1 H4 D1 W1. The chart updates about once a second (live forming candle + bid/ask + tick age).
Chart is clean by default; toggles above it add BOS/MSS, sweeps, or everything.
Look up the exact broker name by searching (e.g. Exness may call Bitcoin BTCUSDm).

Analyst mode only: observes, detects, explains. Never places trades.

## Run (Windows, from the project folder, venv active)
    python -m unittest discover -s tests -t . -v         # all tests
    pip install MetaTrader5                               # once
    python -m scripts.fetch_candles XAUUSD M5 500         # needs MT5 terminal open and logged in
    python -m scripts.analyze_csv data/candles/XAUUSD_M5.csv XAUUSD M5 --equal-tol 0.3 --fvg-min 0.2

## Live monitoring (real time)  -- easiest: python live.py XAUUSD --tf M5 M15 --interval 5
    python -m scripts.run_live XAUUSD --tf M5 M15 H1 --interval 5 --equal-tol 0.3 --fvg-min 0.2
    python -m scripts.run_live XAUUSD --tf M5 --replay data/candles/XAUUSD_M5.csv --interval 1   # demo, no MT5
Polls every few seconds, re-analyses only when a new CLOSED candle appears, prints NEW/UPDATE events,
appends them to data/journal.jsonl, and prints a STATUS line (bid/ask/spread/feed LIVE or STALE/trend) every minute.
The first poll is a silent baseline, so existing history never alerts. Stop with Ctrl+C.

## Layout
    app/models.py        Candle, Swing, Level, Detection (deterministic ids)
    app/config.py        EngineParams (all rule numbers), MT5 env settings
    app/data/            provider interface, MT5 adapter, CSV store, validation
    app/engine/          swings, structure (BOS/MSS), fvg, liquidity (levels+sweeps), pipeline
    app/web/             dashboard server (stdlib) + static/index.html
    app/live/            monitor (poll loop, dedup, feed health), console + JSONL journal sinks
    tests/               hand-built candle tests (+ mirrored bull/bear versions)

## Rules implemented (v0.1.0), documented at the top of each engine file
swing_fractal, structure_close_break, fvg_three_candle, liquidity_levels, liquidity_sweep.
Detection uses closed candles only; swings are never used before they are confirmed.

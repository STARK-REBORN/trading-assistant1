"""Settings and rule parameters. Secrets come from environment variables, never from code."""
from __future__ import annotations

import os
from dataclasses import dataclass

TIMEFRAME_SECONDS = {
    "M1": 60, "M5": 300, "M15": 900, "M30": 1800, "H1": 3600, "H4": 14400, "D1": 86400, "W1": 604800,
}


@dataclass(frozen=True)
class EngineParams:
    """Every tunable number for the detection rules lives here, versioned."""
    rule_version: str = "0.1.0"
    swing_lookback: int = 2          # candles each side that must be lower/higher
    fvg_min_size: float = 0.0        # minimum gap size in price units
    equal_tolerance: float = 0.0     # max price distance for equal highs/lows (price units)
    sweep_reclaim_window: int = 3    # candles allowed to close back inside after closing beyond a level
    # Instrument-independent mode: when set, the absolute values above are derived from ATR(14) of the
    # candles being analysed (so one setting works for BTC at 90,000 and EURUSD at 1.05).
    equal_tolerance_atr: float | None = None
    fvg_min_atr: float | None = None


@dataclass(frozen=True)
class Mt5Settings:
    path: str | None = None
    login: str | None = None
    password: str | None = None
    server: str | None = None


def load_mt5_settings() -> Mt5Settings:
    return Mt5Settings(
        path=os.getenv("MT5_PATH"),
        login=os.getenv("MT5_LOGIN"),
        password=os.getenv("MT5_PASSWORD"),
        server=os.getenv("MT5_SERVER"),
    )

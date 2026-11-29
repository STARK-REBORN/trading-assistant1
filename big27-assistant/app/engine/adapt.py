"""Makes rule parameters instrument-independent by scaling them with volatility (ATR)."""
from __future__ import annotations

from dataclasses import replace

from app.config import EngineParams
from app.models import Candle


def atr(candles: list[Candle], period: int = 14) -> float:
    """Simple average of the last `period` true ranges (0.0 if fewer than 2 candles)."""
    if len(candles) < 2:
        return 0.0
    trs = []
    for i in range(1, len(candles)):
        c, pc = candles[i], candles[i - 1].close
        trs.append(max(c.high - c.low, abs(c.high - pc), abs(c.low - pc)))
    recent = trs[-period:]
    return sum(recent) / len(recent)


def adapt_params(candles: list[Candle], params: EngineParams) -> EngineParams:
    a = atr(candles)
    return replace(
        params,
        equal_tolerance=params.equal_tolerance_atr * a if params.equal_tolerance_atr is not None
        else params.equal_tolerance,
        fvg_min_size=params.fvg_min_atr * a if params.fvg_min_atr is not None else params.fvg_min_size,
    )

"""Runs every detector over one instrument/timeframe. Pure: candles in, structured results out."""
from __future__ import annotations

from dataclasses import dataclass, field

from app.config import EngineParams
from app.engine.fvg import detect_fvgs
from app.engine.liquidity import build_levels, detect_sweeps
from app.engine.structure import detect_structure
from app.engine.swings import find_swings
from app.models import Candle, Detection, Level, Swing


@dataclass
class AnalysisResult:
    instrument: str
    timeframe: str
    params: EngineParams
    trend: str | None
    swings: list[Swing] = field(default_factory=list)
    levels: list[Level] = field(default_factory=list)
    detections: list[Detection] = field(default_factory=list)


def analyze(candles: list[Candle], instrument: str, timeframe: str,
            params: EngineParams | None = None) -> AnalysisResult:
    params = params or EngineParams()
    swings = find_swings(candles, params.swing_lookback)
    structure, trend = detect_structure(candles, swings, instrument, timeframe, params)
    levels = build_levels(swings, params.equal_tolerance)
    sweeps = detect_sweeps(candles, levels, instrument, timeframe, params)
    fvgs = detect_fvgs(candles, instrument, timeframe, params)
    detections = sorted(structure + sweeps + fvgs, key=lambda d: (d.time, d.type))
    return AnalysisResult(instrument, timeframe, params, trend, swings, levels, detections)

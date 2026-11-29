from __future__ import annotations

import csv
from pathlib import Path

from app.models import Candle

FIELDS = ["time", "open", "high", "low", "close", "volume"]


def write_candles(path: str | Path, candles: list[Candle]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(FIELDS)
        for c in candles:
            w.writerow([c.time, c.open, c.high, c.low, c.close, c.volume])


def read_candles(path: str | Path) -> list[Candle]:
    with Path(path).open(newline="") as f:
        return [
            Candle(int(r["time"]), float(r["open"]), float(r["high"]), float(r["low"]),
                   float(r["close"]), float(r.get("volume") or 0))
            for r in csv.DictReader(f)
        ]

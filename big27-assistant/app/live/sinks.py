from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from app.live.monitor import Event


def _fmt_time(epoch: int) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")


def format_event(e: Event) -> str:
    d = e.detection
    where = f"{d.zone_low}-{d.zone_high}" if d.zone_low is not None else d.level
    head = "NEW    " if e.kind == "new" else "UPDATE "
    change = f" (was {e.previous_status})" if e.previous_status else ""
    return (f"{head}{d.instrument} {d.timeframe}  {d.type} {d.direction} {d.status}{change} @ {where}"
            f"  candle {_fmt_time(d.time)} [{d.id}]\n        {d.evidence}")


class ConsoleSink:
    def __call__(self, e: Event) -> None:
        print(format_event(e), flush=True)


class JsonlJournalSink:
    """Append-only journal, one JSON object per line. First version of Module 9."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, e: Event) -> None:
        d = e.detection
        row = {
            "recorded_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "event": e.kind, "previous_status": e.previous_status, "id": d.id,
            "instrument": d.instrument, "timeframe": d.timeframe, "type": d.type,
            "direction": d.direction, "status": d.status, "candle_time": d.time,
            "level": d.level, "zone_low": d.zone_low, "zone_high": d.zone_high,
            "rule": d.rule, "rule_version": d.rule_version, "evidence": d.evidence, "meta": d.meta,
        }
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")

import json
import tempfile
import unittest
from pathlib import Path

from app.config import EngineParams
from app.data.provider import DataProvider
from app.data.replay_provider import ReplayProvider
from app.live.monitor import Monitor
from app.live.sinks import JsonlJournalSink, format_event
from tests.helpers import candles_from
from tests.test_structure import ROWS

P = EngineParams(swing_lookback=1)


def summary(events):
    return [(e.kind, e.detection.type, e.detection.direction, e.detection.status, e.previous_status)
            for e in events]


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.c = candles_from(ROWS)
        self.p = ReplayProvider(self.c, start=5)
        self.m = Monitor(self.p, [("TEST", "M5")], P)

    def test_baseline_is_silent(self):
        self.assertEqual(self.m.poll_once(), [])

    def test_new_and_updated_events_in_order(self):
        self.m.poll_once()
        self.p.advance(1)
        self.assertEqual(summary(self.m.poll_once()),
                         [("new", "BOS", "bullish", "confirmed", None),
                          ("new", "SWEEP", "bearish", "possible", None)])
        self.p.advance(1)
        self.assertEqual(summary(self.m.poll_once()),
                         [("new", "FVG", "bullish", "open", None),
                          ("new", "SWEEP", "bearish", "confirmed", None)])
        self.p.advance(1)
        self.assertEqual(summary(self.m.poll_once()),
                         [("updated", "FVG", "bullish", "filled", "open"),
                          ("new", "MSS", "bearish", "confirmed", None),
                          ("new", "SWEEP", "bullish", "possible", None)])

    def test_no_new_candle_means_no_repeat_alerts(self):
        self.m.poll_once()
        self.p.advance(1)
        self.assertEqual(len(self.m.poll_once()), 2)
        self.assertEqual(self.m.poll_once(), [])
        self.assertEqual(self.m.poll_once(), [])

    def test_old_history_never_alerts_when_window_slides(self):
        # tiny history window: detections near the start fall out and must not re-alert as "new"
        m = Monitor(ReplayProvider(self.c, start=5), [("TEST", "M5")], P, history=4)
        m.poll_once()
        m.provider.advance(1)
        for e in m.poll_once():
            self.assertGreater(e.detection.time, self.c[4].time)

    def test_trend_is_tracked(self):
        self.m.poll_once()
        self.p.advance(3)
        self.m.poll_once()
        self.assertEqual(self.m.trends[("TEST", "M5")], "bearish")

    def test_provider_error_does_not_crash_and_is_reported(self):
        class Broken(DataProvider):
            def get_candles(self, symbol, timeframe, count):
                raise RuntimeError("terminal not running")

        m = Monitor(Broken(), [("TEST", "M5")], P)
        self.assertEqual(m.poll_once(), [])
        self.assertIn("terminal not running", m.heartbeat()[0])

    def test_invalid_data_is_rejected_not_analysed(self):
        bad = list(self.c)
        bad[3] = bad[3].__class__(bad[3].time, 10, 5, 9, 10)  # high < low
        m = Monitor(ReplayProvider(bad, start=6), [("TEST", "M5")], P)
        self.assertEqual(m.poll_once(), [])
        self.assertIn("invalid data", m.heartbeat()[0])
        self.assertEqual(m.trends, {})


class FeedHealthTests(unittest.TestCase):
    def test_live_then_stale_then_live_again(self):
        clock = FakeClock()
        p = ReplayProvider(candles_from(ROWS), start=5)
        m = Monitor(p, [("TEST", "M5")], P, stale_seconds=60, clock=clock)
        self.assertEqual(m.feed_status("TEST"), "NO TICKS")
        m.poll_once()
        self.assertEqual(m.feed_status("TEST"), "LIVE")
        clock.t = 61          # no new tick for > 60s
        m.poll_once()
        self.assertEqual(m.feed_status("TEST"), "STALE")
        p.advance(1)          # a new tick arrives
        m.poll_once()
        self.assertEqual(m.feed_status("TEST"), "LIVE")


class SinkTests(unittest.TestCase):
    def test_journal_writes_one_json_line_per_event(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "j.jsonl"
            p = ReplayProvider(candles_from(ROWS), start=5)
            m = Monitor(p, [("TEST", "M5")], P, [JsonlJournalSink(path)])
            m.poll_once()
            p.advance(1)
            m.poll_once()
            rows = [json.loads(l) for l in path.read_text().splitlines()]
            self.assertEqual([r["type"] for r in rows], ["BOS", "SWEEP"])
            self.assertEqual(rows[0]["rule_version"], "0.1.0")
            self.assertEqual(len(rows[0]["id"]), 12)

    def test_format_event_is_readable(self):
        p = ReplayProvider(candles_from(ROWS), start=5)
        m = Monitor(p, [("TEST", "M5")], P)
        m.poll_once()
        p.advance(1)
        text = format_event(m.poll_once()[0])
        self.assertIn("NEW", text)
        self.assertIn("BOS bullish confirmed", text)


if __name__ == "__main__":
    unittest.main()

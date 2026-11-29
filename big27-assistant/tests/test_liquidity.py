import unittest

from app.config import EngineParams
from app.engine.liquidity import build_levels, detect_sweeps
from app.models import Level, Swing
from tests.helpers import candles_from

P = EngineParams(sweep_reclaim_window=3)
BSL = Level(price=100, kind="BSL", source="swing", index=0, available_from_index=0)
SSL = Level(price=100, kind="SSL", source="swing", index=0, available_from_index=0)
QUIET = (98, 99, 97, 98)


def sweeps(rows, level):
    return detect_sweeps(candles_from(rows), [level], "TEST", "M5", P)


class SweepTests(unittest.TestCase):
    def test_wick_sweep_confirmed(self):
        d = sweeps([QUIET, QUIET, (98, 101, 97.5, 99)], BSL)
        self.assertEqual([(x.status, x.direction, x.meta["mode"]) for x in d],
                         [("confirmed", "bearish", "wick")])

    def test_close_beyond_then_reclaim_is_confirmed(self):
        d = sweeps([QUIET, QUIET, (99, 102, 98.5, 101), (101, 101.5, 99, 99.5)], BSL)
        self.assertEqual([(x.status, x.meta["mode"], x.meta["reclaim_candles"]) for x in d],
                         [("confirmed", "reclaim", 1)])

    def test_close_beyond_window_unfinished_is_possible(self):
        d = sweeps([QUIET, QUIET, (99, 102, 98.5, 101)], BSL)
        self.assertEqual([(x.status, x.meta["mode"]) for x in d], [("possible", "pending")])

    def test_breakout_without_reclaim_emits_nothing(self):
        rows = [QUIET, QUIET, (99, 102, 98.5, 101)] + [(101, 103, 100.5, 102)] * 3
        self.assertEqual(sweeps(rows, BSL), [])

    def test_approach_without_touching_emits_nothing(self):
        self.assertEqual(sweeps([QUIET, (98, 99.9, 97, 99), (99, 99.5, 98, 99)], BSL), [])

    def test_ssl_wick_sweep(self):
        d = sweeps([(105, 106, 104, 105), (105, 106, 104, 105), (101, 102, 99, 101.5)], SSL)
        self.assertEqual([(x.status, x.direction) for x in d], [("confirmed", "bullish")])

    def test_level_unusable_before_available(self):
        lv = Level(100, "BSL", "swing", 0, available_from_index=5)
        self.assertEqual(sweeps([QUIET, QUIET, (98, 101, 97.5, 99)], lv), [])

    def test_only_first_interaction_counts(self):
        rows = [QUIET, QUIET, (98, 101, 97.5, 99), (99, 102, 98, 99.5)]
        self.assertEqual(len(sweeps(rows, BSL)), 1)


class LevelTests(unittest.TestCase):
    def test_equal_highs_merge(self):
        sw = [Swing(2, 0, 100.0, "high", 3), Swing(10, 0, 100.2, "high", 11)]
        lv = build_levels(sw, 0.3)
        self.assertEqual([(l.kind, l.source, l.price, l.available_from_index, l.members) for l in lv],
                         [("BSL", "equal", 100.2, 11, 2)])

    def test_not_equal_when_outside_tolerance(self):
        sw = [Swing(2, 0, 100.0, "high", 3), Swing(10, 0, 100.2, "high", 11)]
        self.assertEqual(len(build_levels(sw, 0.1)), 2)

    def test_equal_lows_use_lowest_price(self):
        sw = [Swing(2, 0, 50.0, "low", 3), Swing(8, 0, 49.9, "low", 9)]
        lv = build_levels(sw, 0.2)
        self.assertEqual([(l.kind, l.price) for l in lv], [("SSL", 49.9)])


if __name__ == "__main__":
    unittest.main()

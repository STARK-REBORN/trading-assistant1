import unittest

from app.config import EngineParams
from app.engine.structure import detect_structure
from app.engine.swings import find_swings
from tests.helpers import candles_from, mirror

ROWS = [
    (10, 11, 9, 10),
    (10, 13, 10, 12),
    (12, 12, 10.5, 11),
    (11, 11.5, 9.5, 10),
    (10, 12, 9.8, 11.5),
    (11.5, 14, 11, 13.5),     # close 13.5 > swing high 13  -> BOS bullish
    (13.5, 13.8, 12.5, 13),
    (13, 13.2, 9, 9.2),       # close 9.2 < swing low 9.5   -> MSS bearish
]
P = EngineParams(swing_lookback=1)


def run(rows):
    c = candles_from(rows)
    return detect_structure(c, find_swings(c, 1), "TEST", "M5", P), c


class StructureTests(unittest.TestCase):
    def test_bos_then_mss(self):
        (dets, trend), c = run(ROWS)
        self.assertEqual([(d.type, d.direction, d.level, d.time) for d in dets],
                         [("BOS", "bullish", 13, c[5].time), ("MSS", "bearish", 9.5, c[7].time)])
        self.assertEqual(trend, "bearish")

    def test_mirrored_series(self):
        (dets, trend), c = run(mirror(ROWS))
        self.assertEqual([(d.type, d.direction) for d in dets], [("BOS", "bearish"), ("MSS", "bullish")])
        self.assertEqual(trend, "bullish")

    def test_wick_alone_is_not_a_break(self):
        rows = [list(r) for r in ROWS[:5]] + [[11.5, 14, 11, 12.5]]  # wick above 13, close below
        (dets, trend), _ = run([tuple(r) for r in rows])
        self.assertEqual(dets, [])
        self.assertIsNone(trend)

    def test_no_lookahead_swing_unusable_before_confirmation(self):
        # swing high at index 1 (13) is only confirmed at index 2; a close above at index 2 must not use it
        rows = [(10, 11, 9, 10), (10, 13, 10, 12), (12, 14, 11, 13.5)]
        (dets, _), _ = run(rows)
        self.assertEqual(dets, [])

    def test_ids_are_deterministic(self):
        (a, _), _ = run(ROWS)
        (b, _), _ = run(ROWS)
        self.assertEqual([d.id for d in a], [d.id for d in b])
        self.assertEqual(len({d.id for d in a}), 2)


if __name__ == "__main__":
    unittest.main()

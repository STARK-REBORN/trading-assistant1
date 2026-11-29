import unittest

from app.config import EngineParams
from app.engine.fvg import detect_fvgs
from tests.helpers import candles_from, mirror

BASE = [
    (10, 10.5, 9.5, 10.4),
    (10.4, 12.5, 10.3, 12.4),
    (12.4, 13, 11, 12.8),      # low 11 > high[0] 10.5 -> bullish FVG (10.5, 11)
]


def fv(rows, **kw):
    return detect_fvgs(candles_from(rows), "TEST", "M5", EngineParams(**kw))


class FvgTests(unittest.TestCase):
    def test_bullish_open(self):
        d = fv(BASE + [(12.8, 13, 12, 12.5)])
        self.assertEqual(len(d), 1)
        self.assertEqual((d[0].direction, d[0].zone_low, d[0].zone_high, d[0].status),
                         ("bullish", 10.5, 11, "open"))

    def test_partial_fill(self):
        d = fv(BASE + [(12.8, 13, 10.8, 12.5)])
        self.assertEqual(d[0].status, "partially_filled")

    def test_full_fill(self):
        d = fv(BASE + [(12.8, 13, 10.4, 12.5)])
        self.assertEqual(d[0].status, "filled")

    def test_bearish_mirror(self):
        d = fv(mirror(BASE + [(12.8, 13, 12, 12.5)]))
        self.assertEqual((d[0].direction, d[0].zone_low, d[0].zone_high, d[0].status),
                         ("bearish", 89, 89.5, "open"))

    def test_min_size_filters_small_gaps(self):
        self.assertEqual(fv(BASE, fvg_min_size=1.0), [])
        self.assertEqual(len(fv(BASE, fvg_min_size=0.5)), 1)

    def test_overlapping_candles_make_no_gap(self):
        self.assertEqual(fv([(10, 11, 9, 10), (10, 12, 10, 11), (11, 12, 10.5, 11)]), [])


if __name__ == "__main__":
    unittest.main()

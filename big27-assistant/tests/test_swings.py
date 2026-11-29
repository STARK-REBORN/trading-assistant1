import unittest

from app.engine.swings import find_swings
from tests.helpers import candles_from


class SwingTests(unittest.TestCase):
    def test_single_swing_high(self):
        c = candles_from([(10, 10, 9, 10), (10, 12, 10, 11), (11, 11, 9.5, 10)])
        s = find_swings(c, 1)
        self.assertEqual([(x.index, x.kind, x.price, x.confirmed_index) for x in s], [(1, "high", 12, 2)])

    def test_single_swing_low(self):
        c = candles_from([(10, 11, 10, 10.5), (10, 10.5, 8, 9), (9, 11, 9, 10.5)])
        s = find_swings(c, 1)
        self.assertEqual([(x.index, x.kind, x.price) for x in s], [(1, "low", 8)])

    def test_equal_adjacent_highs_count_once(self):
        c = candles_from([(10, 10, 9, 10), (10, 12, 10, 11), (11, 12, 10, 11), (11, 10, 9.5, 10)])
        highs = [x for x in find_swings(c, 1) if x.kind == "high"]
        self.assertEqual([(x.index, x.price) for x in highs], [(1, 12)])

    def test_edges_are_never_swings(self):
        c = candles_from([(10, 20, 1, 10), (10, 11, 9, 10), (10, 11, 9, 10), (10, 20, 1, 10)])
        self.assertEqual(find_swings(c, 1), [])

    def test_lookback_two_needs_two_candles_each_side(self):
        rows = [(10, 11, 9, 10), (10, 12, 9, 11), (11, 15, 10, 14), (14, 13, 10, 11), (11, 12, 9, 10)]
        s = find_swings(candles_from(rows), 2)
        self.assertEqual([(x.index, x.kind) for x in s if x.kind == "high"], [(2, "high")])
        self.assertEqual(s[0].confirmed_index, 4)


if __name__ == "__main__":
    unittest.main()

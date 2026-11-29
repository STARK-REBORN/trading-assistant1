import unittest

from app.data.validation import validate_candles
from app.engine import analyze
from app.config import EngineParams
from app.models import Candle
from tests.helpers import START, candles_from
from tests.test_structure import ROWS


class ValidationTests(unittest.TestCase):
    def test_clean_data_has_no_issues(self):
        self.assertEqual(validate_candles(candles_from(ROWS), "M5"), [])

    def test_detects_bad_ohlc_duplicates_order_and_gaps(self):
        c = [Candle(START, 10, 9, 11, 10),                # high < low
             Candle(START + 300, 10, 11, 9, 10),
             Candle(START + 300, 10, 11, 9, 10),          # duplicate
             Candle(START + 100, 10, 11, 9, 10),          # backwards
             Candle(START + 100 + 900, 10, 11, 9, 10)]    # 2 missing
        kinds = [i.kind for i in validate_candles(c, "M5")]
        self.assertEqual(kinds, ["invalid_ohlc", "duplicate", "out_of_order", "gap"])


class PipelineTests(unittest.TestCase):
    def test_pipeline_runs_and_is_deterministic(self):
        c = candles_from(ROWS)
        a = analyze(c, "TEST", "M5", EngineParams(swing_lookback=1))
        b = analyze(c, "TEST", "M5", EngineParams(swing_lookback=1))
        self.assertEqual([d.id for d in a.detections], [d.id for d in b.detections])
        self.assertIn("BOS", [d.type for d in a.detections])
        self.assertIn("MSS", [d.type for d in a.detections])
        self.assertEqual(a.trend, "bearish")


if __name__ == "__main__":
    unittest.main()

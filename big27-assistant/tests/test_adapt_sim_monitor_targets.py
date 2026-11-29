import unittest

from app.config import EngineParams
from app.data.sim_provider import SimProvider
from app.engine import analyze
from app.engine.adapt import adapt_params, atr
from app.live.monitor import Monitor
from tests.helpers import candles_from


class AtrTests(unittest.TestCase):
    def test_atr_simple_average_of_true_ranges(self):
        c = candles_from([(10, 11, 9, 10), (10, 12, 10, 11), (11, 13, 10, 12)])
        # TR1 = max(2, |12-10|, |10-10|) = 2 ; TR2 = max(3, |13-11|, |10-11|) = 3
        self.assertAlmostEqual(atr(c), 2.5)

    def test_adapt_scales_with_price_level(self):
        p = EngineParams(equal_tolerance_atr=0.1, fvg_min_atr=0.2)
        small = adapt_params(candles_from([(1.0, 1.01, 0.99, 1.0)] * 20), p)
        big = adapt_params(candles_from([(90000, 90200, 89800, 90000)] * 20), p)
        self.assertAlmostEqual(small.fvg_min_size, 0.2 * 0.02)
        self.assertAlmostEqual(big.fvg_min_size, 0.2 * 400)
        self.assertAlmostEqual(big.equal_tolerance, 0.1 * 400)

    def test_without_atr_settings_absolute_values_are_kept(self):
        p = EngineParams(equal_tolerance=0.3, fvg_min_size=0.2)
        out = adapt_params(candles_from([(10, 11, 9, 10)] * 5), p)
        self.assertEqual((out.equal_tolerance, out.fvg_min_size), (0.3, 0.2))


class SimTests(unittest.TestCase):
    def test_deterministic_and_all_symbols_present(self):
        a, b = SimProvider(history=50), SimProvider(history=50)
        self.assertEqual(a.get_candles("BTCUSD", "M5", 50), b.get_candles("BTCUSD", "M5", 50))
        self.assertIn("BTCUSD", [s.name for s in a.list_symbols()])

    def test_tick_adds_one_candle_everywhere_and_data_is_valid(self):
        from app.data.validation import validate_candles
        s = SimProvider(history=30)
        s.tick()
        for sym in ("BTCUSD", "EURUSD"):
            c = s.get_candles(sym, "M5", 500)
            self.assertEqual(len(c), 31)
            self.assertEqual([i for i in validate_candles(c, "M5") if i.severity == "error"], [])

    def test_engine_scales_to_btc_and_eurusd(self):
        s = SimProvider(history=600)
        p = EngineParams(equal_tolerance_atr=0.1, fvg_min_atr=0.15)
        for sym in ("BTCUSD", "EURUSD"):
            c = s.get_candles(sym, "M5", 600)
            r = analyze(c, sym, "M5", adapt_params(c, p))
            kinds = {d.type for d in r.detections}
            self.assertTrue({"FVG", "BOS"} <= kinds, f"{sym}: {kinds}")


class DynamicTargetTests(unittest.TestCase):
    def test_add_remove_and_event_log(self):
        sim = SimProvider(history=300)
        m = Monitor(sim, [], EngineParams(swing_lookback=2, equal_tolerance_atr=0.1, fvg_min_atr=0.1),
                    adapt=adapt_params)
        m.add_target("BTCUSD", "M5")
        m.add_target("EURUSD", "M5")
        m.add_target("EURUSD", "M5")  # duplicate ignored
        self.assertEqual(len(m.targets), 2)
        m.poll_once()                  # baseline
        self.assertIn(("BTCUSD", "M5"), m.snapshots)
        for _ in range(60):
            sim.tick()
            m.poll_once()
        self.assertGreater(len(m.log), 0)
        seqs = [e.seq for e in m.log]
        self.assertEqual(seqs, sorted(seqs))
        m.remove_symbol("BTCUSD")
        self.assertEqual(m.targets, [("EURUSD", "M5")])
        self.assertNotIn(("BTCUSD", "M5"), m.snapshots)
        self.assertEqual(m.symbol_status("BTCUSD")["feed"], "NO TICKS")


if __name__ == "__main__":
    unittest.main()

import http.client
import json
import threading
import time
import unittest

from app.config import EngineParams, TIMEFRAME_SECONDS
from app.data.provider import DataProvider
from app.data.sim_provider import SimProvider
from app.data.validation import validate_candles
from app.engine.adapt import adapt_params
from app.live.monitor import Monitor
from app.web.server import AppState, ALLOWED_TFS, create_server
from tests.helpers import candles_from


class TimeframeTests(unittest.TestCase):
    def test_all_requested_timeframes_exist(self):
        for tf in ("M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1"):
            self.assertIn(tf, TIMEFRAME_SECONDS)
            self.assertIn(tf, ALLOWED_TFS)
        self.assertEqual(TIMEFRAME_SECONDS["M30"], 1800)

    def test_weekend_gaps_on_daily_and_weekly_are_not_reported(self):
        day = TIMEFRAME_SECONDS["D1"]
        c = candles_from([(10, 11, 9, 10)] * 3, step=day)
        c[2] = c[2].__class__(c[2].time + 2 * day, 10, 11, 9, 10)   # skip two days (weekend)
        self.assertEqual(validate_candles(c, "D1"), [])


class FormingCandleTests(unittest.TestCase):
    def test_forming_candle_is_newer_than_last_closed_and_valid(self):
        sim = SimProvider(history=50)
        closed = sim.get_candles("BTCUSD", "M5", 5)[-1]
        f = sim.get_live_candle("BTCUSD", "M5")
        self.assertGreater(f.time, closed.time)
        for _ in range(20):
            f = sim.get_live_candle("BTCUSD", "M5")
            self.assertTrue(f.low <= min(f.open, f.close) and f.high >= max(f.open, f.close))

    def test_quote_time_changes_every_poll_in_demo(self):
        sim = SimProvider(history=20)
        self.assertNotEqual(sim.get_quote("BTCUSD").time, sim.get_quote("BTCUSD").time)

    def test_monitor_stores_forming_candle_but_never_analyses_it(self):
        sim = SimProvider(history=300)
        m = Monitor(sim, [("BTCUSD", "M5")], EngineParams(equal_tolerance_atr=0.1, fvg_min_atr=0.1), adapt=adapt_params)
        m.poll_once()
        self.assertIn(("BTCUSD", "M5"), m.live)
        analysed_last = m.snapshots[("BTCUSD", "M5")].candles[-1].time
        self.assertGreater(m.live[("BTCUSD", "M5")].time, analysed_last)

    def test_no_new_candle_means_no_reanalysis_but_forming_candle_still_updates(self):
        sim = SimProvider(history=300)
        m = Monitor(sim, [("BTCUSD", "M5")], EngineParams(), adapt=adapt_params)
        m.poll_once()
        snap = m.snapshots[("BTCUSD", "M5")]
        first = m.live[("BTCUSD", "M5")]
        for _ in range(5):
            m.poll_once()
        self.assertIs(m.snapshots[("BTCUSD", "M5")], snap)            # same object => analysis not re-run
        self.assertNotEqual(m.live[("BTCUSD", "M5")].close, first.close)

    def test_forming_candle_failure_is_not_fatal(self):
        class Flaky(SimProvider):
            def get_live_candle(self, symbol, timeframe):
                raise RuntimeError("boom")
        m = Monitor(Flaky(history=300), [("BTCUSD", "M5")], EngineParams())
        m.poll_once()
        self.assertIn(("BTCUSD", "M5"), m.snapshots)

    def test_tick_age_is_reported(self):
        sim = SimProvider(history=300)
        m = Monitor(sim, [("BTCUSD", "M5")], EngineParams())
        self.assertIsNone(m.symbol_status("BTCUSD")["tick_age"])
        m.poll_once()
        self.assertIsNotNone(m.symbol_status("BTCUSD")["tick_age"])

    def test_default_provider_has_no_forming_candle(self):
        class Plain(DataProvider):
            def get_candles(self, *a): return []
        self.assertIsNone(Plain().get_live_candle("X", "M5"))


class LiveEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = AppState(SimProvider(history=400), EngineParams(equal_tolerance_atr=0.1, fvg_min_atr=0.15),
                           interval=0.03, demo_tick_every=0.5)
        cls.app.start()
        cls.server = create_server(cls.app, 0)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.app.stop()

    def get(self, path):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("GET", path, headers={"Host": f"127.0.0.1:{self.port}"})
        r = c.getresponse()
        return r.status, json.loads(r.read())

    def test_watch_daily_weekly_and_poll_live(self):
        end = time.time() + 5
        while time.time() < end and not self.app.symbols:
            time.sleep(0.05)
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("POST", "/api/watch", body=json.dumps({"symbol": "BTCUSD", "timeframes": ["W1", "D1", "M30", "M5"]}),
                  headers={"Host": f"127.0.0.1:{self.port}", "Content-Type": "application/json"})
        self.assertEqual(c.getresponse().status, 200)
        end = time.time() + 8
        live = {}
        while time.time() < end:
            _, live = self.get("/api/live?symbol=BTCUSD&tf=W1")
            if live.get("ready") and live.get("forming"):
                break
            time.sleep(0.05)
        self.assertTrue(live["ready"])
        self.assertEqual(len(live["forming"]), 5)
        self.assertGreater(live["ask"], live["bid"])
        self.assertIsNotNone(live["tick_age"])
        st, state = self.get("/api/state")
        w = [x for x in state["watching"] if x["symbol"] == "BTCUSD"][0]
        self.assertEqual(w["timeframes"], ["M5", "M30", "D1", "W1"])      # kept in canonical order
        # forming candle changes between polls; the closed-candle chart payload carries closed_time
        a = self.get("/api/live?symbol=BTCUSD&tf=M5")[1]["forming"]
        time.sleep(0.15)
        b = self.get("/api/live?symbol=BTCUSD&tf=M5")[1]["forming"]
        self.assertNotEqual(a[4], b[4])
        _, ch = self.get("/api/chart?symbol=BTCUSD&tf=D1")
        self.assertTrue(ch["ready"])
        self.assertIn("closed_time", ch)
        self.assertEqual(self.get("/api/live?symbol=BTCUSD&tf=W9")[0], 400)


if __name__ == "__main__":
    unittest.main()

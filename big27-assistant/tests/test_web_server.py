import http.client
import json
import threading
import time
import unittest

from app.config import EngineParams
from app.data.sim_provider import SimProvider
from app.web.server import AppState, create_server


class WebServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = AppState(SimProvider(history=400),
                           EngineParams(equal_tolerance_atr=0.1, fvg_min_atr=0.15),
                           interval=0.03, demo_tick_every=0.0)
        cls.app.start()
        cls.server = create_server(cls.app, 0)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.app.stop()

    def req(self, method, path, body=None, headers=None, host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        h = {"Host": host or f"127.0.0.1:{self.port}"}
        data = None
        if body is not None:
            data = json.dumps(body)
            h["Content-Type"] = "application/json"
        h.update(headers or {})
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        raw = r.read()
        c.close()
        try:
            return r.status, json.loads(raw)
        except ValueError:
            return r.status, raw

    def wait_for(self, fn, timeout=8):
        end = time.time() + timeout
        while time.time() < end:
            v = fn()
            if v:
                return v
            time.sleep(0.05)
        self.fail("timed out waiting")

    def test_01_page_and_search(self):
        st, html = self.req("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn(b"Find a market", html)
        self.wait_for(lambda: self.req("GET", "/api/symbols?q=btc")[1]["results"])
        _, j = self.req("GET", "/api/symbols?q=btc")
        self.assertEqual(j["results"][0]["name"], "BTCUSD")
        _, j = self.req("GET", "/api/symbols?q=gold")        # matches description, not just name
        self.assertEqual([r["name"] for r in j["results"]], ["XAUUSD"])
        self.assertEqual(self.req("GET", "/api/symbols?q=")[1]["results"], [])

    def test_02_watch_btc_then_state_chart_and_unwatch(self):
        self.wait_for(lambda: self.app.symbols)
        st, _ = self.req("POST", "/api/watch", {"symbol": "BTCUSD", "timeframes": ["M5", "M15"]})
        self.assertEqual(st, 200)
        st2, _ = self.req("POST", "/api/watch", {"symbol": "EURUSD", "timeframes": ["M5"]})
        self.assertEqual(st2, 200)

        def ready():
            s = self.req("GET", "/api/state")[1]
            w = {x["symbol"]: x for x in s["watching"]}
            return w if "BTCUSD" in w and "EURUSD" in w and all(w["BTCUSD"]["ready"].values()) else None
        w = self.wait_for(ready)
        self.assertEqual(w["BTCUSD"]["timeframes"], ["M5", "M15"])
        self.assertEqual(w["BTCUSD"]["feed"], "LIVE")
        self.assertGreater(w["BTCUSD"]["ask"], w["BTCUSD"]["bid"])

        _, ch = self.req("GET", "/api/chart?symbol=BTCUSD&tf=M5")
        self.assertTrue(ch["ready"])
        self.assertEqual(len(ch["candles"]), 150)
        self.assertEqual(len(ch["candles"][0]), 5)
        self.assertTrue(ch["table"])
        self.assertGreater(ch["last_close"], 10000)       # BTC-sized prices, not gold-sized

        # live alerts arrive as the simulated market keeps ticking
        ev = self.wait_for(lambda: self.req("GET", "/api/state")[1]["events"])
        self.assertIn(ev[0]["symbol"], ("BTCUSD", "EURUSD"))
        self.assertIn(ev[0]["kind"], ("new", "updated"))

        self.assertEqual(self.req("POST", "/api/unwatch", {"symbol": "EURUSD"})[0], 200)
        self.wait_for(lambda: "EURUSD" not in [x["symbol"] for x in self.req("GET", "/api/state")[1]["watching"]])
        self.assertFalse(self.req("GET", "/api/chart?symbol=EURUSD&tf=M5")[1]["ready"])

    def test_03_validation_and_security(self):
        self.wait_for(lambda: self.app.symbols)
        self.assertEqual(self.req("POST", "/api/watch", {"symbol": "NOPE", "timeframes": ["M5"]})[0], 400)
        self.assertEqual(self.req("POST", "/api/watch", {"symbol": "BTCUSD", "timeframes": ["W9"]})[0], 400)
        self.assertEqual(self.req("POST", "/api/watch", {"symbol": "", "timeframes": ["M5"]})[0], 400)
        self.assertEqual(self.req("GET", "/api/chart?symbol=BTCUSD&tf=BAD")[0], 400)
        self.assertEqual(self.req("GET", "/api/state", host="evil.example.com")[0], 403)   # DNS-rebinding guard
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("POST", "/api/watch", body="symbol=BTCUSD",
                  headers={"Host": f"127.0.0.1:{self.port}", "Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(c.getresponse().status, 415)                                      # no cross-site form posts
        self.assertEqual(self.req("GET", "/nope")[0], 404)


class DisconnectedProviderTests(unittest.TestCase):
    def test_provider_that_cannot_connect_is_reported_not_fatal(self):
        from app.data.provider import DataProvider

        class NoTerminal(DataProvider):
            name = "mt5"
            def __init__(self): self._ok = False
            @property
            def connected(self): return self._ok
            def connect(self): raise ConnectionError("MT5 initialize failed: (-10005, 'IPC timeout')")
            def get_candles(self, *a): return []

        app = AppState(NoTerminal(), EngineParams(), interval=0.02)
        app.start()
        try:
            end = time.time() + 3
            while time.time() < end and not app.state()["provider_error"]:
                time.sleep(0.02)
            s = app.state()
            self.assertFalse(s["connected"])
            self.assertIn("IPC timeout", s["provider_error"])
        finally:
            app.stop()


if __name__ == "__main__":
    unittest.main()

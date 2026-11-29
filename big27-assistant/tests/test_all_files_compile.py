import pathlib
import py_compile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class CompileTests(unittest.TestCase):
    def test_every_python_file_compiles_and_mt5_adapter_imports(self):
        """Catches syntax errors in files the other tests never import (e.g. the MT5 adapter)."""
        for f in list(ROOT.glob("*.py")) + list((ROOT / "app").rglob("*.py")) + list((ROOT / "scripts").glob("*.py")):
            py_compile.compile(str(f), doraise=True)
        from app.data.mt5_adapter import Mt5Provider   # MetaTrader5 itself is imported lazily
        p = Mt5Provider()
        self.assertFalse(p.connected)
        for name in ("get_candles", "get_quote", "get_live_candle", "list_symbols", "connect", "shutdown"):
            self.assertTrue(callable(getattr(p, name)))


if __name__ == "__main__":
    unittest.main()

from app.models import Candle

START = 1_700_000_000


def candles_from(rows, step=300):
    """rows = [(open, high, low, close), ...]"""
    return [Candle(START + i * step, o, h, l, c) for i, (o, h, l, c) in enumerate(rows)]


def mirror(rows, pivot=100.0):
    """Flip a price series upside down (bullish <-> bearish) to test the mirrored rule for free."""
    return [(pivot - o, pivot - l, pivot - h, pivot - c) for (o, h, l, c) in rows]

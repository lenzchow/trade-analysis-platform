import math

from app.indicators import calc_bollinger, calc_kdj, calc_macd, calc_ma, calc_rsi
from app.patterns import PATTERN_LABELS, detect_patterns


def test_all_indicator_series_are_finite_or_null():
    close = [float(index) for index in range(1, 80)]
    high = [value + 0.5 for value in close]
    low = [value - 0.5 for value in close]
    series = [calc_ma(close, 5), calc_rsi(close, 14)]
    series.extend(calc_bollinger(close).values())
    series.extend(calc_macd(close).values())
    series.extend(calc_kdj(high, low, close).values())
    assert all(value is None or math.isfinite(value) for group in series for value in group)


def test_pattern_detector_exposes_the_named_pattern_vocabulary():
    bars = [
        {"date": "2024-01-01", "open": 10, "high": 10.2, "low": 9.8, "close": 10.01, "volume": 1},
        {"date": "2024-01-02", "open": 10, "high": 10.1, "low": 8, "close": 10.2, "volume": 1},
        {"date": "2024-01-03", "open": 9, "high": 11, "low": 8.9, "close": 10.9, "volume": 1},
    ]
    events = detect_patterns(bars)
    assert any(event["name"] == "doji" for event in events)
    assert len(PATTERN_LABELS) == 15

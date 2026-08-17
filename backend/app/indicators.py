from __future__ import annotations

import math
from typing import Iterable


NullableSeries = list[float | None]


def _finite(value: float | None) -> float | None:
    return value if value is not None and math.isfinite(value) else None


def calc_ma(values: list[float], period: int) -> NullableSeries:
    result: NullableSeries = [None] * len(values)
    if period <= 0:
        return result
    for index in range(period - 1, len(values)):
        result[index] = _finite(sum(values[index - period + 1 : index + 1]) / period)
    return result


def calc_bollinger(values: list[float], period: int = 20, multiplier: float = 2.0) -> dict[str, NullableSeries]:
    middle = calc_ma(values, period)
    upper: NullableSeries = [None] * len(values)
    lower: NullableSeries = [None] * len(values)
    for index in range(period - 1, len(values)):
        mean = middle[index]
        if mean is None:
            continue
        window = values[index - period + 1 : index + 1]
        deviation = math.sqrt(sum((item - mean) ** 2 for item in window) / period)
        upper[index] = _finite(mean + multiplier * deviation)
        lower[index] = _finite(mean - multiplier * deviation)
    return {"middle": middle, "upper": upper, "lower": lower}


def _ema(values: list[float], period: int) -> NullableSeries:
    result: NullableSeries = [None] * len(values)
    if period <= 0 or len(values) < period:
        return result
    previous = sum(values[:period]) / period
    result[period - 1] = previous
    alpha = 2 / (period + 1)
    for index in range(period, len(values)):
        previous = values[index] * alpha + previous * (1 - alpha)
        result[index] = _finite(previous)
    return result


def calc_macd(values: list[float], fast: int = 12, slow: int = 26, signal: int = 9) -> dict[str, NullableSeries]:
    fast_values = _ema(values, fast)
    slow_values = _ema(values, slow)
    dif: NullableSeries = [
        None if fast_values[index] is None or slow_values[index] is None else fast_values[index] - slow_values[index]
        for index in range(len(values))
    ]
    compact = [value for value in dif if value is not None]
    compact_signal = _ema(compact, signal)
    dea: NullableSeries = [None] * len(values)
    compact_index = 0
    for index, value in enumerate(dif):
        if value is not None:
            dea[index] = compact_signal[compact_index]
            compact_index += 1
    histogram = [None if dif[index] is None or dea[index] is None else 2 * (dif[index] - dea[index]) for index in range(len(values))]
    return {"dif": dif, "signal": dea, "histogram": histogram}


def calc_rsi(values: list[float], period: int = 14) -> NullableSeries:
    result: NullableSeries = [None] * len(values)
    if period <= 0 or len(values) <= period:
        return result
    gains = sum(max(values[index] - values[index - 1], 0) for index in range(1, period + 1))
    losses = sum(max(values[index - 1] - values[index], 0) for index in range(1, period + 1))

    def current() -> float:
        return 100.0 if losses == 0 else 100 - 100 / (1 + gains / losses)

    result[period] = _finite(current())
    for index in range(period + 1, len(values)):
        change = values[index] - values[index - 1]
        gains = (gains * (period - 1) + max(change, 0)) / period
        losses = (losses * (period - 1) + max(-change, 0)) / period
        result[index] = _finite(current())
    return result


def calc_kdj(high: list[float], low: list[float], close: list[float], period: int = 9, smooth_k: int = 3, smooth_d: int = 3) -> dict[str, NullableSeries]:
    raw: NullableSeries = [None] * len(close)
    for index in range(period - 1, len(close)):
        highest = max(high[index - period + 1 : index + 1])
        lowest = min(low[index - period + 1 : index + 1])
        raw[index] = 50.0 if highest == lowest else ((close[index] - lowest) / (highest - lowest)) * 100
    k: NullableSeries = [None] * len(close)
    d: NullableSeries = [None] * len(close)
    previous_k: float | None = None
    previous_d: float | None = None
    for index, value in enumerate(raw):
        if value is None:
            continue
        previous_k = value if previous_k is None else ((smooth_k - 1) * previous_k + value) / smooth_k
        previous_d = previous_k if previous_d is None else ((smooth_d - 1) * previous_d + previous_k) / smooth_d
        k[index], d[index] = _finite(previous_k), _finite(previous_d)
    j = [None if k[index] is None or d[index] is None else _finite(3 * k[index] - 2 * d[index]) for index in range(len(close))]
    return {"k": k, "d": d, "j": j}

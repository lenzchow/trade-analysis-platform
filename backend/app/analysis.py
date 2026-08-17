from __future__ import annotations

import math
from typing import Any


def normalize_finite(value: Any) -> Any:
    """Return JSON-safe values without allowing NaN or infinity to leak out."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: normalize_finite(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [normalize_finite(item) for item in value]
    return value


def _ratio(numerator: Any, denominator: Any) -> float | None:
    try:
        n, d = float(numerator), float(denominator)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(n) or not math.isfinite(d) or d == 0:
        return None
    return n / d


def derive_financial_metrics(values: dict[str, Any]) -> dict[str, Any]:
    """Derive only ratios that can be supported by supplied SEC values."""
    result = dict(values)
    revenue = values.get("revenue")
    gross_profit = values.get("gross_profit")
    operating_income = values.get("operating_income")
    cfo = values.get("cfo")
    capex = values.get("capex")
    cash = values.get("cash")
    debt = values.get("total_debt")

    result["gross_margin"] = _ratio(gross_profit, revenue)
    result["operating_margin"] = _ratio(operating_income, revenue)
    if cfo is not None and capex is not None:
        try:
            result["free_cash_flow"] = float(cfo) - float(capex)
        except (TypeError, ValueError):
            result["free_cash_flow"] = None
    else:
        result["free_cash_flow"] = None
    if cash is not None and debt is not None:
        try:
            result["net_debt"] = float(debt) - float(cash)
        except (TypeError, ValueError):
            result["net_debt"] = None
    else:
        result["net_debt"] = None
    result["roe"] = _ratio(values.get("net_income"), values.get("total_equity"))
    result["roa"] = _ratio(values.get("net_income"), values.get("total_assets"))
    result["leverage"] = _ratio(values.get("total_debt"), values.get("total_equity"))
    return normalize_finite(result)


def summarize_technical_evidence(
    dates: list[str],
    closes: list[float | None],
    indicators: dict[str, list[float | None]],
    patterns: list[dict[str, Any]],
) -> dict[str, Any]:
    valid = [(index, value) for index, value in enumerate(closes) if value is not None and math.isfinite(value)]
    latest_index, latest_close = valid[-1] if valid else (None, None)
    trend = "unknown"
    if len(valid) >= 2:
        trend = "rising" if valid[-1][1] > valid[0][1] else "falling" if valid[-1][1] < valid[0][1] else "flat"
    recent_patterns = patterns[-8:]
    latest_indicators = {
        name: series[latest_index] if latest_index is not None and latest_index < len(series) else None
        for name, series in indicators.items()
    }
    return normalize_finite(
        {
            "trend": trend,
            "latest_date": dates[latest_index] if latest_index is not None and latest_index < len(dates) else None,
            "latest_close": latest_close,
            "latest_indicators": latest_indicators,
            "recent_patterns": recent_patterns,
        }
    )

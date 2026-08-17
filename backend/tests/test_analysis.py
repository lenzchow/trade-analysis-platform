from app.analysis import derive_financial_metrics, normalize_finite, summarize_technical_evidence


def test_financial_metrics_calculate_free_cash_flow_and_margins():
    result = derive_financial_metrics(
        {
            "revenue": 100.0,
            "gross_profit": 40.0,
            "operating_income": 20.0,
            "net_income": 12.0,
            "cfo": 18.0,
            "capex": -6.0,
            "total_debt": 30.0,
            "cash": 10.0,
            "total_equity": 60.0,
            "total_assets": 90.0,
        }
    )
    assert result["gross_margin"] == 0.4
    assert result["operating_margin"] == 0.2
    assert result["free_cash_flow"] == 24.0
    assert result["net_debt"] == 20.0
    assert result["roe"] == 0.2


def test_normalize_finite_replaces_nan_and_infinity_recursively():
    result = normalize_finite({"a": float("nan"), "b": [float("inf"), 1]})
    assert result == {"a": None, "b": [None, 1]}


def test_technical_evidence_reports_latest_values_and_trend():
    evidence = summarize_technical_evidence(
        dates=["2024-01-01", "2024-01-02", "2024-01-03"],
        closes=[10.0, 11.0, 12.0],
        indicators={"ma5": [None, None, 11.0], "rsi": [None, 60.0, 70.0]},
        patterns=[{"name": "hammer", "date": "2024-01-03", "direction": "bullish"}],
    )
    assert evidence["trend"] == "rising"
    assert evidence["latest_close"] == 12.0
    assert evidence["recent_patterns"][0]["name"] == "hammer"

import pytest

from app.backtest import RuleValidationError, run_backtest


def _bars():
    closes = [10, 9, 8, 9, 10, 11, 10, 9, 8]
    return [
        {
            "date": f"2025-01-{index + 1:02d}",
            "open": close,
            "high": close + 0.5,
            "low": close - 0.5,
            "close": close,
            "volume": 1000,
            "available_at": f"2025-01-{index + 1:02d}T21:00:00Z",
        }
        for index, close in enumerate(closes)
    ]


def test_run_backtest_returns_deterministic_trade_and_risk_metrics():
    strategy = {
        "entry": [{"indicator": "close", "operator": "crosses_above", "value": "ma3"}],
        "exit": [{"indicator": "close", "operator": "crosses_below", "value": "ma3"}],
        "position_size": 1.0,
        "fee_rate": 0.01,
        "slippage_rate": 0.0,
    }

    result = run_backtest(_bars(), strategy, initial_capital=1000)

    assert result["metrics"]["trade_count"] == 1
    assert result["metrics"]["max_drawdown"] <= 0
    assert result["trades"][0]["entry_date"] == "2025-01-04"
    assert result["trades"][0]["exit_date"] == "2025-01-07"
    assert result["manifest"]["initial_capital"] == 1000
    assert result == run_backtest(_bars(), strategy, initial_capital=1000)


def test_backtest_rejects_fundamental_rule_without_available_at():
    bars = _bars()
    bars[0].pop("available_at")
    strategy = {"entry": [{"indicator": "revenue", "operator": ">", "value": 100}], "exit": []}

    with pytest.raises(RuleValidationError, match="available_at"):
        run_backtest(bars, strategy)


def test_backtest_rejects_unknown_indicator():
    with pytest.raises(RuleValidationError, match="不支持"):
        run_backtest(_bars(), {"entry": [{"indicator": "magic", "operator": ">", "value": 1}], "exit": []})


def test_numeric_string_comparison_value_is_treated_as_number():
    result = run_backtest(_bars(), {"entry": [{"indicator": "close", "operator": ">", "value": "9"}], "exit": []})

    assert result["metrics"]["trade_count"] == 1
    assert result["trades"][0]["entry_date"] == "2025-01-01"


def test_backtest_supports_common_price_volume_and_indicator_series():
    bars = _bars() + [
        {"date": "2025-01-10", "open": 9, "high": 10, "low": 8, "close": 9, "volume": 1200, "available_at": "2025-01-10T21:00:00Z"},
        {"date": "2025-01-11", "open": 10, "high": 11, "low": 9, "close": 10, "volume": 1300, "available_at": "2025-01-11T21:00:00Z"},
        {"date": "2025-01-12", "open": 11, "high": 12, "low": 10, "close": 11, "volume": 1400, "available_at": "2025-01-12T21:00:00Z"},
    ]

    for indicator in ("open", "high", "low", "volume", "ma10", "bollinger_upper", "macd_dif", "kdj_k"):
        result = run_backtest(bars, {"entry": [{"indicator": indicator, "operator": ">", "value": -1}], "exit": []})
        assert "metrics" in result


def test_backtest_supports_any_condition_logic_and_long_take_profit():
    bars = _bars() + [{"date": "2025-01-10", "open": 12.5, "high": 13, "low": 12, "close": 12.5, "volume": 1000, "available_at": "2025-01-10T21:00:00Z"}]
    strategy = {
        "entry": [
            {"indicator": "close", "operator": ">", "value": 10},
            {"indicator": "close", "operator": "<", "value": 0},
        ],
        "entry_logic": "any",
        "exit": [],
        "take_profit_pct": 0.1,
    }
    result = run_backtest(bars, strategy, initial_capital=1000)

    assert result["metrics"]["trade_count"] == 1
    assert result["trades"][0]["exit_reason"] == "止盈"


def test_backtest_supports_short_direction_and_stop_loss():
    bars = [
        {"date": f"2025-02-{index + 1:02d}", "open": close, "high": close + 0.5, "low": close - 0.5, "close": close, "volume": 1000, "available_at": "2025-02-01T21:00:00Z"}
        for index, close in enumerate([10, 9, 8, 12])
    ]
    result = run_backtest(
        bars,
        {
            "direction": "short",
            "entry": [{"indicator": "close", "operator": "<", "value": 10}],
            "exit": [],
            "stop_loss_pct": 0.2,
        },
        initial_capital=1000,
    )

    assert result["metrics"]["trade_count"] == 1
    assert result["trades"][0]["entry_date"] == "2025-02-02"
    assert result["trades"][0]["exit_reason"] == "止损"
    assert result["trades"][0]["pnl"] < 0

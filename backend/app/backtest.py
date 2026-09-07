from __future__ import annotations

import math
import re
from typing import Any

from .indicators import calc_bollinger, calc_kdj, calc_ma, calc_macd, calc_rsi


class RuleValidationError(ValueError):
    pass


def _is_builtin_indicator(name: str) -> bool:
    return name in {
        "close", "open", "high", "low", "volume", "rsi",
        "bollinger_middle", "bollinger_upper", "bollinger_lower",
        "macd_dif", "macd_signal", "macd_histogram", "kdj_k", "kdj_d", "kdj_j",
    } or bool(re.fullmatch(r"ma\d+", name))


def _indicator_series(bars: list[dict[str, Any]], name: str) -> list[float | None]:
    closes = [float(bar["close"]) for bar in bars]
    if name in {"open", "high", "low", "volume"}:
        return [float(bar.get(name, 0) or 0) for bar in bars]
    if name == "close":
        return closes
    if name == "rsi":
        return calc_rsi(closes, 14)
    match = re.fullmatch(r"ma(\d+)", name)
    if match:
        return calc_ma(closes, int(match.group(1)))
    if name.startswith("bollinger_"):
        return calc_bollinger(closes, 20, 2).get(name.removeprefix("bollinger_"), [])
    if name.startswith("macd_"):
        return calc_macd(closes, 12, 26, 9).get(name.removeprefix("macd_"), [])
    if name.startswith("kdj_"):
        highs = [float(bar["high"]) for bar in bars]
        lows = [float(bar["low"]) for bar in bars]
        return calc_kdj(highs, lows, closes, 9, 3, 3).get(name.removeprefix("kdj_"), [])
    raise RuleValidationError(f"不支持的指标：{name}")


def _value(series: list[float | None], index: int, fallback: Any) -> float | None:
    if isinstance(fallback, str):
        try:
            return float(fallback)
        except ValueError:
            return series[index] if index < len(series) else None
    try:
        return float(fallback)
    except (TypeError, ValueError):
        return None


def _compare(left: float | None, operator: str, right: float | None, prev_left: float | None, prev_right: float | None) -> bool:
    if None in (left, right):
        return False
    if operator == ">": return left > right
    if operator == ">=": return left >= right
    if operator == "<": return left < right
    if operator == "<=": return left <= right
    if operator == "==": return left == right
    if operator == "crosses_above": return prev_left is not None and prev_right is not None and prev_left <= prev_right and left > right
    if operator == "crosses_below": return prev_left is not None and prev_right is not None and prev_left >= prev_right and left < right
    raise RuleValidationError(f"不支持的运算符：{operator}")


def _check_rules(bars: list[dict[str, Any]], rules: list[dict[str, Any]]) -> dict[str, list[float | None]]:
    series: dict[str, list[float | None]] = {}
    for rule in rules:
        name = str(rule.get("indicator", "")).lower()
        if not _is_builtin_indicator(name) and not all(bar.get("available_at") for bar in bars):
            raise RuleValidationError("基本面条件缺少 available_at，不能进入历史回测")
        series[name] = _indicator_series(bars, name)
        right = rule.get("value")
        if isinstance(right, str) and _is_builtin_indicator(right.lower()):
            series[right.lower()] = _indicator_series(bars, right.lower())
        elif isinstance(right, str):
            try: float(right)
            except ValueError: raise RuleValidationError(f"不支持的比较值：{right}")
    return series


def _matches(bars: list[dict[str, Any]], rules: list[dict[str, Any]], index: int, series: dict[str, list[float | None]], mode: str = "all") -> bool:
    if not rules:
        return False
    matches = []
    for rule in rules:
        left_name = str(rule["indicator"]).lower()
        right = rule.get("value")
        left = series[left_name][index]
        prev_left = series[left_name][index - 1] if index else None
        if isinstance(right, str) and right.lower() in series:
            right_values = series[right.lower()]
            right_value = right_values[index]
            prev_right = right_values[index - 1] if index else None
        else:
            right_value = _value(series[left_name], index, right)
            prev_right = right_value
        matches.append(_compare(left, str(rule.get("operator", ">")), right_value, prev_left, prev_right))
    return any(matches) if mode == "any" else all(matches)


def _exit_reason(bars: list[dict[str, Any]], strategy: dict[str, Any], index: int, series: dict[str, list[float | None]], open_trade: dict[str, Any]) -> str | None:
    if _matches(bars, strategy.get("exit", []) or [], index, series, str(strategy.get("exit_logic", "all"))):
        return "规则出场"
    close = float(bars[index]["close"])
    entry_price = float(open_trade["entry_price"])
    direction = str(strategy.get("direction", "long"))
    take_profit = strategy.get("take_profit_pct")
    stop_loss = strategy.get("stop_loss_pct")
    if take_profit is not None and take_profit >= 0:
        target = entry_price * (1 - float(take_profit) if direction == "short" else 1 + float(take_profit))
        if (direction == "short" and close <= target) or (direction != "short" and close >= target):
            return "止盈"
    if stop_loss is not None and stop_loss >= 0:
        target = entry_price * (1 + float(stop_loss) if direction == "short" else 1 - float(stop_loss))
        if (direction == "short" and close >= target) or (direction != "short" and close <= target):
            return "止损"
    max_days = strategy.get("max_holding_days")
    if max_days is not None and index - int(open_trade["entry_index"]) >= int(max_days):
        return "达到最大持有天数"
    return None


def run_backtest(bars: list[dict[str, Any]], strategy: dict[str, Any], *, initial_capital: float = 100000.0) -> dict[str, Any]:
    if len(bars) < 2:
        raise RuleValidationError("行情数据不足，至少需要两根 K 线")
    entry = strategy.get("entry", []) or []
    exit_rules = strategy.get("exit", []) or []
    series = _check_rules(bars, entry + exit_rules)
    fee = float(strategy.get("fee_rate", 0.0) or 0.0)
    slippage = float(strategy.get("slippage_rate", 0.0) or 0.0)
    position_size = max(0.0, min(1.0, float(strategy.get("position_size", 1.0) or 1.0)))
    direction = str(strategy.get("direction", "long"))
    if direction not in {"long", "short"}:
        raise RuleValidationError(f"不支持的方向：{direction}")
    cash, shares = float(initial_capital), 0.0
    open_trade: dict[str, Any] | None = None
    trades: list[dict[str, Any]] = []
    equity_curve: list[dict[str, Any]] = []
    for index, bar in enumerate(bars):
        close = float(bar["close"])
        exited = False
        if shares and open_trade:
            reason = _exit_reason(bars, strategy, index, series, open_trade)
            if reason:
                if direction == "short":
                    price = close * (1 + slippage)
                    cover_cost = abs(shares) * price * (1 + fee)
                    cash -= cover_cost
                    pnl = open_trade["entry_proceeds"] - cover_cost
                else:
                    price = close * (1 - slippage)
                    proceeds_net = shares * price * (1 - fee)
                    cash += proceeds_net
                    pnl = proceeds_net - open_trade["cost"]
                open_trade.update({"exit_date": bar["date"], "exit_price": price, "pnl": pnl, "exit_reason": reason})
                open_trade["return"] = pnl / max(1e-12, open_trade["cost"])
                open_trade["holding_days"] = index - open_trade["entry_index"]
                trades.append(open_trade)
                shares, open_trade = 0.0, None
                exited = True
        if not shares and not exited and _matches(bars, entry, index, series, str(strategy.get("entry_logic", "all"))):
            cost = cash * position_size
            if direction == "short":
                price = close * (1 - slippage)
                entry_proceeds = cost * (1 - fee)
                shares = -entry_proceeds / price if price else 0.0
                cash += entry_proceeds
                open_trade = {"entry_date": bar["date"], "entry_price": price, "entry_index": index, "cost": cost, "entry_proceeds": entry_proceeds}
            else:
                price = close * (1 + slippage)
                shares = (cost * (1 - fee)) / price if price else 0.0
                cash -= cost
                open_trade = {"entry_date": bar["date"], "entry_price": price, "entry_index": index, "cost": cost}
        equity_curve.append({"date": bar["date"], "value": cash + shares * close})
    if shares and open_trade:
        bar = bars[-1]
        if direction == "short":
            price = float(bar["close"]) * (1 + slippage)
            cover_cost = abs(shares) * price * (1 + fee)
            cash -= cover_cost
            pnl = open_trade["entry_proceeds"] - cover_cost
        else:
            price = float(bar["close"]) * (1 - slippage)
            proceeds_net = shares * price * (1 - fee)
            cash += proceeds_net
            pnl = proceeds_net - open_trade["cost"]
        open_trade.update({"exit_date": bar["date"], "exit_price": price, "pnl": pnl, "return": pnl / max(1e-12, open_trade["cost"]), "holding_days": len(bars) - 1 - open_trade["entry_index"], "exit_reason": "回测结束强制平仓", "forced_exit": True})
        trades.append(open_trade)
        equity_curve[-1]["value"] = cash
    values = [point["value"] for point in equity_curve]
    peak, max_drawdown = values[0], 0.0
    for value in values:
        peak = max(peak, value)
        max_drawdown = min(max_drawdown, value / peak - 1 if peak else 0)
    daily_returns = [values[i] / values[i - 1] - 1 for i in range(1, len(values)) if values[i - 1]]
    mean = sum(daily_returns) / len(daily_returns) if daily_returns else 0.0
    deviation = math.sqrt(sum((item - mean) ** 2 for item in daily_returns) / len(daily_returns)) if daily_returns else 0.0
    final_value = values[-1]
    years = max(1 / 252, (len(bars) - 1) / 252)
    return {"manifest": {"initial_capital": initial_capital, "fee_rate": fee, "slippage_rate": slippage, "direction": direction, "entry_logic": strategy.get("entry_logic", "all"), "exit_logic": strategy.get("exit_logic", "all"), "bars": len(bars), "engine_version": "local-mvp-2"}, "metrics": {"final_value": final_value, "total_return": final_value / initial_capital - 1, "annualized_return": (final_value / initial_capital) ** (1 / years) - 1 if final_value > 0 else -1, "max_drawdown": max_drawdown, "volatility": deviation * math.sqrt(252), "sharpe": mean / deviation * math.sqrt(252) if deviation else None, "trade_count": len(trades), "win_rate": sum(1 for trade in trades if trade["pnl"] > 0) / len(trades) if trades else None, "avg_holding_days": sum(trade["holding_days"] for trade in trades) / len(trades) if trades else None}, "equity_curve": equity_curve, "trades": trades}


def evaluate_signal(bars: list[dict[str, Any]], strategy: dict[str, Any]) -> dict[str, Any]:
    if not bars:
        raise RuleValidationError("没有可用行情")
    series = _check_rules(bars, (strategy.get("entry", []) or []) + (strategy.get("exit", []) or []))
    index = len(bars) - 1
    return {"date": bars[index]["date"], "close": float(bars[index]["close"]), "direction": strategy.get("direction", "long"), "entry": _matches(bars, strategy.get("entry", []) or [], index, series, str(strategy.get("entry_logic", "all"))), "exit": _matches(bars, strategy.get("exit", []) or [], index, series, str(strategy.get("exit_logic", "all")))}

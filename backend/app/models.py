from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class TechnicalInterpretationRequest(BaseModel):
    range: str = "1y"
    interval: str = "1D"
    indicators: list[str] = Field(default_factory=list)
    patterns: list[str] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)


class FundamentalRequest(BaseModel):
    asset_type: Literal["stock", "etf"] | None = None
    force: bool = True
    analyze: bool = False


class ThesisRequest(BaseModel):
    horizon: str = ""
    core_logic: str = ""
    catalysts: list[str] = Field(default_factory=list)
    leading_indicators: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    falsification_conditions: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)


class StrategyDraftRequest(BaseModel):
    symbol: str
    name: str = "未命名策略"
    thesis_id: str | None = None
    entry: list[dict[str, Any]] = Field(default_factory=list)
    exit: list[dict[str, Any]] = Field(default_factory=list)
    position_size: float = Field(default=1.0, ge=0, le=1)
    fee_rate: float = Field(default=0.0, ge=0)
    slippage_rate: float = Field(default=0.0, ge=0)
    direction: Literal["long", "short"] = "long"
    entry_logic: Literal["all", "any"] = "all"
    exit_logic: Literal["all", "any"] = "all"
    take_profit_pct: float | None = Field(default=None, ge=0)
    stop_loss_pct: float | None = Field(default=None, ge=0)
    max_holding_days: int | None = Field(default=None, gt=0)
    start: str | None = None
    end: str | None = None


class StrategyConfirmRequest(BaseModel):
    confirmed_by: str = "user"


class BacktestRequest(BaseModel):
    strategy_version_id: str
    initial_capital: float = Field(default=100000.0, gt=0)
    start: str | None = None
    end: str | None = None


class PaperPortfolioRequest(BaseModel):
    name: str = "我的模拟组合"
    initial_cash: float = 100000.0
    strategy_version_ids: list[str] = Field(default_factory=list)


class PaperPortfolioStrategiesRequest(BaseModel):
    strategy_version_ids: list[str] = Field(default_factory=list)


class PaperRebalanceRequest(BaseModel):
    symbol: str | None = None


class PaperCloseRequest(BaseModel):
    symbol: str = Field(min_length=1)

class PaperTradeRemarkRequest(BaseModel):
    remark: str = ""

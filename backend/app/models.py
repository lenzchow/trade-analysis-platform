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

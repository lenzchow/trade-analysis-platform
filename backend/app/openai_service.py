from __future__ import annotations

import json
import os
from typing import Any


class OpenAIAnalysisService:
    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-5.6-terra")

    async def interpret(self, kind: str, evidence: dict[str, Any]) -> dict[str, Any] | None:
        if not self.api_key:
            return None
        try:
            from openai import AsyncOpenAI

            client = AsyncOpenAI(api_key=self.api_key)
            schema = {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "summary": {"type": "string"},
                    "trends": {"type": "array", "items": {"type": "string"}},
                    "strengths": {"type": "array", "items": {"type": "string"}},
                    "risks": {"type": "array", "items": {"type": "string"}},
                    "valuation_context": {"type": "array", "items": {"type": "string"}},
                    "questions": {"type": "array", "items": {"type": "string"}},
                    "limitations": {"type": "array", "items": {"type": "string"}},
                    "evidence_refs": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["summary", "trends", "strengths", "risks", "valuation_context", "questions", "limitations", "evidence_refs"],
            }
            if kind == "stock":
                schema["properties"]["future_analysis"] = {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "business_lines": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "string"}},
                        "growth_engines": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "string"}},
                        "bottleneck": {"type": "string"},
                        "leading_indicators": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "string"}},
                        "falsification_conditions": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "string"}},
                        "scenarios": {"type": "object", "additionalProperties": False, "properties": {"bull": {"type": "string"}, "base": {"type": "string"}, "bear": {"type": "string"}}, "required": ["bull", "base", "bear"]},
                        "valuation_assumptions": {"type": "string"},
                        "evidence_refs": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["business_lines", "growth_engines", "bottleneck", "leading_indicators", "falsification_conditions", "scenarios", "valuation_assumptions", "evidence_refs"],
                }
                schema["required"].append("future_analysis")
            instruction = (
                "你是中文研究助理。只根据给定证据进行描述，不得补猜缺失数据。"
                "不要给出买入、卖出、持有、目标价、投资评分或交易指令。"
                "每条重要结论都应在 evidence_refs 中引用证据键。"
                "future_analysis 必须把事实、推断和待验证假设分开；没有证据时使用‘待核实’，不要编造业务线、收入贡献或估值数字。"
            )
            response = await client.responses.create(
                model=self.model,
                reasoning={"effort": "medium"},
                input=[
                    {"role": "system", "content": instruction},
                    {"role": "user", "content": f"分析类型：{kind}\n证据 JSON：{json.dumps(evidence, ensure_ascii=False)}"},
                ],
                text={"format": {"type": "json_schema", "name": "market_interpretation", "strict": True, "schema": schema}},
            )
            output = getattr(response, "output_text", "")
            parsed = json.loads(output)
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None

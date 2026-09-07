from __future__ import annotations

import json
import os
from typing import Any


class OpenAIAnalysisService:
    def __init__(self, api_key: str | None = None, model: str | None = None, base_url: str | None = None, api_mode: str | None = None):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-5.6-terra")
        self.base_url = base_url or os.getenv("OPENAI_BASE_URL")
        self.api_mode = api_mode or os.getenv("OPENAI_API_MODE", "responses")
        self.last_error: str | None = None

    async def interpret(self, kind: str, evidence: dict[str, Any]) -> dict[str, Any] | None:
        self.last_error = None
        if not self.api_key:
            self.last_error = "OPENAI_API_KEY 未配置"
            return None
        try:
            from openai import AsyncOpenAI

            client_kwargs = {"api_key": self.api_key}
            if self.base_url:
                client_kwargs["base_url"] = self.base_url
            client = AsyncOpenAI(**client_kwargs)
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
                        "business_lines": {"type": "array", "items": {"type": "string"}},
                        "growth_engines": {"type": "array", "items": {"type": "string"}},
                        "bottleneck": {"type": "string"},
                        "leading_indicators": {"type": "array", "items": {"type": "string"}},
                        "falsification_conditions": {"type": "array", "items": {"type": "string"}},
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
                "future_analysis 请按 3 条业务线、2 个增长引擎、1 个瓶颈、3 个领先指标、2 个证伪条件和乐观/基准/悲观三种情景输出；"
                "必须把事实、推断和待验证假设分开；没有证据时用‘待核实’补足，不要编造业务线、收入贡献或估值数字。"
            )
            user_content = f"分析类型：{kind}\n证据 JSON：{json.dumps(evidence, ensure_ascii=False)}"
            if self.api_mode == "chat_completions":
                response = await client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": instruction},
                        {"role": "user", "content": user_content},
                    ],
                    response_format={"type": "json_schema", "json_schema": {"name": "market_interpretation", "strict": True, "schema": schema}},
                )
                output = getattr(response.choices[0].message, "content", "")
            else:
                response = await client.responses.create(
                    model=self.model,
                    reasoning={"effort": "medium"},
                    input=[
                        {"role": "system", "content": instruction},
                        {"role": "user", "content": user_content},
                    ],
                    text={"format": {"type": "json_schema", "name": "market_interpretation", "strict": True, "schema": schema}},
                )
                output = getattr(response, "output_text", "")
            if not output:
                self.last_error = "模型返回为空"
                return None
            parsed = json.loads(output)
            if not isinstance(parsed, dict):
                self.last_error = "模型返回不是 JSON 对象"
                return None
            return parsed
        except Exception as exc:
            message = str(exc).strip() or "无详细错误信息"
            self.last_error = f"{type(exc).__name__}: {message[:500]}"
            return None

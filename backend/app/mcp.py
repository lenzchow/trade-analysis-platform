from __future__ import annotations

import json
from typing import Any


def parse_mcp_result(result: Any) -> Any:
    """Unwrap common FastMCP result forms while preserving structured data."""
    if result is None:
        return None
    if isinstance(result, (dict, list, str, int, float, bool)):
        if isinstance(result, str):
            try:
                return json.loads(result)
            except json.JSONDecodeError:
                return result
        return result
    data = getattr(result, "data", None)
    if data is not None:
        return parse_mcp_result(data)
    content = getattr(result, "content", None)
    if content:
        parts: list[Any] = []
        for item in content:
            text = getattr(item, "text", None)
            if text is not None:
                try:
                    parts.append(json.loads(text))
                except json.JSONDecodeError:
                    parts.append(text)
        if len(parts) == 1:
            return parts[0]
        return parts
    return result


class McpGateway:
    """Small read-only adapter around Vibe-Trading's FastMCP HTTP endpoint."""

    def __init__(self, url: str):
        self.url = url

    async def call(self, tool: str, arguments: dict[str, Any]) -> Any:
        try:
            from fastmcp import Client
        except ImportError as exc:  # pragma: no cover - exercised only in an unconfigured local install
            raise RuntimeError("未安装 fastmcp，请按 README 安装后启动 Vibe-Trading MCP") from exc
        async with Client(self.url) as client:
            result = await client.call_tool(tool, arguments)
        return parse_mcp_result(result)

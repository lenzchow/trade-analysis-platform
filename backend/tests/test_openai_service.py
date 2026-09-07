import json
import sys
from types import SimpleNamespace

import pytest

from app.openai_service import OpenAIAnalysisService


@pytest.mark.asyncio
async def test_stock_structured_schema_avoids_unsupported_array_length_keywords(monkeypatch):
    captured = {}
    client_kwargs = {}

    class FakeResponses:
        async def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(output_text=json.dumps({}))

    class FakeClient:
        responses = FakeResponses()

    def make_client(**kwargs):
        client_kwargs.update(kwargs)
        return FakeClient()

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(AsyncOpenAI=make_client))

    result = await OpenAIAnalysisService(api_key="test-key").interpret("stock", {})

    assert result == {}
    assert client_kwargs == {"api_key": "test-key"}
    future = captured["text"]["format"]["schema"]["properties"]["future_analysis"]
    for field in ("business_lines", "growth_engines", "leading_indicators", "falsification_conditions"):
        assert "minItems" not in future["properties"][field]
        assert "maxItems" not in future["properties"][field]


@pytest.mark.asyncio
async def test_openai_service_passes_optional_base_url_to_sdk(monkeypatch):
    client_kwargs = {}

    class FakeResponses:
        async def create(self, **kwargs):
            return SimpleNamespace(output_text=json.dumps({}))

    class FakeClient:
        responses = FakeResponses()

    def make_client(**kwargs):
        client_kwargs.update(kwargs)
        return FakeClient()

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(AsyncOpenAI=make_client))
    service = OpenAIAnalysisService(api_key="relay-token", base_url="https://relay.example/v1")

    await service.interpret("technical", {})

    assert client_kwargs == {"api_key": "relay-token", "base_url": "https://relay.example/v1"}


@pytest.mark.asyncio
async def test_openai_service_supports_chat_completions_compatible_relays(monkeypatch):
    captured = {}

    class FakeChatCompletions:
        async def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({"summary": "ok"})))])

    class FakeClient:
        chat = SimpleNamespace(completions=FakeChatCompletions())

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(AsyncOpenAI=lambda **kwargs: FakeClient()))
    service = OpenAIAnalysisService(api_key="relay-token", base_url="https://relay.example/v1", api_mode="chat_completions")

    result = await service.interpret("technical", {})

    assert result == {"summary": "ok"}
    assert captured["model"] == "gpt-5.6-terra"
    assert captured["response_format"]["type"] == "json_schema"
    assert captured["response_format"]["json_schema"]["name"] == "market_interpretation"

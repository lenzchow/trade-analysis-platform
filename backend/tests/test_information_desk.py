from fastapi.testclient import TestClient
import json

from app.main import app


def test_information_desk_uses_macro_search_for_us_stock_news(tmp_path, monkeypatch):
    monkeypatch.setenv("INFORMATION_DESK_CACHE_PATH", str(tmp_path / "information.json"))
    calls = []

    class Gateway:
        async def call(self, tool, arguments):
            calls.append((tool, arguments))
            return [{"title": "US macro update", "summary": "A short summary", "published_at": "2026-09-04T08:00:00Z"}]

    previous = app.state.gateway
    app.state.gateway = Gateway()
    try:
        response = TestClient(app).get("/api/information-desk?section=%E7%BE%8E%E8%82%A1%E6%96%B0%E9%97%BB&symbol=AAPL")
    finally:
        app.state.gateway = previous

    assert response.status_code == 200
    payload = response.json()
    assert payload["section"] == "美股新闻"
    assert payload["items"][0]["title"] == "US macro update"
    assert calls == [("web_search", {"query": "美国股市 宏观经济 美联储 利率 通胀 就业 地缘政治 最新新闻 最近 7 天 对 AAPL 的潜在影响", "max_results": 20})]


def test_information_desk_reads_serenity_from_requested_x_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("INFORMATION_DESK_CACHE_PATH", str(tmp_path / "information.json"))
    calls = []

    class Gateway:
        async def call(self, tool, arguments):
            calls.append((tool, arguments))
            return [{"title": "A post", "summary": "Post text", "url": "https://x.com/aleabitoreddit/status/1"}]

    previous = app.state.gateway
    app.state.gateway = Gateway()
    try:
        payload = TestClient(app).get("/api/information-desk?section=serenity&symbol=AAPL").json()
    finally:
        app.state.gateway = previous

    assert payload["items"][0]["url"] == "https://x.com/aleabitoreddit/status/1"
    assert calls == [("web_search", {"query": "site:x.com/aleabitoreddit aleabitoreddit latest posts", "max_results": 20})]


def test_information_desk_uses_prediction_market_search_schema(tmp_path, monkeypatch):
    monkeypatch.setenv("INFORMATION_DESK_CACHE_PATH", str(tmp_path / "information.json"))
    calls = []

    class Gateway:
        async def call(self, tool, arguments):
            calls.append((tool, arguments))
            return {"data": {"events": [{"question": "Fed cut rates?", "outcomes": [{"name": "Yes", "probability": "42%"}], "volume": "$1M"}]}}

    previous = app.state.gateway
    app.state.gateway = Gateway()
    try:
        payload = TestClient(app).get("/api/information-desk?section=polymarket").json()
    finally:
        app.state.gateway = previous

    assert calls == [("prediction_market", {"mode": "search", "query": "US equities macro geopolitics crypto", "status": "open", "limit": 25})]
    assert payload["items"][0]["title"] == "Fed cut rates?"
    assert "Yes 42%" in payload["items"][0]["summary"]


def test_information_desk_replaces_stale_cache_on_first_seven_day_sync(tmp_path, monkeypatch):
    cache_path = tmp_path / "information.json"
    cache_path.write_text(json.dumps({"美股新闻": {"items": [{"title": "stale"}]}}), encoding="utf-8")
    monkeypatch.setenv("INFORMATION_DESK_CACHE_PATH", str(cache_path))
    calls = []

    class Gateway:
        async def call(self, tool, arguments):
            calls.append(arguments)
            return [{"title": "fresh", "summary": "new", "published_at": "2026-09-05T08:00:00Z"}]

    previous = app.state.gateway
    app.state.gateway = Gateway()
    try:
        payload = TestClient(app).get("/api/information-desk?section=%E7%BE%8E%E8%82%A1%E6%96%B0%E9%97%BB").json()
    finally:
        app.state.gateway = previous

    assert [item["title"] for item in payload["items"]] == ["fresh"]
    assert "最近 7 天" in calls[0]["query"]


def test_information_desk_merges_new_items_and_sorts_newest_first(tmp_path, monkeypatch):
    cache_path = tmp_path / "information.json"
    cache_path.write_text(json.dumps({"美股新闻": {"items": [
        {"title": "old", "published_at": "2026-09-04T08:00:00Z", "url": "https://example.com/old"}
    ]}}), encoding="utf-8")
    monkeypatch.setenv("INFORMATION_DESK_CACHE_PATH", str(cache_path))

    class Gateway:
        async def call(self, tool, arguments):
            assert "自上次更新以来" in arguments["query"]
            return [
                {"title": "new", "published_at": "2026-09-05T08:00:00Z", "url": "https://example.com/new"},
                {"title": "old", "published_at": "2026-09-04T08:00:00Z", "url": "https://example.com/old"},
            ]

    previous = app.state.gateway
    app.state.gateway = Gateway()
    try:
        payload = TestClient(app).get("/api/information-desk?section=%E7%BE%8E%E8%82%A1%E6%96%B0%E9%97%BB").json()
    finally:
        app.state.gateway = previous

    assert [item["title"] for item in payload["items"]] == ["new", "old"]


def test_semi_analysis_is_market_wide_not_symbol_scoped(tmp_path, monkeypatch):
    monkeypatch.setenv("INFORMATION_DESK_CACHE_PATH", str(tmp_path / "information.json"))
    calls = []

    class Gateway:
        async def call(self, tool, arguments):
            calls.append(arguments)
            return []

    previous = app.state.gateway
    app.state.gateway = Gateway()
    try:
        TestClient(app).get("/api/information-desk?section=semi-analysis&symbol=AAPL")
    finally:
        app.state.gateway = previous

    assert "AAPL" not in calls[0]["query"]


def test_serenity_ignores_x_javascript_error_pages(tmp_path, monkeypatch):
    monkeypatch.setenv("INFORMATION_DESK_CACHE_PATH", str(tmp_path / "information.json"))

    class Gateway:
        async def call(self, tool, arguments):
            return [
                {"title": "Serenity (@aleabitoreddit) / X", "summary": "Real post", "url": "https://x.com/aleabitoreddit/status/2"},
                {"title": "Serenity (@aleabitoreddit) / Posts and Replies / X", "summary": "JavaScript is not available in this browser", "url": "https://x.com/aleabitoreddit/with_replies"},
            ]

    previous = app.state.gateway
    app.state.gateway = Gateway()
    try:
        payload = TestClient(app).get("/api/information-desk?section=serenity").json()
    finally:
        app.state.gateway = previous

    assert [item["title"] for item in payload["items"]] == ["Serenity (@aleabitoreddit) / X"]

from fastapi.testclient import TestClient

from app.main import _asset_type_from_search, _extract_sec_filing_sections, _filing_diagnostic, _fundamental_panel, _normalize_bars, app


class FakeGateway:
    async def call(self, tool, arguments):
        if tool == "search_symbol":
            return [{"symbol": "AAPL.US", "name": "Apple Inc.", "market": "us", "type": "equity"}, {"symbol": "SPY.US", "name": "SPDR S&P 500 ETF", "market": "us", "type": "etf"}]
        if tool == "get_stock_profile":
            return {"category": "Technology"}
        if tool == "get_fundamentals":
            return {"revenue": 100, "gross_profit": 40, "operating_income": 20, "net_income": 12, "cfo": 18, "capex": -6, "cash": 10, "total_debt": 30, "total_assets": 90, "total_equity": 60}
        if tool == "etf_holdings":
            return [{"symbol": "AAPL", "weight": 7}, {"symbol": "MSFT", "weight": 6}]
        if tool == "get_market_data":
            return [{"date": f"2024-01-{index + 1:02d}", "open": 10 + index * 0.1, "high": 10.2 + index * 0.1, "low": 9.8 + index * 0.1, "close": 10.1 + index * 0.1, "volume": 1000} for index in range(300)]
        return None


def test_stock_and_etf_contracts_return_partial_safe_shapes():
    previous = app.state.gateway
    app.state.gateway = FakeGateway()
    try:
        client = TestClient(app)
        assert client.get("/api/search?q=AAPL").json()[0]["symbol"] == "AAPL"
        technical = client.get("/api/assets/AAPL/technical?range=1y")
        assert technical.status_code == 200
        assert "ma200" in technical.json()["indicators"]
        stock = client.post("/api/assets/AAPL/fundamentals", json={"asset_type": "stock"})
        assert stock.status_code == 200
        assert stock.json()["asset"]["metrics"]["free_cash_flow"] == 24
        etf = client.post("/api/assets/SPY/fundamentals", json={"asset_type": "etf"})
        assert etf.status_code == 200
        assert etf.json()["kind"] == "etf"
    finally:
        app.state.gateway = previous


def test_mcp_calls_use_current_vibe_trading_argument_names():
    calls = []

    class CapturingGateway(FakeGateway):
        async def call(self, tool, arguments):
            calls.append((tool, arguments))
            return await super().call(tool, arguments)

    previous = app.state.gateway
    app.state.gateway = CapturingGateway()
    try:
        client = TestClient(app)
        assert client.get("/api/search?q=AAPL").status_code == 200
        assert client.get("/api/assets/AAPL/technical?range=6m").status_code == 200
    finally:
        app.state.gateway = previous

    search_call = next(arguments for tool, arguments in calls if tool == "search_symbol")
    market_call = next(arguments for tool, arguments in calls if tool == "get_market_data")
    assert search_call == {"query": "AAPL"}
    assert market_call["codes"] == ["AAPL.US"]
    assert "symbol" not in market_call
    assert "code" not in market_call


def test_search_normalizes_vibe_trading_candidate_envelope():
    class SearchGateway:
        async def call(self, tool, arguments):
            return {
                "ok": True,
                "data": {
                    "candidates": [
                        {"symbol": "AAPL.US", "name": "Apple Inc.", "market": "us", "type": "equity"},
                        {"symbol": "SPY.US", "name": "SPDR S&P 500 ETF", "market": "us", "type": "etf"},
                        {"symbol": "600519.SH", "name": "贵州茅台", "market": "cn", "type": "股票"},
                    ]
                },
            }

    previous = app.state.gateway
    app.state.gateway = SearchGateway()
    try:
        results = TestClient(app).get("/api/search?q=AAPL").json()
    finally:
        app.state.gateway = previous

    assert results == [
        {"symbol": "AAPL", "name": "Apple Inc.", "asset_type": "stock"},
        {"symbol": "SPY", "name": "SPDR S&P 500 ETF", "asset_type": "etf"},
    ]


def test_search_accepts_chinese_us_market_labels_and_skips_notes():
    class SearchGateway:
        async def call(self, tool, arguments):
            return {
                "data": {
                    "candidates": [
                        {"symbol": "AAPL.US", "name": "苹果", "market": "us", "type": "美股"},
                        {"symbol": "AAPL22.US", "name": "Apple Inc Notes 2022", "market": "us", "type": "美股"},
                        {"symbol": "AAPB.US", "name": "二倍做多苹果ETF", "market": "us", "type": "美股"},
                    ]
                }
            }

    previous = app.state.gateway
    app.state.gateway = SearchGateway()
    try:
        results = TestClient(app).get("/api/search?q=AAPL").json()
    finally:
        app.state.gateway = previous

    assert results == [
        {"symbol": "AAPL", "name": "苹果", "asset_type": "stock"},
        {"symbol": "AAPB", "name": "二倍做多苹果ETF", "asset_type": "etf"},
    ]


def test_asset_type_prefers_exact_symbol_over_other_search_candidates():
    payload = {
        "data": {
            "candidates": [
                {"symbol": "AAOI.US", "name": "Applied Optoelectronics", "market": "us", "type": "美股"},
                {"symbol": "AAOI2.US", "name": "AAOI 2x ETF", "market": "us", "type": "etf"},
            ]
        }
    }

    assert _asset_type_from_search(payload, "AAOI") == "stock"


def test_search_ranks_exact_matches_before_size_order_and_preserves_size_fields():
    class SearchGateway:
        async def call(self, tool, arguments):
            return {
                "data": {
                    "candidates": [
                        {"symbol": "MSFT.US", "name": "Microsoft", "market": "us", "type": "美股", "market_cap": 3_000_000_000_000},
                        {"symbol": "AAPB.US", "name": "二倍做多苹果ETF", "market": "us", "type": "美股", "aum": 500_000_000},
                        {"symbol": "AAPL.US", "name": "Apple", "market": "us", "type": "美股", "market_cap": 2_000_000_000_000},
                    ]
                }
            }

    previous = app.state.gateway
    app.state.gateway = SearchGateway()
    try:
        results = TestClient(app).get("/api/search?q=AAPL").json()
    finally:
        app.state.gateway = previous

    assert results[0] == {"symbol": "AAPL", "name": "Apple", "asset_type": "stock", "market_cap": 2_000_000_000_000}
    assert results[1]["symbol"] == "AAPB"
    assert results[1]["aum"] == 500_000_000


def test_fundamentals_reads_unified_sec_field_panel():
    class FundamentalsGateway:
        async def call(self, tool, arguments):
            if tool == "search_symbol":
                return [{"symbol": "AAPL.US", "name": "苹果", "market": "us", "type": "美股"}]
            if tool == "get_stock_profile":
                return {"ok": True, "data": {}}
            if tool == "get_fundamentals":
                return {
                    "ok": True,
                    "data": {
                        "revenue": [{"date": "2024-09-28", "AAPL": 100}],
                        "gross_profit": [{"date": "2024-09-28", "AAPL": 40}],
                        "operating_income": [{"date": "2024-09-28", "AAPL": 20}],
                        "net_income": [{"date": "2024-09-28", "AAPL": 12}],
                        "cfo": [{"date": "2024-09-28", "AAPL": 18}],
                        "capex": [{"date": "2024-09-28", "AAPL": 6}],
                        "cash": [{"date": "2024-09-28", "AAPL": 10}],
                        "total_debt": [{"date": "2024-09-28", "AAPL": 30}],
                        "total_assets": [{"date": "2024-09-28", "AAPL": 90}],
                        "total_equity": [{"date": "2024-09-28", "AAPL": 60}],
                    },
                }
            return None

    previous = app.state.gateway
    app.state.gateway = FundamentalsGateway()
    try:
        report = TestClient(app).post("/api/assets/AAPL/fundamentals", json={"asset_type": "stock"}).json()
    finally:
        app.state.gateway = previous

    metrics = report["asset"]["metrics"]
    assert metrics["revenue"] == 100
    assert metrics["gross_margin"] == 0.4
    assert metrics["free_cash_flow"] == 12
    assert metrics["roe"] == 0.2
    assert report["asset"]["periods"][0]["period"] == "2024-09-28"


def test_fundamental_panel_collapses_repeated_daily_snapshots():
    fields = {
        "revenue": 100,
        "gross_profit": 40,
        "operating_income": 20,
        "net_income": 12,
        "cfo": 18,
        "capex": 6,
        "cash": 10,
        "total_debt": 30,
        "total_assets": 90,
        "total_equity": 60,
    }
    dates = ["2026-08-12", "2026-08-13", "2026-08-14", "2026-08-15", "2026-08-16", "2026-08-17"]
    payload = {"data": {field: [{"date": date, "AAPL": value} for date in dates] for field, value in fields.items()}}
    _, periods = _fundamental_panel(payload, "AAPL")
    assert len(periods) == 1
    assert periods[0]["period"] == "2026-08-17"


def test_fundamentals_prefers_historical_annual_statement_rows():
    class StatementsGateway:
        async def call(self, tool, arguments):
            if tool == "search_symbol":
                return [{"symbol": "AAPL.US", "name": "苹果", "market": "us", "type": "美股"}]
            if tool == "get_stock_profile":
                return {"data": {"industry": "Technology"}}
            if tool == "get_financial_statements":
                statement = arguments["statement"]
                values = {
                    "income": {"REVENUE": [100, 110, 120], "GROSSPROFIT": [40, 44, 48], "OPERATINGINCOMELOSS": [20, 22, 24], "NETINCOMELOSS": [12, 14, 16]},
                    "cashflow": {"NETCASHPROVIDEDBYUSEDINOPERATINGACTIVITIES": [18, 20, 22], "PAYMENTS TO ACQUIRE PROPERTY PLANT AND EQUIPMENT": [6, 7, 8]},
                    "balance": {"CASHANDCASHEQUIVALENTSATCARRYINGVALUE": [10, 11, 12], "LONGTERMDEBTANDFINANCELEASEOBLIGATIONSCURRENTANDNONCURRENT": [30, 31, 32], "ASSETS": [90, 95, 100], "STOCKHOLDERSEQUITY": [60, 64, 68]},
                    "indicators": {},
                }[statement]
                periods = []
                for index, period in enumerate(("2023-09-30", "2024-09-28", "2025-09-27")):
                    row = {"REPORT_DATE": period}
                    for key, series in values.items():
                        row[key] = series[index]
                    periods.append(row)
                return {"data": {"AAPL.US": {"periods": periods}}}
            if tool == "get_fundamentals":
                return None
            return None

    previous = app.state.gateway
    app.state.gateway = StatementsGateway()
    try:
        report = TestClient(app).post("/api/assets/AAPL/fundamentals", json={"asset_type": "stock"}).json()
    finally:
        app.state.gateway = previous

    periods = report["asset"]["periods"]
    assert [row["period"] for row in periods] == ["2023-09-30", "2024-09-28", "2025-09-27"]
    assert periods[-1]["metrics"]["revenue"] == 120


def test_market_data_accepts_trade_date_rows():
    bars = _normalize_bars({"AAPL.US": [{"trade_date": "2024-01-02", "open": 1, "high": 2, "low": 0.5, "close": 1.5, "volume": 10}]})
    assert bars == [{"date": "2024-01-02", "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5, "volume": 10.0}]


def test_sec_filing_sections_extract_business_risk_and_mdna():
    text = "ITEM 1. BUSINESS Company sells cloud software. ITEM 1A. RISK FACTORS Competition may reduce demand. ITEM 7. MANAGEMENT'S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS Revenue grew due to usage. ITEM 8. FINANCIAL STATEMENTS"
    sections = _extract_sec_filing_sections(text)
    assert "cloud software" in sections["business"]
    assert "reduce demand" in sections["risk_factors"]
    assert "usage" in sections["management_discussion"]


def test_sec_filing_sections_accept_sec_markdown_headings():
    text = "## Item 1. Business\nCompany sells devices.\n## Item 1A. Risk Factors\nSupply constraints may delay shipments.\n## Item 7 — Management's Discussion and Analysis\nServices revenue increased.\n## Item 8. Financial Statements"
    sections = _extract_sec_filing_sections(text)
    assert "devices" in sections["business"]
    assert "Supply constraints" in sections["risk_factors"]
    assert "Services revenue" in sections["management_discussion"]


def test_sec_filing_sections_unwrap_markdown_links_and_quarterly_item_two():
    text = "[Item 1. Business](https://sec.test/item1)\nThe company sells cloud software.\n[Item 1A. Risk Factors](https://sec.test/item1a)\nSupply constraints may delay shipments.\n[Item 2. Management's Discussion and Analysis](https://sec.test/item2)\nRevenue increased from subscriptions.\n[Item 3. Quantitative and Qualitative Disclosures](https://sec.test/item3)"
    sections = _extract_sec_filing_sections(text)
    assert "cloud software" in sections["business"]
    assert "Supply constraints" in sections["risk_factors"]
    assert "Revenue increased" in sections["management_discussion"]


def test_filing_diagnostic_marks_mcp_reader_truncation():
    diagnostic = _filing_diagnostic("Item 1. Business\n... (truncated, total 211894 chars)")
    assert diagnostic["truncated"] is True
    assert diagnostic["reported_length"] == 211894


def test_sec_filing_sections_skip_table_of_contents_and_choose_body():
    text = "Item 1. Business The company operates stores and an online marketplace with customers across the United States. Item 1A. Risk Factors Competition, supply disruption, and cyber incidents could affect results. Item 7. Management's Discussion and Analysis Revenue grew because comparable sales and digital orders increased. Item 8. Financial Statements Item 1. Business 1 Item 1A. Risk Factors 5 Item 7. Management's Discussion and Analysis 21 Item 8. Financial Statements 40"
    sections = _extract_sec_filing_sections(text)
    assert "Business 1" not in sections["business"][:30]
    assert "operates stores" in sections["business"]
    assert "Competition" in sections["risk_factors"]
    assert "Revenue grew" in sections["management_discussion"]


def test_sec_filing_sections_use_fallback_narrative_headings():
    text = "Company Overview The company sells subscriptions to small businesses and enterprises. Results of Operations Revenue increased from renewals and new customers. Item 8. Financial Statements"
    sections = _extract_sec_filing_sections(text)
    assert "Company Overview" in sections["business"]
    assert "Revenue increased" in sections["management_discussion"]


def test_fundamentals_exposes_sec_fetch_errors():
    class FailingSecGateway(FakeGateway):
        async def call(self, tool, arguments):
            if tool == "get_sec_filings":
                return {"ok": False, "error": "SEC submissions request failed: timeout"}
            return await super().call(tool, arguments)

    previous = app.state.gateway
    app.state.gateway = FailingSecGateway()
    try:
        report = TestClient(app).post("/api/assets/AAPL/fundamentals", json={"asset_type": "stock"}).json()
    finally:
        app.state.gateway = previous

    assert report["disclosures"]["errors"]
    assert "timeout" in report["disclosures"]["errors"][0]["message"]


def test_fundamentals_returns_sec_disclosure_evidence_for_future_analysis():
    class FilingGateway:
        async def call(self, tool, arguments):
            if tool == "search_symbol":
                return [{"symbol": "AAPL.US", "name": "苹果", "market": "us", "type": "美股"}]
            if tool == "get_stock_profile":
                return {"data": {"industry": "Technology"}}
            if tool == "get_sec_filings":
                return {"data": {"filings": [{"form": "10-K", "filing_date": "2025-11-01", "report_date": "2025-09-27", "primary_document_url": "https://sec.test/aapl.htm"}]}}
            if tool == "read_url":
                return "ITEM 1. BUSINESS Company sells cloud software. ITEM 1A. RISK FACTORS Competition may reduce demand. ITEM 7. MANAGEMENT'S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS Revenue grew due to usage. ITEM 8. FINANCIAL STATEMENTS"
            if tool == "get_financial_statements":
                return None
            if tool == "get_fundamentals":
                return {"data": {"revenue": [{"date": "2025-09-27", "AAPL": 100}]}}
            return None

    previous = app.state.gateway
    app.state.gateway = FilingGateway()
    try:
        report = TestClient(app).post("/api/assets/AAPL/fundamentals", json={"asset_type": "stock"}).json()
    finally:
        app.state.gateway = previous

    assert report["disclosures"]["sections"]["business"]
    assert report["disclosures"]["sections"]["risk_factors"]
    assert report["disclosures"]["sources"][0]["tool"] == "get_sec_filings"
    assert report["disclosures"]["diagnostics"][0]["text_length"] > 0


def test_fundamentals_exposes_ai_failure_reason_instead_of_generic_empty_state():
    class FailingAI:
        api_key = "configured"
        model = "test-model"
        last_error = "BadRequestError: 模型不支持当前请求格式"

        async def interpret(self, kind, evidence):
            return None

    previous_gateway = app.state.gateway
    previous_ai = app.state.ai
    app.state.gateway = FakeGateway()
    app.state.ai = FailingAI()
    try:
        report = TestClient(app).post("/api/assets/AAPL/fundamentals", json={"asset_type": "stock", "analyze": True}).json()
    finally:
        app.state.gateway = previous_gateway
        app.state.ai = previous_ai

    assert report["ai_available"] is False
    assert report["ai_error"] == "BadRequestError: 模型不支持当前请求格式"


def test_fundamentals_only_calls_ai_when_explicitly_requested():
    class TrackingAI:
        api_key = "configured"
        model = "test-model"
        last_error = None

        def __init__(self):
            self.calls = 0

        async def interpret(self, kind, evidence):
            self.calls += 1
            return {"summary": "已按按钮生成", "future_analysis": None}

    previous_gateway = app.state.gateway
    previous_ai = app.state.ai
    tracking = TrackingAI()
    app.state.gateway = FakeGateway()
    app.state.ai = tracking
    try:
        without_ai = TestClient(app).post("/api/assets/AAPL/fundamentals", json={"asset_type": "stock"}).json()
        with_ai = TestClient(app).post("/api/assets/AAPL/fundamentals", json={"asset_type": "stock", "analyze": True}).json()
    finally:
        app.state.gateway = previous_gateway
        app.state.ai = previous_ai

    assert tracking.calls == 1
    assert without_ai["ai_available"] is False
    assert without_ai["ai_requested"] is False
    assert with_ai["ai_available"] is True
    assert with_ai["ai_requested"] is True


def test_technical_passes_selected_intraday_interval():
    calls = []

    class CapturingGateway(FakeGateway):
        async def call(self, tool, arguments):
            calls.append((tool, arguments))
            return await super().call(tool, arguments)

    previous = app.state.gateway
    app.state.gateway = CapturingGateway()
    try:
        response = TestClient(app).get("/api/assets/AAPL/technical?range=5d&interval=5m")
    finally:
        app.state.gateway = previous

    assert response.status_code == 200
    market_call = next(arguments for tool, arguments in calls if tool == "get_market_data")
    assert market_call["interval"] == "5m"

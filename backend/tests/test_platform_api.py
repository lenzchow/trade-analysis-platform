from fastapi.testclient import TestClient

from app.main import app
from app.store import ResearchStore


class PlatformGateway:
    async def call(self, tool, arguments):
        if tool == "get_market_data":
            return [
                {"date": f"2025-01-{index + 1:02d}", "open": 10 + index * 0.1, "high": 10.2 + index * 0.1, "low": 9.8 + index * 0.1, "close": 10 + index * 0.1, "volume": 1000, "available_at": f"2025-01-{index + 1:02d}T21:00:00Z"}
                for index in range(40)
            ]
        return None


class RebalanceGateway:
    def __init__(self):
        self.closes = [10.0, 10.0]

    async def call(self, tool, arguments):
        if tool == "get_market_data":
            return [
                {"date": f"2025-01-{index + 1:02d}", "open": close, "high": close, "low": close, "close": close, "volume": 1000}
                for index, close in enumerate(self.closes)
            ]
        return None


def test_platform_api_saves_thesis_confirms_strategy_and_runs_job(tmp_path):
    previous_store, previous_gateway = getattr(app.state, "store", None), app.state.gateway
    app.state.store = ResearchStore(tmp_path / "research.sqlite3")
    app.state.gateway = PlatformGateway()
    try:
        client = TestClient(app)
        thesis_response = client.post("/api/assets/AAPL/theses", json={"horizon": "中长期", "core_logic": "现金流质量", "catalysts": ["新品"]})
        assert thesis_response.status_code == 200
        thesis_id = thesis_response.json()["id"]
        assert client.get("/api/theses?symbol=AAPL").json()[0]["id"] == thesis_id

        strategy = client.post("/api/strategies", json={"symbol": "AAPL", "name": "均线", "thesis_id": thesis_id, "entry": [{"indicator": "close", "operator": ">", "value": 9}], "exit": []}).json()
        version = client.post(f"/api/strategies/{strategy['id']}/confirm", json={}).json()
        assert version["version"] == 1
        assert version["thesis_id"] == thesis_id

        job = client.post("/api/backtests", json={"strategy_version_id": version["id"], "initial_capital": 1000}).json()
        assert job["job_id"]
        status = client.get(f"/api/jobs/{job['job_id']}").json()
        assert status["status"] == "completed"
        assert status["result"]["backtest_id"]
    finally:
        app.state.store = previous_store
        app.state.gateway = previous_gateway


def test_platform_api_deletes_thesis_and_strategy(tmp_path):
    previous_store = getattr(app.state, "store", None)
    app.state.store = ResearchStore(tmp_path / "research.sqlite3")
    try:
        client = TestClient(app)
        thesis = client.post("/api/assets/AAPL/theses", json={"core_logic": "现金流"}).json()
        strategy = client.post("/api/strategies", json={"symbol": "AAPL", "name": "趋势", "entry": [], "exit": []}).json()

        assert client.delete(f"/api/theses/{thesis['id']}").status_code == 200
        assert client.delete(f"/api/strategies/{strategy['id']}").status_code == 200
        assert client.delete(f"/api/theses/{thesis['id']}").status_code == 404
    finally:
        app.state.store = previous_store


def test_platform_api_creates_and_deletes_paper_portfolio(tmp_path):
    previous_store = getattr(app.state, "store", None)
    app.state.store = ResearchStore(tmp_path / "research.sqlite3")
    try:
        client = TestClient(app)
        portfolio = client.post("/api/paper-portfolios", json={"name": "测试组合", "initial_cash": 1000, "strategy_version_ids": []})
        assert portfolio.status_code == 200
        portfolio_id = portfolio.json()["id"]
        assert client.get("/api/paper-portfolios").json()[0]["id"] == portfolio_id
        assert client.delete(f"/api/paper-portfolios/{portfolio_id}").json() == {"deleted": True, "id": portfolio_id}
        assert client.delete(f"/api/paper-portfolios/{portfolio_id}").status_code == 404
    finally:
        app.state.store = previous_store


def test_platform_api_binds_strategy_and_rebalances_from_latest_signal(tmp_path):
    previous_store, previous_gateway = getattr(app.state, "store", None), app.state.gateway
    gateway = RebalanceGateway()
    app.state.store = ResearchStore(tmp_path / "research.sqlite3")
    app.state.gateway = gateway
    try:
        client = TestClient(app)
        strategy = client.post(
            "/api/strategies",
            json={
                "symbol": "AAPL",
                "name": "价格区间",
                "position_size": 0.5,
                "entry": [{"indicator": "close", "operator": ">", "value": 9}],
                "exit": [{"indicator": "close", "operator": "<", "value": 9}],
            },
        ).json()
        version = client.post(f"/api/strategies/{strategy['id']}/confirm", json={}).json()
        portfolio = client.post("/api/paper-portfolios", json={"name": "测试组合", "initial_cash": 1000}).json()

        bound = client.put(f"/api/paper-portfolios/{portfolio['id']}/strategies", json={"strategy_version_ids": [version["id"]]})
        assert bound.status_code == 200
        assert bound.json()["strategy_version_ids"] == [version["id"]]

        entered = client.post(f"/api/paper-portfolios/{portfolio['id']}/rebalance", json={})
        assert entered.status_code == 200
        assert entered.json()["actions"][0]["type"] == "entry"
        current = client.get("/api/paper-portfolios").json()[0]
        assert current["cash"] == 500
        assert current["positions"][version["id"]]["shares"] == 50

        gateway.closes = [10.0, 8.0]
        exited = client.post(f"/api/paper-portfolios/{portfolio['id']}/rebalance", json={})
        assert exited.status_code == 200
        assert exited.json()["actions"][0]["type"] == "exit"
        current = client.get("/api/paper-portfolios").json()[0]
        assert current["cash"] == 900
        assert current["positions"] == {}
    finally:
        app.state.store = previous_store
        app.state.gateway = previous_gateway


def test_platform_api_marks_open_positions_to_market_after_unbinding(tmp_path):
    previous_store, previous_gateway = getattr(app.state, "store", None), app.state.gateway
    gateway = RebalanceGateway()
    app.state.store = ResearchStore(tmp_path / "research.sqlite3")
    app.state.gateway = gateway
    try:
        client = TestClient(app)
        strategy = client.post(
            "/api/strategies",
            json={
                "symbol": "AAPL",
                "name": "价格区间",
                "position_size": 0.5,
                "entry": [{"indicator": "close", "operator": ">", "value": 9}],
                "exit": [{"indicator": "close", "operator": "<", "value": 9}],
            },
        ).json()
        version = client.post(f"/api/strategies/{strategy['id']}/confirm", json={}).json()
        portfolio = client.post("/api/paper-portfolios", json={"name": "测试组合", "initial_cash": 1000}).json()
        client.put(f"/api/paper-portfolios/{portfolio['id']}/strategies", json={"strategy_version_ids": [version["id"]]})
        client.post(f"/api/paper-portfolios/{portfolio['id']}/rebalance", json={})

        client.put(f"/api/paper-portfolios/{portfolio['id']}/strategies", json={"strategy_version_ids": []})
        gateway.closes = [10.0, 12.0]
        current = client.get("/api/paper-portfolios").json()[0]

        assert current["cash"] == 500
        assert current["positions"][version["id"]]["shares"] == 50
        assert current["valuation"]["total_assets"] == 1100
        assert current["valuation"]["gross_position_value"] == 600
        assert current["valuation"]["unrealized_pnl"] == 100
        assert current["valuation"]["prices"][version["id"]] == 12
    finally:
        app.state.store = previous_store
        app.state.gateway = previous_gateway


def test_platform_api_can_manually_close_unbound_position(tmp_path):
    previous_store, previous_gateway = getattr(app.state, "store", None), app.state.gateway
    gateway = RebalanceGateway()
    app.state.store = ResearchStore(tmp_path / "research.sqlite3")
    app.state.gateway = gateway
    try:
        client = TestClient(app)
        strategy = client.post(
            "/api/strategies",
            json={
                "symbol": "AAPL",
                "name": "价格区间",
                "position_size": 0.5,
                "entry": [{"indicator": "close", "operator": ">", "value": 9}],
                "exit": [{"indicator": "close", "operator": "<", "value": 9}],
            },
        ).json()
        version = client.post(f"/api/strategies/{strategy['id']}/confirm", json={}).json()
        portfolio = client.post("/api/paper-portfolios", json={"name": "测试组合", "initial_cash": 1000}).json()
        client.put(f"/api/paper-portfolios/{portfolio['id']}/strategies", json={"strategy_version_ids": [version["id"]]})
        client.post(f"/api/paper-portfolios/{portfolio['id']}/rebalance", json={})

        client.put(f"/api/paper-portfolios/{portfolio['id']}/strategies", json={"strategy_version_ids": []})
        gateway.closes = [10.0, 12.0]
        closed = client.post(f"/api/paper-portfolios/{portfolio['id']}/close", json={"symbol": "AAPL"})

        assert closed.status_code == 200
        assert closed.json()["actions"][0]["type"] == "exit"
        assert closed.json()["actions"][0]["reason"] == "手动平仓"
        current = client.get("/api/paper-portfolios").json()[0]
        assert current["cash"] == 1100
        assert current["positions"] == {}
        assert len(current["trades"]) == 2

        repeated = client.post(f"/api/paper-portfolios/{portfolio['id']}/close", json={"symbol": "AAPL"})
        assert repeated.status_code == 200
        assert repeated.json()["actions"][0]["type"] == "none"
    finally:
        app.state.store = previous_store
        app.state.gateway = previous_gateway

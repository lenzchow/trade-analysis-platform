from app.store import ResearchStore


def test_store_persists_thesis_strategy_version_and_job(tmp_path):
    store = ResearchStore(tmp_path / "research.sqlite3")

    thesis = store.create_thesis(
        "AAPL",
        {
            "horizon": "中长期",
            "core_logic": "服务收入增长与现金流质量是核心观察点",
            "catalysts": ["新产品周期"],
            "leading_indicators": ["服务收入增速"],
            "falsification_conditions": ["服务收入连续两个季度下降"],
        },
    )
    assert thesis["version"] == 1
    assert store.list_theses("AAPL")[0]["core_logic"].startswith("服务收入")

    strategy = store.create_strategy(
        "AAPL",
        {"name": "均线择时", "entry": [{"indicator": "close", "operator": ">", "value": 100}], "exit": []},
        thesis_id=thesis["id"],
    )
    version = store.confirm_strategy(strategy["id"], {"confirmed_by": "user"})
    assert version["version"] == 1
    assert store.get_strategy(strategy["id"])["status"] == "active"
    assert store.list_strategy_versions(strategy["id"])[0]["id"] == version["id"]

    job = store.create_job("backtest", {"strategy_version_id": version["id"]})
    store.update_job(job["id"], "completed", result={"backtest_id": "bt-1"})
    assert store.get_job(job["id"])["result"]["backtest_id"] == "bt-1"


def test_confirming_strategy_creates_immutable_versions(tmp_path):
    store = ResearchStore(tmp_path / "research.sqlite3")
    strategy = store.create_strategy("SPY", {"name": "趋势", "entry": [], "exit": []})
    first = store.confirm_strategy(strategy["id"], {})
    store.update_strategy(strategy["id"], {"name": "趋势 v2"})
    second = store.confirm_strategy(strategy["id"], {})

    assert first["version"] == 1
    assert second["version"] == 2
    assert store.list_strategy_versions(strategy["id"])[0]["version"] == 2
    assert store.list_strategy_versions(strategy["id"])[1]["version"] == 1


def test_delete_thesis_and_strategy_removes_saved_versions(tmp_path):
    store = ResearchStore(tmp_path / "store.sqlite3")
    thesis = store.create_thesis("AAPL", {"core_logic": "现金流"})
    strategy = store.create_strategy("AAPL", {"name": "趋势", "entry": [], "exit": []}, thesis_id=thesis["id"])
    store.confirm_strategy(strategy["id"], {})

    assert store.delete_thesis(thesis["id"]) is True
    assert store.list_theses("AAPL") == []
    assert store.delete_strategy(strategy["id"]) is True
    assert store.list_strategies("AAPL") == []
    assert store.list_strategy_versions(strategy["id"]) == []

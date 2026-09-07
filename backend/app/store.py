from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ResearchStore:
    """Small local repository; swap the implementation for PostgreSQL later."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def _init(self) -> None:
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS theses (
                    id TEXT PRIMARY KEY, symbol TEXT NOT NULL, version INTEGER NOT NULL,
                    payload TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS strategies (
                    id TEXT PRIMARY KEY, symbol TEXT NOT NULL, thesis_id TEXT,
                    name TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS strategy_versions (
                    id TEXT PRIMARY KEY, strategy_id TEXT NOT NULL, version INTEGER NOT NULL,
                    payload TEXT NOT NULL, confirmed_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, payload TEXT NOT NULL,
                    status TEXT NOT NULL, progress INTEGER NOT NULL, result TEXT,
                    error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS backtests (
                    id TEXT PRIMARY KEY, strategy_version_id TEXT NOT NULL,
                    payload TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS paper_portfolios (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, payload TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                """
            )

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        for key in ("payload", "result"):
            if item.get(key):
                item[key] = json.loads(item[key])
        return item

    def create_thesis(self, symbol: str, payload: dict[str, Any]) -> dict[str, Any]:
        symbol = symbol.upper().replace(".US", "")
        with self._connect() as db:
            version = db.execute("SELECT COALESCE(MAX(version), 0) + 1 FROM theses WHERE symbol = ?", (symbol,)).fetchone()[0]
            item = {"id": str(uuid.uuid4()), "symbol": symbol, "version": version, **payload, "created_at": _now()}
            db.execute("INSERT INTO theses VALUES (?, ?, ?, ?, ?)", (item["id"], symbol, version, json.dumps(payload, ensure_ascii=False), item["created_at"]))
        return item

    def list_theses(self, symbol: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            clean = symbol.upper().replace(".US", "")
            rows = db.execute("SELECT * FROM theses WHERE symbol = ? ORDER BY version DESC", (clean,)).fetchall() if clean else db.execute("SELECT * FROM theses ORDER BY version DESC").fetchall()
        return [self._decode(row) | json.loads(row["payload"]) for row in rows]

    def delete_thesis(self, thesis_id: str) -> bool:
        with self._connect() as db:
            db.execute("UPDATE strategies SET thesis_id = NULL WHERE thesis_id = ?", (thesis_id,))
            deleted = db.execute("DELETE FROM theses WHERE id = ?", (thesis_id,)).rowcount
        return deleted > 0

    def create_strategy(self, symbol: str, payload: dict[str, Any], thesis_id: str | None = None) -> dict[str, Any]:
        item = {"id": str(uuid.uuid4()), "symbol": symbol.upper().replace(".US", ""), "name": payload.get("name", "未命名策略"), "status": "draft", "thesis_id": thesis_id, "payload": payload, "created_at": _now(), "updated_at": _now()}
        with self._connect() as db:
            db.execute("INSERT INTO strategies VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (item["id"], item["symbol"], thesis_id, item["name"], json.dumps(payload, ensure_ascii=False), item["status"], item["created_at"], item["updated_at"]))
        return item

    def list_strategies(self, symbol: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM strategies WHERE symbol = ? ORDER BY updated_at DESC", (symbol.upper().replace(".US", ""),)).fetchall() if symbol else db.execute("SELECT * FROM strategies ORDER BY updated_at DESC").fetchall()
        return [self._decode(row) | json.loads(row["payload"]) for row in rows]

    def delete_strategy(self, strategy_id: str) -> bool:
        with self._connect() as db:
            version_ids = [row[0] for row in db.execute("SELECT id FROM strategy_versions WHERE strategy_id = ?", (strategy_id,)).fetchall()]
            if version_ids:
                placeholders = ",".join("?" for _ in version_ids)
                db.execute(f"DELETE FROM backtests WHERE strategy_version_id IN ({placeholders})", version_ids)
            db.execute("DELETE FROM strategy_versions WHERE strategy_id = ?", (strategy_id,))
            deleted = db.execute("DELETE FROM strategies WHERE id = ?", (strategy_id,)).rowcount
        return deleted > 0

    def get_strategy(self, strategy_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM strategies WHERE id = ?", (strategy_id,)).fetchone()
        return self._decode(row) | (json.loads(row["payload"]) if row else {}) if row else None

    def update_strategy(self, strategy_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        current = self.get_strategy(strategy_id)
        if not current:
            raise KeyError(strategy_id)
        payload = {key: current.get(key) for key in ("name", "entry", "exit", "position_size", "fee_rate", "slippage_rate", "direction", "entry_logic", "exit_logic", "take_profit_pct", "stop_loss_pct", "max_holding_days", "start", "end") if current.get(key) is not None}
        payload.update(patch)
        with self._connect() as db:
            db.execute("UPDATE strategies SET name = ?, payload = ?, updated_at = ? WHERE id = ?", (payload.get("name", current["name"]), json.dumps(payload, ensure_ascii=False), _now(), strategy_id))
        return self.get_strategy(strategy_id) or current

    def confirm_strategy(self, strategy_id: str, metadata: dict[str, Any]) -> dict[str, Any]:
        strategy = self.get_strategy(strategy_id)
        if not strategy:
            raise KeyError(strategy_id)
        with self._connect() as db:
            version = db.execute("SELECT COALESCE(MAX(version), 0) + 1 FROM strategy_versions WHERE strategy_id = ?", (strategy_id,)).fetchone()[0]
            item = {"id": str(uuid.uuid4()), "strategy_id": strategy_id, "version": version, "symbol": strategy["symbol"], "thesis_id": strategy.get("thesis_id"), **strategy.get("payload", {}), **metadata, "confirmed_at": _now()}
            db.execute("INSERT INTO strategy_versions VALUES (?, ?, ?, ?, ?)", (item["id"], strategy_id, version, json.dumps(item, ensure_ascii=False), item["confirmed_at"]))
            db.execute("UPDATE strategies SET status = 'active', updated_at = ? WHERE id = ?", (_now(), strategy_id))
        return item

    def list_strategy_versions(self, strategy_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM strategy_versions WHERE strategy_id = ? ORDER BY version DESC", (strategy_id,)).fetchall()
        return [json.loads(row["payload"]) | {"id": row["id"], "strategy_id": row["strategy_id"], "version": row["version"]} for row in rows]

    def get_strategy_version(self, version_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM strategy_versions WHERE id = ?", (version_id,)).fetchone()
        return json.loads(row["payload"]) | {"id": row["id"], "strategy_id": row["strategy_id"], "version": row["version"]} if row else None

    def create_job(self, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        item = {"id": str(uuid.uuid4()), "kind": kind, "payload": payload, "status": "queued", "progress": 0, "result": None, "error": None, "created_at": _now(), "updated_at": _now()}
        with self._connect() as db:
            db.execute("INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (item["id"], kind, json.dumps(payload, ensure_ascii=False), item["status"], 0, None, None, item["created_at"], item["updated_at"]))
        return item

    def update_job(self, job_id: str, status: str, *, progress: int | None = None, result: dict[str, Any] | None = None, error: str | None = None) -> dict[str, Any]:
        with self._connect() as db:
            current = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if current is None:
                raise KeyError(job_id)
            db.execute("UPDATE jobs SET status = ?, progress = ?, result = ?, error = ?, updated_at = ? WHERE id = ?", (status, progress if progress is not None else current["progress"], json.dumps(result, ensure_ascii=False) if result is not None else current["result"], error, _now(), job_id))
        return self.get_job(job_id) or {}

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return self._decode(row)

    def create_backtest(self, strategy_version_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        item = {"id": str(uuid.uuid4()), "strategy_version_id": strategy_version_id, **payload, "created_at": _now()}
        with self._connect() as db:
            db.execute("INSERT INTO backtests VALUES (?, ?, ?, ?)", (item["id"], strategy_version_id, json.dumps(payload, ensure_ascii=False), item["created_at"]))
        return item

    def get_backtest(self, backtest_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM backtests WHERE id = ?", (backtest_id,)).fetchone()
        return json.loads(row["payload"]) | {"id": row["id"], "strategy_version_id": row["strategy_version_id"], "created_at": row["created_at"]} if row else None

    def create_paper_portfolio(self, name: str, payload: dict[str, Any]) -> dict[str, Any]:
        initial_cash = float(payload.get("initial_cash", 100000.0))
        normalized = {
            "initial_cash": initial_cash,
            "strategy_version_ids": list(dict.fromkeys(payload.get("strategy_version_ids", []))),
            "cash": initial_cash,
            "positions": {},
            "trades": [],
        }
        item = {"id": str(uuid.uuid4()), "name": name, **normalized, "created_at": _now(), "updated_at": _now()}
        with self._connect() as db:
            db.execute("INSERT INTO paper_portfolios VALUES (?, ?, ?, ?, ?)", (item["id"], name, json.dumps(normalized, ensure_ascii=False), item["created_at"], item["updated_at"]))
        return item

    @staticmethod
    def _normalize_portfolio(row: sqlite3.Row) -> dict[str, Any]:
        payload = json.loads(row["payload"])
        initial_cash = float(payload.get("initial_cash", 100000.0))
        return payload | {
            "id": row["id"],
            "name": row["name"],
            "initial_cash": initial_cash,
            "strategy_version_ids": list(dict.fromkeys(payload.get("strategy_version_ids", []))),
            "cash": float(payload.get("cash", initial_cash)),
            "positions": payload.get("positions", {}) or {},
            "trades": payload.get("trades", []) or [],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_paper_portfolios(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM paper_portfolios ORDER BY updated_at DESC").fetchall()
        return [self._normalize_portfolio(row) for row in rows]

    def get_paper_portfolio(self, portfolio_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM paper_portfolios WHERE id = ?", (portfolio_id,)).fetchone()
        return self._normalize_portfolio(row) if row else None

    def bind_paper_portfolio_strategies(self, portfolio_id: str, strategy_version_ids: list[str]) -> dict[str, Any]:
        current = self.get_paper_portfolio(portfolio_id)
        if current is None:
            raise KeyError(portfolio_id)
        ids = list(dict.fromkeys(strategy_version_ids))
        payload = {key: current[key] for key in ("initial_cash", "strategy_version_ids", "cash", "positions", "trades")}
        payload["strategy_version_ids"] = ids
        updated_at = _now()
        with self._connect() as db:
            db.execute("UPDATE paper_portfolios SET payload = ?, updated_at = ? WHERE id = ?", (json.dumps(payload, ensure_ascii=False), updated_at, portfolio_id))
        return self.get_paper_portfolio(portfolio_id) or current

    def record_paper_rebalance(self, portfolio_id: str, actions: list[dict[str, Any]]) -> dict[str, Any]:
        current = self.get_paper_portfolio(portfolio_id)
        if current is None:
            raise KeyError(portfolio_id)
        cash = float(current["cash"])
        positions = dict(current["positions"])
        trades = list(current["trades"])
        for action in actions:
            action_type = action.get("type")
            if action_type == "entry":
                amount = float(action.get("amount", 0.0))
                fee = float(action.get("fee", 0.0))
                direction = action.get("direction", "long")
                cash += (-amount - fee) if direction == "long" else (amount - fee)
                positions[str(action["strategy_version_id"])] = {
                    "symbol": action.get("symbol"),
                    "direction": direction,
                    "shares": float(action.get("shares", 0.0)),
                    "entry_price": float(action.get("price", 0.0)),
                    "entry_date": action.get("date"),
                }
                trades.append(action)
            elif action_type == "exit":
                amount = float(action.get("amount", 0.0))
                fee = float(action.get("fee", 0.0))
                direction = action.get("direction", "long")
                cash += (amount - fee) if direction == "long" else (-amount - fee)
                positions.pop(str(action["strategy_version_id"]), None)
                trades.append(action)
        payload = {
            "initial_cash": current["initial_cash"],
            "strategy_version_ids": current["strategy_version_ids"],
            "cash": cash,
            "positions": positions,
            "trades": trades,
        }
        updated_at = _now()
        with self._connect() as db:
            db.execute("UPDATE paper_portfolios SET payload = ?, updated_at = ? WHERE id = ?", (json.dumps(payload, ensure_ascii=False), updated_at, portfolio_id))
        return self.get_paper_portfolio(portfolio_id) or current

    def delete_paper_portfolio(self, portfolio_id: str) -> bool:
        with self._connect() as db:
            deleted = db.execute("DELETE FROM paper_portfolios WHERE id = ?", (portfolio_id,)).rowcount
        return deleted > 0

    def update_paper_trade_remark(self, portfolio_id: str, trade_index: int, remark: str) -> dict[str, Any] | None:
        current = self.get_paper_portfolio(portfolio_id)
        if current is None or trade_index < 0 or trade_index >= len(current["trades"]):
            return None
        trades = list(current["trades"])
        trades[trade_index] = {**trades[trade_index], "exit_remark": remark}
        payload = {key: current[key] for key in ("initial_cash", "strategy_version_ids", "cash", "positions")}
        payload["trades"] = trades
        with self._connect() as db:
            db.execute("UPDATE paper_portfolios SET payload = ?, updated_at = ? WHERE id = ?", (json.dumps(payload, ensure_ascii=False), _now(), portfolio_id))
        return trades[trade_index]

    def delete_paper_trade(self, portfolio_id: str, trade_index: int) -> bool:
        current = self.get_paper_portfolio(portfolio_id)
        if current is None or trade_index < 0 or trade_index >= len(current["trades"]):
            return False
        trades = list(current["trades"])
        target = trades[trade_index]
        strategy_id = target.get("strategy_version_id")
        entry_index = next((i for i in range(trade_index - 1, -1, -1) if trades[i].get("type") == "entry" and trades[i].get("strategy_version_id") == strategy_id), None)
        indexes = {trade_index} | ({entry_index} if entry_index is not None else set())
        payload = {key: current[key] for key in ("initial_cash", "strategy_version_ids", "cash", "positions")}
        payload["trades"] = [trade for i, trade in enumerate(trades) if i not in indexes]
        with self._connect() as db:
            db.execute("UPDATE paper_portfolios SET payload = ?, updated_at = ? WHERE id = ?", (json.dumps(payload, ensure_ascii=False), _now(), portfolio_id))
        return True

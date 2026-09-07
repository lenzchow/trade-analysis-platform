from __future__ import annotations

import json
import os
import re
import asyncio
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .analysis import derive_financial_metrics, normalize_finite, summarize_technical_evidence
from .backtest import RuleValidationError, evaluate_signal, run_backtest
from .indicators import calc_bollinger, calc_kdj, calc_macd, calc_ma, calc_rsi
from .mcp import McpGateway
from .models import BacktestRequest, FundamentalRequest, PaperCloseRequest, PaperPortfolioRequest, PaperPortfolioStrategiesRequest, PaperRebalanceRequest, PaperTradeRemarkRequest, StrategyConfirmRequest, StrategyDraftRequest, TechnicalInterpretationRequest, ThesisRequest
from .openai_service import OpenAIAnalysisService
from .patterns import detect_patterns
from .store import ResearchStore

load_dotenv()

MCP_URL = os.getenv("VIBE_TRADING_MCP_URL", "http://127.0.0.1:8900/mcp")
app = FastAPI(title="US Equity Research Workbench", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)
app.state.gateway = McpGateway(MCP_URL)
app.state.ai = OpenAIAnalysisService()
app.state.store = ResearchStore(os.getenv("RESEARCH_DB_PATH", str(Path(__file__).resolve().parents[1] / "data" / "research.sqlite3")))


def _symbol(value: str) -> str:
    clean = value.strip().upper().replace("/", "")
    return clean if clean.endswith(".US") else f"{clean}.US"


def _unwrap(payload: Any) -> Any:
    if isinstance(payload, dict):
        for key in ("data", "result", "results", "items", "records", "quotes", "bars"):
            if key in payload and payload[key] is not None:
                return payload[key]
        return payload
    return payload


def _rows(payload: Any) -> list[dict[str, Any]]:
    value = _unwrap(payload)
    if isinstance(value, dict) and isinstance(value.get("candidates"), list):
        value = value["candidates"]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, dict):
        return [value]
    return []


def _pick(item: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in item:
            return item[key]
    return None


def _information_cache_path() -> Path:
    return Path(os.getenv("INFORMATION_DESK_CACHE_PATH", str(Path(__file__).resolve().parents[1] / "data" / "information_desk.json")))


def _load_information_cache() -> dict[str, Any]:
    path = _information_cache_path()
    try:
        return json.loads(path.read_text()) if path.exists() else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_information_cache(cache: dict[str, Any]) -> None:
    path = _information_cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, ensure_ascii=False, indent=2))


def _information_item_time(item: dict[str, Any]) -> datetime:
    value = item.get("published_at")
    if not value:
        return datetime.min.replace(tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)


def _sort_information_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(items, key=_information_item_time, reverse=True)


def _extract_information_time(row: dict[str, Any], summary: str) -> Any:
    value = _pick(row, "published_at", "published", "date", "datetime", "timestamp", "created_at", "createdAt", "date_time", "time")
    if value:
        return value
    match = re.search(r"(\d{4}[/-]\d{1,2}[/-]\d{1,2})(?:[ T](\d{1,2}:\d{2}(?::\d{2})?))?", summary)
    return f"{match.group(1)} {match.group(2)}" if match and match.group(2) else (match.group(1) if match else None)


def _number(value: Any) -> float | None:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed == parsed and parsed not in (float("inf"), float("-inf")) else None


def _search_relevance(symbol: str, name: str, query: str) -> int:
    symbol = symbol.upper()
    query = query.upper()
    name = name.casefold()
    query_name = query.casefold()
    if symbol == query:
        return 0
    if symbol.startswith(query):
        return 1
    common = 0
    for left, right in zip(symbol, query):
        if left != right:
            break
        common += 1
    if common >= 2:
        return 2
    if name.startswith(query_name):
        return 3
    if query_name in name or query in symbol:
        return 4
    return 5


def _search_size(item: dict[str, Any]) -> float | None:
    value = item.get("market_cap") if item.get("asset_type") == "stock" else item.get("aum")
    return value if isinstance(value, (int, float)) else None


def _normalize_bars(payload: Any) -> list[dict[str, Any]]:
    bars: list[dict[str, Any]] = []
    value = _unwrap(payload)
    if isinstance(value, dict):
        nested = next((item for item in value.values() if isinstance(item, list)), None)
        if nested is not None:
            value = nested
    for item in _rows(value):
        date_value = _pick(item, "date", "trade_date", "datetime", "timestamp", "time")
        if date_value is None:
            continue
        try:
            bar = {
                "date": str(date_value)[:10],
                "open": float(_pick(item, "open", "o")),
                "high": float(_pick(item, "high", "h")),
                "low": float(_pick(item, "low", "l")),
                "close": float(_pick(item, "close", "c", "adj_close")),
                "volume": float(_pick(item, "volume", "v") or 0),
            }
            available_at = _pick(item, "available_at", "availableAt", "published_at", "timestamp")
            if available_at is not None:
                bar["available_at"] = str(available_at)
        except (TypeError, ValueError):
            continue
        bars.append(bar)
    return sorted(bars, key=lambda item: item["date"])


def _portfolio_valuation(portfolio: dict[str, Any], quotes: dict[str, dict[str, Any] | None]) -> dict[str, Any]:
    cash = _number(portfolio.get("cash")) or 0.0
    gross_position_value = 0.0
    net_position_value = 0.0
    unrealized_pnl = 0.0
    valued_positions: dict[str, dict[str, Any]] = {}
    as_of_values: list[str] = []
    prices: dict[str, float] = {}
    for position_id, position in (portfolio.get("positions") or {}).items():
        quote = quotes.get(position_id)
        shares = _number(position.get("shares"))
        entry_price = _number(position.get("entry_price"))
        market_price = _number(quote.get("price")) if quote else None
        if shares is None or entry_price is None or market_price is None:
            continue
        direction = position.get("direction", "long")
        signed_shares = -abs(shares) if direction == "short" else shares
        market_value = signed_shares * market_price
        position_pnl = (market_price - entry_price) * signed_shares
        cost_basis = abs(signed_shares * entry_price)
        gross_position_value += abs(market_value)
        net_position_value += market_value
        unrealized_pnl += position_pnl
        valued_positions[position_id] = {
            "market_price": market_price,
            "market_value": market_value,
            "unrealized_pnl": position_pnl,
            "unrealized_pnl_pct": position_pnl / cost_basis if cost_basis else None,
            "as_of": quote.get("as_of"),
        }
        prices[position_id] = market_price
        if quote.get("as_of"):
            as_of_values.append(str(quote["as_of"]))
    total_assets = cash + net_position_value
    initial_cash = _number(portfolio.get("initial_cash")) or 0.0
    return {
        "cash": cash,
        "gross_position_value": gross_position_value,
        "net_position_value": net_position_value,
        "total_assets": total_assets,
        "unrealized_pnl": unrealized_pnl,
        "total_return_pct": (total_assets - initial_cash) / initial_cash if initial_cash else None,
        "total_position_ratio": gross_position_value / total_assets if total_assets > 0 else 0.0,
        "as_of": max(as_of_values) if as_of_values else None,
        "prices": prices,
        "positions": valued_positions,
    }


async def _decorate_portfolio_valuation(portfolio: dict[str, Any]) -> dict[str, Any]:
    positions = portfolio.get("positions") or {}
    quotes: dict[str, dict[str, Any] | None] = {}
    symbol_quotes: dict[str, dict[str, Any] | None] = {}
    end = date.today()
    for position_id, position in positions.items():
        symbol = str(position.get("symbol", "")).strip().upper().replace(".US", "")
        if not symbol:
            quotes[position_id] = None
            continue
        if symbol not in symbol_quotes:
            payload = await _optional_call("get_market_data", {"codes": [_symbol(symbol)], "interval": "1D", "start_date": (end - timedelta(days=14)).isoformat(), "end_date": end.isoformat(), "max_rows": 0})
            bars = _normalize_bars(payload) if payload is not None else []
            latest = bars[-1] if bars else None
            symbol_quotes[symbol] = {"price": latest["close"], "as_of": latest.get("date")} if latest else None
        quotes[position_id] = symbol_quotes[symbol]
    result = dict(portfolio)
    result["valuation"] = _portfolio_valuation(portfolio, quotes)
    return result


def _range_days(value: str) -> int:
    return {"1d": 1, "5d": 5, "1mo": 31, "3mo": 92, "6m": 183, "1y": 365, "3y": 1095, "5y": 1825}.get(value, 365)


def _bars_per_day(interval: str) -> float:
    return {"1m": 390, "5m": 78, "15m": 26, "30m": 13, "1h": 7, "1D": 252 / 365}.get(interval, 252 / 365)


def _warmup_days(interval: str) -> int:
    return {"1m": 5, "5m": 15, "15m": 30, "30m": 60, "1h": 120, "1D": 420}.get(interval, 420)


async def _call(tool: str, arguments: dict[str, Any]) -> Any:
    try:
        return await asyncio.wait_for(app.state.gateway.call(tool, arguments), timeout=30)
    except asyncio.TimeoutError as exc:
        raise HTTPException(status_code=504, detail="Vibe-Trading MCP 请求超过 30 秒") from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Vibe-Trading MCP 不可用：{exc}") from exc


async def _optional_call(tool: str, arguments: dict[str, Any]) -> Any:
    try:
        return await app.state.gateway.call(tool, arguments)
    except Exception:
        return None


@app.get("/api/health")
async def health() -> dict[str, Any]:
    mcp_ok = False
    mcp_error = None
    try:
        await app.state.gateway.call("search_symbol", {"query": "AAPL"})
        mcp_ok = True
    except Exception as exc:
        mcp_error = str(exc)
    return {
        "backend": "ok",
        "mcp": {"ok": mcp_ok, "url": MCP_URL, "error": mcp_error},
        "openai": {"configured": bool(app.state.ai.api_key), "model": app.state.ai.model, "error": getattr(app.state.ai, "last_error", None)},
    }


@app.get("/api/search")
async def search(q: str = Query(default="", min_length=0)) -> list[dict[str, Any]]:
    if not q.strip():
        return []
    payload = await _call("search_symbol", {"query": q.strip()})
    results: list[dict[str, Any]] = []
    for item in _rows(payload):
        raw_symbol = str(_pick(item, "symbol", "ticker", "code") or "").upper()
        symbol = raw_symbol.replace(".US", "")
        name = str(_pick(item, "name", "company_name", "short_name", "description") or symbol)
        market = str(_pick(item, "market", "market_type") or "").lower()
        raw_type = str(_pick(item, "asset_type", "type", "quote_type", "security_type") or "").lower()
        if not symbol or not (raw_symbol.endswith(".US") or market in {"us", "usa", "us_equity"}):
            continue
        name_lower = name.lower()
        if "note" in name_lower or "notes" in name_lower or "票据" in name_lower:
            continue
        if raw_type in {"etf", "fund", "exchange traded fund", "etf基金"} or "etf" in name_lower:
            asset_type = "etf"
        elif raw_type in {"", "stock", "equity", "common stock", "股票", "美股"}:
            asset_type = "stock"
        else:
            continue
        result: dict[str, Any] = {"symbol": symbol.replace(".US", ""), "name": name, "asset_type": asset_type}
        market_cap = _number(_pick(item, "market_cap", "marketCap", "market_value", "marketValue", "market_capitalization", "市值"))
        aum = _number(_pick(item, "aum", "assets_under_management", "fund_size", "规模"))
        if market_cap is not None:
            result["market_cap"] = market_cap
        if aum is not None:
            result["aum"] = aum
        results.append(result)

    query = q.strip()
    results.sort(
        key=lambda item: (
            _search_relevance(item["symbol"], item["name"], query),
            0 if (item.get("market_cap") if item["asset_type"] == "stock" else item.get("aum")) is not None else 1,
            -(_search_size(item) or 0),
            item["symbol"],
        )
    )
    return results[:20]


@app.get("/api/assets/{symbol}/technical")
async def technical(symbol: str, range: str = Query(default="1y", alias="range"), interval: str = Query(default="1D")) -> dict[str, Any]:
    if range not in {"1d", "5d", "1mo", "3mo", "6m", "1y", "3y", "5y"}:
        raise HTTPException(status_code=422, detail="range 不受支持")
    if interval not in {"1m", "5m", "15m", "30m", "1h", "1D"}:
        raise HTTPException(status_code=422, detail="interval 必须是 1m、5m、15m、30m、1h 或 1D")
    end = date.today()
    start = end - timedelta(days=_range_days(range) + _warmup_days(interval))
    payload = await _call(
        "get_market_data",
        {"codes": [_symbol(symbol)], "interval": interval, "start_date": start.isoformat(), "end_date": end.isoformat(), "max_rows": 0},
    )
    bars = _normalize_bars(payload)
    if not bars:
        raise HTTPException(status_code=404, detail="该标的没有可用日线行情")
    closes = [bar["close"] for bar in bars]
    highs = [bar["high"] for bar in bars]
    lows = [bar["low"] for bar in bars]
    indicators: dict[str, Any] = {}
    for period in (5, 10, 15, 30, 50, 100, 200):
        indicators[f"ma{period}"] = calc_ma(closes, period)
    indicators["bollinger"] = calc_bollinger(closes, 20, 2)
    indicators["macd"] = calc_macd(closes, 12, 26, 9)
    indicators["kdj"] = calc_kdj(highs, lows, closes, 9, 3, 3)
    indicators["rsi"] = calc_rsi(closes, 14)
    patterns = detect_patterns(bars)
    visible_start = max(0, len(bars) - int(_range_days(range) * _bars_per_day(interval)))
    visible_dates = [bar["date"] for bar in bars[visible_start:]]
    evidence = summarize_technical_evidence([bar["date"] for bar in bars], closes, {"ma50": indicators["ma50"], "ma200": indicators["ma200"], "rsi": indicators["rsi"]}, patterns)
    return normalize_finite(
        {
            "symbol": symbol.upper().replace(".US", ""),
            "range": range,
            "interval": interval,
            "bars": bars[visible_start:],
            "indicators": {key: value[visible_start:] if isinstance(value, list) else {name: series[visible_start:] for name, series in value.items()} for key, value in indicators.items()},
            "patterns": [event for event in patterns if event["date"] in visible_dates],
            "warmup_bars": len(bars) - len(bars[visible_start:]),
            "source": {"provider": "Vibe-Trading MCP", "tool": "get_market_data", "as_of": bars[-1]["date"]},
            "evidence": evidence,
        }
    )


def _asset_type_from_search(payload: Any, symbol: str | None = None) -> str:
    rows = _rows(payload)
    target = symbol.upper().replace(".US", "") if symbol else None
    exact_rows = [
        item for item in rows
        if str(_pick(item, "symbol", "ticker", "code") or "").upper().replace(".US", "") == target
    ] if target else []
    # A symbol search can return several related securities, including ETFs.
    # Only the exact symbol may determine the requested asset's template.
    candidates = exact_rows or rows[:1]
    for item in candidates:
        kind = str(_pick(item, "asset_type", "type", "quote_type", "security_type") or "stock").lower()
        if kind in {"etf", "fund"}:
            return "etf"
    return "stock"


def _flatten_numeric(payload: Any) -> dict[str, float]:
    if not isinstance(payload, dict):
        return {}
    result: dict[str, float] = {}
    for key, value in payload.items():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            result[key.lower()] = float(value)
    return result


def _fundamental_panel(payload: Any, symbol: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Convert Vibe-Trading's field -> dated-record SEC panel into metrics."""
    data = payload.get("data") if isinstance(payload, dict) and isinstance(payload.get("data"), dict) else payload
    if not isinstance(data, dict):
        return {}, []

    direct = _flatten_numeric(data)
    if direct:
        return direct, []

    periods: dict[str, dict[str, float]] = {}
    target = symbol.upper().replace(".US", "")
    for field, records in data.items():
        if not isinstance(records, list):
            continue
        for record in records:
            if not isinstance(record, dict):
                continue
            period = _pick(record, "date", "period", "fiscal_year", "year")
            if period is None:
                continue
            value = None
            for key, candidate in record.items():
                key_symbol = str(key).upper().replace(".US", "")
                if key_symbol == target and isinstance(candidate, (int, float)) and not isinstance(candidate, bool):
                    value = float(candidate)
                    break
            if value is None:
                numeric = _flatten_numeric({key: candidate for key, candidate in record.items() if key not in {"date", "period", "fiscal_year", "year"}})
                value = next(iter(numeric.values()), None)
            if value is not None:
                periods.setdefault(str(period), {})[str(field).lower()] = value

    ordered = sorted(periods.items())
    latest = ordered[-1][1] if ordered else {}
    period_rows = [{"period": period, "metrics": derive_financial_metrics(values)} for period, values in ordered[-6:]]
    collapsed: list[dict[str, Any]] = []
    for row in period_rows:
        previous = collapsed[-1] if collapsed else None
        if previous and str(previous["period"])[:4] == str(row["period"])[:4] and previous["metrics"] == row["metrics"]:
            collapsed[-1] = row
        else:
            collapsed.append(row)
    return latest, collapsed


def _statement_records(payload: Any) -> list[dict[str, Any]]:
    """Extract flat annual rows from get_financial_statements envelopes."""
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if not isinstance(payload, dict):
        return []
    if isinstance(payload.get("periods"), list):
        return [row for row in payload["periods"] if isinstance(row, dict)]
    for key in ("data", "result", "results"):
        if key in payload:
            rows = _statement_records(payload[key])
            if rows:
                return rows
    for value in payload.values():
        rows = _statement_records(value)
        if rows:
            return rows
    return []


def _statement_field(name: str) -> str | None:
    clean = "".join(character for character in name.lower() if character.isalnum())
    aliases = {
        "revenue": "revenue",
        "revenues": "revenue",
        "revenuefromcontractwithcustomerexcludingassessedtax": "revenue",
        "grossprofit": "gross_profit",
        "operatingincomeloss": "operating_income",
        "operatingincome": "operating_income",
        "netincomeloss": "net_income",
        "netincome": "net_income",
        "netcashprovidedbyusedinoperatingactivities": "cfo",
        "cashfromoperations": "cfo",
        "cfo": "cfo",
        "paymentstoacquirepropertyplantandequipment": "capex",
        "capitalexpenditures": "capex",
        "capex": "capex",
        "cashandcashequivalentsatcarryingvalue": "cash",
        "cashandequivalents": "cash",
        "cash": "cash",
        "totaldebt": "total_debt",
        "longtermdebtandfinanceleaseobligationscurrentandnoncurrent": "total_debt",
        "assets": "total_assets",
        "totalassets": "total_assets",
        "stockholdersequity": "total_equity",
        "totalequity": "total_equity",
        "equity": "total_equity",
    }
    return aliases.get(clean)


def _statement_panel(payloads: list[Any]) -> list[dict[str, Any]]:
    combined: dict[str, dict[str, float]] = {}
    for payload in payloads:
        for row in _statement_records(payload):
            period = _pick(row, "REPORT_DATE", "report_date", "period", "fiscal_year", "year")
            if period is None:
                continue
            values = combined.setdefault(str(period), {})
            for key, raw in row.items():
                field = _statement_field(str(key))
                number = _number(raw)
                if field and number is not None:
                    values[field] = number
    return [
        {"period": period, "metrics": derive_financial_metrics(values)}
        for period, values in sorted(combined.items())[-6:]
    ]


def _filing_rows(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, str):
        try:
            return _filing_rows(json.loads(payload))
        except json.JSONDecodeError:
            return []
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if not isinstance(payload, dict):
        return []
    if isinstance(payload.get("filings"), list):
        return [row for row in payload["filings"] if isinstance(row, dict)]
    for value in payload.values():
        rows = _filing_rows(value)
        if rows:
            return rows
    return []


def _mcp_error(payload: Any) -> str | None:
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            return None
    if isinstance(payload, dict) and payload.get("ok") is False:
        return str(payload.get("error") or "MCP 返回失败")
    return None


async def _sec_call(tool: str, arguments: dict[str, Any]) -> tuple[Any, str | None]:
    try:
        payload = await app.state.gateway.call(tool, arguments)
    except Exception as exc:
        return None, str(exc)
    error = _mcp_error(payload)
    return (None, error) if error else (payload, None)


async def _sec_disclosures(symbol: str) -> dict[str, Any]:
    sections = {"business": "", "risk_factors": "", "management_discussion": ""}
    filings: list[dict[str, Any]] = []
    sources: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    diagnostics: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    ticker = symbol.upper().replace(".US", "")
    for form in ("10-K", "10-Q"):
        payload, error = await _sec_call("get_sec_filings", {"ticker": ticker, "form": form, "limit": 1})
        if error:
            errors.append({"tool": "get_sec_filings", "form": form, "message": error})
            continue
        row = next(iter(_filing_rows(payload)), None)
        if not row:
            errors.append({"tool": "get_sec_filings", "form": form, "message": "未返回可用的申报记录"})
            continue
        url = _pick(row, "primary_document_url", "document_url", "url", "primary_doc_url")
        if not url or str(url) in seen_urls:
            if not url:
                errors.append({"tool": "get_sec_filings", "form": form, "message": "申报记录缺少正文 URL"})
            continue
        seen_urls.add(str(url))
        filing_date = _pick(row, "filing_date", "filed", "filed_date")
        sources.append({"provider": "SEC EDGAR via Vibe-Trading MCP", "tool": "get_sec_filings", "as_of": filing_date, "form": form})
        document, read_error = await _sec_call("read_url", {"url": str(url)})
        if read_error:
            errors.append({"tool": "read_url", "form": form, "message": read_error})
            continue
        diagnostic = _filing_diagnostic(document)
        diagnostic["form"] = form
        diagnostics.append(diagnostic)
        extracted = _extract_sec_filing_sections(document)
        if not any(extracted.values()):
            if diagnostic["truncated"]:
                total = f"{diagnostic['reported_length']:,}" if diagnostic["reported_length"] else "未知"
                message = f"MCP read_url 只返回前 {diagnostic['text_length']:,} 个字符，正文总长约 {total} 个字符；当前内容主要是目录，无法识别业务/风险/经营讨论段落。需要 MCP 提供分页或提高正文上限。"
            else:
                message = f"正文已返回（{diagnostic['text_length']} 个字符），但未识别到可用的业务/风险/经营讨论段落；检测到标题：{'、'.join(diagnostic['headings'][:6]) or '无'}"
            errors.append({"tool": "read_url", "form": form, "message": message})
        for key, value in extracted.items():
            if value and not sections[key]:
                sections[key] = value
        filing = {"form": str(_pick(row, "form") or form), "filing_date": filing_date, "report_date": _pick(row, "report_date", "period_of_report", "period"), "url": str(url)}
        filings.append(filing)
        source = {"provider": "SEC EDGAR via Vibe-Trading MCP", "tool": "read_url", "as_of": filing["filing_date"], "url": str(url), "form": filing["form"]}
        sources.append(source)
    missing = [key for key, value in sections.items() if not value]
    return {"sections": sections, "filings": filings, "sources": sources, "errors": errors, "diagnostics": diagnostics, "missing_sections": missing}


def _period_rows(payload: Any) -> list[dict[str, Any]]:
    """Keep annual/TTM rows when the MCP returns a nested SEC-shaped payload."""
    rows: list[dict[str, Any]] = []
    candidates = payload if isinstance(payload, list) else payload.values() if isinstance(payload, dict) else []
    for item in candidates:
        if not isinstance(item, dict):
            continue
        period = _pick(item, "period", "fiscal_year", "year", "fy", "ttm")
        if period is None:
            continue
        numeric = _flatten_numeric(item)
        if numeric:
            rows.append({"period": str(period), "metrics": derive_financial_metrics({key: numeric.get(key) for key in ("revenue", "gross_profit", "operating_income", "net_income", "cfo", "capex", "cash", "total_debt", "total_assets", "total_equity")})})
    return rows[-6:]


class _VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.parts.append(data)


def _filing_text(value: Any) -> str:
    if isinstance(value, dict):
        for key in ("text", "content", "markdown", "body", "data", "result"):
            if value.get(key) is not None:
                return _filing_text(value[key])
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if parsed != value:
                return _filing_text(parsed)
        except json.JSONDecodeError:
            pass
        # read_url may return Markdown. Strip link syntax before looking for
        # SEC headings so a TOC entry like [Item 1. Business](...) remains a
        # normal "Item 1. Business" marker.
        value = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", value)
        value = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", value)
        value = re.sub(r"`([^`]+)`", r"\1", value)
    parser = _VisibleTextParser()
    parser.feed(str(value or ""))
    return re.sub(r"\s+", " ", " ".join(parser.parts)).strip()


def _extract_sec_filing_sections(value: Any, limit: int = 9000) -> dict[str, str]:
    """Extract the narrative sections needed for a grounded future analysis."""
    text = _filing_text(value)
    markers = {
        "business": [r"\bITEM\s+1\s*\.?\s*[-—–:]?\s*BUSINESS\b", r"\bCOMPANY\s+OVERVIEW\b", r"\bOUR\s+BUSINESS\b", r"\bBUSINESS\s+OVERVIEW\b", r"\bSEGMENTS?\s+(?:INFORMATION|OVERVIEW)\b"],
        "risk_factors": [r"\bITEM\s+1A\s*\.?\s*[-—–:]?\s*RISK\s+FACTORS\b", r"\bKEY\s+RISKS?\b", r"\bRISK\s+MANAGEMENT\b"],
        "management_discussion": [r"\bITEM\s+[27]\s*\.?\s*[-—–:]?\s*MANAGEMENT(?:'|’)?S\s+DISCUSSION\s+AND\s+ANALYSIS\b", r"\bRESULTS\s+OF\s+OPERATIONS\b", r"\bLIQUIDITY\s+AND\s+CAPITAL\s+RESOURCES\b", r"\bOUTLOOK\b"],
    }
    all_items = list(re.finditer(r"\bITEM\s+[0-9]+[A-Z]?\s*\.?\s*", text, re.IGNORECASE))
    sections: dict[str, str] = {}
    for name, patterns in markers.items():
        candidates: list[tuple[int, str, str]] = []
        for pattern in patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                following = [item.start() for item in all_items if item.start() > match.start()]
                end = following[0] if following else len(text)
                chunk = text[match.start(): min(end, match.start() + limit)].strip()
                body = text[match.end(): min(end, match.start() + limit)].strip()
                candidates.append((len(body), chunk, body))
        # SEC/Jina output can place the table of contents before or after the
        # filing body. The body is the longest candidate; a page-number-only
        # table-of-contents entry is intentionally rejected.
        _, best, body = max(candidates, key=lambda item: item[0], default=(0, "", ""))
        sections[name] = best if len(body) >= 20 and re.search(r"[A-Za-z]{3}", body) else ""
    return sections


def _filing_diagnostic(value: Any) -> dict[str, Any]:
    text = _filing_text(value)
    raw_headings = re.findall(r"\bITEM\s+[0-9]+[A-Z]?\s*\.?\s*[^.]{0,100}", text, re.IGNORECASE)
    headings = list(dict.fromkeys(item.strip() for item in raw_headings))[:20]
    match = re.search(r"truncated,\s*total\s*([\d,]+)\s*chars", text, re.IGNORECASE)
    reported_length = int(match.group(1).replace(",", "")) if match else None
    return {"text_length": len(text), "reported_length": reported_length, "truncated": match is not None, "headings": headings, "preview": text[:320]}


@app.post("/api/assets/{symbol}/fundamentals")
async def fundamentals(symbol: str, request: FundamentalRequest | None = None) -> dict[str, Any]:
    requested_type = request.asset_type if request else None
    analyze = bool(request and request.analyze)
    search_payload = await _call("search_symbol", {"query": symbol})
    asset_type = requested_type or _asset_type_from_search(search_payload, symbol)
    profile = await _optional_call("get_stock_profile", {"ticker": _symbol(symbol)})
    sources = [{"provider": "Vibe-Trading MCP", "tool": "get_stock_profile", "as_of": date.today().isoformat()}]
    missing: list[str] = []
    if profile is None:
        missing.append("公司/基金概览")
    if asset_type == "etf":
        holdings = await _optional_call("etf_holdings", {"mode": "holdings", "symbol": symbol.upper().replace(".US", ""), "top_n": 20})
        raw = _unwrap(profile)
        holding_rows = _rows(holdings)
        total_weight = sum(float(_pick(item, "weight", "percent", "allocation") or 0) for item in holding_rows if _pick(item, "weight", "percent", "allocation") is not None)
        concentration = sum(sorted([float(_pick(item, "weight", "percent", "allocation") or 0) for item in holding_rows], reverse=True)[:10]) if holding_rows else None
        asset = {"fund_type": _pick(raw if isinstance(raw, dict) else {}, "fund_type", "category", "type"), "aum": _pick(raw if isinstance(raw, dict) else {}, "aum", "assets_under_management"), "expense_ratio": _pick(raw if isinstance(raw, dict) else {}, "expense_ratio", "fee"), "yield": _pick(raw if isinstance(raw, dict) else {}, "yield", "distribution_yield"), "sector_exposure": _pick(raw if isinstance(raw, dict) else {}, "sector_exposure", "sector_weights", "sectors"), "holdings": holding_rows, "top10_concentration": concentration, "holding_weight_total": total_weight}
        for key, label in (("aum", "规模"), ("expense_ratio", "费率"), ("holdings", "主要持仓"), ("sector_exposure", "行业暴露")):
            if asset.get(key) in (None, []):
                missing.append(label)
        end = date.today()
        market = await _optional_call("get_market_data", {"codes": [_symbol(symbol)], "interval": "1D", "start_date": (end - timedelta(days=1825)).isoformat(), "end_date": end.isoformat(), "max_rows": 0})
        market_bars = _normalize_bars(market)
        returns: dict[str, float | None] = {}
        volatility: dict[str, float | None] = {}
        for label, days in (("6m", 126), ("1y", 252), ("3y", 756), ("5y", 1260)):
            if len(market_bars) > days:
                start, end = market_bars[-days - 1]["close"], market_bars[-1]["close"]
                returns[label] = end / start - 1 if start else None
                sample = [market_bars[index]["close"] / market_bars[index - 1]["close"] - 1 for index in range(max(1, len(market_bars) - days), len(market_bars)) if market_bars[index - 1]["close"]]
                mean = sum(sample) / len(sample) if sample else 0
                volatility[label] = (sum((item - mean) ** 2 for item in sample) / len(sample)) ** 0.5 * (252**0.5) if sample else None
            else:
                returns[label], volatility[label] = None, None
        asset["returns"] = returns
        asset["volatility"] = volatility
        if not market_bars:
            missing.append("收益率与波动")
        evidence = {"asset_type": "etf", "asset": asset}
        ai = await app.state.ai.interpret("etf", evidence) if analyze else None
        return normalize_finite({"symbol": symbol.upper().replace(".US", ""), "kind": "etf", "asset": asset, "ai": ai, "ai_error": getattr(app.state.ai, "last_error", None) if analyze else None, "sources": sources + [{"provider": "Vibe-Trading MCP", "tool": "etf_holdings", "as_of": date.today().isoformat()}], "as_of": date.today().isoformat(), "missing_fields": missing, "ai_available": ai is not None, "ai_requested": analyze})

    disclosures = await _sec_disclosures(symbol)
    end = date.today()
    statement_payloads: list[Any] = []
    statement_sources: list[dict[str, Any]] = []
    for statement in ("income", "cashflow", "balance", "indicators"):
        statement_payload = await _optional_call(
            "get_financial_statements",
            {"code": _symbol(symbol), "statement": statement, "period": "annual"},
        )
        if statement_payload is not None and _statement_records(statement_payload):
            statement_payloads.append(statement_payload)
            statement_sources.append({"provider": "Vibe-Trading MCP", "tool": "get_financial_statements", "as_of": date.today().isoformat()})
    fundamentals_payload = await _optional_call(
        "get_fundamentals",
        {
            "symbols": [symbol.upper().replace(".US", "")],
            "fields": ["revenue", "gross_profit", "operating_income", "net_income", "cfo", "capex", "cash", "total_debt", "total_assets", "total_equity"],
            "start": (end - timedelta(days=1825)).isoformat(),
            "end": end.isoformat(),
            "freq": "annual",
        },
    )
    raw = fundamentals_payload
    values, periods = _fundamental_panel(raw, symbol)
    historical_periods = _statement_panel(statement_payloads)
    if historical_periods:
        periods = historical_periods
        values = periods[-1]["metrics"]
    aliases = {"revenue": ("revenue", "total_revenue"), "gross_profit": ("gross_profit",), "operating_income": ("operating_income", "operating_profit"), "net_income": ("net_income", "net_profit"), "cfo": ("cfo", "operating_cash_flow", "cash_from_operations"), "capex": ("capex", "capital_expenditures"), "cash": ("cash", "cash_and_equivalents"), "total_debt": ("total_debt", "debt"), "total_assets": ("total_assets", "assets"), "total_equity": ("total_equity", "equity"), "pe_ratio": ("pe_ratio", "pe", "price_earnings"), "pb_ratio": ("pb_ratio", "pb", "price_book")}
    normalized = {target: next((values[key] for key in keys if key in values), None) for target, keys in aliases.items()}
    metrics = derive_financial_metrics(normalized)
    for key, label in (("revenue", "收入"), ("net_income", "净利润"), ("cfo", "经营现金流"), ("total_assets", "资产")):
        if metrics.get(key) is None:
            missing.append(label)
    evidence = {"asset_type": "stock", "metrics": metrics, "periods": periods, "profile": _unwrap(profile), "sec_disclosures": disclosures, "raw_fields": list(values.keys())}
    ai = await app.state.ai.interpret("stock", evidence) if analyze else None
    if disclosures["missing_sections"]:
        missing.extend(f"SEC {key}" for key in disclosures["missing_sections"])
    return normalize_finite({"symbol": symbol.upper().replace(".US", ""), "kind": "stock", "asset": {"metrics": metrics, "periods": periods, "raw": raw}, "ai": ai, "ai_error": getattr(app.state.ai, "last_error", None) if analyze else None, "future_analysis": ai.get("future_analysis") if isinstance(ai, dict) else None, "disclosures": disclosures, "sources": sources + statement_sources + disclosures["sources"] + [{"provider": "Vibe-Trading MCP", "tool": "get_fundamentals", "as_of": date.today().isoformat()}], "as_of": date.today().isoformat(), "missing_fields": missing, "ai_available": ai is not None, "ai_requested": analyze})


@app.post("/api/assets/{symbol}/technical-interpretation")
async def technical_interpretation(symbol: str, request: TechnicalInterpretationRequest) -> dict[str, Any]:
    evidence = {"symbol": symbol.upper(), "range": request.range, "interval": request.interval, "indicators": request.indicators, "patterns": request.patterns, "evidence": request.evidence}
    ai = await app.state.ai.interpret("technical", evidence)
    if ai is None:
        return {"available": False, "message": f"AI 解读不可用：{getattr(app.state.ai, 'last_error', None) or '未返回结果'}", "sections": {}}
    return {"available": True, "message": None, "sections": ai}


@app.post("/api/assets/{symbol}/theses")
async def create_thesis(symbol: str, request: ThesisRequest) -> dict[str, Any]:
    return app.state.store.create_thesis(symbol, request.model_dump())


@app.get("/api/theses")
async def list_theses(symbol: str = Query(..., min_length=1)) -> list[dict[str, Any]]:
    return app.state.store.list_theses(symbol)


@app.get("/api/theses/{thesis_id}")
async def get_thesis(thesis_id: str) -> dict[str, Any]:
    item = next((thesis for thesis in app.state.store.list_theses("") if thesis["id"] == thesis_id), None)
    if item is None:
        raise HTTPException(status_code=404, detail="投资假设不存在")
    return item


@app.delete("/api/theses/{thesis_id}")
async def delete_thesis(thesis_id: str) -> dict[str, Any]:
    if not app.state.store.delete_thesis(thesis_id):
        raise HTTPException(status_code=404, detail="投资假设不存在")
    return {"deleted": True, "id": thesis_id}


@app.post("/api/strategies")
async def create_strategy(request: StrategyDraftRequest) -> dict[str, Any]:
    payload = request.model_dump(exclude={"symbol", "thesis_id"})
    return app.state.store.create_strategy(request.symbol, payload, request.thesis_id)


@app.get("/api/strategies")
async def list_strategies(symbol: str | None = None) -> list[dict[str, Any]]:
    return app.state.store.list_strategies(symbol)


@app.get("/api/strategies/{strategy_id}")
async def get_strategy(strategy_id: str) -> dict[str, Any]:
    item = app.state.store.get_strategy(strategy_id)
    if item is None:
        raise HTTPException(status_code=404, detail="策略不存在")
    return item


@app.delete("/api/strategies/{strategy_id}")
async def delete_strategy(strategy_id: str) -> dict[str, Any]:
    if not app.state.store.delete_strategy(strategy_id):
        raise HTTPException(status_code=404, detail="策略不存在")
    return {"deleted": True, "id": strategy_id}


@app.post("/api/strategies/{strategy_id}/confirm")
async def confirm_strategy(strategy_id: str, request: StrategyConfirmRequest) -> dict[str, Any]:
    try:
        return app.state.store.confirm_strategy(strategy_id, request.model_dump())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="策略不存在") from exc


@app.get("/api/strategies/{strategy_id}/versions")
async def strategy_versions(strategy_id: str) -> list[dict[str, Any]]:
    return app.state.store.list_strategy_versions(strategy_id)


async def _execute_backtest_job(job_id: str, request: BacktestRequest) -> None:
    store = app.state.store
    try:
        store.update_job(job_id, "running", progress=10)
        version = store.get_strategy_version(request.strategy_version_id)
        if version is None:
            raise ValueError("策略版本不存在")
        end = request.end or date.today().isoformat()
        start = request.start or (date.today() - timedelta(days=1825)).isoformat()
        payload = await _call("get_market_data", {"codes": [_symbol(version["symbol"])], "interval": "1D", "start_date": start, "end_date": end, "max_rows": 0})
        bars = [bar for bar in _normalize_bars(payload) if start <= bar["date"] <= end]
        if not bars:
            raise ValueError("指定区间没有可用行情")
        store.update_job(job_id, "running", progress=50)
        result = run_backtest(bars, version, initial_capital=request.initial_capital)
        result["manifest"].update({"strategy_version_id": request.strategy_version_id, "symbol": version["symbol"], "start": start, "end": end})
        backtest = store.create_backtest(request.strategy_version_id, result)
        store.update_job(job_id, "completed", progress=100, result={"backtest_id": backtest["id"]})
    except Exception as exc:
        store.update_job(job_id, "failed", progress=100, error=str(exc))


@app.post("/api/backtests")
async def create_backtest(request: BacktestRequest, background_tasks: BackgroundTasks) -> dict[str, Any]:
    if app.state.store.get_strategy_version(request.strategy_version_id) is None:
        raise HTTPException(status_code=404, detail="策略版本不存在")
    job = app.state.store.create_job("backtest", request.model_dump())
    background_tasks.add_task(_execute_backtest_job, job["id"], request)
    return {"job_id": job["id"], "status": job["status"]}


@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str) -> dict[str, Any]:
    item = app.state.store.get_job(job_id)
    if item is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return item


@app.get("/api/backtests/{backtest_id}")
async def get_backtest(backtest_id: str) -> dict[str, Any]:
    item = app.state.store.get_backtest(backtest_id)
    if item is None:
        raise HTTPException(status_code=404, detail="回测不存在")
    return item


@app.post("/api/paper-portfolios")
async def create_paper_portfolio(request: PaperPortfolioRequest) -> dict[str, Any]:
    return app.state.store.create_paper_portfolio(request.name, request.model_dump(exclude={"name"}))


@app.get("/api/paper-portfolios")
async def list_paper_portfolios() -> list[dict[str, Any]]:
    portfolios = app.state.store.list_paper_portfolios()
    return [await _decorate_portfolio_valuation(portfolio) for portfolio in portfolios]


@app.put("/api/paper-portfolios/{portfolio_id}/strategies")
async def bind_paper_portfolio_strategies(portfolio_id: str, request: PaperPortfolioStrategiesRequest) -> dict[str, Any]:
    if app.state.store.get_paper_portfolio(portfolio_id) is None:
        raise HTTPException(status_code=404, detail="模拟组合不存在")
    strategy_ids = list(dict.fromkeys(request.strategy_version_ids))
    for version_id in strategy_ids:
        if app.state.store.get_strategy_version(version_id) is None:
            raise HTTPException(status_code=404, detail=f"策略版本不存在：{version_id}")
    return app.state.store.bind_paper_portfolio_strategies(portfolio_id, strategy_ids)


@app.post("/api/paper-portfolios/{portfolio_id}/rebalance")
async def rebalance_paper_portfolio(portfolio_id: str, request: PaperRebalanceRequest) -> dict[str, Any]:
    portfolio = app.state.store.get_paper_portfolio(portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail="模拟组合不存在")
    versions = [app.state.store.get_strategy_version(version_id) for version_id in portfolio["strategy_version_ids"]]
    versions = [version for version in versions if version is not None]
    if not versions:
        return {"portfolio": await _decorate_portfolio_valuation(portfolio), "actions": [{"type": "none", "reason": "组合尚未绑定策略"}]}

    bars_by_symbol: dict[str, list[dict[str, Any]]] = {}
    end = date.today()
    for version in versions:
        symbol = str(version.get("symbol", "")).upper()
        if request.symbol and symbol != request.symbol.strip().upper().replace(".US", ""):
            continue
        if symbol not in bars_by_symbol:
            payload = await _call("get_market_data", {"codes": [_symbol(symbol)], "interval": "1D", "start_date": (end - timedelta(days=420)).isoformat(), "end_date": end.isoformat(), "max_rows": 0})
            bars_by_symbol[symbol] = _normalize_bars(payload)

    working_cash = float(portfolio["cash"])
    working_positions = dict(portfolio["positions"])
    actions: list[dict[str, Any]] = []
    for version in versions:
        symbol = str(version.get("symbol", "")).upper()
        if request.symbol and symbol != request.symbol.strip().upper().replace(".US", ""):
            continue
        bars = bars_by_symbol.get(symbol, [])
        version_id = str(version["id"])
        position = working_positions.get(version_id)
        if not bars:
            actions.append({"type": "none", "strategy_version_id": version_id, "symbol": symbol, "reason": "无可用行情"})
            continue
        try:
            signal = evaluate_signal(bars, version)
        except RuleValidationError as exc:
            actions.append({"type": "none", "strategy_version_id": version_id, "symbol": symbol, "reason": f"策略不可执行：{exc}"})
            continue
        latest = bars[-1]
        close = float(latest["close"])
        trade_date = latest.get("date") or end.isoformat()
        direction = position.get("direction", version.get("direction", "long")) if position else version.get("direction", "long")
        fee_rate = float(version.get("fee_rate") or 0.0)
        slippage_rate = float(version.get("slippage_rate") or 0.0)
        should_exit = bool(position) and bool(signal.get("exit"))
        if position and version.get("max_holding_days") and position.get("entry_date"):
            try:
                should_exit = should_exit or (date.fromisoformat(str(trade_date)[:10]) - date.fromisoformat(str(position["entry_date"])[:10])).days >= int(version["max_holding_days"])
            except ValueError:
                pass
        if should_exit and position:
            effective_price = close * (1 - slippage_rate) if direction == "long" else close * (1 + slippage_rate)
            shares = abs(float(position.get("shares", 0.0)))
            amount = shares * effective_price
            fee = amount * fee_rate
            actions.append({"type": "exit", "strategy_version_id": version_id, "symbol": symbol, "direction": direction, "date": trade_date, "price": effective_price, "shares": shares, "amount": amount, "fee": fee, "reason": "出场条件触发" if signal.get("exit") else "达到最长持有天数"})
            working_cash += (amount - fee) if direction == "long" else (-amount - fee)
            working_positions.pop(version_id, None)
        elif not position and signal.get("entry"):
            position_size = min(max(float(version.get("position_size") or 0.0), 0.0), 1.0)
            amount = working_cash * position_size
            if amount <= 0:
                actions.append({"type": "none", "strategy_version_id": version_id, "symbol": symbol, "reason": "可用现金不足"})
                continue
            effective_price = close * (1 + slippage_rate) if direction == "long" else close * (1 - slippage_rate)
            fee = amount * fee_rate
            shares = amount * (1 - fee_rate) / effective_price
            signed_shares = shares if direction == "long" else -shares
            actions.append({"type": "entry", "strategy_version_id": version_id, "symbol": symbol, "direction": direction, "date": trade_date, "price": effective_price, "shares": signed_shares, "amount": amount, "fee": fee, "reason": "入场条件触发"})
            working_cash += (-amount - fee) if direction == "long" else (amount - fee)
            working_positions[version_id] = {"symbol": symbol, "direction": direction, "shares": signed_shares, "entry_price": effective_price, "entry_date": trade_date}
        else:
            actions.append({"type": "none", "strategy_version_id": version_id, "symbol": symbol, "reason": "当前未触发调仓条件"})
    updated = app.state.store.record_paper_rebalance(portfolio_id, actions)
    return {"portfolio": await _decorate_portfolio_valuation(updated), "actions": actions}


@app.post("/api/paper-portfolios/{portfolio_id}/close")
async def close_paper_portfolio_positions(portfolio_id: str, request: PaperCloseRequest) -> dict[str, Any]:
    portfolio = app.state.store.get_paper_portfolio(portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail="模拟组合不存在")

    normalized_symbol = request.symbol.strip().upper().replace(".US", "")
    matching: list[tuple[str, dict[str, Any]]] = []
    for version_id, position in portfolio.get("positions", {}).items():
        position_symbol = str(position.get("symbol", "")).upper().replace(".US", "")
        if position_symbol == normalized_symbol:
            matching.append((str(version_id), position))
    if not matching:
        return {
            "portfolio": await _decorate_portfolio_valuation(portfolio),
            "actions": [{"type": "none", "symbol": normalized_symbol, "reason": "当前标的没有可平仓的持仓"}],
        }

    end = date.today()
    payload = await _call("get_market_data", {"codes": [_symbol(normalized_symbol)], "interval": "1D", "start_date": (end - timedelta(days=30)).isoformat(), "end_date": end.isoformat(), "max_rows": 0})
    bars = _normalize_bars(payload)
    if not bars:
        raise HTTPException(status_code=503, detail="无法获取当前标的最新收盘价，暂时不能手动平仓")

    latest = bars[-1]
    close = float(latest["close"])
    trade_date = latest.get("date") or end.isoformat()
    actions: list[dict[str, Any]] = []
    for version_id, position in matching:
        version = app.state.store.get_strategy_version(version_id) or {}
        direction = position.get("direction") or version.get("direction", "long")
        fee_rate = float(version.get("fee_rate") or 0.0)
        slippage_rate = float(version.get("slippage_rate") or 0.0)
        effective_price = close * (1 - slippage_rate) if direction == "long" else close * (1 + slippage_rate)
        shares = abs(float(position.get("shares") or 0.0))
        if shares <= 0:
            continue
        amount = shares * effective_price
        fee = amount * fee_rate
        actions.append({"type": "exit", "strategy_version_id": version_id, "symbol": normalized_symbol, "direction": direction, "date": trade_date, "price": effective_price, "shares": shares, "amount": amount, "fee": fee, "reason": "手动平仓"})

    if not actions:
        return {
            "portfolio": await _decorate_portfolio_valuation(portfolio),
            "actions": [{"type": "none", "symbol": normalized_symbol, "reason": "当前标的没有可平仓的持仓"}],
        }
    updated = app.state.store.record_paper_rebalance(portfolio_id, actions)
    return {"portfolio": await _decorate_portfolio_valuation(updated), "actions": actions}


@app.delete("/api/paper-portfolios/{portfolio_id}")
async def delete_paper_portfolio(portfolio_id: str) -> dict[str, Any]:
    if not app.state.store.delete_paper_portfolio(portfolio_id):
        raise HTTPException(status_code=404, detail="模拟组合不存在")
    return {"deleted": True, "id": portfolio_id}

@app.get("/api/paper-portfolios/{portfolio_id}/trades")
async def paper_portfolio_trades(portfolio_id: str) -> dict[str, Any]:
    portfolio = app.state.store.get_paper_portfolio(portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail="模拟组合不存在")
    records = []
    for index, trade in enumerate(portfolio.get("trades", [])):
        if trade.get("type") != "exit":
            continue
        version = app.state.store.get_strategy_version(str(trade.get("strategy_version_id", ""))) or {}
        thesis = None
        thesis_id = version.get("thesis_id")
        if thesis_id:
            thesis = next((item for item in app.state.store.list_theses("") if item.get("id") == thesis_id), None)
        entry = next((item for item in reversed(portfolio.get("trades", [])[:index]) if item.get("type") == "entry" and item.get("strategy_version_id") == trade.get("strategy_version_id")), None)
        pnl = ((trade.get("price", 0) - entry.get("price", 0)) * abs(trade.get("shares", 0)) if entry and trade.get("direction") == "long" else (entry.get("price", 0) - trade.get("price", 0)) * abs(trade.get("shares", 0)) if entry else None)
        records.append({"id": str(index), "portfolio_id": portfolio_id, "portfolio_name": portfolio["name"], "symbol": trade.get("symbol") or version.get("symbol"), "direction": trade.get("direction") or version.get("direction"), "entry_strategy": version.get("name", "未命名策略"), "entry_price": entry.get("price") if entry else None, "entry_time": entry.get("date") if entry else None, "exit_price": trade.get("price"), "exit_time": trade.get("date"), "exit_reason": trade.get("reason"), "exit_remark": trade.get("exit_remark", ""), "investment_thesis": thesis, "shares": trade.get("shares"), "pnl": pnl, "return_pct": pnl / (entry.get("amount") or 1) * 100 if entry and pnl is not None else None})
    return {"portfolio_id": portfolio_id, "portfolio_name": portfolio["name"], "trades": records}

@app.post("/api/paper-portfolios/{portfolio_id}/trades/{trade_id}/remark")
async def update_paper_trade_remark(portfolio_id: str, trade_id: str, request: PaperTradeRemarkRequest) -> dict[str, Any]:
    try:
        index = int(trade_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="交易记录编号无效")
    item = app.state.store.update_paper_trade_remark(portfolio_id, index, request.remark.strip())
    if item is None:
        raise HTTPException(status_code=404, detail="交易记录不存在")
    return {"trade": item}

@app.delete("/api/paper-portfolios/{portfolio_id}/trades/{trade_id}")
async def delete_paper_trade(portfolio_id: str, trade_id: str) -> dict[str, Any]:
    try:
        index = int(trade_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="交易记录编号无效")
    if not app.state.store.delete_paper_trade(portfolio_id, index):
        raise HTTPException(status_code=404, detail="交易记录不存在")
    return {"deleted": True, "id": trade_id}


@app.get("/api/information-desk")
async def information_desk(section: str = Query(...), symbol: str = "") -> dict[str, Any]:
    """Return a small, honest information feed for one desk section.

    The upstream MCP exposes stock news and web search, but it does not expose
    a private Discord timeline. The Serenity section is therefore scoped to
    the requested public X profile instead of pretending Discord is its source.
    """
    clean_symbol = symbol.strip().upper()
    cache = _load_information_cache()
    cache_entry = cache.get(section) if isinstance(cache.get(section), dict) else {}
    initialized = bool(cache_entry.get("initialized"))
    cached_items = cache_entry.get("items", []) if initialized else []
    if section == "semi-analysis" and cache_entry.get("cache_version") != 2:
        initialized, cached_items = False, []
    history_hint = "自上次更新以来" if initialized else "最近 7 天"
    if section == "美股新闻":
        query = f"美国股市 宏观经济 美联储 利率 通胀 就业 地缘政治 最新新闻 {history_hint}"
        if clean_symbol:
            query += f" 对 {clean_symbol} 的潜在影响"
        tool, arguments = "web_search", {"query": query, "max_results": 20}
    elif section == "polymarket":
        tool, arguments = "prediction_market", {"mode": "search", "query": "US equities macro geopolitics crypto", "status": "open", "limit": 25}
    else:
        queries = {
            "川普 truth": "site:x.com/TrumpDailyPosts Trump latest posts",
            "serenity": "site:x.com/aleabitoreddit aleabitoreddit latest posts",
            "semi-analysis": "semiconductor industry news analysis AI memory foundry equipment latest",
            "btc-盯盘日报": "Bitcoin BTC market daily report",
            "昨夜美股": "US stock market overnight recap S&P Nasdaq earnings",
            "美股大事历": "US economic calendar today tomorrow Federal Reserve earnings",
            "投行研报信号": "Bernstein Morgan Stanley JPMorgan Goldman Sachs equity research analyst report latest",
        }
        if section == "投行研报信号":
            query = (
                "site:morganstanley.com OR site:jpmorgan.com OR site:goldmansachs.com OR "
                "site:bernsteinresearch.com OR site:ubs.com OR site:barclays.com "
                "equity research analyst rating price target report latest"
            )
            tool, arguments = "web_search", {"query": query, "max_results": 30}
        else:
            tool, arguments = "web_search", {"query": queries.get(section, section), "max_results": 20 if section == "serenity" else 10}
    try:
        payload = await _call(tool, arguments)
    except HTTPException as exc:
        return {"section": section, "items": _sort_information_items(cached_items), "diagnostic": {"code": "source_error", "message": exc.detail}}
    if section == "polymarket":
        data = payload.get("data") if isinstance(payload, dict) else None
        data = data if isinstance(data, dict) else payload
        rows = data.get("events") or data.get("markets") or [] if isinstance(data, dict) else []
    else:
        rows = _rows(payload)
        if section == "serenity":
            rows = [
                row for row in rows
                if not any(marker in f"{_pick(row, 'title', 'headline', 'name') or ''} {_pick(row, 'summary', 'snippet', 'description', 'content') or ''} {_pick(row, 'url', 'link') or ''}".casefold()
                           for marker in ("javascript is not available", "enable javascript", "supported browsers", "with_replies", "posts and replies", "/replies"))
            ]
    items = []
    for row in rows:
        if section == "polymarket":
            outcomes = row.get("outcomes") or row.get("tokens") or []
            outcome_text = ""
            if isinstance(outcomes, list):
                parts = []
                for outcome in outcomes[:4]:
                    if isinstance(outcome, dict):
                        name = _pick(outcome, "name", "outcome", "title")
                        probability = _pick(outcome, "probability", "price", "prob")
                        parts.append(f"{name} {probability}" if name and probability is not None else str(name or ""))
                    elif outcome:
                        parts.append(str(outcome))
                outcome_text = "；".join(part for part in parts if part)
            summary = _pick(row, "summary", "description", "question") or "暂无摘要"
            if outcome_text:
                summary = f"{summary}｜主要结果：{outcome_text}"
            volume = _pick(row, "volume", "volume_24h", "liquidity")
            if volume is not None:
                summary = f"{summary}｜交易量/流动性：{volume}"
        else:
            summary = _pick(row, "summary", "snippet", "description", "content") or "暂无摘要"
        items.append({
            "title": _pick(row, "title", "name", "headline", "question") or "未命名信息",
            "summary": summary,
            "published_at": _extract_information_time(row, summary),
            "url": _pick(row, "url", "link", "source_url"),
            "source": _pick(row, "source", "publisher", "provider") or tool,
        })
        if section == "serenity":
            text = f"{items[-1]['title']} {items[-1]['summary']}".casefold()
            items[-1]["kind"] = "subscription" if any(marker in text for marker in ("subscriber", "subscription", "订阅")) else "regular"
        elif section == "川普 truth":
            text = f"{items[-1]['title']} {items[-1]['summary']}".casefold()
            items[-1]["kind"] = "repost" if any(marker in text for marker in ("repost", "reposting", "转发")) else "regular"
    merged = {f"{item.get('url') or item.get('title')}" : item for item in [*cached_items, *items]}
    merged_items = _sort_information_items(list(merged.values()))
    cache[section] = {"initialized": True, "cache_version": 2 if section == "semi-analysis" else cache_entry.get("cache_version", 1), "updated_at": datetime.now(timezone.utc).isoformat(), "items": merged_items}
    _save_information_cache(cache)
    return {"section": section, "items": merged_items, "diagnostic": None}

@app.get("/api/signals")
async def signals(symbol: str = Query(..., min_length=1)) -> list[dict[str, Any]]:
    versions = [version for strategy in app.state.store.list_strategies(symbol) for version in app.state.store.list_strategy_versions(strategy["id"])]
    if not versions:
        return []
    end = date.today()
    payload = await _call("get_market_data", {"codes": [_symbol(symbol)], "interval": "1D", "start_date": (end - timedelta(days=420)).isoformat(), "end_date": end.isoformat(), "max_rows": 0})
    bars = _normalize_bars(payload)
    if not bars:
        return [{"strategy_version_id": version["id"], "thesis_id": version.get("thesis_id"), "status": "无行情", "symbol": symbol.upper()} for version in versions]
    result = []
    for version in versions:
        try:
            signal = evaluate_signal(bars, version)
            signal.update({"strategy_version_id": version["id"], "thesis_id": version.get("thesis_id"), "strategy_name": version.get("name", "未命名策略"), "status": "已触发入场" if signal["entry"] else "已触发出场" if signal["exit"] else "观察中", "symbol": symbol.upper()})
            result.append(signal)
        except RuleValidationError as exc:
            result.append({"strategy_version_id": version["id"], "thesis_id": version.get("thesis_id"), "symbol": symbol.upper(), "status": "不可执行", "error": str(exc)})
    return result


@app.get("/{path:path}")
async def frontend(path: str):
    static_root = Path(__file__).resolve().parents[1] / "static"
    index = static_root / "index.html"
    if index.exists():
        return FileResponse(index)
    raise HTTPException(status_code=404, detail="前端尚未构建，请运行 pnpm build")

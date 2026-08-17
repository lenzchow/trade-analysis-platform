from __future__ import annotations

import json
import os
import re
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .analysis import derive_financial_metrics, normalize_finite, summarize_technical_evidence
from .indicators import calc_bollinger, calc_kdj, calc_macd, calc_ma, calc_rsi
from .mcp import McpGateway
from .models import FundamentalRequest, TechnicalInterpretationRequest
from .openai_service import OpenAIAnalysisService
from .patterns import detect_patterns

load_dotenv()

MCP_URL = os.getenv("VIBE_TRADING_MCP_URL", "http://127.0.0.1:8900/mcp")
app = FastAPI(title="US Equity Research Workbench", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.state.gateway = McpGateway(MCP_URL)
app.state.ai = OpenAIAnalysisService()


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
        except (TypeError, ValueError):
            continue
        bars.append(bar)
    return sorted(bars, key=lambda item: item["date"])


def _range_days(value: str) -> int:
    return {"1d": 1, "5d": 5, "1mo": 31, "3mo": 92, "6m": 183, "1y": 365, "3y": 1095, "5y": 1825}.get(value, 365)


def _bars_per_day(interval: str) -> float:
    return {"1m": 390, "5m": 78, "15m": 26, "30m": 13, "1h": 7, "1D": 252 / 365}.get(interval, 252 / 365)


def _warmup_days(interval: str) -> int:
    return {"1m": 5, "5m": 15, "15m": 30, "30m": 60, "1h": 120, "1D": 420}.get(interval, 420)


async def _call(tool: str, arguments: dict[str, Any]) -> Any:
    try:
        return await app.state.gateway.call(tool, arguments)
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
        "openai": {"configured": bool(app.state.ai.api_key), "model": app.state.ai.model},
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


def _asset_type_from_search(payload: Any) -> str:
    for item in _rows(payload):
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
            errors.append({"tool": "read_url", "form": form, "message": f"正文已返回（{diagnostic['text_length']} 个字符），但未识别到可用的业务/风险/经营讨论段落；检测到标题：{'、'.join(diagnostic['headings'][:6]) or '无'}"})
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
    parser = _VisibleTextParser()
    parser.feed(str(value or ""))
    return re.sub(r"\s+", " ", " ".join(parser.parts)).strip()


def _extract_sec_filing_sections(value: Any, limit: int = 9000) -> dict[str, str]:
    """Extract the narrative sections needed for a grounded future analysis."""
    text = _filing_text(value)
    markers = {
        "business": [r"\bITEM\s+1\s*\.?\s*[-—–:]?\s*BUSINESS\b", r"\bCOMPANY\s+OVERVIEW\b", r"\bOUR\s+BUSINESS\b", r"\bBUSINESS\s+OVERVIEW\b", r"\bSEGMENTS?\s+(?:INFORMATION|OVERVIEW)\b"],
        "risk_factors": [r"\bITEM\s+1A\s*\.?\s*[-—–:]?\s*RISK\s+FACTORS\b", r"\bKEY\s+RISKS?\b", r"\bRISK\s+MANAGEMENT\b"],
        "management_discussion": [r"\bITEM\s+7\s*\.?\s*[-—–:]?\s*MANAGEMENT(?:'|’)?S\s+DISCUSSION\s+AND\s+ANALYSIS\b", r"\bRESULTS\s+OF\s+OPERATIONS\b", r"\bLIQUIDITY\s+AND\s+CAPITAL\s+RESOURCES\b", r"\bOUTLOOK\b"],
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
    return {"text_length": len(text), "headings": headings, "preview": text[:320]}


@app.post("/api/assets/{symbol}/fundamentals")
async def fundamentals(symbol: str, request: FundamentalRequest | None = None) -> dict[str, Any]:
    requested_type = request.asset_type if request else None
    search_payload = await _call("search_symbol", {"query": symbol})
    asset_type = requested_type or _asset_type_from_search(search_payload)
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
        ai = await app.state.ai.interpret("etf", evidence)
        return normalize_finite({"symbol": symbol.upper().replace(".US", ""), "kind": "etf", "asset": asset, "ai": ai, "sources": sources + [{"provider": "Vibe-Trading MCP", "tool": "etf_holdings", "as_of": date.today().isoformat()}], "as_of": date.today().isoformat(), "missing_fields": missing, "ai_available": ai is not None})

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
    ai = await app.state.ai.interpret("stock", evidence)
    if disclosures["missing_sections"]:
        missing.extend(f"SEC {key}" for key in disclosures["missing_sections"])
    return normalize_finite({"symbol": symbol.upper().replace(".US", ""), "kind": "stock", "asset": {"metrics": metrics, "periods": periods, "raw": raw}, "ai": ai, "future_analysis": ai.get("future_analysis") if isinstance(ai, dict) else None, "disclosures": disclosures, "sources": sources + statement_sources + disclosures["sources"] + [{"provider": "Vibe-Trading MCP", "tool": "get_fundamentals", "as_of": date.today().isoformat()}], "as_of": date.today().isoformat(), "missing_fields": missing, "ai_available": ai is not None})


@app.post("/api/assets/{symbol}/technical-interpretation")
async def technical_interpretation(symbol: str, request: TechnicalInterpretationRequest) -> dict[str, Any]:
    evidence = {"symbol": symbol.upper(), "range": request.range, "interval": request.interval, "indicators": request.indicators, "patterns": request.patterns, "evidence": request.evidence}
    ai = await app.state.ai.interpret("technical", evidence)
    if ai is None:
        return {"available": False, "message": "AI 解读不可用；页面仍保留确定性指标。", "sections": {}}
    return {"available": True, "message": None, "sections": ai}


@app.get("/{path:path}")
async def frontend(path: str):
    static_root = Path(__file__).resolve().parents[1] / "static"
    index = static_root / "index.html"
    if index.exists():
        return FileResponse(index)
    raise HTTPException(status_code=404, detail="前端尚未构建，请运行 pnpm build")

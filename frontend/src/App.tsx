import { useEffect, useRef, useState } from "react";
import { BrowserRouter, Navigate, NavLink, Route, Routes, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { searchAssets } from "./lib/api";
import type { AssetRef } from "./lib/types";
import { FundamentalsPage } from "./pages/FundamentalsPage";
import { TechnicalPage } from "./pages/TechnicalPage";
import "./styles.css";

function sizeLabel(asset: AssetRef): string | null {
  const value = asset.asset_type === "etf" ? asset.aum : asset.market_cap;
  if (typeof value !== "number" || !Number.isFinite(value)) return null;
  const label = asset.asset_type === "etf" ? "规模" : "市值";
  return `${label} ${new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(value)}`;
}

function SearchBox() {
  const location = useLocation();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const symbol = params.get("symbol");
  const [query, setQuery] = useState(symbol ?? "");
  const [results, setResults] = useState<AssetRef[]>([]);
  const [open, setOpen] = useState(false);
  const [searching, setSearching] = useState(false);
  const requestId = useRef(0);
  useEffect(() => setQuery(symbol ?? ""), [symbol]);
  useEffect(() => {
    const value = query.trim();
    if (!value || value.toUpperCase() === symbol?.toUpperCase()) { requestId.current += 1; setResults([]); setSearching(false); return; }
    const currentRequest = ++requestId.current;
    setSearching(true);
    const timer = window.setTimeout(() => searchAssets(value).then((next) => { if (currentRequest === requestId.current) setResults(next); }).catch(() => { if (currentRequest === requestId.current) setResults([]); }).finally(() => { if (currentRequest === requestId.current) setSearching(false); }), 250);
    return () => window.clearTimeout(timer);
  }, [query, symbol]);
  const pick = (asset: AssetRef) => { setQuery(asset.symbol); setResults([]); setOpen(false); navigate({ pathname: location.pathname, search: `?symbol=${encodeURIComponent(asset.symbol)}` }); };
  const canSearch = query.trim().length > 0 && query.trim().toUpperCase() !== symbol?.toUpperCase();
  return <div className="search-wrap"><div className="search-box"><span className="search-icon">⌕</span><input value={query} onFocus={() => setOpen(true)} onChange={(event) => { setQuery(event.target.value); setOpen(true); }} placeholder="搜索公司名称或股票代码，例如 AAPL" aria-label="搜索美股公司名称或股票代码" aria-expanded={open && canSearch} autoComplete="off" /><kbd>⌘ K</kbd></div><div className="search-hint">请输入公司名称或股票代码，从结果中选择美股股票或 ETF</div>{open && canSearch && <div className="search-results" role="listbox">{searching ? <div className="search-empty">正在搜索…</div> : results.length > 0 ? results.map((asset) => <button key={asset.symbol} onMouseDown={() => pick(asset)}><strong>{asset.symbol}</strong><span>{asset.name}</span><em>{asset.asset_type === "etf" ? "ETF" : "股票"}{sizeLabel(asset) && <> · {sizeLabel(asset)}</>}</em></button>) : <div className="search-empty">没有找到匹配的美股股票或 ETF</div>}</div>}</div>;
}

function Shell() {
  const [params] = useSearchParams();
  const symbol = params.get("symbol");
  return <><header className="app-header"><div className="header-row search-row"><div className="brand"><span className="brand-mark">V</span><span><strong>Vibe Research</strong><small>美股研究工作台</small></span></div><SearchBox /><div className="header-status"><span className="pulse" />本地模式</div></div><div className="header-row nav-row"><nav><NavLink to={symbol ? `/fundamentals?symbol=${encodeURIComponent(symbol)}` : "/fundamentals"} className={({ isActive }) => isActive ? "active" : ""}>基本面分析</NavLink><NavLink to={symbol ? `/technical?symbol=${encodeURIComponent(symbol)}` : "/technical"} className={({ isActive }) => isActive ? "active" : ""}>技术面分析</NavLink></nav><span className="nav-caption">数据来自只读 Vibe-Trading MCP · AI 不提供交易建议</span></div></header><Routes><Route path="/fundamentals" element={<FundamentalsPage symbol={symbol} />} /><Route path="/technical" element={<TechnicalPage symbol={symbol} />}></Route><Route path="*" element={<Navigate to="/fundamentals" replace />} /></Routes></>;
}

export default function App() { return <BrowserRouter><Shell /></BrowserRouter>; }

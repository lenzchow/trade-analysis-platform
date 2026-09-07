import { useEffect, useRef, useState } from "react";
import { BrowserRouter, Navigate, NavLink, Route, Routes, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { searchAssets } from "./lib/api";
import type { AssetRef } from "./lib/types";
import { FundamentalsPage } from "./pages/FundamentalsPage";
import { TechnicalPage } from "./pages/TechnicalPage";
import { StrategyPage } from "./pages/StrategyPage";
import { BacktestPage } from "./pages/BacktestPage";
import { PortfolioPage } from "./pages/PortfolioPage";
import { TradeRecordsPage } from "./pages/TradeRecordsPage";
import { InformationDeskPage } from "./pages/InformationDeskPage";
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
  const searchRef = useRef<HTMLDivElement>(null);
  const searchTimer = useRef<number | null>(null);
  useEffect(() => setQuery(symbol ?? ""), [symbol]);
  useEffect(() => {
    const handlePointerDown = (event: PointerEvent) => {
      const target = event.target;
      if (!(target instanceof Element) || !target.closest(".search-box, .search-results")) setOpen(false);
    };
    document.addEventListener("pointerdown", handlePointerDown);
    return () => document.removeEventListener("pointerdown", handlePointerDown);
  }, []);
  useEffect(() => {
    const value = query.trim();
    if (searchTimer.current !== null) window.clearTimeout(searchTimer.current);
    if (!value || value.toUpperCase() === symbol?.toUpperCase()) { requestId.current += 1; setResults([]); setSearching(false); return; }
    const currentRequest = ++requestId.current;
    setSearching(true);
    searchTimer.current = window.setTimeout(() => searchAssets(value).then((next) => { if (currentRequest === requestId.current) setResults(next); }).catch(() => { if (currentRequest === requestId.current) setResults([]); }).finally(() => { if (currentRequest === requestId.current) setSearching(false); }), 250);
    return () => { if (searchTimer.current !== null) window.clearTimeout(searchTimer.current); };
  }, [query, symbol]);
  const pick = (asset: AssetRef) => { setQuery(asset.symbol); setResults([]); setOpen(false); navigate({ pathname: location.pathname, search: `?symbol=${encodeURIComponent(asset.symbol)}` }); };
  const submitSearch = () => {
    const value = query.trim();
    if (!value) { setResults([]); setOpen(false); return; }
    if (searchTimer.current !== null) window.clearTimeout(searchTimer.current);
    if (value.toUpperCase() === symbol?.toUpperCase()) { setOpen(false); return; }
    const currentRequest = ++requestId.current;
    setOpen(true);
    setSearching(true);
    searchAssets(value).then((next) => { if (currentRequest === requestId.current) setResults(next); }).catch(() => { if (currentRequest === requestId.current) setResults([]); }).finally(() => { if (currentRequest === requestId.current) setSearching(false); });
  };
  const canSearch = query.trim().length > 0 && query.trim().toUpperCase() !== symbol?.toUpperCase();
  return <div ref={searchRef} className="search-wrap"><div className="search-box"><span className="search-icon">⌕</span><input value={query} onFocus={() => setOpen(true)} onChange={(event) => { setQuery(event.target.value); setOpen(true); }} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); submitSearch(); } }} placeholder="搜索公司名称或股票代码，例如 AAPL" aria-label="搜索美股公司名称或股票代码" aria-expanded={open && canSearch} autoComplete="off" /><button type="button" className="search-submit" onClick={submitSearch}>搜索</button><kbd>⌘ K</kbd></div><div className="search-hint">请输入公司名称或股票代码，从结果中选择美股股票或 ETF</div>{open && canSearch && <div className="search-results" role="listbox">{searching ? <div className="search-empty">正在搜索…</div> : results.length > 0 ? results.map((asset) => <button key={asset.symbol} onMouseDown={() => pick(asset)}><strong>{asset.symbol}</strong><span>{asset.name}</span><em>{asset.asset_type === "etf" ? "ETF" : "股票"}{sizeLabel(asset) && <> · {sizeLabel(asset)}</>}</em></button>) : <div className="search-empty">没有找到匹配的美股股票或 ETF</div>}</div>}</div>;
}

function Shell() {
  const [params] = useSearchParams();
  const symbol = params.get("symbol");
  const link = (path: string) => symbol ? `${path}?symbol=${encodeURIComponent(symbol)}` : path;
  return <><header className="app-header"><div className="header-row search-row"><div className="brand"><span className="brand-mark">V</span><span><strong>Vibe Research</strong><small>美股研究工作台</small></span></div><SearchBox /><div className="header-status"><span className="pulse" />本地模式</div></div><div className="header-row nav-row"><nav><NavLink to={link("/fundamentals")} className={({ isActive }) => isActive ? "active" : ""}>公司研究</NavLink><NavLink to={link("/technical")} className={({ isActive }) => isActive ? "active" : ""}>技术分析</NavLink><NavLink to={link("/information")} className={({ isActive }) => isActive ? "active" : ""}>信息台</NavLink><NavLink to={link("/strategy")} className={({ isActive }) => isActive ? "active" : ""}>策略实验室</NavLink><NavLink to={link("/backtest")} className={({ isActive }) => isActive ? "active" : ""}>回测与风险</NavLink><NavLink to={link("/portfolio")} className={({ isActive }) => isActive ? "active" : ""}>组合与信号</NavLink><NavLink to={link("/trades")} className={({ isActive }) => isActive ? "active" : ""}>交易记录</NavLink></nav><span className="nav-caption">数据来自只读 Vibe-Trading MCP · AI 不提供交易建议</span></div></header><Routes><Route path="/fundamentals" element={<FundamentalsPage symbol={symbol} />} /><Route path="/technical" element={<TechnicalPage symbol={symbol} />} /><Route path="/strategy" element={<StrategyPage symbol={symbol} />} /><Route path="/backtest" element={<BacktestPage symbol={symbol} />} /><Route path="/portfolio" element={<PortfolioPage symbol={symbol} />} /><Route path="/trades" element={<TradeRecordsPage symbol={symbol} />} /><Route path="/information" element={<InformationDeskPage symbol={symbol} />} /><Route path="*" element={<Navigate to="/fundamentals" replace />} /></Routes></>;
}

export default function App() { return <BrowserRouter><Shell /></BrowserRouter>; }

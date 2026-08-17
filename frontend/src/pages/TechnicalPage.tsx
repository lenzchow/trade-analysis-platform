import { useEffect, useMemo, useState } from "react";
import { fetchTechnical, fetchTechnicalInterpretation } from "../lib/api";
import type { AiInterpretation, TechnicalSnapshot } from "../lib/types";
import { TechnicalChart } from "../components/TechnicalChart";
import { EmptyState, ErrorBox } from "./FundamentalsPage";

const intervals = [
  { value: "1D", label: "日K", ranges: [["6m", "6个月"], ["1y", "1年"], ["3y", "3年"], ["5y", "5年"]] },
  { value: "1m", label: "1分", ranges: [["1d", "1日"], ["5d", "5日"]] },
  { value: "5m", label: "5分", ranges: [["1d", "1日"], ["5d", "5日"], ["1mo", "1个月"]] },
  { value: "15m", label: "15分", ranges: [["1d", "1日"], ["5d", "5日"], ["1mo", "1个月"]] },
  { value: "30m", label: "30分", ranges: [["5d", "5日"], ["1mo", "1个月",]] },
  { value: "1h", label: "1小时", ranges: [["5d", "5日"], ["1mo", "1个月"], ["3mo", "3个月"]] },
];
const overlayOptions = [["ma5", "MA5"], ["ma10", "MA10"], ["ma15", "MA15"], ["ma30", "MA30"], ["ma50", "MA50"], ["ma100", "MA100"], ["ma200", "MA200"], ["bollinger", "布林带"]];
const paneOptions = [["volume", "成交量"], ["macd", "MACD"], ["kdj", "KDJ"], ["rsi", "RSI"]];
const patterns = [["doji", "十字星"], ["dragonfly_doji", "蜻蜓十字"], ["gravestone_doji", "墓碑十字"], ["hammer", "锤头"], ["inverted_hammer", "倒锤头"], ["hanging_man", "上吊线"], ["shooting_star", "流星线"], ["bullish_engulfing", "看涨吞没"], ["bearish_engulfing", "看跌吞没"], ["morning_star", "启明星"], ["evening_star", "黄昏星"], ["piercing_line", "刺透形态"], ["dark_cloud_cover", "乌云盖顶"], ["three_white_soldiers", "三白兵"], ["three_black_crows", "三黑鸦"]];

function Interpretation({ result }: { result: AiInterpretation | null }) {
  if (!result) return <p className="muted">调整指标后，停止操作 1 秒会生成解读。</p>;
  if (!result.available) return <div className="ai-unavailable">{result.message}</div>;
  const sections: Array<[string, string]> = [["summary", "摘要"], ["trends", "趋势与动量"], ["strengths", "支持信号"], ["risks", "风险与矛盾信号"], ["limitations", "局限"]];
  return <div className="ai-sections">{sections.map(([key, title]) => { const value = result.sections[key]; if (!value) return null; return <section key={key}><h3>{title}</h3>{Array.isArray(value) ? <ul>{value.map((item) => <li key={String(item)}>{String(item)}</li>)}</ul> : <p>{String(value)}</p>}</section>; })}{Array.isArray(result.sections.evidence_refs) && result.sections.evidence_refs.length > 0 && <section><h3>证据引用</h3><p>{result.sections.evidence_refs.map(String).join(" · ")}</p></section>}</div>;
}

function formatPrice(value: number | undefined) { return value === undefined ? "—" : value.toFixed(2); }

export function TechnicalPage({ symbol }: { symbol: string | null }) {
  const [interval, setInterval] = useState("1D");
  const [range, setRange] = useState("1y");
  const [snapshot, setSnapshot] = useState<TechnicalSnapshot | null>(null);
  const [overlays, setOverlays] = useState(["ma5", "ma50", "ma200"]);
  const [panes, setPanes] = useState(["volume"]);
  const [selectedPatterns, setSelectedPatterns] = useState<string[]>([]);
  const [interpretation, setInterpretation] = useState<AiInterpretation | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resetToken, setResetToken] = useState(0);
  const activeInterval = intervals.find((item) => item.value === interval) ?? intervals[0];
  const selectionKey = useMemo(() => JSON.stringify({ symbol, interval, range, overlays: [...overlays].sort(), panes: [...panes].sort(), patterns: [...selectedPatterns].sort() }), [symbol, interval, range, overlays, panes, selectedPatterns]);
  const lastBar = snapshot?.bars.at(-1);
  const previousBar = snapshot?.bars.at(-2);
  const change = lastBar && previousBar ? lastBar.close - previousBar.close : undefined;
  const changePct = change !== undefined && previousBar?.close ? change / previousBar.close : undefined;

  useEffect(() => {
    if (!symbol) return;
    let cancelled = false;
    setSnapshot(null); setLoading(true); setError(null); setInterpretation(null);
    fetchTechnical(symbol, range, interval).then((next) => { if (!cancelled) setSnapshot(next); }).catch((cause) => { if (!cancelled) setError(cause instanceof Error ? cause.message : "请求失败"); }).finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [symbol, range, interval]);

  useEffect(() => {
    if (!symbol || !snapshot) return;
    const cacheKey = `technical-ai:${selectionKey}`;
    const cached = sessionStorage.getItem(cacheKey);
    if (cached) { setInterpretation(JSON.parse(cached)); return; }
    let cancelled = false;
    const timer = window.setTimeout(() => {
      fetchTechnicalInterpretation(symbol, { range, interval, indicators: [...overlays, ...panes], patterns: selectedPatterns, evidence: snapshot.evidence }).then((next) => { if (!cancelled) { setInterpretation(next); sessionStorage.setItem(cacheKey, JSON.stringify(next)); } }).catch(() => { if (!cancelled) setInterpretation({ available: false, message: "AI 解读不可用；确定性指标仍可查看。", sections: {} }); });
    }, 1000);
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [selectionKey, snapshot, symbol, range, interval, overlays, panes, selectedPatterns]);

  if (!symbol) return <EmptyState title="先搜索一个标的" body="选择股票或 ETF 后查看价格、成交量和技术指标。" />;
  const toggle = (current: string[], value: string, setter: (next: string[]) => void) => setter(current.includes(value) ? current.filter((item) => item !== value) : [...current, value]);
  const chooseInterval = (value: string) => {
    const next = intervals.find((item) => item.value === value) ?? intervals[0];
    setInterval(value);
    if (!next.ranges.some(([item]) => item === range)) setRange(next.ranges[0][0]);
  };

  return <main className="page-shell technical-shell">
    <div className="page-heading technical-heading"><div><p className="eyebrow">TECHNICAL / 技术面</p><h1>{symbol} <span>{interval === "1D" ? "日线研究" : `${activeInterval.label}行情`}</span></h1><p className="muted">十字光标查看具体价格与涨跌幅 · 指标仅用于描述趋势，不构成交易指令</p></div><div className="quote-strip"><strong>{formatPrice(lastBar?.close)}</strong><span className={change !== undefined && change >= 0 ? "up" : "down"}>{change === undefined ? "—" : `${change >= 0 ? "+" : ""}${change.toFixed(2)} (${(changePct! * 100).toFixed(2)}%)`}</span></div></div>
    {error && <ErrorBox message={error} onRetry={() => { setResetToken((value) => value + 1); setRange(range); }} />}
    {loading && <div className="loading-line">正在抓取 {activeInterval.label} · {range} 行情与指标预热数据…</div>}
    {snapshot && <>
      <section className="market-card">
        <div className="market-toolbar"><div className="interval-tabs" role="tablist" aria-label="行情周期">{intervals.map((item) => <button key={item.value} className={interval === item.value ? "active" : ""} onClick={() => chooseInterval(item.value)}>{item.label}</button>)}</div><div className="chart-actions"><span className="source-chip">{snapshot.bars.length} 根 · 截止 {snapshot.source.as_of}</span><button onClick={() => setResetToken((value) => value + 1)}>重置缩放</button></div></div>
        <div className="range-toolbar"><div className="range-tabs" role="tablist" aria-label="行情范围">{activeInterval.ranges.map(([value, label]) => <button key={value} className={range === value ? "active" : ""} onClick={() => setRange(value)}>{label}</button>)}</div><span className="toolbar-hint">普通滚轮滚动页面 · Ctrl/⌘+滚轮缩放 · 拖拽平移 · 双击恢复</span></div>
        <TechnicalChart snapshot={snapshot} overlays={overlays} panes={panes} selectedPatterns={selectedPatterns} resetToken={resetToken} />
      </section>
      <section className="indicator-dock">
        <div className="dock-group"><strong>主图</strong>{overlayOptions.map(([value, label]) => <label key={value} className="toggle-chip"><input type="checkbox" checked={overlays.includes(value)} onChange={() => toggle(overlays, value, setOverlays)} />{label}</label>)}</div>
        <div className="dock-group"><strong>子图</strong>{paneOptions.map(([value, label]) => <label key={value} className="toggle-chip"><input type="checkbox" checked={panes.includes(value)} onChange={() => toggle(panes, value, setPanes)} />{label}</label>)}</div>
        <details className="pattern-dock"><summary>形态标注 <span>{selectedPatterns.length ? `已选 ${selectedPatterns.length}` : "未选择"}</span></summary><div className="pattern-grid">{patterns.map(([value, label]) => <label key={value} className="toggle-chip"><input type="checkbox" checked={selectedPatterns.includes(value)} onChange={() => toggle(selectedPatterns, value, setSelectedPatterns)} />{label}</label>)}</div></details>
      </section>
      <section className="ai-card technical-ai"><div className="card-heading"><h2>AI 技术解读</h2><span className="muted">周期或指标停止变化 1 秒后生成</span></div><Interpretation result={interpretation} /></section>
    </>}
  </main>;
}

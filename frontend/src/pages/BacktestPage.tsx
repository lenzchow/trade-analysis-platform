import { useEffect, useRef, useState } from "react";
import { createBacktest, getBacktest, getJob, listStrategies, listStrategyVersions } from "../lib/platformApi";
import type { BacktestResult, Job, Strategy, StrategyVersion } from "../lib/types";
import { EmptyState } from "./FundamentalsPage";
import { flattenStrategyVersions, getDropdownMenuLayout, sortTradesByEntryDateDesc, toggleSelectAll } from "../lib/platformPresentation";

function displayValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "空";
  return String(value);
}

function ruleSummary(rules: StrategyVersion["entry"]): string {
  return rules?.length ? rules.map((rule) => `${displayValue(rule.indicator)} ${displayValue(rule.operator)} ${displayValue(rule.value)}`).join("；") : "空";
}

function SelectedStrategyPreview({ versions, selectedIds }: { versions: StrategyVersion[]; selectedIds: string[] }) {
  const selected = versions.filter((version) => selectedIds.includes(version.id));
  if (!selected.length) return null;
  return <div className="selected-strategy-preview">
    <div className="selected-strategy-preview-heading"><h3>已选策略规则</h3><span className="field-hint">回测将按以下已确认版本分别计算</span></div>
    {selected.map((version) => <article className="selected-strategy-card" key={version.id}>
      <header><strong>{displayValue(version.name)} · v{displayValue(version.version)}</strong><span>{version.direction === "short" ? "做空" : "做多"}</span></header>
      <div className="selected-strategy-grid">
        <div className="selected-strategy-field"><span>方向</span><strong>{version.direction === "short" ? "做空：下跌获利" : "做多：上涨获利"}</strong></div>
        <div className="selected-strategy-field"><span>仓位比例</span><strong>{displayValue(version.position_size)}</strong></div>
        <div className="selected-strategy-field"><span>关联投资假设卡</span><strong>{displayValue(version.thesis_id)}</strong></div>
        <div className="selected-strategy-field selected-strategy-rule"><span>入场条件（{version.entry_logic === "any" ? "任一满足" : "全部满足"}）</span><strong>{ruleSummary(version.entry)}</strong></div>
        <div className="selected-strategy-field selected-strategy-rule"><span>出场条件（{version.exit_logic === "any" ? "任一满足" : "全部满足"}）</span><strong>{ruleSummary(version.exit)}</strong></div>
        <div className="selected-strategy-field"><span>止盈（%）</span><strong>{displayValue(version.take_profit_pct)}</strong></div>
        <div className="selected-strategy-field"><span>止损（%）</span><strong>{displayValue(version.stop_loss_pct)}</strong></div>
        <div className="selected-strategy-field"><span>最大持有天数</span><strong>{displayValue(version.max_holding_days)}</strong></div>
        <div className="selected-strategy-field"><span>手续费率</span><strong>{displayValue(version.fee_rate)}</strong></div>
        <div className="selected-strategy-field"><span>滑点率</span><strong>{displayValue(version.slippage_rate)}</strong></div>
      </div>
    </article>)}
  </div>;
}

function ResultCard({ result }: { result: BacktestResult }) {
  return <><section className="evidence-card"><div className="card-heading"><h2>风险与收益</h2><span className="muted">{String(result.manifest.direction === "short" ? "做空" : "做多")} · 引擎 {String(result.manifest.engine_version)}</span></div><div className="metric-grid">{[["累计收益", result.metrics.total_return], ["年化收益", result.metrics.annualized_return], ["最大回撤", result.metrics.max_drawdown], ["波动率", result.metrics.volatility], ["夏普", result.metrics.sharpe], ["交易次数", result.metrics.trade_count], ["胜率", result.metrics.win_rate], ["平均持有天数", result.metrics.avg_holding_days]].map(([label, value]) => <div className="metric" key={String(label)}><span>{label}</span><strong>{typeof value === "number" && Math.abs(value) < 1 ? `${(value * 100).toFixed(2)}%` : value == null ? "—" : Number(value).toFixed(2)}</strong></div>)}</div></section><section className="evidence-card"><div className="card-heading"><h2>交易记录</h2><span className="muted">共 {result.trades.length} 笔 · 入场时间倒序</span></div><div className="period-table backtest-trades"><div className="period-row period-head"><span>入场</span><span>出场</span><span>盈亏</span><span>收益率</span><span>持有天数</span><span>出场原因</span></div>{sortTradesByEntryDateDesc(result.trades).map((trade, index) => <div className="period-row" key={`${String(trade.entry_date)}-${index}`}><span>{String(trade.entry_date)}</span><span>{String(trade.exit_date)}</span><span>{Number(trade.pnl).toFixed(2)}</span><span>{(Number(trade.return) * 100).toFixed(2)}%</span><span>{String(trade.holding_days)}</span><span>{String(trade.exit_reason ?? "—")}</span></div>)}</div></section></>;
}

export function BacktestPage({ symbol }: { symbol: string | null }) {
  const [strategies, setStrategies] = useState<Strategy[]>([]);
  const [versions, setVersions] = useState<StrategyVersion[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [capital, setCapital] = useState("100000");
  const [job, setJob] = useState<Job | null>(null);
  const [results, setResults] = useState<BacktestResult[]>([]);
  const [error, setError] = useState<string | null>(null);
  const strategyDropdownRef = useRef<HTMLDetailsElement>(null);
  const [menuPlacement, setMenuPlacement] = useState<"up" | "down">("down");
  const [menuMaxHeight, setMenuMaxHeight] = useState(240);
  useEffect(() => {
    let cancelled = false;
    if (!symbol) return () => { cancelled = true; };
    setVersions([]); setSelectedIds([]); setResults([]); setError(null);
    listStrategies(symbol).then(async (items) => {
      const groups = await Promise.all(items.map(async (strategy) => ({ strategyId: strategy.id, versions: await listStrategyVersions(strategy.id) })));
      if (cancelled) return;
      const all = flattenStrategyVersions(groups);
      setStrategies(items); setVersions(all); setSelectedIds([]);
    }).catch((cause) => { if (!cancelled) setError(cause instanceof Error ? cause.message : "读取策略失败"); });
    return () => { cancelled = true; };
  }, [symbol]);
  useEffect(() => {
    const closeOnOutsideClick = (event: MouseEvent) => {
      const dropdown = strategyDropdownRef.current;
      if (dropdown?.open && event.target instanceof Node && !dropdown.contains(event.target)) dropdown.open = false;
    };
    document.addEventListener("click", closeOnOutsideClick);
    return () => document.removeEventListener("click", closeOnOutsideClick);
  }, []);
  const updateMenuLayout = () => {
    const dropdown = strategyDropdownRef.current;
    if (!dropdown?.open) return;
    const menu = dropdown.querySelector<HTMLElement>(".backtest-strategy-menu");
    const layout = getDropdownMenuLayout(dropdown.getBoundingClientRect(), window.innerHeight, menu?.scrollHeight || 240);
    setMenuPlacement(layout.placement);
    setMenuMaxHeight(layout.maxHeight);
  };
  useEffect(() => {
    const updateOnViewportChange = () => updateMenuLayout();
    window.addEventListener("resize", updateOnViewportChange);
    window.addEventListener("scroll", updateOnViewportChange, true);
    return () => {
      window.removeEventListener("resize", updateOnViewportChange);
      window.removeEventListener("scroll", updateOnViewportChange, true);
    };
  }, []);
  if (!symbol) return <EmptyState title="先搜索一个标的" body="回测需要选择已确认的单标的策略版本。" />;
  const poll = async (jobId: string) => {
    while (true) {
      const next = await getJob(jobId); setJob(next);
      if (next.status === "completed" && next.result?.backtest_id) return getBacktest(next.result.backtest_id);
      if (next.status === "failed") throw new Error(next.error ?? "回测失败");
      await new Promise((resolve) => window.setTimeout(resolve, 500));
    }
  };
  const run = async () => {
    if (!selectedIds.length) return;
    setError(null); setResults([]); setJob({ id: "batch", kind: "backtest", status: "running", progress: 0 });
    try {
      const completed = await Promise.all(selectedIds.map(async (strategyVersionId) => poll((await createBacktest({ strategy_version_id: strategyVersionId, initial_capital: Number(capital) })).job_id)));
      setResults(completed); setJob({ id: "batch", kind: "backtest", status: "completed", progress: 100 });
    } catch (cause) { setError(cause instanceof Error ? cause.message : "回测失败"); setJob(null); }
  };
  const selectedSummary = selectedIds.length ? versions.filter((version) => selectedIds.includes(version.id)).map((version) => version.name ?? "未命名").join("、") : "请选择策略版本";
  const allSelected = versions.length > 0 && selectedIds.length === versions.length;
  return <main className="page-shell platform-page"><div className="page-heading"><div><p className="eyebrow">BACKTEST / 回测与风险</p><h1>{symbol} <span>单标的验证</span></h1><p className="muted">可同时选择多个已确认策略版本分别回测；程序计算收益和风险，AI 只解释结果。</p></div></div><section className="evidence-card"><div className="card-heading"><h2>运行回测</h2><span className="source-chip">{selectedIds.length} 个策略已选</span></div><div className="backtest-select-label"><span>策略版本</span><details className={`backtest-strategy-dropdown ${menuPlacement === "up" ? "dropdown-up" : ""}`} ref={strategyDropdownRef} onToggle={() => { if (strategyDropdownRef.current?.open) window.requestAnimationFrame(updateMenuLayout); else { setMenuPlacement("down"); setMenuMaxHeight(240); } }}><summary className="backtest-strategy-summary"><span>{selectedSummary}</span><span className="backtest-strategy-chevron" aria-hidden="true">⌄</span></summary><div className="backtest-strategy-menu" style={{ maxHeight: `${menuMaxHeight}px` }}>{versions.length ? <><label className="backtest-strategy-option backtest-select-all"><input type="checkbox" checked={allSelected} onChange={(event) => setSelectedIds(toggleSelectAll(versions.map((version) => version.id), event.target.checked))} /><strong>全选</strong></label>{versions.map((version) => <label className="backtest-strategy-option" key={version.id}><input type="checkbox" checked={selectedIds.includes(version.id)} onChange={(event) => setSelectedIds((current) => event.target.checked ? [...current, version.id] : current.filter((id) => id !== version.id))} /><span>{version.name ?? "未命名"} · v{version.version} · {version.direction === "short" ? "做空" : "做多"} · 仓位 {Number.isFinite(Number(version.position_size)) ? `${(Number(version.position_size) * 100).toFixed(0)}%` : "空"}</span></label>)}</> : <span className="field-hint">暂无已确认版本</span>}</div></details><span className="field-hint">点击下拉框后勾选一个或多个策略；“全选”可一次选中或取消全部策略。</span></div><SelectedStrategyPreview versions={versions} selectedIds={selectedIds} /><label className="capital-field">初始资金<input type="number" value={capital} onChange={(event) => setCapital(event.target.value)} /></label><button className="primary-button" disabled={!selectedIds.length || job?.status === "running"} onClick={run}>{job?.status === "running" ? "回测中…" : "开始回测"}</button>{error && <div className="error-box"><span>{error}</span></div>}</section>{results.map((result) => <div key={result.id}><div className="backtest-result-label">{versions.find((version) => version.id === result.strategy_version_id)?.name ?? "策略"} · v{versions.find((version) => version.id === result.strategy_version_id)?.version ?? "?"}</div><ResultCard result={result} /></div>)}</main>;
}

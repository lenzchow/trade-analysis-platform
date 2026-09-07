import { useEffect, useRef, useState } from "react";
import { bindPaperPortfolioStrategies, closePaperPortfolioPosition, createPaperPortfolio, deletePaperPortfolio, listPaperPortfolios, listSignals, listStrategies, listStrategyVersions, listTheses, rebalancePaperPortfolio } from "../lib/platformApi";
import type { PaperPortfolio, PaperRebalanceAction, Signal, StrategyVersion, ThesisVersion } from "../lib/types";
import { EmptyState } from "./FundamentalsPage";
import { getDropdownMenuLayout, getPortfolioExposure, getStrategySelectionExposure, strategySelectionSummary, toggleSelectAll } from "../lib/platformPresentation";

function ThesisModal({ thesis, onClose }: { thesis: ThesisVersion; onClose: () => void }) {
  useEffect(() => {
    const closeOnEscape = (event: KeyboardEvent) => { if (event.key === "Escape") onClose(); };
    document.addEventListener("keydown", closeOnEscape);
    return () => document.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);

  return <div className="thesis-modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
    <div className="thesis-modal" role="dialog" aria-modal="true" aria-labelledby="thesis-modal-title">
      <button type="button" className="modal-close-icon" aria-label="关闭" onClick={onClose}>×</button>
      <h2 id="thesis-modal-title">关联投资假设卡 · v{thesis.version}</h2>
      <p className="muted">{thesis.symbol} · 创建于 {new Date(thesis.created_at).toLocaleString()}</p>
      <div className="thesis-modal-grid">
        <div><strong>核心逻辑</strong><p>{thesis.core_logic || "空"}</p></div>
        <div><strong>投资周期</strong><p>{thesis.horizon || "空"}</p></div>
        <div><strong>催化剂</strong><p>{thesis.catalysts?.length ? thesis.catalysts.join("、") : "空"}</p></div>
        <div><strong>领先指标</strong><p>{thesis.leading_indicators?.length ? thesis.leading_indicators.join("、") : "空"}</p></div>
        <div><strong>主要风险</strong><p>{thesis.risks?.length ? thesis.risks.join("、") : "空"}</p></div>
        <div><strong>证伪条件</strong><p>{thesis.falsification_conditions?.length ? thesis.falsification_conditions.join("、") : "空"}</p></div>
        <div className="thesis-modal-wide"><strong>证据来源</strong><p>{thesis.evidence_refs?.length ? thesis.evidence_refs.join("、") : "空"}</p></div>
      </div>
      <button type="button" className="primary-button modal-close-button" onClick={onClose}>关闭</button>
    </div>
  </div>;
}

function StrategyMultiSelect({ options, value, onChange }: { options: StrategyVersion[]; value: string[]; onChange: (ids: string[]) => void }) {
  const dropdownRef = useRef<HTMLDetailsElement>(null);
  const [menuPlacement, setMenuPlacement] = useState<"up" | "down">("down");
  const [menuMaxHeight, setMenuMaxHeight] = useState(240);
  const optionIds = options.map((version) => version.id);
  const allSelected = optionIds.length > 0 && optionIds.every((id) => value.includes(id));
  const selectionExposure = getStrategySelectionExposure(options, value);
  const selectedRatioLabel = `${(selectionExposure.totalPositionRatio * 100).toFixed(1)}%`;

  const updateMenuLayout = () => {
    const dropdown = dropdownRef.current;
    if (!dropdown?.open) return;
    const menu = dropdown.querySelector<HTMLElement>(".backtest-strategy-menu");
    const layout = getDropdownMenuLayout(dropdown.getBoundingClientRect(), window.innerHeight, menu?.scrollHeight || 240);
    setMenuPlacement(layout.placement);
    setMenuMaxHeight(layout.maxHeight);
  };

  useEffect(() => {
    const closeOnOutsideClick = (event: MouseEvent) => {
      const dropdown = dropdownRef.current;
      if (dropdown?.open && event.target instanceof Node && !dropdown.contains(event.target)) dropdown.open = false;
    };
    document.addEventListener("click", closeOnOutsideClick);
    const updateOnViewportChange = () => updateMenuLayout();
    window.addEventListener("resize", updateOnViewportChange);
    window.addEventListener("scroll", updateOnViewportChange, true);
    return () => {
      document.removeEventListener("click", closeOnOutsideClick);
      window.removeEventListener("resize", updateOnViewportChange);
      window.removeEventListener("scroll", updateOnViewportChange, true);
    };
  }, []);

  return <details className={`backtest-strategy-dropdown ${menuPlacement === "up" ? "dropdown-up" : ""}`} ref={dropdownRef} onToggle={() => { if (dropdownRef.current?.open) window.requestAnimationFrame(updateMenuLayout); else { setMenuPlacement("down"); setMenuMaxHeight(240); } }}>
    <summary className="backtest-strategy-summary"><span>{strategySelectionSummary(options, value)}</span><span className="backtest-strategy-chevron" aria-hidden="true">⌄</span></summary>
    <div className="backtest-strategy-menu" style={{ maxHeight: `${menuMaxHeight}px` }}>
      {options.length ? <>
        <div className={`backtest-strategy-exposure ${selectionExposure.isOverLimit ? "overlimit" : ""}`}><span>已选策略仓位合计 {selectedRatioLabel}</span>{selectionExposure.isOverLimit && <strong>超过 100%，请取消策略或降低仓位</strong>}</div>
        <label className="backtest-strategy-option backtest-select-all"><input type="checkbox" checked={allSelected} onChange={(event) => onChange(toggleSelectAll(optionIds, event.target.checked))} /><strong>全选</strong></label>
        {options.map((version) => { const ratio = Number(version.position_size); const ratioLabel = Number.isFinite(ratio) ? `${(Math.max(0, ratio) * 100).toFixed(0)}%` : "空"; return <label className="backtest-strategy-option" key={version.id}><input type="checkbox" checked={value.includes(version.id)} onChange={(event) => onChange(event.target.checked ? [...value, version.id] : value.filter((id) => id !== version.id))} /><span className="backtest-strategy-option-name">{version.symbol} · {version.name || "未命名"} · v{version.version} · {version.direction === "short" ? "做空" : "做多"}</span><span className="backtest-strategy-option-ratio">仓位 {ratioLabel}</span></label>; })}
      </> : <span className="field-hint">暂无已确认策略</span>}
    </div>
  </details>;
}

type RebalanceResultState = { checkedAt: string; actions: PaperRebalanceAction[] };

function strategyVersionLabel(version: StrategyVersion | undefined, fallbackId?: string): string {
  return version ? `${version.name || "未命名策略"} · v${version.version}` : `策略版本 ${fallbackId ?? "未知"}`;
}

function RebalanceResultCard({ result, options }: { result: RebalanceResultState; options: StrategyVersion[] }) {
  const executed = result.actions.filter((action) => action.type !== "none");
  return <div className="rebalance-result-card">
    <div className="rebalance-result-heading"><strong>最近一次调仓检查</strong><span>检查于 {new Date(result.checkedAt).toLocaleString()}</span></div>
    <p className={`rebalance-result-summary ${executed.length ? "executed" : "not-executed"}`}>{executed.length ? `已执行 ${executed.length} 笔模拟调仓` : "本次未调仓：没有触发调仓条件"}</p>
    <ul className="rebalance-result-list">{result.actions.map((action, index) => {
      const version = options.find((item) => item.id === action.strategy_version_id);
      const label = strategyVersionLabel(version, action.strategy_version_id);
      const detail = action.type === "none" ? action.reason : `${action.type === "entry" ? "入场" : "出场"} · ${action.direction === "short" ? "做空" : "做多"} · ${action.symbol ?? "当前标的"} · ${action.shares ?? 0} 股 · 价格 ${action.price?.toFixed(2) ?? "空"} · ${action.reason}`;
      return <li key={`${action.strategy_version_id ?? "action"}-${index}`}><span className="rebalance-action-label">{label}</span><span>{detail}</span></li>;
    })}</ul>
  </div>;
}

export function PortfolioPage({ symbol }: { symbol: string | null }) {
  const [portfolios, setPortfolios] = useState<PaperPortfolio[]>([]);
  const [signals, setSignals] = useState<Signal[]>([]);
  const [theses, setTheses] = useState<ThesisVersion[]>([]);
  const [thesisModal, setThesisModal] = useState<ThesisVersion | null>(null);
  const [strategyOptions, setStrategyOptions] = useState<StrategyVersion[]>([]);
  const [boundSelections, setBoundSelections] = useState<Record<string, string[]>>({});
  const [rebalanceResults, setRebalanceResults] = useState<Record<string, RebalanceResultState>>({});
  const [name, setName] = useState("我的模拟组合");
  const [message, setMessage] = useState<string | null>(null);

  const refreshPortfolios = async () => {
    try {
      const items = await listPaperPortfolios();
      setPortfolios(items);
      setBoundSelections(Object.fromEntries(items.map((item) => [item.id, item.strategy_version_ids ?? []])));
    } catch (cause) { setMessage(cause instanceof Error ? cause.message : "读取模拟组合失败"); }
  };
  const refreshSignals = () => { if (symbol) listSignals(symbol).then(setSignals).catch((cause) => setMessage(cause instanceof Error ? cause.message : "读取信号失败")); };

  useEffect(() => {
    setThesisModal(null);
    setSignals([]);
    setTheses([]);
    setStrategyOptions([]);
    setRebalanceResults({});
    refreshPortfolios();
    if (symbol) {
      refreshSignals();
      listTheses(symbol).then(setTheses).catch(() => setTheses([]));
      listStrategies().then(async (strategies) => {
        const versions = await Promise.all(strategies.map((strategy) => listStrategyVersions(strategy.id)));
        setStrategyOptions(versions.flat());
      }).catch(() => setStrategyOptions([]));
    }
  }, [symbol]);

  const create = async () => {
    try {
      const trimmedName = name.trim();
      if (!trimmedName) throw new Error("请输入组合名称");
      await createPaperPortfolio({ name: trimmedName, initial_cash: 100000, strategy_version_ids: [] });
      await refreshPortfolios();
      setMessage("模拟组合已创建；绑定策略后点击“执行模拟调仓”，系统会按当前信号记录纸上交易，不会连接券商。");
    } catch (error) { setMessage(error instanceof Error ? error.message : "创建失败"); }
  };

  const remove = async (portfolio: PaperPortfolio) => {
    if (!window.confirm(`确定删除模拟组合“${portfolio.name}”吗？此操作不可恢复。`)) return;
    try {
      await deletePaperPortfolio(portfolio.id);
      setPortfolios((current) => current.filter((item) => item.id !== portfolio.id));
      setMessage("模拟组合已删除。");
    } catch (error) { setMessage(error instanceof Error ? error.message : "删除失败"); }
  };

  const saveBinding = async (portfolio: PaperPortfolio) => {
    try {
      const ids = boundSelections[portfolio.id] ?? [];
      const selectionExposure = getStrategySelectionExposure(strategyOptions, ids);
      if (selectionExposure.isOverLimit) {
        setMessage(`已选策略仓位合计 ${(selectionExposure.totalPositionRatio * 100).toFixed(1)}%，超过 100%；请取消部分策略或降低仓位后再保存。`);
        return;
      }
      await bindPaperPortfolioStrategies(portfolio.id, ids);
      await refreshPortfolios();
      setMessage(`${portfolio.name} 已保存 ${ids.length} 个策略绑定。`);
    } catch (error) { setMessage(error instanceof Error ? error.message : "保存策略绑定失败"); }
  };

  const rebalance = async (portfolio: PaperPortfolio) => {
    try {
      const persistedExposure = getStrategySelectionExposure(strategyOptions, portfolio.strategy_version_ids ?? []);
      if (persistedExposure.isOverLimit) {
        setMessage(`当前绑定策略仓位合计 ${(persistedExposure.totalPositionRatio * 100).toFixed(1)}%，超过 100%；请先重新绑定并降低仓位。`);
        return;
      }
      const result = await rebalancePaperPortfolio(portfolio.id, symbol ?? undefined);
      setRebalanceResults((current) => ({ ...current, [portfolio.id]: { checkedAt: new Date().toISOString(), actions: result.actions } }));
      await refreshPortfolios();
      refreshSignals();
      const executed = result.actions.filter((action) => action.type !== "none");
      setMessage(executed.length ? `${portfolio.name} 已执行 ${executed.length} 笔模拟调仓：${executed.map((action) => action.type === "entry" ? "入场" : "出场").join("、")}。` : `${portfolio.name} 当前没有触发调仓条件。`);
    } catch (error) { setMessage(error instanceof Error ? error.message : "执行模拟调仓失败"); }
  };

  const closePosition = async (portfolio: PaperPortfolio) => {
    if (!symbol) { setMessage("请先选择标的后再手动平仓。"); return; }
    const normalizedSymbol = symbol.toUpperCase().replace(".US", "");
    const hasPosition = Object.values(portfolio.positions ?? {}).some((position) => String(position.symbol).toUpperCase().replace(".US", "") === normalizedSymbol);
    if (!hasPosition) { setMessage(`${normalizedSymbol} 当前没有可平仓的持仓。`); return; }
    if (!window.confirm(`确定手动平仓组合“${portfolio.name}”中的 ${normalizedSymbol} 全部持仓吗？此操作不受策略出场条件限制。`)) return;
    try {
      const result = await closePaperPortfolioPosition(portfolio.id, normalizedSymbol);
      setRebalanceResults((current) => ({ ...current, [portfolio.id]: { checkedAt: new Date().toISOString(), actions: result.actions } }));
      await refreshPortfolios();
      refreshSignals();
      const executed = result.actions.filter((action) => action.type !== "none");
      setMessage(executed.length ? `${portfolio.name} 已手动平仓 ${executed.length} 笔 ${normalizedSymbol} 持仓。` : `${normalizedSymbol} 当前没有可平仓的持仓。`);
    } catch (error) { setMessage(error instanceof Error ? error.message : "手动平仓失败"); }
  };

  return <main className="page-shell platform-page">
    <div className="page-heading"><div><p className="eyebrow">PORTFOLIO / 组合与信号</p><h1>模拟组合 <span>每日信号</span></h1><p className="muted">只记录模拟调仓，不会触发真实交易。</p></div></div>
    <section className="evidence-card">
      <div className="card-heading"><div><h2>创建模拟组合</h2><p className="muted">模拟组合是纸上交易容器，用来记录现金、持仓和调仓。当前版本创建的是空组合，需后续绑定策略并执行模拟调仓才会有资产变化。</p></div><span className="source-chip">纸上交易</span></div>
      <div className="inline-form"><input aria-label="组合名称" value={name} onChange={(event) => setName(event.target.value)} /><button className="primary-button" onClick={create}>创建</button></div>
      {message && <p className="inline-message">{message}</p>}
    </section>
    {symbol ? <section className="evidence-card">
      <div className="card-heading"><h2>{symbol} 当前信号</h2><button className="secondary-button" onClick={refreshSignals}>刷新</button></div>
      {signals.length ? <div className="strategy-list">{signals.map((signal) => {
        const linkedThesis = signal.thesis_id ? theses.find((thesis) => thesis.id === signal.thesis_id) : undefined;
        return <div className="strategy-row" key={signal.strategy_version_id}>
          <div><strong>{signal.strategy_name ?? "策略"}</strong><span>{signal.date ?? "—"} · 收盘 {signal.close?.toFixed(2) ?? "—"}</span></div>
          <div className="strategy-actions">
            {linkedThesis ? <button type="button" className="text-link" onClick={() => setThesisModal(linkedThesis)}>查看关联投资假设卡</button> : <span className="muted">未关联投资假设卡</span>}
            <span className="metric-signal neutral">{signal.status}</span>
          </div>
        </div>;
      })}</div> : <p className="muted">尚无已确认策略信号。</p>}
    </section> : <EmptyState title="选择标的后查看信号" body="模拟组合可以先创建，选择股票或 ETF 后会显示对应策略状态。" />}
    {portfolios.length > 0 && <section className="evidence-card">
      <div className="card-heading"><h2>我的模拟组合</h2><span className="muted">{portfolios.length} 个</span></div>
      {portfolios.map((portfolio) => <div className="portfolio-entry" key={portfolio.id}>
        {(() => {
          const persistedIds = portfolio.strategy_version_ids ?? [];
          const selectedIds = boundSelections[portfolio.id] ?? persistedIds;
          const bindingDirty = selectedIds.length !== persistedIds.length || selectedIds.some((id) => !persistedIds.includes(id));
          const valuation = portfolio.valuation;
          const exposure = getPortfolioExposure({ cash: Number(portfolio.cash ?? portfolio.initial_cash), positions: portfolio.positions, marketPrices: valuation?.prices });
          const totalAssets = valuation?.total_assets ?? exposure.totalAssets;
          const cash = valuation?.cash ?? Number(portfolio.cash ?? portfolio.initial_cash);
          const positionValue = valuation?.gross_position_value ?? exposure.grossPositionValue;
          const unrealizedPnl = valuation?.unrealized_pnl;
          const totalReturnPct = valuation?.total_return_pct;
          const rawPositionCount = Object.keys(portfolio.positions ?? {}).length;
          const valuedPositionCount = Object.keys(valuation?.positions ?? {}).length;
          const valuationPartial = rawPositionCount > valuedPositionCount;
          const selectedVersionEntries = selectedIds.map((id) => ({ id, version: strategyOptions.find((version) => version.id === id) }));
          const selectionExposure = getStrategySelectionExposure(strategyOptions, selectedIds);
          const persistedExposure = getStrategySelectionExposure(strategyOptions, persistedIds);
          const selectionRatioLabel = `${(selectionExposure.totalPositionRatio * 100).toFixed(1)}%`;
          const normalizedSymbol = symbol?.toUpperCase().replace(".US", "");
          const hasCurrentSymbolPosition = Boolean(normalizedSymbol && Object.values(portfolio.positions ?? {}).some((position) => String(position.symbol).toUpperCase().replace(".US", "") === normalizedSymbol));
          return <>
            <div className="strategy-row"><div><strong>{portfolio.name}</strong><span>现金 {cash.toLocaleString(undefined, { maximumFractionDigits: 2 })} · 持仓 {rawPositionCount} 个 · 已记录 {portfolio.trades?.length ?? 0} 笔交易</span><div className="portfolio-summary-metrics"><span>持仓市值 {positionValue.toLocaleString(undefined, { maximumFractionDigits: 2 })}</span><span>组合总资产 {totalAssets.toLocaleString(undefined, { maximumFractionDigits: 2 })}</span><span className={exposure.isOverLimit ? "metric-signal weak" : "metric-signal neutral"}>组合总仓位 {((valuation?.total_position_ratio ?? exposure.totalPositionRatio) * 100).toFixed(1)}%</span>{typeof unrealizedPnl === "number" && <span className={unrealizedPnl >= 0 ? "metric-signal good" : "metric-signal weak"}>浮动盈亏 {unrealizedPnl >= 0 ? "+" : ""}{unrealizedPnl.toLocaleString(undefined, { maximumFractionDigits: 2 })}{typeof totalReturnPct === "number" ? ` (${(totalReturnPct * 100).toFixed(2)}%)` : ""}</span>}{valuation?.as_of && <span className="muted">估值截至 {valuation.as_of}</span>}{valuationPartial && <span className="portfolio-overlimit">部分持仓暂无最新收盘价，组合总资产按可估值部分计算</span>}{exposure.isOverLimit && <span className="portfolio-overlimit">仓位超限：名义敞口超过组合总资产</span>}</div><small className="muted">解绑不会自动平仓；如需立即退出当前标的全部持仓，请使用“手动平仓”，否则仍按最新可用收盘价估值。</small></div><div className="strategy-actions"><button type="button" className="secondary-button" disabled={!symbol || !hasCurrentSymbolPosition} title={!symbol ? "请先选择标的" : !hasCurrentSymbolPosition ? "当前标的没有持仓" : "平掉当前标的的全部持仓，不受策略出场条件限制"} onClick={() => closePosition(portfolio)}>手动平仓</button><button type="button" className="danger-button" onClick={() => remove(portfolio)}>删除</button></div></div>
            <div className="portfolio-binding-status"><div><strong>{bindingDirty ? "编辑中的策略绑定" : "当前已绑定策略"}</strong>{bindingDirty && <span className="metric-signal missing">有未保存修改</span>}<span className={selectionExposure.isOverLimit ? "portfolio-overlimit" : "portfolio-selected-exposure"}>已选策略仓位合计 {selectionRatioLabel}</span></div>{selectionExposure.isOverLimit && <p className="portfolio-overlimit">策略仓位合计超过 100%，请取消部分策略或降低仓位后再保存。</p>}{selectedVersionEntries.length ? <ul>{selectedVersionEntries.map(({ id, version }) => { const ratio = Number(version?.position_size); const ratioLabel = Number.isFinite(ratio) ? `${(Math.max(0, ratio) * 100).toFixed(0)}%` : "空"; return <li key={id}><span>{strategyVersionLabel(version, id)} · {version ? version.direction === "short" ? "做空" : "做多" : "方向未知"} · 仓位 {ratioLabel}</span><button type="button" className="text-link" onClick={() => setBoundSelections((current) => ({ ...current, [portfolio.id]: (current[portfolio.id] ?? persistedIds).filter((selectedId) => selectedId !== id) }))}>移除</button></li>; })}</ul> : <p className="muted">{bindingDirty ? "保存后将解除全部策略绑定" : "尚未绑定策略，保存后才能执行模拟调仓。"}</p>}</div>
            <div className="portfolio-controls">
              <div className="portfolio-strategy-label"><span>编辑绑定（可多选）</span><StrategyMultiSelect options={strategyOptions} value={selectedIds} onChange={(ids) => setBoundSelections((current) => ({ ...current, [portfolio.id]: ids }))} /></div>
              <div className="portfolio-actions"><button type="button" className="secondary-button" disabled={!bindingDirty} onClick={() => setBoundSelections((current) => ({ ...current, [portfolio.id]: persistedIds }))}>取消修改</button><button type="button" className="secondary-button" disabled={!bindingDirty || selectionExposure.isOverLimit} title={selectionExposure.isOverLimit ? "已选策略仓位超过 100%" : undefined} onClick={() => saveBinding(portfolio)}>保存绑定</button><button type="button" className="primary-button" disabled={!persistedIds.length || bindingDirty || persistedExposure.isOverLimit} title={bindingDirty ? "请先保存策略绑定" : !persistedIds.length ? "请先绑定并保存至少一个策略" : persistedExposure.isOverLimit ? "当前绑定策略仓位超过 100%" : undefined} onClick={() => rebalance(portfolio)}>执行模拟调仓</button></div>
            </div>
            {rebalanceResults[portfolio.id] && <RebalanceResultCard result={rebalanceResults[portfolio.id]} options={strategyOptions} />}
          </>;
        })()}
      </div>)}
    </section>}
    {thesisModal && <ThesisModal thesis={thesisModal} onClose={() => setThesisModal(null)} />}
  </main>;
}

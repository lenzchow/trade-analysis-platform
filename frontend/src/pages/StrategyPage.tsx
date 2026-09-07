import { useEffect, useState } from "react";
import { confirmStrategy, createStrategy, deleteStrategy, listStrategies, listTheses } from "../lib/platformApi";
import { comparisonHelp, createRuleCondition, parseOptionalPercent } from "../lib/strategyRules";
import type { RuleCondition, Strategy, ThesisVersion } from "../lib/types";
import { EmptyState } from "./FundamentalsPage";

const indicatorGroups = [
  { label: "价格与成交量", options: [["close", "收盘价"], ["open", "开盘价"], ["high", "最高价"], ["low", "最低价"], ["volume", "成交量"]] },
  { label: "移动平均线", options: [["ma5", "MA5"], ["ma10", "MA10"], ["ma15", "MA15"], ["ma20", "MA20"], ["ma30", "MA30"], ["ma50", "MA50"], ["ma100", "MA100"], ["ma200", "MA200"]] },
  { label: "动量指标", options: [["rsi", "RSI(14)"], ["macd_dif", "MACD DIF"], ["macd_signal", "MACD Signal"], ["macd_histogram", "MACD 柱"], ["kdj_k", "KDJ K"], ["kdj_d", "KDJ D"], ["kdj_j", "KDJ J"]] },
  { label: "布林带", options: [["bollinger_middle", "布林中轨"], ["bollinger_upper", "布林上轨"], ["bollinger_lower", "布林下轨"]] },
] as const;
const operators = [["crosses_above", "上穿"], ["crosses_below", "下穿"], [">", "大于"], [">=", "大于等于"], ["<", "小于"], ["<=", "小于等于"], ["==", "等于"]] as const;
type RuleDraft = { indicator: string; operator: string; value: string };
const blankRule = (indicator = "close", operator = "crosses_above", value = "ma20"): RuleDraft => ({ indicator, operator, value });
function IndicatorOptions() { return <>{indicatorGroups.map((group) => <optgroup key={group.label} label={group.label}>{group.options.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</optgroup>)}</>; }
function OperatorOptions() { return <>{operators.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</>; }
function ruleText(rule?: RuleCondition) { return rule ? `${rule.indicator} ${rule.operator} ${rule.value}` : "未设置"; }

function RuleEditor({ title, rules, setRules, logic, setLogic }: { title: string; rules: RuleDraft[]; setRules: (rules: RuleDraft[]) => void; logic: "all" | "any"; setLogic: (logic: "all" | "any") => void }) {
  const update = (index: number, patch: Partial<RuleDraft>) => setRules(rules.map((rule, ruleIndex) => ruleIndex === index ? { ...rule, ...patch } : rule));
  return <section className="strategy-rule-section"><div className="rule-section-heading"><h3>{title}条件</h3><label className="logic-picker">条件关系<select value={logic} onChange={(event) => setLogic(event.target.value as "all" | "any")}><option value="all">全部满足（AND）</option><option value="any">任一满足（OR）</option></select></label></div>{rules.map((rule, index) => <div className="rule-row" key={`${title}-${index}`}><div className="rule-fields"><label>指标<select value={rule.indicator} onChange={(event) => update(index, { indicator: event.target.value })}><IndicatorOptions /></select></label><label>运算<select value={rule.operator} onChange={(event) => update(index, { operator: event.target.value })}><OperatorOptions /></select></label><label><span className="field-label">比较值 <span className="help-icon-wrap"><button type="button" className="help-icon" aria-label="比较值说明">?</button><span className="help-tooltip" role="tooltip">{comparisonHelp(rule.operator)}</span></span></span><input list="strategy-indicator-values" value={rule.value} onChange={(event) => update(index, { value: event.target.value })} placeholder="例如 ma20 或 200" /></label></div>{rules.length > 1 && <button type="button" className="danger-button rule-remove" onClick={() => setRules(rules.filter((_, ruleIndex) => ruleIndex !== index))}>删除</button>}</div>)}<button type="button" className="secondary-button add-rule" onClick={() => setRules([...rules, blankRule()])}>＋ 添加{title}条件</button></section>;
}

export function StrategyPage({ symbol }: { symbol: string | null }) {
  const [name, setName] = useState("均线择时策略");
  const [direction, setDirection] = useState<"long" | "short">("long");
  const [entryRules, setEntryRules] = useState<RuleDraft[]>([blankRule()]);
  const [exitRules, setExitRules] = useState<RuleDraft[]>([blankRule("close", "crosses_below", "ma20")]);
  const [entryLogic, setEntryLogic] = useState<"all" | "any">("all");
  const [exitLogic, setExitLogic] = useState<"all" | "any">("all");
  const [positionSize, setPositionSize] = useState("1");
  const [takeProfit, setTakeProfit] = useState("");
  const [stopLoss, setStopLoss] = useState("");
  const [maxHoldingDays, setMaxHoldingDays] = useState("");
  const [strategies, setStrategies] = useState<Strategy[]>([]);
  const [theses, setTheses] = useState<ThesisVersion[]>([]);
  const [selectedThesisId, setSelectedThesisId] = useState("");
  const [expandedThesisId, setExpandedThesisId] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const refresh = () => { if (symbol) listStrategies(symbol).then(setStrategies).catch((error) => setMessage(error.message)); };
  useEffect(() => {
    refresh();
    setSelectedThesisId("");
    setExpandedThesisId(null);
    if (symbol) listTheses(symbol).then(setTheses).catch(() => setTheses([]));
    else setTheses([]);
  }, [symbol]);
  if (!symbol) return <EmptyState title="先搜索一个标的" body="策略规则需要绑定到一个美股股票或 ETF。" />;
  const selectedThesis = theses.find((thesis) => thesis.id === selectedThesisId);
  const save = async () => {
    try {
      const toConditions = (rules: RuleDraft[]): RuleCondition[] => rules.filter((rule) => rule.value.trim()).map((rule) => createRuleCondition(rule.indicator, rule.operator, rule.value));
      const payload = { symbol, name, thesis_id: selectedThesisId || undefined, direction, entry: toConditions(entryRules), exit: toConditions(exitRules), entry_logic: entryLogic, exit_logic: exitLogic, position_size: Number(positionSize), take_profit_pct: parseOptionalPercent(takeProfit), stop_loss_pct: parseOptionalPercent(stopLoss), max_holding_days: maxHoldingDays.trim() ? Number(maxHoldingDays) : undefined };
      if (!payload.entry.length) throw new Error("至少填写一条入场条件");
      await createStrategy(payload);
      setMessage("策略草稿已保存；确认后才会产生可回测版本。多条件按你选择的 AND / OR 计算。");
      refresh();
    } catch (error) { setMessage(error instanceof Error ? error.message : "保存失败"); }
  };
  const remove = async (strategy: Strategy) => { if (!window.confirm(`确定删除策略“${strategy.name}”及其已确认版本吗？此操作不可恢复。`)) return; try { await deleteStrategy(strategy.id); refresh(); } catch (error) { setMessage(error instanceof Error ? error.message : "删除失败"); } };
  return <main className="page-shell platform-page"><div className="page-heading"><div><p className="eyebrow">STRATEGY LAB / 策略实验室</p><h1>{symbol} <span>完整规则创建与版本</span></h1><p className="muted">支持做多、做空，以及多条入场/出场条件组合；只用于回测与模拟，不会自动下单。</p></div></div>
    <section className="evidence-card"><div className="card-heading"><div><h2>创建策略草稿</h2><p className="muted">入场和出场是独立规则。比较值可填固定数字或指标代码；止盈、止损和最大持有天数为可选风控。</p></div><span className="source-chip">不自动下单</span></div>
      <div className="form-grid strategy-meta-grid"><label>策略名称<input value={name} onChange={(event) => setName(event.target.value)} /></label><label>方向<select value={direction} onChange={(event) => setDirection(event.target.value as "long" | "short")}><option value="long">做多：上涨获利</option><option value="short">做空：下跌获利</option></select></label><label>仓位比例<input type="number" min="0" max="1" step="0.1" value={positionSize} onChange={(event) => setPositionSize(event.target.value)} /></label><label>关联投资假设卡（可选）<select value={selectedThesisId} onChange={(event) => setSelectedThesisId(event.target.value)}><option value="">不关联</option>{theses.map((thesis) => <option key={thesis.id} value={thesis.id}>v{thesis.version} · {thesis.core_logic?.slice(0, 28) || "未填写核心逻辑"}</option>)}</select></label></div>
      {selectedThesis && <div className="strategy-thesis-details"><div><strong>策略依据：投资假设 v{selectedThesis.version}</strong></div><div>核心逻辑：{selectedThesis.core_logic || "—"}</div><div>领先指标：{selectedThesis.leading_indicators?.join("、") || "—"}</div><div>主要风险：{selectedThesis.risks?.join("、") || "—"}</div><div>证据来源：{selectedThesis.evidence_refs?.join("、") || "—"}</div></div>}
      <div className="strategy-rule-grid"><RuleEditor title="入场" rules={entryRules} setRules={setEntryRules} logic={entryLogic} setLogic={setEntryLogic} /><RuleEditor title="出场" rules={exitRules} setRules={setExitRules} logic={exitLogic} setLogic={setExitLogic} /></div>
      <div className="form-grid strategy-risk-grid"><label>止盈（%）<input type="number" min="0" step="0.1" value={takeProfit} onChange={(event) => setTakeProfit(event.target.value)} placeholder="例如 20" /></label><label>止损（%）<input type="number" min="0" step="0.1" value={stopLoss} onChange={(event) => setStopLoss(event.target.value)} placeholder="例如 10" /></label><label>最大持有天数<input type="number" min="1" step="1" value={maxHoldingDays} onChange={(event) => setMaxHoldingDays(event.target.value)} placeholder="可选" /></label></div>
      <datalist id="strategy-indicator-values"><option value="ma5" /><option value="ma10" /><option value="ma20" /><option value="ma50" /><option value="ma200" /><option value="rsi" /><option value="macd_dif" /><option value="kdj_k" /><option value="bollinger_middle" /></datalist><p className="rule-help">例：做多时“收盘价上穿 MA20”触发入场，“收盘价下穿 MA20”触发出场；做空时盈亏方向相反。止盈/止损按收盘价判断。</p><button className="primary-button" onClick={save}>保存策略草稿</button>{message && <p className="inline-message">{message}</p>}
    </section>
    <section className="evidence-card"><div className="card-heading"><h2>我的策略</h2><span className="muted">{strategies.length} 个</span></div>{strategies.length ? <div className="strategy-list">{strategies.map((strategy) => { const linkedThesis = theses.find((thesis) => thesis.id === strategy.thesis_id); const thesisOpen = linkedThesis && expandedThesisId === strategy.id; return <div className="strategy-entry" key={strategy.id}><div className="strategy-row"><div><strong>{strategy.name}</strong><span>{strategy.status === "active" ? "已确认" : "草稿"} · {strategy.direction === "short" ? "做空" : "做多"} · 入场 {strategy.entry_logic === "any" ? "任一" : "全部"}满足：{strategy.entry?.map(ruleText).join("，")} · 出场 {strategy.exit_logic === "any" ? "任一" : "全部"}满足：{strategy.exit?.map(ruleText).join("，")}</span></div><div className="strategy-actions">{linkedThesis && <button className="secondary-button" onClick={() => setExpandedThesisId(thesisOpen ? null : strategy.id)}>{thesisOpen ? "收起假设依据" : `查看假设依据 v${linkedThesis.version}`}</button>}{strategy.status === "active" ? <span className="metric-signal good">可回测</span> : <button className="secondary-button" onClick={async () => { await confirmStrategy(strategy.id); refresh(); }}>确认版本</button>}<button className="danger-button" onClick={() => remove(strategy)}>删除</button></div></div>{thesisOpen && linkedThesis && <div className="strategy-thesis-details"><div><strong>核心逻辑：</strong>{linkedThesis.core_logic || "—"}</div><div><strong>领先指标：</strong>{linkedThesis.leading_indicators?.join("、") || "—"}</div><div><strong>主要风险：</strong>{linkedThesis.risks?.join("、") || "—"}</div><div><strong>证伪条件：</strong>{linkedThesis.falsification_conditions?.join("、") || "—"}</div><div><strong>证据来源：</strong>{linkedThesis.evidence_refs?.join("、") || "—"}</div></div>}</div>; })}</div> : <p className="muted">还没有策略草稿。</p>}</section>
  </main>;
}

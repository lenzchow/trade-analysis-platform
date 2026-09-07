import { useEffect, useRef, useState } from "react";
import { fetchFundamentals } from "../lib/api";
import { aiCacheKey, readAiCache, writeAiCache, type CachedAiResult } from "../lib/aiCache";
import { aiActionLabel, aiStatusLabel } from "../lib/aiPresentation";
import { fundamentalGuidance, formatMetricValue, metricSignal } from "../lib/fundamentalGuidance";
import { formatDisclosureStatus, formatSecItemLabels } from "../lib/secDisclosure";
import type { FundamentalReport, FutureAnalysis, SecDisclosures } from "../lib/types";
import { createThesis, deleteThesis, listTheses } from "../lib/platformApi";
import { parseThesisList } from "../lib/platformPresentation";
import { visibleThesisVersions } from "../lib/platformPresentation";
import type { ThesisVersion } from "../lib/types";

const metricLabels: Record<string, string> = { revenue: "收入", gross_margin: "毛利率", operating_margin: "营业利润率", net_income: "净利润", cfo: "经营现金流", capex: "资本开支", free_cash_flow: "自由现金流", cash: "现金", total_debt: "总债务", net_debt: "净债务", total_assets: "资产", total_equity: "权益", leverage: "债务/权益", roe: "ROE", roa: "ROA", pe_ratio: "市盈率", pb_ratio: "市净率" };
const guideKeys = ["gross_margin", "operating_margin", "roe", "roa", "leverage", "free_cash_flow", "pe_ratio"];
function display(value: unknown): string { if (value === null || value === undefined || value === "") return "—"; if (typeof value === "number") return Math.abs(value) < 1 ? `${(value * 100).toFixed(1)}%` : value.toLocaleString("en-US", { maximumFractionDigits: 2 }); if (typeof value === "object") return JSON.stringify(value); return String(value); }
function signalClass(signal: string): string { return signal === "偏强" ? "good" : signal === "偏弱" ? "weak" : signal === "待核实" ? "missing" : "neutral"; }
function formLabel(form: string): string { return form === "10-K" ? "年度报告" : form === "10-Q" ? "季度报告" : form; }

type FundamentalAiPayload = Pick<FundamentalReport, "ai" | "future_analysis" | "ai_available" | "ai_error">;

function fundamentalAiBasis(report: FundamentalReport): string[] {
  const filings = report.disclosures?.filings ?? [];
  return [
    `财务数据截至 ${report.as_of || "未知"}`,
    ...filings.map((filing) => `${filing.form} 报告期 ${filing.report_date ?? "未知"}，提交日 ${filing.filing_date ?? "未知"}`),
  ];
}

function FilingSchedule({ disclosures }: { disclosures: SecDisclosures | null }) {
  const filings = disclosures?.filings ?? [];
  if (!filings.length) return null;
  const latest = (form: string) => filings.find((filing) => filing.form === form);
  const rows = [["最近季度报告（10-Q）", latest("10-Q")], ["最近年度报告（10-K）", latest("10-K")]] as const;
  return <section className="evidence-card filing-schedule"><div className="card-heading"><div><h2>财报更新时间</h2><p className="muted">这里显示 SEC 已返回的最新申报记录，作为 AI 解读的时间依据。</p></div><span className="source-chip">SEC EDGAR</span></div><div className="filing-schedule-grid">{rows.map(([label, filing]) => <div key={label}><strong>{label}</strong>{filing ? <span>报告期：{filing.report_date ?? "未知"} · 提交日：{filing.filing_date ?? "未知"}</span> : <span>当前未返回</span>}</div>)}</div><p className="filing-schedule-note">SEC 不会提前提供统一的下一季度固定发布日期。本页面不猜测未来日期；请点击“重新抓取数据”检查新申报，并以公司 IR 财报日历和 SEC 链接为准。</p></section>;
}

function FutureAnalysisCard({ data, disclosures, aiError, onAnalyze, aiLoading }: { data: FutureAnalysis | null; disclosures: SecDisclosures | null; aiError?: string | null; onAnalyze: () => void; aiLoading: boolean }) {
  const sections: Array<[string, string[]]> = data ? [
    ["3 条业务线", data.business_lines],
    ["2 个增长引擎", data.growth_engines],
    ["3 个领先指标", data.leading_indicators],
    ["2 个证伪条件", data.falsification_conditions],
  ] : [];
  const hasText = Boolean(disclosures && Object.values(disclosures.sections).some(Boolean));
  const errorSummary = disclosures?.errors?.[0]?.message;
  return <section className="evidence-card future-card"><div className="card-heading"><div><h2>业务与未来分析</h2><p className="muted">把财务结果连接到业务线、增长瓶颈和可验证的未来假设</p></div><div className="future-actions"><span className={data ? "source-chip" : "source-chip muted-chip"}>{data ? "AI 结构化解读" : "待生成"}</span><button className="primary-button" onClick={onAnalyze} disabled={aiLoading}>{aiLoading ? "AI分析中…" : "AI分析"}</button></div></div>
    {!data ? <div className="future-empty">{aiError ? `AI 结构化分析失败：${aiError}` : hasText ? "已抓取 SEC 披露文本，但尚未生成结构化未来分析。请点击本卡片右侧“AI分析”。" : errorSummary ? `SEC 披露抓取失败：${errorSummary}` : "尚未抓取到 SEC 披露文本。页面不会根据财务指标猜测业务线或未来情景。"}</div> : <>
      <div className="future-grid">{sections.map(([title, items]) => <div className="future-block" key={title}><h3>{title}</h3>{items.length ? <ul>{items.map((item, index) => <li key={`${title}-${index}`}>{item}</li>)}</ul> : <p className="muted">待核实</p>}</div>)}</div>
      <div className="future-grid future-grid-wide"><div className="future-block"><h3>1 个最大瓶颈</h3><p>{data.bottleneck || "待核实"}</p></div><div className="future-block"><h3>估值假设</h3><p>{data.valuation_assumptions || "待核实"}</p></div></div>
      <div className="scenario-grid"><div><strong>乐观</strong><p>{data.scenarios?.bull || "待核实"}</p></div><div><strong>基准</strong><p>{data.scenarios?.base || "待核实"}</p></div><div><strong>悲观</strong><p>{data.scenarios?.bear || "待核实"}</p></div></div>
      {data.evidence_refs?.length > 0 && <p className="future-evidence">证据引用：{data.evidence_refs.join(" · ")}</p>}
    </>}
    {hasText ? <details className="disclosure-evidence"><summary>查看 SEC 披露依据（{disclosures?.filings.map((filing) => `${filing.form} ${formLabel(filing.form)}`).join("、")}）</summary><div className="disclosure-note">以下内容保留 SEC 英文原文，仅用于核对；中文解释和未来分析在上方单独显示。每个文本框固定高度，可在框内滚动查看全文。</div><div className="disclosure-sources">{disclosures?.filings.map((filing) => <a key={`${filing.form}-${filing.filing_date}`} href={filing.url} target="_blank" rel="noreferrer">{filing.form} · {formLabel(filing.form)} · {filing.filing_date ?? "日期未知"}</a>)}</div>{([ ["business", "业务与公司概览"], ["risk_factors", "风险因素"], ["management_discussion", "经营业绩与管理层讨论"] ] as Array<[keyof SecDisclosures["sections"], string]>).map(([key, label]) => disclosures?.sections[key] ? <div className="disclosure-section" key={key}><div className="disclosure-heading"><h3>{label}</h3><span>SEC 英文原文</span></div><div className="disclosure-original disclosure-scrollbox">{disclosures.sections[key]}</div></div> : null)}</details> : null}
    {disclosures?.errors?.length ? <details className="disclosure-evidence"><summary>查看 SEC 抓取诊断</summary><ul>{disclosures.errors.map((item, index) => <li key={`${item.tool}-${item.form ?? ""}-${index}`}>{item.form ? `${item.form} · ` : ""}{item.tool}：{item.message}</li>)}</ul></details> : null}
    {disclosures?.diagnostics?.length ? <details className="disclosure-evidence"><summary>查看正文读取状态</summary><div className="disclosure-note">这里展示 MCP 返回结果的读取状态，不是公司业务内容。若正文被截断，当前结果通常只包含 SEC 目录，不能据此判断公司的业务或风险。</div>{disclosures.diagnostics.map((item) => { const itemLabels = formatSecItemLabels(item.headings); return <div className="disclosure-section disclosure-structure-item" key={item.form}><div className="disclosure-heading"><h3>{item.form} · {formLabel(item.form)}</h3><span>{item.truncated ? "已截断" : "已读取"}</span></div><p>{formatDisclosureStatus(item)}</p><p>识别到的 SEC 章节编号：{itemLabels.length ? itemLabels.join("、") : "未识别到 Item 章节编号"}</p></div>; })}</details> : null}
  </section>;
}

function AiSections({ ai, aiError }: { ai: Record<string, unknown> | null; aiError?: string | null }) {
  if (!ai) return <div className="ai-unavailable">AI 解读不可用{aiError ? `：${aiError}` : "；以下仍展示确定性数据。"}</div>;
  const sections: Array<[string, string]> = [["summary", "摘要"], ["trends", "经营 / 基金趋势"], ["strengths", "优势"], ["risks", "风险"], ["valuation_context", "估值或成本背景"], ["questions", "待核实问题"], ["limitations", "数据局限"]];
  return <div className="ai-sections">{sections.map(([key, label]) => { const value = ai[key]; if (!value || (Array.isArray(value) && !value.length)) return null; return <section key={key}><h3>{label}</h3>{Array.isArray(value) ? <ul>{value.map((item) => <li key={String(item)}>{String(item)}</li>)}</ul> : <p>{String(value)}</p>}</section>; })}{Array.isArray(ai.evidence_refs) && ai.evidence_refs.length > 0 && <section><h3>证据引用</h3><p>{ai.evidence_refs.map(String).join(" · ")}</p></section>}</div>;
}

export function FundamentalsPage({ symbol }: { symbol: string | null }) {
  const [report, setReport] = useState<FundamentalReport | null>(null);
  const [aiReport, setAiReport] = useState<FundamentalAiPayload | null>(null);
  const [aiGeneratedAt, setAiGeneratedAt] = useState<string | null>(null);
  const [aiBasis, setAiBasis] = useState<string[]>([]);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiError, setAiError] = useState<string | null>(null);
  const aiRequestRef = useRef(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [theses, setTheses] = useState<ThesisVersion[]>([]);
  const [showAllTheses, setShowAllTheses] = useState(false);
  const [expandedThesisId, setExpandedThesisId] = useState<string | null>(null);
  const [thesisLogic, setThesisLogic] = useState("");
  const [thesisIndicators, setThesisIndicators] = useState("");
  const [thesisRisks, setThesisRisks] = useState("");
  const [thesisCatalysts, setThesisCatalysts] = useState("");
  const [thesisFalsification, setThesisFalsification] = useState("");
  const [thesisEvidenceRefs, setThesisEvidenceRefs] = useState("");
  const load = (force = false) => {
    if (!symbol) return;
    const key = `fundamentals:v6:${symbol}`;
    if (!force) { const cached = sessionStorage.getItem(key); if (cached) { setReport(JSON.parse(cached)); return; } }
    setLoading(true); setError(null);
    fetchFundamentals(symbol, undefined, false).then((next) => { setReport(next); sessionStorage.setItem(key, JSON.stringify(next)); }).catch((cause) => setError(cause instanceof Error ? cause.message : "请求失败")).finally(() => setLoading(false));
  };
  useEffect(() => {
    setReport(null);
    setAiReport(null);
    setAiGeneratedAt(null);
    setAiBasis([]);
    setAiError(null);
    aiRequestRef.current += 1;
    load(false);
    if (symbol) listTheses(symbol).then(setTheses).catch(() => setTheses([]));
    const cached = symbol && readAiCache<FundamentalAiPayload>(window.localStorage, aiCacheKey("fundamentals", symbol));
    if (cached) {
      setAiReport(cached.result);
      setAiGeneratedAt(cached.generated_at);
      setAiBasis(cached.basis);
    }
  }, [symbol]);
  if (!symbol) return <EmptyState title="先搜索一个标的" body="输入美股代码或公司名，选择后开始查看基本面。" />;
  const interpretFundamentals = () => {
    const requestId = ++aiRequestRef.current;
    setAiLoading(true);
    setAiError(null);
    fetchFundamentals(symbol, undefined, true).then((next) => {
      if (requestId !== aiRequestRef.current) return;
      if (!next.ai_available || !next.ai) {
        setAiError(next.ai_error || "模型未返回结构化解读");
        return;
      }
      const result: FundamentalAiPayload = { ai: next.ai, future_analysis: next.future_analysis ?? null, ai_available: true, ai_error: null };
      const cached: CachedAiResult<FundamentalAiPayload> = { result, generated_at: new Date().toISOString(), basis: fundamentalAiBasis(next) };
      setAiReport(result);
      setAiGeneratedAt(cached.generated_at);
      setAiBasis(cached.basis);
      setReport(next);
      writeAiCache(window.localStorage, aiCacheKey("fundamentals", symbol), cached);
    }).catch((cause) => {
      if (requestId === aiRequestRef.current) setAiError(cause instanceof Error ? cause.message : "请求失败");
    }).finally(() => {
      if (requestId === aiRequestRef.current) setAiLoading(false);
    });
  };
  const asset = report?.asset ?? {};
  const metrics = (asset.metrics ?? {}) as Record<string, unknown>;
  const periods = Array.isArray(asset.periods) ? (asset.periods as Array<{ period: string; metrics: Record<string, unknown> }>) : [];
  const isEtf = report?.kind === "etf";
  const etfReturns = (asset.returns ?? {}) as Record<string, unknown>;
  const etfVolatility = (asset.volatility ?? {}) as Record<string, unknown>;
  const futureAnalysis = (aiReport?.future_analysis ?? aiReport?.ai?.future_analysis ?? null) as FutureAnalysis | null;
  const disclosures = (report?.disclosures ?? null) as SecDisclosures | null;
  const saveThesis = async () => {
    if (!symbol || !thesisLogic.trim()) return;
    const next = await createThesis(symbol, { core_logic: thesisLogic.trim(), leading_indicators: parseThesisList(thesisIndicators), risks: parseThesisList(thesisRisks), catalysts: parseThesisList(thesisCatalysts), falsification_conditions: parseThesisList(thesisFalsification), evidence_refs: parseThesisList(thesisEvidenceRefs) });
    setTheses((current) => [next, ...current]);
    setThesisLogic(""); setThesisIndicators(""); setThesisRisks(""); setThesisCatalysts(""); setThesisFalsification(""); setThesisEvidenceRefs("");
  };
  const removeThesis = async (thesis: ThesisVersion) => {
    if (!window.confirm(`确定删除投资假设 v${thesis.version} 吗？此操作不可恢复。`)) return;
    try {
      await deleteThesis(thesis.id);
      setTheses((current) => current.filter((item) => item.id !== thesis.id));
      if (expandedThesisId === thesis.id) setExpandedThesisId(null);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "删除失败"); }
  };
  return <main className="page-shell">
    <div className="page-heading"><div><p className="eyebrow">FUNDAMENTALS / 基本面</p><h1>{symbol} <span>{isEtf ? "ETF 画像" : "公司画像"}</span></h1><p className="muted">统一 SEC 字段与基金资料 · 截止 {report?.as_of ?? "—"}</p></div><button className="primary-button" onClick={() => load(true)} disabled={loading}>{loading ? "抓取中…" : "重新抓取数据"}</button></div>
    {error && <ErrorBox message={error} onRetry={() => load(true)} />}
    {loading && report && <div className="refresh-note">正在刷新，当前保留上一次结果…</div>}
    {report && <>
      <section className="evidence-card"><div className="card-heading"><h2>{isEtf ? "基金概览" : "关键财务指标"}</h2><span className="source-chip">来源：Vibe-Trading MCP</span></div>
        {!isEtf && <div className="beginner-note"><strong>新手先记住：</strong>绝对值不能脱离行业比较；先看连续趋势，再看同业。下面的区间只是大型非金融公司的入门参考，不是买卖标准。</div>}
        {isEtf ? <div className="metric-grid">{Object.entries(asset).filter(([key]) => !["holdings", "returns", "volatility"].includes(key)).map(([key, value]) => <div className="metric" key={key}><span>{key}</span><strong>{display(value)}</strong></div>)}</div> : <div className="metric-grid">{Object.entries(metricLabels).map(([key, label]) => { const signal = metricSignal(key, metrics[key]); return <div className="metric" key={key}><div className="metric-heading"><span>{label}</span><em className={`metric-signal ${signalClass(signal)}`}>{signal}</em></div><strong>{formatMetricValue(key, metrics[key])}</strong></div>; })}</div>}
        {!isEtf && <details className="fundamental-guide"><summary className="guide-summary"><h3>新手怎么看这些指标</h3><span className="muted">先看参考区间，再结合趋势和行业</span></summary><div className="guide-grid">{guideKeys.map((key) => <div className="guide-item" key={key}><strong>{metricLabels[key]}</strong><span>{fundamentalGuidance[key].benchmark}</span></div>)}</div></details>}
      </section>
      {!isEtf && <FutureAnalysisCard data={futureAnalysis} disclosures={disclosures} aiError={aiError} onAnalyze={interpretFundamentals} aiLoading={aiLoading} />}
      {!isEtf && <section className="evidence-card thesis-card"><div className="card-heading"><div><h2>投资假设卡</h2><p className="muted">把研究判断保存成版本；定性内容不会被偷偷转换成历史回测规则。</p></div><span className="source-chip">本地版本化</span></div><div className="thesis-form"><label>核心逻辑<textarea value={thesisLogic} onChange={(event) => setThesisLogic(event.target.value)} placeholder="为什么关注这家公司？" /></label><label>领先指标<textarea value={thesisIndicators} onChange={(event) => setThesisIndicators(event.target.value)} placeholder="用逗号或换行分隔，例如服务收入增速" /></label><label>主要风险<textarea value={thesisRisks} onChange={(event) => setThesisRisks(event.target.value)} placeholder="用逗号或换行分隔" /></label><label>催化剂<textarea value={thesisCatalysts} onChange={(event) => setThesisCatalysts(event.target.value)} placeholder="用逗号或换行分隔，例如新品发布、行业扩张" /></label><label>证伪条件<textarea value={thesisFalsification} onChange={(event) => setThesisFalsification(event.target.value)} placeholder="出现什么情况说明判断错了？" /></label><label>证据来源<textarea value={thesisEvidenceRefs} onChange={(event) => setThesisEvidenceRefs(event.target.value)} placeholder="填写 SEC、财报、公司公告或链接" /></label></div><button className="primary-button" onClick={saveThesis} disabled={!thesisLogic.trim()}>保存假设版本</button>{theses.length > 0 && <div className="thesis-history"><div className="thesis-history-toolbar"><span>已保存 {theses.length} 个版本，默认显示最近 3 个</span>{theses.length > 3 && <button className="secondary-button" onClick={() => setShowAllTheses((value) => !value)}>{showAllTheses ? "收起旧版本" : `查看全部 ${theses.length} 个版本`}</button>}</div>{visibleThesisVersions(theses, showAllTheses).map((thesis) => <article className="thesis-version" key={thesis.id}><div className="thesis-version-row"><strong>v{thesis.version}</strong><span>{thesis.core_logic || "未填写核心逻辑"}</span><em>{new Date(thesis.created_at).toLocaleDateString()}</em><button className="secondary-button" onClick={() => setExpandedThesisId((current) => current === thesis.id ? null : thesis.id)}>{expandedThesisId === thesis.id ? "收起详情" : "查看详情"}</button><button className="danger-button" onClick={() => removeThesis(thesis)}>删除</button></div>{expandedThesisId === thesis.id && <div className="thesis-details"><div><strong>核心逻辑</strong><p>{thesis.core_logic || "—"}</p></div><div><strong>领先指标</strong><p>{thesis.leading_indicators?.length ? thesis.leading_indicators.join("、") : "—"}</p></div><div><strong>主要风险</strong><p>{thesis.risks?.length ? thesis.risks.join("、") : "—"}</p></div><div><strong>催化剂</strong><p>{thesis.catalysts?.length ? thesis.catalysts.join("、") : "—"}</p></div><div><strong>证伪条件</strong><p>{thesis.falsification_conditions?.length ? thesis.falsification_conditions.join("、") : "—"}</p></div><div><strong>证据来源</strong><p>{thesis.evidence_refs?.length ? thesis.evidence_refs.join("、") : "—"}</p></div></div>}</article>)}</div>}</section>}
      {!isEtf && <FilingSchedule disclosures={disclosures} />}
      {!isEtf && periods.length > 0 && <section className="evidence-card"><div className="card-heading"><div><h2>历史报告期（年度）</h2><p className="muted">每行是一份年度财报，不是交易日快照；最多显示最近 6 个报告期</p></div><span className="muted">用于观察经营趋势</span></div><div className="period-table"><div className="period-row period-head"><span>报告期</span><span>收入</span><span>净利润</span><span>自由现金流</span><span>ROE</span></div>{periods.map((period) => <div className="period-row" key={period.period}><span>{period.period}</span><span>{formatMetricValue("revenue", period.metrics.revenue)}</span><span>{formatMetricValue("net_income", period.metrics.net_income)}</span><span>{formatMetricValue("free_cash_flow", period.metrics.free_cash_flow)}</span><span>{formatMetricValue("roe", period.metrics.roe)}</span></div>)}</div></section>}
      {isEtf && <section className="evidence-card"><div className="card-heading"><h2>表现与波动</h2><span className="muted">年化波动仅作描述</span></div><div className="metric-grid">{["6m", "1y", "3y", "5y"].flatMap((period) => [{ label: `${period} 收益`, value: etfReturns[period] }, { label: `${period} 波动`, value: etfVolatility[period] }]).map(({ label, value }) => <div className="metric" key={label}><span>{label}</span><strong>{display(value)}</strong></div>)}</div></section>}
      {isEtf && <section className="evidence-card"><div className="card-heading"><h2>主要持仓</h2><span className="muted">集中度：{display(asset.top10_concentration)}</span></div><div className="holdings-list">{Array.isArray(asset.holdings) && asset.holdings.length ? asset.holdings.slice(0, 10).map((item: Record<string, unknown>, index) => <div key={`${String(item.symbol ?? item.name)}-${index}`}><span>{String(item.symbol ?? item.name ?? "未命名")}</span><strong>{display(item.weight ?? item.percent ?? item.allocation)}</strong></div>) : <p className="muted">暂无主要持仓字段</p>}</div></section>}
      <section className="ai-card"><div className="card-heading"><div><h2>AI 研究解读</h2><p className="muted">默认不调用 AI；点击“AI解读”后才生成，结果会按标的保存在本机浏览器。</p></div><div className="ai-action"><span className={`ai-status ${aiReport?.ai_available ? "" : "offline"}`}>{aiStatusLabel(Boolean(aiReport?.ai_available))}</span><button className="primary-button" onClick={interpretFundamentals} disabled={aiLoading}>{aiActionLabel(Boolean(aiReport), aiLoading)}</button></div></div>{aiReport ? <AiSections ai={aiReport.ai} aiError={aiReport.ai_error} /> : <div className="ai-unavailable">{aiError ? `AI 解读不可用：${aiError}` : "尚未生成基本面解读。点击右侧“AI解读”后，才会调用 AI。"}</div>}{aiGeneratedAt && <div className="ai-meta"><strong>本地缓存</strong><span>生成时间：{new Date(aiGeneratedAt).toLocaleString()}</span><span>分析依据：{aiBasis.join("；")}</span></div>}</section>
      <section className="data-footer"><span>数据来源：{report.sources.map((source) => `${source.provider} / ${source.tool}`).join(" · ")}</span><span>缺失字段：{report.missing_fields.length ? report.missing_fields.join("、") : "无"}</span></section>
    </>}
  </main>;
}

export function EmptyState({ title, body }: { title: string; body: string }) { return <main className="empty-state"><div className="empty-mark">⌕</div><h1>{title}</h1><p>{body}</p></main>; }
export function ErrorBox({ message, onRetry }: { message: string; onRetry: () => void }) { return <div className="error-box"><span>{message}</span><button onClick={onRetry}>重试</button></div>; }

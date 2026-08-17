import { useEffect, useState } from "react";
import { fetchFundamentals } from "../lib/api";
import { fundamentalGuidance, formatMetricValue, metricSignal } from "../lib/fundamentalGuidance";
import type { FundamentalReport, FutureAnalysis, SecDisclosures } from "../lib/types";

const metricLabels: Record<string, string> = { revenue: "收入", gross_margin: "毛利率", operating_margin: "营业利润率", net_income: "净利润", cfo: "经营现金流", capex: "资本开支", free_cash_flow: "自由现金流", cash: "现金", total_debt: "总债务", net_debt: "净债务", total_assets: "资产", total_equity: "权益", leverage: "债务/权益", roe: "ROE", roa: "ROA", pe_ratio: "市盈率", pb_ratio: "市净率" };
const guideKeys = ["gross_margin", "operating_margin", "roe", "roa", "leverage", "free_cash_flow", "pe_ratio"];
function display(value: unknown): string { if (value === null || value === undefined || value === "") return "—"; if (typeof value === "number") return Math.abs(value) < 1 ? `${(value * 100).toFixed(1)}%` : value.toLocaleString("en-US", { maximumFractionDigits: 2 }); if (typeof value === "object") return JSON.stringify(value); return String(value); }
function signalClass(signal: string): string { return signal === "偏强" ? "good" : signal === "偏弱" ? "weak" : signal === "待核实" ? "missing" : "neutral"; }
const secTermMap: Array<[RegExp, string]> = [
  [/forward-looking statements?/gi, "前瞻性陈述"],
  [/results of operations/gi, "经营业绩"],
  [/financial condition/gi, "财务状况"],
  [/liquidity and capital resources/gi, "流动性与资本资源"],
  [/risk factors?/gi, "风险因素"],
  [/business overview/gi, "业务概览"],
  [/company overview/gi, "公司概览"],
  [/macroeconomic conditions?/gi, "宏观经济状况"],
  [/future events?/gi, "未来事件"],
  [/current expectations?/gi, "当前预期"],
  [/assumptions?/gi, "假设"],
  [/tariffs?/gi, "关税"],
  [/revenue/gi, "收入"],
  [/net sales/gi, "净销售额"],
  [/gross margin/gi, "毛利率"],
  [/operating income/gi, "营业利润"],
  [/operating expenses?/gi, "营业费用"],
];
function readableDisclosure(text: string, maxChars = 2400): string {
  let value = text.replace(/\[([^\]]+)\]\([^)]*\)/g, "$1").replace(/\s+/g, " ").trim().slice(0, maxChars);
  secTermMap.forEach(([pattern, replacement]) => { value = value.replace(pattern, replacement); });
  return value.replace(/([.!?])\s+/g, "$1\n\n");
}
function formLabel(form: string): string { return form === "10-K" ? "年度报告" : form === "10-Q" ? "季度报告" : form; }
function headingLabel(value: string): string {
  return value.replace(/Item\s+1A?\.?/i, (match) => match.toUpperCase().includes("1A") ? "项目 1A" : "项目 1").replace(/Item\s+7\.?/i, "项目 7");
}

function FutureAnalysisCard({ data, disclosures }: { data: FutureAnalysis | null; disclosures: SecDisclosures | null }) {
  const sections: Array<[string, string[]]> = data ? [
    ["3 条业务线", data.business_lines],
    ["2 个增长引擎", data.growth_engines],
    ["3 个领先指标", data.leading_indicators],
    ["2 个证伪条件", data.falsification_conditions],
  ] : [];
  const hasText = Boolean(disclosures && Object.values(disclosures.sections).some(Boolean));
  const errorSummary = disclosures?.errors?.[0]?.message;
  return <section className="evidence-card future-card"><div className="card-heading"><div><h2>业务与未来分析</h2><p className="muted">把财务结果连接到业务线、增长瓶颈和可验证的未来假设</p></div><span className={data ? "source-chip" : "source-chip muted-chip"}>{data ? "AI 结构化解读" : "待生成"}</span></div>
    {!data ? <div className="future-empty">{hasText ? "已抓取 SEC 披露文本，但当前没有结构化未来分析。配置 OPENAI_API_KEY 后点击“重新抓取并分析”生成；页面不会根据财务指标猜测业务线或未来情景。" : errorSummary ? `SEC 披露抓取失败：${errorSummary}` : "尚未抓取到 SEC 披露文本。页面不会根据财务指标猜测业务线或未来情景。"}</div> : <>
      <div className="future-grid">{sections.map(([title, items]) => <div className="future-block" key={title}><h3>{title}</h3>{items.length ? <ul>{items.map((item, index) => <li key={`${title}-${index}`}>{item}</li>)}</ul> : <p className="muted">待核实</p>}</div>)}</div>
      <div className="future-grid future-grid-wide"><div className="future-block"><h3>1 个最大瓶颈</h3><p>{data.bottleneck || "待核实"}</p></div><div className="future-block"><h3>估值假设</h3><p>{data.valuation_assumptions || "待核实"}</p></div></div>
      <div className="scenario-grid"><div><strong>乐观</strong><p>{data.scenarios?.bull || "待核实"}</p></div><div><strong>基准</strong><p>{data.scenarios?.base || "待核实"}</p></div><div><strong>悲观</strong><p>{data.scenarios?.bear || "待核实"}</p></div></div>
      {data.evidence_refs?.length > 0 && <p className="future-evidence">证据引用：{data.evidence_refs.join(" · ")}</p>}
    </>}
    {hasText ? <details className="disclosure-evidence"><summary>查看 SEC 披露依据（{disclosures?.filings.map((filing) => `${filing.form} ${formLabel(filing.form)}`).join("、")}）</summary><div className="disclosure-note">中文内容是 SEC 固定术语与段落结构整理；英文原文可展开核对。全文翻译需要配置 AI。</div><div className="disclosure-sources">{disclosures?.filings.map((filing) => <a key={`${filing.form}-${filing.filing_date}`} href={filing.url} target="_blank" rel="noreferrer">{filing.form} · {formLabel(filing.form)} · {filing.filing_date ?? "日期未知"}</a>)}</div>{([ ["business", "业务与公司概览"], ["risk_factors", "风险因素"], ["management_discussion", "经营业绩与管理层讨论"] ] as Array<[keyof SecDisclosures["sections"], string]>).map(([key, label]) => disclosures?.sections[key] ? <div className="disclosure-section" key={key}><div className="disclosure-heading"><h3>{label}</h3><span>中文整理</span></div><p className="disclosure-readable">{readableDisclosure(disclosures.sections[key])}</p><details><summary>查看英文原文（{disclosures.sections[key].length.toLocaleString()} 字符）</summary><p className="disclosure-original">{disclosures.sections[key]}</p></details></div> : null)}</details> : null}
    {disclosures?.errors?.length ? <details className="disclosure-evidence"><summary>查看 SEC 抓取诊断</summary><ul>{disclosures.errors.map((item, index) => <li key={`${item.tool}-${item.form ?? ""}-${index}`}>{item.form ? `${item.form} · ` : ""}{item.tool}：{item.message}</li>)}</ul></details> : null}
    {disclosures?.diagnostics?.length ? <details className="disclosure-evidence"><summary>查看正文结构预览</summary>{disclosures.diagnostics.map((item) => <div className="disclosure-section" key={item.form}><h3>{item.form} · {formLabel(item.form)} · {item.text_length.toLocaleString()} 字符</h3><p>检测到标题：{item.headings.map(headingLabel).join(" · ") || "无"}</p><p className="disclosure-readable">{readableDisclosure(item.preview, 1200)}</p></div>)}</details> : null}
  </section>;
}

function AiSections({ ai }: { ai: Record<string, unknown> | null }) {
  if (!ai) return <div className="ai-unavailable">AI 解读不可用；以下仍展示确定性数据。</div>;
  const sections: Array<[string, string]> = [["summary", "摘要"], ["trends", "经营 / 基金趋势"], ["strengths", "优势"], ["risks", "风险"], ["valuation_context", "估值或成本背景"], ["questions", "待核实问题"], ["limitations", "数据局限"]];
  return <div className="ai-sections">{sections.map(([key, label]) => { const value = ai[key]; if (!value || (Array.isArray(value) && !value.length)) return null; return <section key={key}><h3>{label}</h3>{Array.isArray(value) ? <ul>{value.map((item) => <li key={String(item)}>{String(item)}</li>)}</ul> : <p>{String(value)}</p>}</section>; })}{Array.isArray(ai.evidence_refs) && ai.evidence_refs.length > 0 && <section><h3>证据引用</h3><p>{ai.evidence_refs.map(String).join(" · ")}</p></section>}</div>;
}

export function FundamentalsPage({ symbol }: { symbol: string | null }) {
  const [report, setReport] = useState<FundamentalReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const load = (force = false) => {
    if (!symbol) return;
    const key = `fundamentals:v4:${symbol}`;
    if (!force) { const cached = sessionStorage.getItem(key); if (cached) { setReport(JSON.parse(cached)); return; } }
    setLoading(true); setError(null);
    fetchFundamentals(symbol).then((next) => { setReport(next); sessionStorage.setItem(key, JSON.stringify(next)); }).catch((cause) => setError(cause instanceof Error ? cause.message : "请求失败")).finally(() => setLoading(false));
  };
  useEffect(() => { setReport(null); load(false); }, [symbol]);
  if (!symbol) return <EmptyState title="先搜索一个标的" body="输入美股代码或公司名，选择后开始查看基本面。" />;
  const asset = report?.asset ?? {};
  const metrics = (asset.metrics ?? {}) as Record<string, unknown>;
  const periods = Array.isArray(asset.periods) ? (asset.periods as Array<{ period: string; metrics: Record<string, unknown> }>) : [];
  const isEtf = report?.kind === "etf";
  const etfReturns = (asset.returns ?? {}) as Record<string, unknown>;
  const etfVolatility = (asset.volatility ?? {}) as Record<string, unknown>;
  const futureAnalysis = (report?.future_analysis ?? report?.ai?.future_analysis ?? null) as FutureAnalysis | null;
  const disclosures = (report?.disclosures ?? null) as SecDisclosures | null;
  return <main className="page-shell">
    <div className="page-heading"><div><p className="eyebrow">FUNDAMENTALS / 基本面</p><h1>{symbol} <span>{isEtf ? "ETF 画像" : "公司画像"}</span></h1><p className="muted">统一 SEC 字段与基金资料 · 截止 {report?.as_of ?? "—"}</p></div><button className="primary-button" onClick={() => load(true)} disabled={loading}>{loading ? "抓取中…" : "重新抓取并分析"}</button></div>
    {error && <ErrorBox message={error} onRetry={() => load(true)} />}
    {loading && report && <div className="refresh-note">正在刷新，当前保留上一次结果…</div>}
    {report && <>
      <section className="evidence-card"><div className="card-heading"><h2>{isEtf ? "基金概览" : "关键财务指标"}</h2><span className="source-chip">来源：Vibe-Trading MCP</span></div>
        {!isEtf && <div className="beginner-note"><strong>新手先记住：</strong>绝对值不能脱离行业比较；先看连续趋势，再看同业。下面的区间只是大型非金融公司的入门参考，不是买卖标准。</div>}
        {isEtf ? <div className="metric-grid">{Object.entries(asset).filter(([key]) => !["holdings", "returns", "volatility"].includes(key)).map(([key, value]) => <div className="metric" key={key}><span>{key}</span><strong>{display(value)}</strong></div>)}</div> : <div className="metric-grid">{Object.entries(metricLabels).map(([key, label]) => { const signal = metricSignal(key, metrics[key]); return <div className="metric" key={key}><div className="metric-heading"><span>{label}</span><em className={`metric-signal ${signalClass(signal)}`}>{signal}</em></div><strong>{formatMetricValue(key, metrics[key])}</strong></div>; })}</div>}
        {!isEtf && <details className="fundamental-guide"><summary className="guide-summary"><h3>新手怎么看这些指标</h3><span className="muted">先看参考区间，再结合趋势和行业</span></summary><div className="guide-grid">{guideKeys.map((key) => <div className="guide-item" key={key}><strong>{metricLabels[key]}</strong><span>{fundamentalGuidance[key].benchmark}</span></div>)}</div></details>}
      </section>
      {!isEtf && <FutureAnalysisCard data={futureAnalysis} disclosures={disclosures} />}
      {!isEtf && periods.length > 0 && <section className="evidence-card"><div className="card-heading"><div><h2>历史报告期（年度）</h2><p className="muted">每行是一份年度财报，不是交易日快照；最多显示最近 6 个报告期</p></div><span className="muted">用于观察经营趋势</span></div><div className="period-table"><div className="period-row period-head"><span>报告期</span><span>收入</span><span>净利润</span><span>自由现金流</span><span>ROE</span></div>{periods.map((period) => <div className="period-row" key={period.period}><span>{period.period}</span><span>{formatMetricValue("revenue", period.metrics.revenue)}</span><span>{formatMetricValue("net_income", period.metrics.net_income)}</span><span>{formatMetricValue("free_cash_flow", period.metrics.free_cash_flow)}</span><span>{formatMetricValue("roe", period.metrics.roe)}</span></div>)}</div></section>}
      {isEtf && <section className="evidence-card"><div className="card-heading"><h2>表现与波动</h2><span className="muted">年化波动仅作描述</span></div><div className="metric-grid">{["6m", "1y", "3y", "5y"].flatMap((period) => [{ label: `${period} 收益`, value: etfReturns[period] }, { label: `${period} 波动`, value: etfVolatility[period] }]).map(({ label, value }) => <div className="metric" key={label}><span>{label}</span><strong>{display(value)}</strong></div>)}</div></section>}
      {isEtf && <section className="evidence-card"><div className="card-heading"><h2>主要持仓</h2><span className="muted">集中度：{display(asset.top10_concentration)}</span></div><div className="holdings-list">{Array.isArray(asset.holdings) && asset.holdings.length ? asset.holdings.slice(0, 10).map((item: Record<string, unknown>, index) => <div key={`${String(item.symbol ?? item.name)}-${index}`}><span>{String(item.symbol ?? item.name ?? "未命名")}</span><strong>{display(item.weight ?? item.percent ?? item.allocation)}</strong></div>) : <p className="muted">暂无主要持仓字段</p>}</div></section>}
      <section className="ai-card"><div className="card-heading"><h2>AI 研究解读</h2><span className={report.ai_available ? "status-dot" : "status-dot offline"}>{report.ai_available ? "已生成" : "不可用"}</span></div><AiSections ai={report.ai} /></section>
      <section className="data-footer"><span>数据来源：{report.sources.map((source) => `${source.provider} / ${source.tool}`).join(" · ")}</span><span>缺失字段：{report.missing_fields.length ? report.missing_fields.join("、") : "无"}</span></section>
    </>}
  </main>;
}

export function EmptyState({ title, body }: { title: string; body: string }) { return <main className="empty-state"><div className="empty-mark">⌕</div><h1>{title}</h1><p>{body}</p></main>; }
export function ErrorBox({ message, onRetry }: { message: string; onRetry: () => void }) { return <div className="error-box"><span>{message}</span><button onClick={onRetry}>重试</button></div>; }

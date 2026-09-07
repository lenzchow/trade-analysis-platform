export interface FundamentalGuidance {
  benchmark: string;
}

export const fundamentalGuidance: Record<string, FundamentalGuidance> = {
  revenue: { benchmark: "看连续增长；单看金额没有统一好坏线。" },
  gross_margin: { benchmark: "入门参考：≥40%偏强，20–40%中性，<20%偏弱；行业差异很大。" },
  operating_margin: { benchmark: "入门参考：≥20%偏强，10–20%中性，<10%偏弱。" },
  net_income: { benchmark: "优先看连续为正和增长质量；留意一次性收益。" },
  cfo: { benchmark: "连续为正更重要，最好与净利润方向一致。" },
  capex: { benchmark: "不是越低越好，要和收入增长、经营现金流一起看。" },
  free_cash_flow: { benchmark: "持续为正通常更健康，也要看是否能覆盖分红和回购。" },
  cash: { benchmark: "看现金能否覆盖短期债务和经营需要。" },
  total_debt: { benchmark: "绝对值需结合现金、资产和利息负担判断。" },
  net_debt: { benchmark: "越低通常越稳；成长投资期可能暂时偏高。" },
  total_assets: { benchmark: "规模本身没有好坏线，看回报率和变化。" },
  total_equity: { benchmark: "结合ROE和资本结构看，不能单独判断。" },
  leverage: { benchmark: "入门参考：<1偏稳，1–2中性，>2偏高；金融公司不适用。" },
  roe: { benchmark: "入门参考：≥15%偏强，8–15%中性，<8%偏弱；高杠杆会抬高ROE。" },
  roa: { benchmark: "入门参考：≥5%偏强，2–5%中性，<2%偏弱；行业差异明显。" },
  pe_ratio: { benchmark: "没有统一好坏线，要和行业、增长率及自身历史比较。" },
  pb_ratio: { benchmark: "没有统一好坏线；资产质量和行业属性比单一数字重要。" },
};

const percentageMetrics = new Set(["gross_margin", "operating_margin", "roe", "roa"]);
const ratioMetrics = new Set(["leverage", "pe_ratio", "pb_ratio"]);

export function formatMetricValue(key: string, value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value !== "number" || !Number.isFinite(value)) return String(value);
  if (percentageMetrics.has(key)) return `${(value * 100).toFixed(1)}%`;
  if (ratioMetrics.has(key)) return `${value.toFixed(2)}x`;
  return value.toLocaleString("en-US", { maximumFractionDigits: 2 });
}

export function metricSignal(key: string, value: unknown): "偏强" | "中性" | "偏弱" | "看趋势" | "看估值" | "待核实" {
  if (typeof value !== "number" || !Number.isFinite(value)) return "待核实";
  if (key === "gross_margin") return value >= 0.4 ? "偏强" : value < 0.2 ? "偏弱" : "中性";
  if (key === "operating_margin") return value >= 0.2 ? "偏强" : value < 0.1 ? "偏弱" : "中性";
  if (key === "roe") return value >= 0.15 ? "偏强" : value < 0.08 ? "偏弱" : "中性";
  if (key === "roa") return value >= 0.05 ? "偏强" : value < 0.02 ? "偏弱" : "中性";
  if (key === "leverage") return value < 1 ? "偏强" : value > 2 ? "偏弱" : "中性";
  if (key === "pe_ratio" || key === "pb_ratio") return "看估值";
  return "看趋势";
}

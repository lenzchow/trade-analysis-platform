export type AssetType = "stock" | "etf";

export interface AssetRef {
  symbol: string;
  name: string;
  asset_type: AssetType;
  market_cap?: number;
  aum?: number;
}

export interface SourceRef {
  provider: string;
  tool: string;
  as_of?: string | null;
  url?: string;
  form?: string;
}

export interface TechnicalBar {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface PatternEvent {
  name: string;
  label: string;
  date: string;
  index: number;
  direction: "bullish" | "bearish" | "neutral";
}

export interface TechnicalSnapshot {
  symbol: string;
  range: string;
  interval: string;
  bars: TechnicalBar[];
  indicators: Record<string, number[] | null[] | Record<string, number[] | null[]>>;
  patterns: PatternEvent[];
  source: SourceRef;
  evidence: Record<string, unknown>;
  warmup_bars: number;
}

export interface AiInterpretation {
  available: boolean;
  message?: string | null;
  sections: {
    summary?: string;
    trends?: string[];
    strengths?: string[];
    risks?: string[];
    valuation_context?: string[];
    questions?: string[];
    limitations?: string[];
    evidence_refs?: string[];
    [key: string]: unknown;
  };
}

export interface FundamentalReport {
  symbol: string;
  kind: AssetType;
  asset: Record<string, unknown>;
  ai: Record<string, unknown> | null;
  ai_available: boolean;
  ai_requested?: boolean;
  ai_error?: string | null;
  future_analysis?: FutureAnalysis | null;
  disclosures?: SecDisclosures;
  sources: SourceRef[];
  as_of: string;
  missing_fields: string[];
}

export interface SecDisclosures {
  sections: { business: string; risk_factors: string; management_discussion: string };
  filings: Array<{ form: string; filing_date?: string | null; report_date?: string | null; url: string }>;
  sources: SourceRef[];
  errors?: Array<{ tool: string; form?: string; message: string }>;
  diagnostics?: Array<{ form: string; text_length: number; reported_length?: number | null; truncated?: boolean; headings: string[]; preview: string }>;
  missing_sections: string[];
}

export interface FutureAnalysis {
  business_lines: string[];
  growth_engines: string[];
  bottleneck: string;
  leading_indicators: string[];
  falsification_conditions: string[];
  scenarios: { bull: string; base: string; bear: string };
  valuation_assumptions: string;
  evidence_refs: string[];
}

export interface ThesisVersion { id: string; symbol: string; version: number; horizon?: string; core_logic?: string; catalysts: string[]; leading_indicators: string[]; risks: string[]; falsification_conditions: string[]; evidence_refs: string[]; created_at: string; }
export interface Strategy { id: string; symbol: string; name: string; status: string; thesis_id?: string | null; entry: RuleCondition[]; exit: RuleCondition[]; position_size?: number; fee_rate?: number; slippage_rate?: number; direction?: "long" | "short"; entry_logic?: "all" | "any"; exit_logic?: "all" | "any"; take_profit_pct?: number | null; stop_loss_pct?: number | null; max_holding_days?: number | null; }
export interface StrategyVersion extends Strategy { strategy_id: string; version: number; confirmed_at: string; }
export interface RuleCondition { indicator: string; operator: string; value: string | number; }
export interface Job { id: string; kind: string; status: string; progress: number; result?: { backtest_id?: string } | null; error?: string | null; }
export interface BacktestResult { id: string; strategy_version_id: string; metrics: Record<string, number | null>; trades: Array<Record<string, unknown>>; equity_curve: Array<{ date: string; value: number }>; manifest: Record<string, unknown>; }
export interface Signal { strategy_version_id: string; thesis_id?: string | null; strategy_name?: string; symbol: string; status: string; date?: string; close?: number; entry?: boolean; exit?: boolean; error?: string; }
export interface PaperPosition { symbol: string; direction: "long" | "short"; shares: number; entry_price: number; entry_date?: string; }
export interface PaperTrade { type: "entry" | "exit"; strategy_version_id: string; symbol: string; direction: "long" | "short"; date: string; price: number; shares: number; amount: number; fee: number; reason?: string; }
export interface PaperTradeRecord { id: string; portfolio_id: string; portfolio_name: string; symbol?: string; direction?: "long" | "short"; entry_strategy: string; entry_price?: number | null; entry_time?: string | null; exit_price?: number | null; exit_time?: string | null; exit_reason?: string; exit_remark?: string; investment_thesis?: ThesisVersion | null; shares?: number; pnl?: number | null; return_pct?: number | null; }
export interface PaperPositionValuation { market_price: number; market_value: number; unrealized_pnl: number; unrealized_pnl_pct?: number | null; as_of?: string | null; }
export interface PaperPortfolioValuation { cash: number; gross_position_value: number; net_position_value: number; total_assets: number; unrealized_pnl: number; total_return_pct?: number | null; total_position_ratio: number; as_of?: string | null; prices: Record<string, number>; positions: Record<string, PaperPositionValuation>; }
export interface PaperPortfolio { id: string; name: string; initial_cash: number; strategy_version_ids: string[]; cash?: number; positions?: Record<string, PaperPosition>; trades?: PaperTrade[]; valuation?: PaperPortfolioValuation; created_at: string; updated_at: string; }
export interface PaperRebalanceAction { type: "entry" | "exit" | "none"; strategy_version_id?: string; symbol?: string; direction?: "long" | "short"; date?: string; price?: number; shares?: number; amount?: number; fee?: number; reason: string; }

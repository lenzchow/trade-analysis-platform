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
  diagnostics?: Array<{ form: string; text_length: number; headings: string[]; preview: string }>;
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

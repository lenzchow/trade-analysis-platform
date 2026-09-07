import type { BacktestResult, Job, PaperPortfolio, PaperRebalanceAction, PaperTradeRecord, RuleCondition, Signal, Strategy, StrategyVersion, ThesisVersion } from "./types";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, { headers: { "Content-Type": "application/json" }, ...init });
  if (!response.ok) { const body = await response.json().catch(() => ({})); throw new Error(body.detail ?? `${response.status} ${response.statusText}`); }
  return response.json() as Promise<T>;
}

export const listTheses = (symbol: string) => request<ThesisVersion[]>(`/api/theses?symbol=${encodeURIComponent(symbol)}`);
export const createThesis = (symbol: string, payload: Partial<ThesisVersion>) => request<ThesisVersion>(`/api/assets/${encodeURIComponent(symbol)}/theses`, { method: "POST", body: JSON.stringify(payload) });
export const deleteThesis = (id: string) => request<{ deleted: boolean; id: string }>(`/api/theses/${encodeURIComponent(id)}`, { method: "DELETE" });
export const listStrategies = (symbol?: string) => request<Strategy[]>(`/api/strategies${symbol ? `?symbol=${encodeURIComponent(symbol)}` : ""}`);
export const createStrategy = (payload: { symbol: string; name: string; thesis_id?: string; entry: RuleCondition[]; exit: RuleCondition[]; position_size?: number; fee_rate?: number; slippage_rate?: number; direction?: "long" | "short"; entry_logic?: "all" | "any"; exit_logic?: "all" | "any"; take_profit_pct?: number; stop_loss_pct?: number; max_holding_days?: number }) => request<Strategy>("/api/strategies", { method: "POST", body: JSON.stringify(payload) });
export const deleteStrategy = (id: string) => request<{ deleted: boolean; id: string }>(`/api/strategies/${encodeURIComponent(id)}`, { method: "DELETE" });
export const confirmStrategy = (id: string) => request<StrategyVersion>(`/api/strategies/${encodeURIComponent(id)}/confirm`, { method: "POST", body: JSON.stringify({}) });
export const listStrategyVersions = (id: string) => request<StrategyVersion[]>(`/api/strategies/${encodeURIComponent(id)}/versions`);
export const createBacktest = (payload: { strategy_version_id: string; initial_capital: number; start?: string; end?: string }) => request<{ job_id: string; status: string }>("/api/backtests", { method: "POST", body: JSON.stringify(payload) });
export const getJob = (id: string) => request<Job>(`/api/jobs/${encodeURIComponent(id)}`);
export const getBacktest = (id: string) => request<BacktestResult>(`/api/backtests/${encodeURIComponent(id)}`);
export const createPaperPortfolio = (payload: { name: string; initial_cash: number; strategy_version_ids: string[] }) => request<PaperPortfolio>("/api/paper-portfolios", { method: "POST", body: JSON.stringify(payload) });
export const listPaperPortfolios = () => request<PaperPortfolio[]>("/api/paper-portfolios");
export const deletePaperPortfolio = (id: string) => request<{ deleted: boolean; id: string }>(`/api/paper-portfolios/${encodeURIComponent(id)}`, { method: "DELETE" });
export const bindPaperPortfolioStrategies = (id: string, strategy_version_ids: string[]) => request<PaperPortfolio>(`/api/paper-portfolios/${encodeURIComponent(id)}/strategies`, { method: "PUT", body: JSON.stringify({ strategy_version_ids }) });
export const rebalancePaperPortfolio = (id: string, symbol?: string) => request<{ portfolio: PaperPortfolio; actions: PaperRebalanceAction[] }>(`/api/paper-portfolios/${encodeURIComponent(id)}/rebalance`, { method: "POST", body: JSON.stringify(symbol ? { symbol } : {}) });
export const closePaperPortfolioPosition = (id: string, symbol: string) => request<{ portfolio: PaperPortfolio; actions: PaperRebalanceAction[] }>(`/api/paper-portfolios/${encodeURIComponent(id)}/close`, { method: "POST", body: JSON.stringify({ symbol }) });
export const listPaperPortfolioTrades = (id: string) => request<{ portfolio_id: string; portfolio_name: string; trades: PaperTradeRecord[] }>(`/api/paper-portfolios/${encodeURIComponent(id)}/trades`);
export const updatePaperTradeRemark = (portfolioId: string, tradeId: string, remark: string) => request<{ trade: Record<string, unknown> }>(`/api/paper-portfolios/${encodeURIComponent(portfolioId)}/trades/${encodeURIComponent(tradeId)}/remark`, { method: "POST", body: JSON.stringify({ remark }) });
export const deletePaperTrade = (portfolioId: string, tradeId: string) => request<{ deleted: boolean; id: string }>(`/api/paper-portfolios/${encodeURIComponent(portfolioId)}/trades/${encodeURIComponent(tradeId)}`, { method: "DELETE" });
export const listSignals = (symbol: string) => request<Signal[]>(`/api/signals?symbol=${encodeURIComponent(symbol)}`);

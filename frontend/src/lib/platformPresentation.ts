export interface StrategySelectionExposure {
  totalPositionRatio: number;
  isOverLimit: boolean;
}

export function getStrategySelectionExposure(versions: Array<{ id: string; position_size?: number | null }>, selectedIds: string[]): StrategySelectionExposure {
  const selected = versions.filter((version) => selectedIds.includes(version.id));
  const totalPositionRatio = selected.reduce((total, version) => {
    const ratio = Number(version.position_size);
    return total + (Number.isFinite(ratio) ? Math.max(0, ratio) : 0);
  }, 0);
  return { totalPositionRatio, isOverLimit: totalPositionRatio > 1 + 1e-9 };
}

export function visibleThesisVersions<T>(theses: T[], showAll: boolean, limit = 3): T[] {
  return showAll ? theses : theses.slice(0, limit);
}

export function parseThesisList(value: string): string[] {
  return value.split(/[，,\n]/).map((item) => item.trim()).filter(Boolean);
}

export function flattenStrategyVersions<T extends { id: string }>(groups: Array<{ strategyId: string; versions: T[] }>): T[] {
  return groups.flatMap((group) => group.versions);
}

export function toggleSelectAll(ids: string[], selectAll: boolean): string[] {
  return selectAll ? [...ids] : [];
}

export function strategySelectionSummary<T extends { id: string; name?: string | null }>(versions: T[], selectedIds: string[]): string {
  const names = versions.filter((version) => selectedIds.includes(version.id)).map((version) => version.name || "未命名");
  return names.length ? names.join("、") : "请选择策略版本";
}

export function getDropdownMenuLayout(rect: { top: number; bottom: number }, viewportHeight: number, desiredHeight = 240): { placement: "up" | "down"; maxHeight: number } {
  const margin = 12;
  const height = Math.max(56, Math.min(240, desiredHeight));
  const above = Math.max(0, rect.top - margin);
  const below = Math.max(0, viewportHeight - rect.bottom - margin);
  const placement = below >= height || below >= above ? "down" : "up";
  const available = placement === "up" ? above : below;
  return { placement, maxHeight: Math.max(56, Math.min(height, available || height)) };
}

export function sortTradesByEntryDateDesc<T extends { entry_date?: unknown }>(trades: T[]): T[] {
  return [...trades].sort((left, right) => String(right.entry_date ?? "").localeCompare(String(left.entry_date ?? "")));
}

export interface PortfolioExposure {
  grossPositionValue: number;
  netPositionValue: number;
  totalAssets: number;
  totalPositionRatio: number;
  isOverLimit: boolean;
}

export function getPortfolioExposure(portfolio: {
  cash?: number;
  positions?: Record<string, { shares?: number; entry_price?: number; direction?: "long" | "short" }>;
  marketPrices?: Record<string, number>;
}): PortfolioExposure {
  const cash = Number(portfolio.cash ?? 0);
  let grossPositionValue = 0;
  let netPositionValue = 0;
  Object.entries(portfolio.positions ?? {}).forEach(([positionId, position]) => {
    const shares = Number(position.shares ?? 0);
    const marketPrice = Number(portfolio.marketPrices?.[positionId]);
    const price = Number.isFinite(marketPrice) ? marketPrice : Number(position.entry_price ?? 0);
    if (!Number.isFinite(shares) || !Number.isFinite(price) || price < 0) return;
    const notional = Math.abs(shares * price);
    grossPositionValue += notional;
    const signedShares = position.direction === "short" ? -Math.abs(shares) : shares;
    netPositionValue += signedShares * price;
  });
  const totalAssets = Number.isFinite(cash + netPositionValue) ? cash + netPositionValue : 0;
  const totalPositionRatio = totalAssets > 0 && Number.isFinite(grossPositionValue / totalAssets) ? grossPositionValue / totalAssets : 0;
  return { grossPositionValue, netPositionValue, totalAssets, totalPositionRatio, isOverLimit: totalPositionRatio > 1 };
}

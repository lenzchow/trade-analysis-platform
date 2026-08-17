export interface ChartGridLayout {
  top: string;
  height: string;
}

export function chartGridLayout(paneCount: number): ChartGridLayout[] {
  const count = Math.max(0, Math.floor(paneCount));
  const mainHeight = count ? 56 : 82;
  const paneHeight = count ? 32 / count : 0;

  return Array.from({ length: count + 1 }, (_, index) => ({
    top: index === 0 ? "5%" : `${mainHeight + 9 + (index - 1) * paneHeight}%`,
    height: index === 0 ? `${mainHeight}%` : `${Math.max(5, paneHeight - 2)}%`,
  }));
}

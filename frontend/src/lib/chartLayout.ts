export interface ChartGridLayout {
  top: number;
  height: number;
}

export const TECHNICAL_MAIN_HEIGHT = 420;
export const TECHNICAL_PANE_HEIGHT = 130;
export const TECHNICAL_GRID_GAP = 14;
export const TECHNICAL_CHART_TOP = 36;
export const TECHNICAL_CHART_BOTTOM = 44;

export function technicalChartHeight(paneCount: number): number {
  const count = Math.max(0, Math.floor(paneCount));
  const mainHeight = count ? TECHNICAL_MAIN_HEIGHT : 520;
  const gaps = count ? count * TECHNICAL_GRID_GAP : 0;
  return TECHNICAL_CHART_TOP + mainHeight + count * TECHNICAL_PANE_HEIGHT + gaps + TECHNICAL_CHART_BOTTOM;
}

export function chartGridLayout(paneCount: number): ChartGridLayout[] {
  const count = Math.max(0, Math.floor(paneCount));
  const mainHeight = count ? TECHNICAL_MAIN_HEIGHT : 520;
  const layouts: ChartGridLayout[] = [{ top: TECHNICAL_CHART_TOP, height: mainHeight }];
  for (let index = 0; index < count; index += 1) {
    layouts.push({
      top: TECHNICAL_CHART_TOP + mainHeight + TECHNICAL_GRID_GAP + index * (TECHNICAL_PANE_HEIGHT + TECHNICAL_GRID_GAP),
      height: TECHNICAL_PANE_HEIGHT,
    });
  }
  return layouts;
}

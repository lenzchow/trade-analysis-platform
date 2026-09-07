import { describe, expect, it } from "vitest";
import { isChartZoomGesture } from "./chartInteraction";
import { chartGridLayout, technicalChartHeight } from "./chartLayout";
import { formatMetricValue, metricSignal } from "./fundamentalGuidance";
import { calcBollinger, calcKdj, calcMacd, calcMa, calcRsi } from "./indicators";

describe("technical indicators", () => {
  const close = [1, 2, 3, 4, 5, 6];
  const high = [1.5, 2.5, 3.5, 4.5, 5.5, 6.5];
  const low = [0.5, 1.5, 2.5, 3.5, 4.5, 5.5];

  it("calculates a simple moving average with a warm-up null", () => {
    expect(calcMa(close, 3)).toEqual([null, null, 2, 3, 4, 5]);
  });

  it("calculates Bollinger bands around the moving average", () => {
    const result = calcBollinger(close, 3, 2);
    expect(result.middle[2]).toBe(2);
    expect(result.upper[2]).toBeCloseTo(3.63299, 4);
    expect(result.lower[2]).toBeCloseTo(0.36701, 4);
  });

  it("calculates MACD, RSI and KDJ without non-finite values", () => {
    const macd = calcMacd(close, 3, 5, 2);
    const rsi = calcRsi(close, 3);
    const kdj = calcKdj(high, low, close, 3);
    for (const series of [macd.dif, macd.signal, macd.histogram, rsi, kdj.k, kdj.d, kdj.j]) {
      expect(series.every((value) => value === null || Number.isFinite(value))).toBe(true);
    }
    expect(rsi[3]).toBe(100);
    expect(kdj.k[2]).toBeCloseTo(83.3333, 3);
  });
});

describe("technical chart layout", () => {
  it("gives the price chart most of the available height", () => {
    const grids = chartGridLayout(1);
    expect(grids[0]).toEqual({ top: 36, height: 420 });
    expect(grids[1]).toEqual({ top: 470, height: 130 });
    expect(technicalChartHeight(4)).toBeGreaterThan(technicalChartHeight(1));
  });

  it("leaves regular wheel scrolling to the page", () => {
    expect(isChartZoomGesture({ ctrlKey: false, metaKey: false })).toBe(false);
    expect(isChartZoomGesture({ ctrlKey: true, metaKey: false })).toBe(true);
  });

  it("formats ratios and gives beginner-friendly reference signals", () => {
    expect(formatMetricValue("roe", 1.52)).toBe("152.0%");
    expect(formatMetricValue("leverage", 1.23)).toBe("1.23x");
    expect(metricSignal("gross_margin", 0.469)).toBe("偏强");
    expect(metricSignal("gross_margin", 0.12)).toBe("偏弱");
  });
});

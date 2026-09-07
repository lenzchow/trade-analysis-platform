import { describe, expect, it } from "vitest";
import { flattenStrategyVersions, getDropdownMenuLayout, getPortfolioExposure, getStrategySelectionExposure, parseThesisList, sortTradesByEntryDateDesc, strategySelectionSummary, toggleSelectAll, visibleThesisVersions } from "./platformPresentation";

describe("platform presentation helpers", () => {
  it("shows only the latest three thesis versions until expanded", () => {
    const theses = Array.from({ length: 5 }, (_, index) => ({ version: 5 - index }));

    expect(visibleThesisVersions(theses, false)).toHaveLength(3);
    expect(visibleThesisVersions(theses, false)[0].version).toBe(5);
    expect(visibleThesisVersions(theses, true)).toHaveLength(5);
  });

  it("parses comma- or line-separated thesis fields into trimmed evidence items", () => {
    expect(parseThesisList("新品发布， 行业扩张\n海外收入增长,  ")).toEqual(["新品发布", "行业扩张", "海外收入增长"]);
  });

  it("sorts trades by entry date descending without mutating the source", () => {
    const trades = [{ entry_date: "2024-01-02" }, { entry_date: "2025-03-01" }, { entry_date: "2023-06-10" }];

    expect(sortTradesByEntryDateDesc(trades).map((trade) => trade.entry_date)).toEqual(["2025-03-01", "2024-01-02", "2023-06-10"]);
    expect(trades[0].entry_date).toBe("2024-01-02");
  });

  it("keeps confirmed versions from every strategy", () => {
    const versions = flattenStrategyVersions([
      { strategyId: "one", versions: [{ id: "one-v1" }] },
      { strategyId: "two", versions: [{ id: "two-v1" }] },
    ]);

    expect(versions.map((version) => version.id)).toEqual(["one-v1", "two-v1"]);
  });

  it("selects all or clears all strategy versions", () => {
    expect(toggleSelectAll(["one-v1", "two-v1"], true)).toEqual(["one-v1", "two-v1"]);
    expect(toggleSelectAll(["one-v1", "two-v1"], false)).toEqual([]);
  });

  it("summarizes selected strategy versions for a collapsed multi-select", () => {
    const versions = [{ id: "one-v1", name: "均线择时" }, { id: "two-v1", name: "突破策略" }];

    expect(strategySelectionSummary(versions, ["one-v1"])).toBe("均线择时");
    expect(strategySelectionSummary(versions, ["one-v1", "two-v1"])).toBe("均线择时、突破策略");
    expect(strategySelectionSummary(versions, [])).toBe("请选择策略版本");
  });

  it("calculates selected strategy position ratios and flags totals above 100%", () => {
    const versions = [
      { id: "long-v1", position_size: 0.5 },
      { id: "short-v1", position_size: 0.75 },
      { id: "missing-v1" },
    ];

    expect(getStrategySelectionExposure(versions, ["long-v1", "short-v1"])).toEqual({ totalPositionRatio: 1.25, isOverLimit: true });
    expect(getStrategySelectionExposure(versions, ["long-v1", "missing-v1"])).toEqual({ totalPositionRatio: 0.5, isOverLimit: false });
  });

  it("opens the strategy menu upward when the viewport bottom has insufficient space", () => {
    expect(getDropdownMenuLayout({ top: 680, bottom: 720 }, 760, 240)).toEqual({ placement: "up", maxHeight: 240 });
    expect(getDropdownMenuLayout({ top: 80, bottom: 120 }, 760, 240)).toEqual({ placement: "down", maxHeight: 240 });
  });

  it("calculates gross portfolio exposure and flags leverage above 100%", () => {
    const exposure = getPortfolioExposure({
      cash: 100,
      positions: {
        long: { shares: 100, entry_price: 10, direction: "long" },
        short: { shares: 90, entry_price: 10, direction: "short" },
      },
    });

    expect(exposure.grossPositionValue).toBe(1900);
    expect(exposure.totalAssets).toBe(200);
    expect(exposure.totalPositionRatio).toBe(9.5);
    expect(exposure.isOverLimit).toBe(true);
  });

  it("uses latest market prices when calculating portfolio exposure", () => {
    const exposure = getPortfolioExposure({
      cash: 500,
      positions: {
        long: { shares: 50, entry_price: 10, direction: "long" },
      },
      marketPrices: { long: 12 },
    });

    expect(exposure.grossPositionValue).toBe(600);
    expect(exposure.netPositionValue).toBe(600);
    expect(exposure.totalAssets).toBe(1100);
  });

  it("returns a stable zero exposure for an empty or invalid portfolio", () => {
    expect(getPortfolioExposure({ cash: 100, positions: {} })).toEqual({
      grossPositionValue: 0,
      netPositionValue: 0,
      totalAssets: 100,
      totalPositionRatio: 0,
      isOverLimit: false,
    });
    expect(getPortfolioExposure({ cash: 0, positions: { broken: { shares: 10, entry_price: 0 } } }).totalPositionRatio).toBe(0);
  });

});

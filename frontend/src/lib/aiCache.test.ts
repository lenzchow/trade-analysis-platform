import { describe, expect, it } from "vitest";
import { aiCacheKey, readAiCache, writeAiCache } from "./aiCache";

describe("AI report cache", () => {
  it("按解读类型、标的和技术选项生成独立缓存键", () => {
    expect(aiCacheKey("fundamentals", "aapl")).toBe("ai-report:v1:fundamentals:AAPL");
    expect(aiCacheKey("technical", "AAPL", "1y:1D:ma5,ma50:volume:doji")).toBe("ai-report:v1:technical:AAPL:1y:1D:ma5,ma50:volume:doji");
  });

  it("保存生成时间和分析依据，并能读回报告", () => {
    const storage = new Map<string, string>();
    const fakeStorage = {
      getItem: (key: string) => storage.get(key) ?? null,
      setItem: (key: string, value: string) => storage.set(key, value),
    };
    const value = { result: { available: true }, generated_at: "2026-08-23T00:00:00.000Z", basis: ["财务数据截至 2026-08-22"] };
    writeAiCache(fakeStorage, "key", value);
    expect(readAiCache<typeof value.result>(fakeStorage, "key")).toEqual(value);
  });
});

import { describe, expect, it } from "vitest";
import { aiActionLabel, aiStatusLabel } from "./aiPresentation";

describe("AI action labels", () => {
  it("明确区分首次 AI 解读、重新 AI 解读和生成状态", () => {
    expect(aiActionLabel(false, false)).toBe("AI解读");
    expect(aiActionLabel(true, false)).toBe("重新AI解读");
    expect(aiActionLabel(false, true)).toBe("AI解读中…");
    expect(aiStatusLabel(false)).toBe("未生成");
    expect(aiStatusLabel(true)).toBe("已生成");
  });
});

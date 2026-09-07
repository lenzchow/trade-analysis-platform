import { describe, expect, it } from "vitest";
import { comparisonHelp, createRuleCondition, parseOptionalPercent } from "./strategyRules";

describe("strategy rule values", () => {
  it("converts numeric comparison values while preserving indicator codes", () => {
    expect(createRuleCondition("close", ">", " 200 ")).toEqual({ indicator: "close", operator: ">", value: 200 });
    expect(createRuleCondition("close", "crosses_above", "ma200")).toEqual({ indicator: "close", operator: "crosses_above", value: "ma200" });
  });

  it("explains which comparison value is expected", () => {
    expect(comparisonHelp("crosses_above")).toContain("指标代码");
    expect(comparisonHelp(">")).toContain("固定数值");
  });

  it("parses optional percentage inputs", () => {
    expect(parseOptionalPercent("10")).toBe(0.1);
    expect(parseOptionalPercent(" ")).toBeUndefined();
  });
});

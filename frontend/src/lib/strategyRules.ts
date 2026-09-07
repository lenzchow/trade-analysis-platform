import type { RuleCondition } from "./types";

export function comparisonHelp(operator: string) {
  return operator.startsWith("crosses")
    ? "上穿或下穿需要比较两条序列，通常填指标代码，例如 ma20、ma50；也可填固定数值。"
    : "大于或小于通常比较固定数值，例如 200、0；需要时也可填指标代码。";
}

export function createRuleCondition(indicator: string, operator: string, value: string): RuleCondition {
  const trimmed = value.trim();
  const numericValue = Number(trimmed);
  return {
    indicator,
    operator,
    value: trimmed !== "" && Number.isFinite(numericValue) ? numericValue : trimmed,
  };
}

export function parseOptionalPercent(value: string): number | undefined {
  const trimmed = value.trim();
  if (!trimmed) return undefined;
  const parsed = Number(trimmed);
  return Number.isFinite(parsed) && parsed >= 0 ? parsed / 100 : undefined;
}

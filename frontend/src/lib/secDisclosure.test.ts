import { describe, expect, it } from "vitest";
import { formatDisclosureStatus, formatSecItemLabels } from "./secDisclosure";

describe("SEC disclosure presentation", () => {
  it("只把 SEC Item 编号转换成中文章节编号，不暴露英文标题", () => {
    expect(formatSecItemLabels([
      "Item 1. Business 1",
      "Item 1A. Risk Factors 5",
      "Item 7. Management's Discussion and Analysis 21",
      "Item 1A. Risk Factors 5",
    ])).toEqual(["项目 1", "项目 1A", "项目 7"]);
  });

  it("用中文说明正文是否被 MCP 截断", () => {
    expect(formatDisclosureStatus({ text_length: 7_711, reported_length: 211_847, truncated: true }))
      .toBe("正文已截断：当前读取 7,711 字符，原文约 211,847 字符");
    expect(formatDisclosureStatus({ text_length: 6_200, truncated: false }))
      .toBe("正文已读取：6,200 字符，未发现截断标记");
  });
});

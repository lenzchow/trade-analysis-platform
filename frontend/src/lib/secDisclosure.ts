export interface DisclosureDiagnosticLike {
  text_length: number;
  reported_length?: number | null;
  truncated?: boolean;
}

function itemCode(value: string): string | null {
  const match = value
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .match(/\bItem\s+([0-9]+[A-Z]?)(?:\b|\.)/i);
  return match ? match[1].toUpperCase() : null;
}

export function formatSecItemLabels(headings: string[]): string[] {
  return Array.from(new Set(headings.map(itemCode).filter((code): code is string => Boolean(code))))
    .map((code) => `项目 ${code}`);
}

export function formatDisclosureStatus(item: DisclosureDiagnosticLike): string {
  const current = item.text_length.toLocaleString();
  if (item.truncated && item.reported_length) {
    return `正文已截断：当前读取 ${current} 字符，原文约 ${item.reported_length.toLocaleString()} 字符`;
  }
  if (item.truncated) return `正文已截断：当前读取 ${current} 字符`;
  return `正文已读取：${current} 字符，未发现截断标记`;
}

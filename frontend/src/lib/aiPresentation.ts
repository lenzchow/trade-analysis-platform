export function aiActionLabel(hasReport: boolean, loading: boolean): string {
  if (loading) return "AI解读中…";
  return hasReport ? "重新AI解读" : "AI解读";
}

export function aiStatusLabel(hasReport: boolean): string {
  return hasReport ? "已生成" : "未生成";
}

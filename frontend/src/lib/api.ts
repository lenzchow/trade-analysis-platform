import type { AssetRef, FundamentalReport, TechnicalSnapshot, AiInterpretation } from "./types";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, { headers: { "Content-Type": "application/json" }, ...init });
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json();
      detail = body.detail ?? detail;
    } catch {
      // Keep the HTTP status when the server did not return JSON.
    }
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

export const searchAssets = (query: string) => request<AssetRef[]>(`/api/search?q=${encodeURIComponent(query)}`);

export const fetchFundamentals = (symbol: string, assetType?: string, analyze = false) =>
  request<FundamentalReport>(`/api/assets/${encodeURIComponent(symbol)}/fundamentals`, {
    method: "POST",
    body: JSON.stringify({ force: true, asset_type: assetType ?? null, analyze }),
  });

export const fetchTechnical = (symbol: string, range: string, interval = "1D") =>
  request<TechnicalSnapshot>(`/api/assets/${encodeURIComponent(symbol)}/technical?range=${range}&interval=${interval}`);

export const fetchTechnicalInterpretation = (
  symbol: string,
  payload: { range: string; interval?: string; indicators: string[]; patterns: string[]; evidence: Record<string, unknown> },
) =>
  request<{ available: boolean; message?: string | null; sections: AiInterpretation["sections"] }>(
    `/api/assets/${encodeURIComponent(symbol)}/technical-interpretation`,
    { method: "POST", body: JSON.stringify(payload) },
  );

export interface AiCacheStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

export interface CachedAiResult<T> {
  result: T;
  generated_at: string;
  basis: string[];
}

export function aiCacheKey(kind: "fundamentals" | "technical", symbol: string, variant?: string): string {
  const base = `ai-report:v1:${kind}:${symbol.trim().toUpperCase()}`;
  return variant ? `${base}:${variant}` : base;
}

export function readAiCache<T>(storage: AiCacheStorage | undefined, key: string): CachedAiResult<T> | null {
  if (!storage) return null;
  try {
    const raw = storage.getItem(key);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as CachedAiResult<T>;
    if (!parsed || typeof parsed !== "object" || typeof parsed.generated_at !== "string" || !Array.isArray(parsed.basis) || !("result" in parsed)) return null;
    return parsed;
  } catch {
    return null;
  }
}

export function writeAiCache<T>(storage: AiCacheStorage | undefined, key: string, value: CachedAiResult<T>): void {
  if (!storage) return;
  try {
    storage.setItem(key, JSON.stringify(value));
  } catch {
    // Storage can be unavailable or full; the current response remains usable.
  }
}

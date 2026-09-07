export type NullableSeries = Array<number | null>;

const finite = (value: number): number | null => (Number.isFinite(value) ? value : null);

export function calcMa(values: number[], period: number): NullableSeries {
  const result: NullableSeries = values.map(() => null);
  if (period <= 0) return result;
  for (let index = period - 1; index < values.length; index += 1) {
    const window = values.slice(index - period + 1, index + 1);
    result[index] = finite(window.reduce((sum, value) => sum + value, 0) / period);
  }
  return result;
}

export function calcBollinger(values: number[], period = 20, multiplier = 2) {
  const middle = calcMa(values, period);
  const upper: NullableSeries = values.map(() => null);
  const lower: NullableSeries = values.map(() => null);
  for (let index = period - 1; index < values.length; index += 1) {
    const window = values.slice(index - period + 1, index + 1);
    const mean = middle[index];
    if (mean === null) continue;
    const variance = window.reduce((sum, value) => sum + (value - mean) ** 2, 0) / period;
    const deviation = Math.sqrt(variance);
    upper[index] = finite(mean + multiplier * deviation);
    lower[index] = finite(mean - multiplier * deviation);
  }
  return { middle, upper, lower };
}

function ema(values: number[], period: number): NullableSeries {
  const result: NullableSeries = values.map(() => null);
  if (period <= 0 || values.length < period) return result;
  let previous = values.slice(0, period).reduce((sum, value) => sum + value, 0) / period;
  result[period - 1] = previous;
  const alpha = 2 / (period + 1);
  for (let index = period; index < values.length; index += 1) {
    previous = values[index] * alpha + previous * (1 - alpha);
    result[index] = finite(previous);
  }
  return result;
}

export function calcMacd(values: number[], fast = 12, slow = 26, signal = 9) {
  const fastEma = ema(values, fast);
  const slowEma = ema(values, slow);
  const dif: NullableSeries = values.map((_, index) =>
    fastEma[index] === null || slowEma[index] === null ? null : fastEma[index]! - slowEma[index]!,
  );
  const compactDif = dif.filter((value): value is number => value !== null);
  const compactSignal = ema(compactDif, signal);
  const dea: NullableSeries = dif.map(() => null);
  let compactIndex = 0;
  dif.forEach((value, index) => {
    if (value !== null) {
      dea[index] = compactSignal[compactIndex] ?? null;
      compactIndex += 1;
    }
  });
  const histogram = dif.map((value, index) => (value === null || dea[index] === null ? null : (value - dea[index]!) * 2));
  return { dif, signal: dea, histogram };
}

export function calcRsi(values: number[], period = 14): NullableSeries {
  const result: NullableSeries = values.map(() => null);
  if (values.length <= period || period <= 0) return result;
  let gains = 0;
  let losses = 0;
  for (let index = 1; index <= period; index += 1) {
    const change = values[index] - values[index - 1];
    gains += Math.max(change, 0);
    losses += Math.max(-change, 0);
  }
  const compute = () => (losses === 0 ? 100 : 100 - 100 / (1 + gains / losses));
  result[period] = finite(compute());
  for (let index = period + 1; index < values.length; index += 1) {
    const change = values[index] - values[index - 1];
    gains = (gains * (period - 1) + Math.max(change, 0)) / period;
    losses = (losses * (period - 1) + Math.max(-change, 0)) / period;
    result[index] = finite(compute());
  }
  return result;
}

export function calcKdj(high: number[], low: number[], close: number[], period = 9, smoothK = 3, smoothD = 3) {
  const raw: NullableSeries = close.map((_, index) => {
    if (index < period - 1) return null;
    const highest = Math.max(...high.slice(index - period + 1, index + 1));
    const lowest = Math.min(...low.slice(index - period + 1, index + 1));
    return highest === lowest ? 50 : ((close[index] - lowest) / (highest - lowest)) * 100;
  });
  const k: NullableSeries = close.map(() => null);
  const d: NullableSeries = close.map(() => null);
  let previousK: number | null = null;
  let previousD: number | null = null;
  raw.forEach((value, index) => {
    if (value === null) return;
    previousK = previousK === null ? value : ((smoothK - 1) * previousK + value) / smoothK;
    previousD = previousD === null ? previousK : ((smoothD - 1) * previousD + previousK) / smoothD;
    k[index] = finite(previousK);
    d[index] = finite(previousD);
  });
  const j = k.map((value, index) => (value === null || d[index] === null ? null : finite(3 * value - 2 * d[index]!)));
  return { k, d, j };
}

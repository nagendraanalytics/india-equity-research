/** Axis helpers shared by the charts: round tick values, readable numbers, evenly spread labels. */

const STEPS = [1, 2, 2.5, 5, 10];

/** About `target` round values between lo and hi (inclusive), never more than target + 2. */
export function niceTicks(lo: number, hi: number, target = 5): number[] {
  if (!Number.isFinite(lo) || !Number.isFinite(hi) || hi <= lo) return Number.isFinite(lo) ? [lo] : [];
  const raw = (hi - lo) / Math.max(1, target - 1);
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  let step = mag;
  for (const s of STEPS) if (s * mag <= raw) step = s * mag;
  let ticks = ticksFor(lo, hi, step);
  while (ticks.length > target + 2) { step = nextStep(step); ticks = ticksFor(lo, hi, step); }
  return ticks;
}

function nextStep(step: number): number {
  const mag = Math.pow(10, Math.floor(Math.log10(step)));
  const i = STEPS.findIndex((s) => Math.abs(s * mag - step) < mag * 1e-6);
  return i >= 0 && i < STEPS.length - 1 ? STEPS[i + 1] * mag : step * 2;
}

function ticksFor(lo: number, hi: number, step: number): number[] {
  const out: number[] = [];
  for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + step * 1e-9; v += step) out.push(Math.round(v / step) * step);
  return out;
}

/** 1,250 -> "1.3K", 10,664,300 -> "10.7M"; small numbers keep a sensible number of decimals. */
export function shortNum(v: number): string {
  const a = Math.abs(v);
  if (a >= 1e9) return trim(v / 1e9) + "B";
  if (a >= 1e6) return trim(v / 1e6) + "M";
  if (a >= 1e4) return trim(v / 1e3) + "K";
  if (a >= 100) return v.toFixed(0);
  if (a >= 10) return trim(v, 1);
  return trim(v, 2);
}
const trim = (v: number, d = 1) => String(Number(v.toFixed(d)));

/** Full number for a tooltip: thousands separators, up to two decimals. */
export function fullNum(v: number): string {
  return v.toLocaleString("en-IN", { maximumFractionDigits: 2 });
}

/** `count` indices spread evenly over 0..n-1, always including the first and the last. */
export function spreadIndices(n: number, count: number): number[] {
  if (n <= 0) return [];
  if (n <= count) return Array.from({ length: n }, (_, i) => i);
  return Array.from({ length: count }, (_, k) => Math.round((k * (n - 1)) / (count - 1)));
}

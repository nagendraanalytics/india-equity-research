import type { StockItem } from "./types";

// PLACEHOLDER thresholds on the 0-100 price score; not calibrated.
export const STRONG_AT = 60;
export const WEAK_AT = 40;
export const CAP_COLS = ["Large", "Mid", "Small", "Unclassified"] as const;

export type Cell = { avg: number; n: number };

export function capLabel(s: StockItem): string {
  return s.cap_class ?? "Unclassified";
}

/** sector -> cap class -> mean price score (long-term) of the companies that have one. */
export function sectorCapMatrix(items: StockItem[]): Record<string, Record<string, Cell>> {
  const sums: Record<string, Record<string, { t: number; n: number }>> = {};
  for (const s of items) {
    if (s.price_long_score === null || !s.sector) continue;
    const row = (sums[s.sector] ??= {});
    const c = (row[capLabel(s)] ??= { t: 0, n: 0 });
    c.t += s.price_long_score;
    c.n += 1;
  }
  const out: Record<string, Record<string, Cell>> = {};
  for (const [sector, caps] of Object.entries(sums)) {
    out[sector] = {};
    for (const [cap, c] of Object.entries(caps)) out[sector][cap] = { avg: Math.round(c.t / c.n), n: c.n };
  }
  return out;
}

export function breadth(items: StockItem[]) {
  const r = { strong: 0, neutral: 0, weak: 0, unscored: 0 };
  for (const s of items) {
    const v = s.price_long_score;
    if (v === null) r.unscored += 1;
    else if (v >= STRONG_AT) r.strong += 1;
    else if (v <= WEAK_AT) r.weak += 1;
    else r.neutral += 1;
  }
  return r;
}

export function strongestWeakest(items: StockItem[], n: number) {
  const scored = items.filter((s) => s.price_long_score !== null);
  const byScore = (a: StockItem, b: StockItem) =>
    (b.price_long_score as number) - (a.price_long_score as number) || a.name.localeCompare(b.name);
  const sorted = [...scored].sort(byScore);
  return { strongest: sorted.slice(0, n), weakest: sorted.slice(-n).reverse() };
}

/** Biggest one-day risers and fallers among companies that have a daily change. */
export function gainersLosers(items: StockItem[], n: number) {
  const have = items.filter((s) => s.chg_1d_pct !== null);
  const up = [...have].sort((a, b) => (b.chg_1d_pct as number) - (a.chg_1d_pct as number) || a.name.localeCompare(b.name));
  const down = [...have].sort((a, b) => (a.chg_1d_pct as number) - (b.chg_1d_pct as number) || a.name.localeCompare(b.name));
  return { gainers: up.slice(0, n), losers: down.slice(0, n) };
}

export function pct(v: number | null): string {
  return v === null ? "—" : `${v > 0 ? "+" : ""}${(Math.round(v * 10) / 10).toFixed(1)}%`;
}

export type Mood = { tone: "strong" | "weak" | "mixed" | "none"; label: string; text: string };

/** One plain-English verdict from the strong/weak counts. Leads when one side has 1.5x the other. */
export function marketMood(b: { strong: number; neutral: number; weak: number; unscored: number }): Mood {
  const scored = b.strong + b.neutral + b.weak;
  if (scored === 0) return { tone: "none", label: "No data yet", text: "Companies are not scored yet. Run the price scoring to fill this in." };
  const detail = `${b.strong} of ${scored} scored companies are strong and ${b.weak} are weak.`;
  if (b.strong >= b.weak * 1.5 && b.strong > b.weak) return { tone: "strong", label: "Strong", text: detail };
  if (b.weak >= b.strong * 1.5 && b.weak > b.strong) return { tone: "weak", label: "Weak", text: detail };
  return { tone: "mixed", label: "Mixed", text: detail };
}

export type SectorStat = { n: number; scored: number; strong: number; weak: number; avg1d: number | null; avg1m: number | null };

/** Per-sector counts of strong and weak price scores and the mean daily and monthly change. */
export function sectorPriceStats(items: StockItem[]): Record<string, SectorStat> {
  const acc: Record<string, SectorStat & { d: number[]; m: number[] }> = {};
  for (const s of items) {
    if (!s.sector) continue;
    const a = (acc[s.sector] ??= { n: 0, scored: 0, strong: 0, weak: 0, avg1d: null, avg1m: null, d: [], m: [] });
    a.n += 1;
    if (s.price_long_score !== null) {
      a.scored += 1;
      if (s.price_long_score >= STRONG_AT) a.strong += 1;
      else if (s.price_long_score <= WEAK_AT) a.weak += 1;
    }
    if (s.chg_1d_pct !== null) a.d.push(s.chg_1d_pct);
    if (s.chg_1m_pct !== null) a.m.push(s.chg_1m_pct);
  }
  const mean = (v: number[]) => (v.length ? Math.round((v.reduce((x, y) => x + y, 0) / v.length) * 10) / 10 : null);
  const out: Record<string, SectorStat> = {};
  for (const [k, a] of Object.entries(acc)) out[k] = { n: a.n, scored: a.scored, strong: a.strong, weak: a.weak, avg1d: mean(a.d), avg1m: mean(a.m) };
  return out;
}

/** Up to three plain sentences for a first-time reader: market mood, leading sector, biggest riser and faller. */
export function todayHighlights(items: StockItem[]): string[] {
  const out: string[] = [];
  const b = breadth(items);
  const { gainers, losers } = gainersLosers(items, 1);
  if (b.strong + b.neutral + b.weak === 0 && gainers.length === 0) {
    return ["Prices and scores are not loaded yet. They fill in after the nightly price scoring."];
  }
  const mood = marketMood(b);
  if (mood.tone !== "none") out.push(`The market looks ${mood.label.toLowerCase()} today: ${mood.text}`);
  const withMove = Object.entries(sectorPriceStats(items)).filter((e): e is [string, SectorStat & { avg1d: number }] => e[1].avg1d !== null);
  if (withMove.length > 0) {
    const [name, st] = withMove.sort((a, c) => c[1].avg1d - a[1].avg1d || a[0].localeCompare(c[0]))[0];
    out.push(`${name} is leading today, ${st.avg1d >= 0 ? "up" : "down"} ${Math.abs(st.avg1d).toFixed(1)}% on average.`);
  }
  if (gainers.length > 0 && losers.length > 0) {
    out.push(`${gainers[0].name} rose the most today (${pct(gainers[0].chg_1d_pct)}) and ${losers[0].name} fell the most (${pct(losers[0].chg_1d_pct)}).`);
  }
  return out;
}

export type DiscoverList = { id: "steady" | "rising" | "weak"; title: string; help: string; items: StockItem[] };

/** Curated idea lists for people who do not know where to start. Each holds at most six stocks. */
export function discoverLists(items: StockItem[]): DiscoverList[] {
  const top = (rows: StockItem[]) => rows.slice(0, 6);
  const steady = items.filter((s) => (s.long_term_score ?? -1) >= STRONG_AT && s.confidence === "high")
    .sort((a, b) => b.long_term_score! - a.long_term_score!);
  const rising = items.filter((s) => (s.chg_1m_pct ?? 0) > 0).sort((a, b) => b.chg_1m_pct! - a.chg_1m_pct!);
  const weak = items.filter((s) => s.rating === "reduce" || s.rating === "avoid")
    .sort((a, b) => (a.long_term_score ?? 100) - (b.long_term_score ?? 100));
  return [
    { id: "steady", title: "Strong and steady", help: "Good overall scores backed by strong, recent data.", items: top(steady) },
    { id: "rising", title: "Rising this month", help: "Share prices that gained the most over the last month.", items: top(rising) },
    { id: "weak", title: "Looking weak", help: "Companies whose signals mostly point the wrong way. Worth knowing about.", items: top(weak) },
  ];
}

const noView = (s: StockItem) => !s.rating || /insufficient/i.test(s.rating);

/** How many companies have a real research rating, and how sure we are. */
export function researchSnapshot(items: StockItem[]) {
  const byConfidence: Record<string, number> = { high: 0, medium: 0, low: 0, none: 0 };
  for (const s of items) byConfidence[s.confidence && s.confidence in byConfidence ? s.confidence : "none"] += 1;
  const insufficient = items.filter(noView).length;
  return { total: items.length, rated: items.length - insufficient, insufficient, scored: items.filter((s) => s.long_term_score !== null).length, byConfidence };
}

/** Highest and lowest long-term research scores. */
export function scoreLeaders(items: StockItem[], n: number) {
  const sorted = items.filter((s) => s.long_term_score !== null)
    .sort((a, b) => (b.long_term_score as number) - (a.long_term_score as number) || a.name.localeCompare(b.name));
  return { top: sorted.slice(0, n), bottom: sorted.slice(-n).reverse() };
}

/** One line per sector: average long-term score and the best and worst company. */
export function sectorScorecard(items: StockItem[]) {
  const by: Record<string, StockItem[]> = {};
  for (const s of items) if (s.long_term_score !== null) (by[s.sector ?? "Unclassified"] ??= []).push(s);
  return Object.entries(by).map(([sector, rows]) => {
    const sorted = [...rows].sort((a, b) => (b.long_term_score as number) - (a.long_term_score as number) || a.name.localeCompare(b.name));
    const avg = rows.reduce((t, s) => t + (s.long_term_score as number), 0) / rows.length;
    return { sector, n: rows.length, avg: Math.round(avg * 10) / 10, best: sorted[0].name, worst: sorted[sorted.length - 1].name };
  }).sort((a, b) => b.avg - a.avg);
}

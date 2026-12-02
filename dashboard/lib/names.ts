const PLAIN: Record<string, string> = {
  rnd_intensity: "R&D spend",
  price_vs_sma200: "Price vs 200-day average",
  price_vs_sma50: "Price vs 50-day average",
  sma50_vs_sma200: "50-day vs 200-day average",
  usfda_observations: "USFDA observations",
  momentum_3m: "3-month momentum",
  momentum_12m_skip_1m: "12-month momentum (latest month left out)",
  rsi14: "RSI (14-day)",
  pe_ratio: "Price to earnings (P/E)",
  profit_growth: "Profit growth (year on year)",
  roce: "Return on capital (ROCE)",
};

/** A readable name for an indicator id. */
export function metricName(m: string): string {
  if (PLAIN[m]) return PLAIN[m];
  const t = m.replace(/_/g, " ");
  return t.charAt(0).toUpperCase() + t.slice(1);
}

/** Join sentence-like items with "; " without leaving stray full stops. */
export function joinClauses(items: string[]): string {
  return items.map((s) => s.trim().replace(/[.;]+$/, "")).join("; ");
}

/** If the given texts cite more than one reporting period (e.g. "Q1 FY26" and "Q1 FY27"), say so. */
export function periodNote(texts: string[]): string {
  const found = new Set<string>();
  for (const t of texts) for (const m of t.matchAll(/Q[1-4] FY\d{2}/g)) found.add(m[0]);
  if (found.size < 2) return "";
  const list = [...found].sort();
  return `These lines cite more than one period (${list.join(", ")}); the older ones may be out of date.`;
}

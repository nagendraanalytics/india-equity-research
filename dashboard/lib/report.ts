import { CAP_COLS, STRONG_AT, WEAK_AT, capLabel } from "./market";
import type { StockItem } from "./types";

export type ReportTable = { head: string[]; rows: string[][] };
export type ReportSection = { id: string; title: string; paragraphs: string[]; table?: ReportTable };

const RATINGS = ["accumulate", "hold", "reduce", "avoid", "insufficient evidence"];
const NO_SECTOR = "No sector";

const mean = (v: number[]) => v.reduce((a, b) => a + b, 0) / v.length;
const one = (v: number) => v.toFixed(1);
const whole = (v: number) => String(Math.round(v));
const share = (n: number, of: number) => `${Math.round((n / of) * 100)}%`;
const companies = (n: number) => (n === 1 ? "1 company" : `${n} companies`);

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function dayText(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${d} ${MONTHS[m - 1]} ${y}`;
}
const dayNum = (iso: string) => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) / 86400000;
const latestDate = (items: StockItem[]) => items.map((s) => s.as_of).filter((d): d is string => !!d).sort().pop() ?? null;
const signed = (v: number) => `${v > 0 ? "+" : ""}${one(v)}%`;

function median(v: number[]): number {
  const s = [...v].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

type Scored = StockItem & { price_long_score: number };
const byScoreDesc = (a: Scored, b: Scored) => b.price_long_score - a.price_long_score || a.name.localeCompare(b.name);

function bands(scored: Scored[]): ReportTable {
  const edges = [0, 20, 40, 60, 80, 100];
  const rows = edges.slice(0, -1).map((lo, i) => {
    const hi = edges[i + 1];
    const n = scored.filter((s) => s.price_long_score >= lo && (hi === 100 ? s.price_long_score <= hi : s.price_long_score < hi)).length;
    return [`${lo}–${hi}`, String(n), share(n, scored.length)];
  });
  return { head: ["Score band", "Companies", "Share"], rows };
}

function overview(all: StockItem[], scored: Scored[]): ReportSection {
  const latest = latestDate(all);
  const current = latest ? all.filter((s) => s.as_of?.slice(0, 10) === latest.slice(0, 10)).length : 0;
  const scores = scored.map((s) => s.price_long_score);
  const strong = scores.filter((v) => v >= STRONG_AT).length;
  const weak = scores.filter((v) => v <= WEAK_AT).length;
  return {
    id: "overview",
    title: "Market overview",
    paragraphs: [
      `${companies(all.length)} ${all.length === 1 ? "is" : "are"} tracked and ${scored.length} ${scored.length === 1 ? "has" : "have"} a price score (0 to 100, long-term).`,
      `The average score is ${one(mean(scores))} and the middle company scores ${one(median(scores))}.`,
      `Of the scored companies, ${strong} (${share(strong, scored.length)}) are strong and ${weak} (${share(weak, scored.length)}) are weak.`,
      ...(latest ? [`Latest price date in the data: ${dayText(latest)}; ${current} of ${all.length} ${all.length === 1 ? "company is" : "companies are"} current to it.`] : []),
    ],
    table: bands(scored),
  };
}

function ratings(all: StockItem[]): ReportSection | null {
  const counts = new Map<string, number>();
  for (const s of all) if (s.rating) counts.set(s.rating, (counts.get(s.rating) ?? 0) + 1);
  const total = [...counts.values()].reduce((a, b) => a + b, 0);
  if (total === 0) return null;
  const names = [...RATINGS.filter((r) => counts.has(r)), ...[...counts.keys()].filter((r) => !RATINGS.includes(r))];
  return {
    id: "ratings",
    title: "Research ratings",
    paragraphs: [`${companies(total)} ${total === 1 ? "carries" : "carry"} a research rating: ${names.map((r) => `${counts.get(r)} ${r}`).join(", ")}.`],
    table: { head: ["Rating", "Companies"], rows: names.map((r) => [r, String(counts.get(r))]) },
  };
}

function size(all: StockItem[], scored: Scored[]): ReportSection | null {
  const groups = CAP_COLS.map((name) => {
    const inGroup = all.filter((s) => capLabel(s) === name);
    const sc = scored.filter((s) => capLabel(s) === name);
    return { name, n: inGroup.length, sc, avg: sc.length ? mean(sc.map((s) => s.price_long_score)) : null };
  }).filter((g) => g.n > 0);
  const ranked = groups.filter((g) => g.name !== "Unclassified" && g.avg !== null);
  if (ranked.length < 2) return null;
  const sorted = [...ranked].sort((a, b) => (b.avg as number) - (a.avg as number));
  const top = sorted[0];
  const low = sorted[sorted.length - 1];
  return {
    id: "size",
    title: "By company size",
    paragraphs: [
      `${top.name} companies score highest (average ${one(top.avg as number)}) and ${low.name} companies lowest (average ${one(low.avg as number)}), a gap of ${one((top.avg as number) - (low.avg as number))} points.`,
    ],
    table: {
      head: ["Size", "Companies", "Average score", "Strong", "Weak"],
      rows: groups.map((g) => [
        g.name, String(g.n), g.avg === null ? "—" : one(g.avg),
        String(g.sc.filter((s) => s.price_long_score >= STRONG_AT).length),
        String(g.sc.filter((s) => s.price_long_score <= WEAK_AT).length),
      ]),
    },
  };
}

type SectorGroup = { name: string; n: number; sc: Scored[]; avg: number };

function sectorGroups(all: StockItem[], scored: Scored[]): SectorGroup[] {
  const names = [...new Set(all.map((s) => s.sector ?? NO_SECTOR))];
  return names
    .map((name) => {
      const sc = scored.filter((s) => (s.sector ?? NO_SECTOR) === name);
      return { name, n: all.filter((s) => (s.sector ?? NO_SECTOR) === name).length, sc, avg: sc.length ? mean(sc.map((s) => s.price_long_score)) : NaN };
    })
    .filter((g) => g.sc.length > 0)
    .sort((a, b) => b.avg - a.avg || a.name.localeCompare(b.name));
}

function sectors(groups: SectorGroup[]): ReportSection | null {
  if (groups.length === 0) return null;
  const paragraphs = groups.map((g) => {
    const strong = g.sc.filter((s) => s.price_long_score >= STRONG_AT).length;
    const weak = g.sc.filter((s) => s.price_long_score <= WEAK_AT).length;
    const ranked = [...g.sc].sort(byScoreDesc);
    const best = ranked[0];
    const worst = ranked[ranked.length - 1];
    const tail = ranked.length > 1
      ? `Strongest: ${best.name} (${whole(best.price_long_score)}); weakest: ${worst.name} (${whole(worst.price_long_score)}).`
      : `Only scored company: ${best.name} (${whole(best.price_long_score)}).`;
    return `${g.name}: ${companies(g.n)}, average score ${one(g.avg)}, with ${strong} strong and ${weak} weak. ${tail}`;
  });
  return {
    id: "sectors",
    title: "By sector",
    paragraphs,
    table: {
      head: ["Sector", "Companies", "Average score", "Strong", "Weak"],
      rows: groups.map((g) => [
        g.name, String(g.n), one(g.avg),
        String(g.sc.filter((s) => s.price_long_score >= STRONG_AT).length),
        String(g.sc.filter((s) => s.price_long_score <= WEAK_AT).length),
      ]),
    },
  };
}

/** The sector that appears most often in `picked`, if it holds enough of them and clearly more than its universe share. */
function concentration(picked: Scored[], scored: Scored[]): { sector: string; hit: number; universe: number } | null {
  const tally = new Map<string, number>();
  for (const s of picked) if (s.sector) tally.set(s.sector, (tally.get(s.sector) ?? 0) + 1);
  const [sector, hit] = [...tally.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))[0] ?? [];
  if (!sector || !hit) return null;
  const inUniverse = scored.filter((s) => s.sector === sector).length;
  const pickedShare = (hit / picked.length) * 100;
  const universeShare = (inUniverse / scored.length) * 100;
  if (pickedShare >= 40 && pickedShare - universeShare >= 10) return { sector, hit, universe: Math.round(universeShare) };
  return null;
}

function standsOut(all: StockItem[], scored: Scored[], groups: SectorGroup[]): ReportSection | null {
  const out: string[] = [];
  const k = Math.max(3, Math.ceil(scored.length * 0.2));
  const sorted = [...scored].sort(byScoreDesc);
  const top = sorted.slice(0, k);
  const bottom = sorted.slice(-k).reverse();

  const strength = concentration(top, scored);
  if (strength) out.push(`Strength is concentrated: ${strength.hit} of the ${top.length} highest-scoring companies are in ${strength.sector}, which is ${strength.universe}% of the companies tracked.`);
  const weakness = concentration(bottom, scored);
  if (weakness) out.push(`Weakness is concentrated: ${weakness.hit} of the ${bottom.length} lowest-scoring companies are in ${weakness.sector}, which is ${weakness.universe}% of the companies tracked.`);

  const multi = groups.filter((g) => g.sc.length >= 2);
  if (multi.length >= 2) {
    const hi = multi[0];
    const lo = multi[multi.length - 1];
    if (hi.avg - lo.avg >= 10) out.push(`${hi.name} (average ${one(hi.avg)}) scores ${one(hi.avg - lo.avg)} points above ${lo.name} (average ${one(lo.avg)}).`);
  }

  const wide = groups
    .filter((g) => g.sc.length >= 4)
    .map((g) => ({ g, lo: Math.min(...g.sc.map((s) => s.price_long_score)), hi: Math.max(...g.sc.map((s) => s.price_long_score)) }))
    .filter((w) => w.hi - w.lo >= 60)
    .sort((a, b) => b.hi - b.lo - (a.hi - a.lo) || a.g.name.localeCompare(b.g.name));
  if (wide.length > 0) {
    out.push(wide.slice(0, 3).map((w) => `${w.g.name} is a stock-by-stock story: scores run from ${whole(w.lo)} to ${whole(w.hi)}.`).join(" ")
      + " The sector average hides large differences, so look at each company.");
  }

  const both = scored.filter((s) => s.price_short_score !== null);
  const fading = both.filter((s) => (s.price_short_score as number) < s.price_long_score - 15);
  const rising = both.filter((s) => (s.price_short_score as number) > s.price_long_score + 15);
  const names = (v: StockItem[]) => v.slice(0, 3).map((s) => s.name).join(", ") + (v.length > 3 ? " and others" : "");
  if (fading.length > 0) {
    out.push(`${companies(fading.length)} ${fading.length === 1 ? "has a short-term score" : "have short-term scores"} well below ${fading.length === 1 ? "its" : "their"} long-term ${fading.length === 1 ? "score" : "scores"} (${names(fading)}), so recent price action is weaker than the longer trend.`);
    if (rising.length > 0) out.push(`${companies(rising.length)} ${rising.length === 1 ? "has" : "have"} the reverse (${names(rising)}): recent price action is stronger than the longer trend.`);
  } else if (rising.length > 0) {
    out.push(`${companies(rising.length)} ${rising.length === 1 ? "has a short-term score" : "have short-term scores"} well above ${rising.length === 1 ? "its" : "their"} long-term ${rising.length === 1 ? "score" : "scores"} (${names(rising)}), so recent price action is stronger than the longer trend.`);
  }

  const rated = all.filter((s) => s.rating && s.rating !== "insufficient evidence").length;
  if (rated < all.length) {
    out.push(`${rated} of ${all.length} ${all.length === 1 ? "company has" : "companies have"} a research rating. The rest show a price reading only, because too little filings text and financial data is loaded for them. That is a gap in the data, not a verdict on the company.`);
  }

  const stale = all.filter((s) => s.stale).length;
  const moved = all.filter((s) => s.chg_1d_pct !== null).length;
  const one1 = all.length === 1;
  if (stale > 0 || moved < all.length) {
    out.push(`Data gaps limit what this report can say: ${stale} of ${all.length} ${one1 ? "company has" : "companies have"} an older price, and ${moved} of ${all.length} ${one1 ? "company has" : "companies have"} a daily price change.`);
  }
  return out.length ? { id: "stands-out", title: "What stands out", paragraphs: out } : null;
}

function method(): ReportSection {
  return {
    id: "method",
    title: "How to read this report",
    paragraphs: [
      `Scores run from 0 to 100 and come from price behaviour only. A company counts as strong at ${STRONG_AT} or more and weak at ${WEAK_AT} or less. These cut-offs are placeholders and have not been calibrated yet.`,
      "Everything here is calculated by fixed rules from the latest stored prices, with no judgement added. It is research information, not investment advice. You decide what to do with it.",
    ],
  };
}

/** A full written report over every company: overview, ratings, size groups, sectors, insights and method. */
export function marketReport(items: StockItem[]): ReportSection[] {
  const scored = items.filter((s): s is Scored => s.price_long_score !== null);
  if (scored.length === 0) return [];
  const groups = sectorGroups(items, scored);
  return [
    overview(items, scored), ratings(items), size(items, scored), sectors(groups), standsOut(items, scored, groups), method(),
  ].filter((s): s is ReportSection => s !== null);
}

const CSV_HEAD = ["Name", "NSE code", "ISIN", "Sector", "Industry", "Size", "Price score (long)", "Price score (short)", "Long-term score", "Short-term score", "Rating", "Confidence", "Last close", "1-day %", "1-month %", "Price date"];

function cell(v: string | number | null | undefined): string {
  if (v === null || v === undefined) return "";
  const t = String(v);
  return /[",\n\r]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t;
}

/** One line per company for download. Missing values stay empty. */
export function stocksCsv(items: StockItem[]): string {
  const lines = items.map((s) =>
    [s.name, s.nse_code, s.isin, s.sector, s.industry, s.cap_class, s.price_long_score, s.price_short_score, s.long_term_score,
      s.short_term_score, s.rating, s.confidence, s.last_close, s.chg_1d_pct, s.chg_1m_pct, s.as_of].map(cell).join(","));
  return [CSV_HEAD.join(","), ...lines].join("\n");
}

export type DrillSector = { name: string; avg: number | null; companies: StockItem[] };
export type DrillSize = { size: string; sectors: DrillSector[] };

/** Size group -> sector -> companies. Sectors by average score, companies by score (unscored last). */
export function drillDown(items: StockItem[]): DrillSize[] {
  const score = (s: StockItem) => s.price_long_score ?? -1;
  return CAP_COLS.map((size) => {
    const inSize = items.filter((s) => capLabel(s) === size);
    const names = [...new Set(inSize.map((s) => s.sector ?? NO_SECTOR))];
    const sectors = names.map((name) => {
      const cos = inSize.filter((s) => (s.sector ?? NO_SECTOR) === name).sort((a, b) => score(b) - score(a) || a.name.localeCompare(b.name));
      const sc = cos.filter((s) => s.price_long_score !== null).map((s) => s.price_long_score as number);
      return { name, avg: sc.length ? mean(sc) : null, companies: cos };
    }).sort((a, b) => (b.avg ?? -1) - (a.avg ?? -1) || a.name.localeCompare(b.name));
    return { size, sectors };
  }).filter((g) => g.sectors.length > 0);
}

/** Where one company stands today, from the stored prices and scores: against its sector, size group and the whole market. */
export function companyProfile(s: StockItem, all: StockItem[]): string[] {
  const v = s.price_long_score;
  if (v === null) return [`${s.name} has no price score yet, so it cannot be compared with its sector or the market.`];
  const scored = all.filter((x): x is Scored => x.price_long_score !== null);
  const out: string[] = [];
  const sector = s.sector ?? NO_SECTOR;
  const peers = scored.filter((x) => (x.sector ?? NO_SECTOR) === sector).sort(byScoreDesc);
  const rank = peers.findIndex((x) => x.isin === s.isin) + 1;
  const sAvg = mean(peers.map((x) => x.price_long_score));
  const mAvg = mean(scored.map((x) => x.price_long_score));
  const diff = (a: number, b: number, what: string) => {
    const d = a - b;
    return Math.abs(d) < 0.05 ? `in line with the ${what}` : `${one(Math.abs(d))} points ${d > 0 ? "above" : "below"} the ${what}`;
  };
  out.push(`Its price score is ${whole(v)} out of 100. It ranks ${rank} of ${peers.length} in ${sector}, ${diff(v, sAvg, `${sector} average of ${one(sAvg)}`)}, and ${diff(v, mAvg, `market average of ${one(mAvg)}`)}.`);
  const size = capLabel(s);
  const sizePeers = scored.filter((x) => capLabel(x) === size);
  if (sizePeers.length > 1) out.push(`Among ${size.toLowerCase()} companies (average ${one(mean(sizePeers.map((x) => x.price_long_score)))}), it is ${diff(v, mean(sizePeers.map((x) => x.price_long_score)), "size-group average").replace("the size-group average", "that average")}.`);
  if (s.last_close !== null) {
    const moves = [s.chg_1d_pct !== null && `${signed(s.chg_1d_pct)} on the day`, s.chg_1m_pct !== null && `${signed(s.chg_1m_pct)} over the past month`].filter(Boolean);
    out.push(`It closed at ₹${s.last_close.toLocaleString("en-IN", { maximumFractionDigits: 2 })}${s.as_of ? ` on ${dayText(s.as_of)}` : ""}${moves.length ? `, ${moves.join(" and ")}` : ""}.`);
  }
  const sh = s.price_short_score;
  if (sh !== null) out.push(sh < v - 15 ? `Its short-term score (${whole(sh)}) is well below its long-term score, so recent price action is weaker than the longer trend.`
    : sh > v + 15 ? `Its short-term score (${whole(sh)}) is well above its long-term score, so recent price action is stronger than the longer trend.`
    : `Its short-term score (${whole(sh)}) is close to its long-term score, so recent and longer-run price action agree.`);
  if (!s.rating) out.push("It has a price reading only and is not yet researched, so there is no research rating.");
  else if (s.rating === "insufficient evidence") out.push("Its label is insufficient evidence: too little filings text or financial data is loaded to rate it. That is a gap in the data, not a verdict on the company.");
  const latest = latestDate(all);
  if (latest && s.as_of && dayNum(latest) - dayNum(s.as_of) > 0) out.push(`Its price is ${dayNum(latest) - dayNum(s.as_of)} days older than the latest price date in the data (${dayText(latest)}), so treat this reading with care.`);
  else if (s.stale) out.push("Its latest price is older than the other companies', so treat today's reading with care.");
  return out;
}

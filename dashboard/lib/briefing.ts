import { CAP_COLS, breadth, capLabel, marketMood, pct, sectorPriceStats, strongestWeakest } from "./market";
import type { StockItem } from "./types";

export type BriefingSection = { id: "market" | "sectors" | "size" | "watch" | "data"; title: string; paragraphs: string[] };

const mean = (v: number[]): number | null => (v.length ? v.reduce((a, b) => a + b, 0) / v.length : null);
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const dayText = (iso: string): string => { const [y, m, d] = iso.split("-").map(Number); return `${d} ${MONTHS[m - 1]} ${y}`; };
const move = (v: number): string => `${v >= 0 ? "up" : "down"} ${Math.abs(Math.round(v * 10) / 10).toFixed(1)}%`;

function market(items: StockItem[]): BriefingSection {
  const b = breadth(items);
  const scored = b.strong + b.neutral + b.weak;
  const mood = marketMood(b);
  const out: string[] = [];
  if (scored > 0) {
    const lean = mood.tone === "strong" ? "More companies lean strong than weak, which usually means the support is broad."
      : mood.tone === "weak" ? "More companies lean weak than strong, which usually means the pressure is broad."
      : "Strong and weak companies are close in number, so differences between companies matter more than the overall trend.";
    out.push(`Of ${items.length} companies tracked, ${scored} have a price score. ${b.strong} are strong, ${b.neutral} are neutral and ${b.weak} are weak, so the market looks ${mood.label.toLowerCase()}. ${lean}`);
  }
  const day = items.map((s) => s.chg_1d_pct).filter((v): v is number => v !== null);
  if (day.length > 0) {
    const up = day.filter((v) => v > 0).length, down = day.filter((v) => v < 0).length, flat = day.length - up - down;
    out.push(`On the latest close, ${up} rose and ${down} fell${flat > 0 ? ` and ${flat} were unchanged` : ""}. The average company moved ${pct(mean(day))} on the day.`);
  }
  const mon = items.map((s) => s.chg_1m_pct).filter((v): v is number => v !== null);
  if (mon.length > 0) out.push(`Over the past month the average company moved ${pct(mean(mon))}.`);
  return { id: "market", title: "The market", paragraphs: out };
}

function sectors(items: StockItem[]): BriefingSection | null {
  const stats = Object.entries(sectorPriceStats(items));
  const day = stats.filter((e): e is [string, typeof e[1] & { avg1d: number }] => e[1].avg1d !== null)
    .sort((a, b) => b[1].avg1d - a[1].avg1d || a[0].localeCompare(b[0]));
  if (day.length < 2) return null;
  const [lead, lag] = [day[0], day[day.length - 1]];
  const out = [
    `${lead[0]} led, ${move(lead[1].avg1d)} on average${lead[1].scored > 0 ? `, and ${lead[1].strong} of ${lead[1].scored} scored companies are strong` : ""}. `
    + `${lag[0]} lagged, ${move(lag[1].avg1d)} on average${lag[1].scored > 0 ? `, and ${lag[1].weak} of ${lag[1].scored} scored companies are weak` : ""}.`,
  ];
  const mon = stats.filter((e): e is [string, typeof e[1] & { avg1m: number }] => e[1].avg1m !== null)
    .sort((a, b) => b[1].avg1m - a[1].avg1m || a[0].localeCompare(b[0]));
  if (mon.length >= 2) out.push(`Over the past month, ${mon[0][0]} has done best (${pct(mon[0][1].avg1m)}) and ${mon[mon.length - 1][0]} worst (${pct(mon[mon.length - 1][1].avg1m)}).`);
  return { id: "sectors", title: "Sectors", paragraphs: out };
}

function size(items: StockItem[]): BriefingSection | null {
  const groups = CAP_COLS.filter((c) => c !== "Unclassified").map((cap) => {
    const v = items.filter((s) => capLabel(s) === cap && s.chg_1d_pct !== null).map((s) => s.chg_1d_pct as number);
    return { cap, avg: mean(v) };
  }).filter((g): g is { cap: typeof g.cap; avg: number } => g.avg !== null);
  if (groups.length < 2) return null;
  const sorted = [...groups].sort((a, b) => b.avg - a.avg);
  return {
    id: "size", title: "Large, mid and small companies",
    paragraphs: [`${groups.map((g) => `${g.cap} companies averaged ${pct(g.avg)}`).join(", ")} on the day. ${sorted[0].cap} companies did best and ${sorted[sorted.length - 1].cap} worst.`],
  };
}

function watch(items: StockItem[]): BriefingSection | null {
  const scored = items.filter((s) => s.price_long_score !== null).length;
  const n = Math.min(3, Math.floor(scored / 2));
  if (n < 1) return null;
  const { strongest, weakest } = strongestWeakest(items, n);
  const line = (s: StockItem) => `${s.name} (score ${Math.round(s.price_long_score as number)}${s.chg_1d_pct !== null ? `, ${pct(s.chg_1d_pct)} today` : ""})`;
  return {
    id: "watch", title: "Worth a closer look",
    paragraphs: [
      `Strongest price readings: ${strongest.map(line).join("; ")}.`,
      `Weakest price readings: ${weakest.map(line).join("; ")}.`,
      "These are research readings, not instructions. Open a company to see what drives its score.",
    ],
  };
}

function data(items: StockItem[]): BriefingSection {
  const days = items.map((s) => s.as_of).filter((d): d is string => d !== null).sort();
  const stale = items.filter((s) => s.stale).length;
  const out: string[] = [];
  if (days.length > 0) {
    out.push(`Figures use the close of ${dayText(days[days.length - 1])}. ${stale > 0
      ? `${stale} of ${items.length} companies ${stale === 1 ? "has" : "have"} an older price, so ${stale === 1 ? "its" : "their"} figures may lag.`
      : "Every company has a current price."}`);
  }
  out.push("This briefing is built by fixed rules from the data on this site. It is not written by a person or an AI service, and it is not investment advice.");
  return { id: "data", title: "About these figures", paragraphs: out };
}

/** A short narrated read of the day, built only from the stock list. Deterministic and never an instruction to trade. */
export function dailyBriefing(items: StockItem[]): BriefingSection[] {
  const hasData = items.some((s) => s.price_long_score !== null || s.chg_1d_pct !== null || s.chg_1m_pct !== null);
  if (!hasData) return [];
  return [market(items), sectors(items), size(items), watch(items), data(items)].filter((s): s is BriefingSection => s !== null);
}

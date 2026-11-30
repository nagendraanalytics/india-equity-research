import { describe, expect, it } from "vitest";

import { companyNarrative, dailyBriefing, watchlistBriefing } from "../lib/briefing";
import type { HistoryPoint, StockDetail, StockItem, WatchlistItem } from "../lib/types";
import { HISTORY, STOCK, STOCKS } from "./fixtures";
import { tradingWords } from "./helpers";

const base = STOCKS.items[0];
const row = (o: Partial<StockItem>): StockItem => ({ ...base, ...o } as StockItem);
const ITEMS = [
  row({ isin: "A", name: "Alpha Ltd", sector: "Software", cap_class: "Large", price_long_score: 80, chg_1d_pct: 3, chg_1m_pct: 8, as_of: "2026-11-06", stale: false }),
  row({ isin: "B", name: "Beta Ltd", sector: "Software", cap_class: "Large", price_long_score: 70, chg_1d_pct: 1, chg_1m_pct: 4, as_of: "2026-11-06", stale: false }),
  row({ isin: "C", name: "Gamma Ltd", sector: "Hardware", cap_class: "Small", price_long_score: 20, chg_1d_pct: -2, chg_1m_pct: -6, as_of: "2026-11-06", stale: false }),
  row({ isin: "D", name: "Delta Ltd", sector: "Hardware", cap_class: "Small", price_long_score: 30, chg_1d_pct: -4, chg_1m_pct: -10, as_of: "2026-10-20", stale: true }),
];
const text = (id: string) => dailyBriefing(ITEMS).find((s) => s.id === id)!.paragraphs.join(" ");

describe("daily briefing", () => {
  it("has the sections in a fixed order, each with a plain heading and at least one paragraph", () => {
    const b = dailyBriefing(ITEMS);
    expect(b.map((s) => s.id)).toEqual(["market", "sectors", "size", "watch", "data"]);
    for (const s of b) { expect(s.title.length).toBeGreaterThan(3); expect(s.paragraphs.length).toBeGreaterThan(0); }
  });

  it("narrates the market: how many are strong, neutral and weak, who rose and fell, and the average move", () => {
    const t = text("market");
    expect(t).toContain("2 are strong, 0 are neutral and 2 are weak");
    expect(t).toContain("2 rose and 2 fell");
    expect(t).toContain("-0.5%");
    expect(t).toContain("-1.0%");   // average one-month move: (8+4-6-10)/4
  });

  it("names the leading and lagging sector with their average move and how many companies are strong", () => {
    const t = text("sectors");
    expect(t).toContain("Software led, up 2.0% on average");
    expect(t).toContain("Hardware lagged, down 3.0% on average");
    expect(t).toMatch(/2 of 2 scored companies are strong/);
    expect(t).toMatch(/2 of 2 scored companies are weak/);
  });

  it("compares large, mid and small companies and leaves out a size with no data", () => {
    const t = text("size");
    expect(t).toContain("Large companies averaged +2.0%");
    expect(t).toContain("Small companies averaged -3.0%");
    expect(t).not.toContain("Mid companies");
  });

  it("points to the strongest and weakest readings as research, never as instructions", () => {
    const t = text("watch");
    expect(t.indexOf("Alpha Ltd")).toBeGreaterThan(-1);
    expect(t.indexOf("Alpha Ltd")).toBeLessThan(t.indexOf("Beta Ltd"));
    expect(t.indexOf("Gamma Ltd")).toBeLessThan(t.indexOf("Delta Ltd"));
    expect(t).toMatch(/research readings, not instructions/i);
  });

  it("says which close the figures come from and how many prices are older", () => {
    const t = text("data");
    expect(t).toContain("6 Nov 2026");
    expect(t).toContain("1 of 4 companies has an older price");
  });

  it("never uses trading words", () => {
    const all = dailyBriefing(ITEMS).flatMap((s) => [s.title, ...s.paragraphs]).join(" ");
    expect(tradingWords(all)).toEqual([]);
  });

  it("returns nothing when no company has a price or score yet", () => {
    expect(dailyBriefing([])).toEqual([]);
    expect(dailyBriefing([row({ price_long_score: null, chg_1d_pct: null, chg_1m_pct: null })])).toEqual([]);
  });

  it("skips the sector section when there is only one sector", () => {
    const one = ITEMS.map((r) => ({ ...r, sector: "Software" }));
    expect(dailyBriefing(one).map((s) => s.id)).not.toContain("sectors");
  });
});

const wl = (o: Partial<WatchlistItem>): WatchlistItem => ({ ...row({}), added_at: "2026-11-01", previous_rating: "hold", change: "unchanged", ...o } as WatchlistItem);
const LIST = [
  wl({ isin: "A", name: "Alpha Ltd", rating: "accumulate", previous_rating: "hold", change: "improved", chg_1d_pct: 3, price_long_score: 80 }),
  wl({ isin: "C", name: "Gamma Ltd", rating: "reduce", previous_rating: "hold", change: "worsened", chg_1d_pct: -2, price_long_score: 20 }),
  wl({ isin: "B", name: "Beta Ltd", rating: "hold", change: "unchanged", chg_1d_pct: 1, price_long_score: 55 }),
];

describe("watchlist briefing", () => {
  it("says how the list did on the day against the whole market", () => {
    const t = watchlistBriefing(LIST, -0.5).join(" ");
    expect(t).toContain("You follow 3 stocks");
    expect(t).toContain("2 rose and 1 fell");
    expect(t).toContain("+0.7% on average");     // (3-2+1)/3 = 0.67
    expect(t).toContain("against -0.5% for all tracked companies");
  });

  it("names the stocks whose research view improved or worsened", () => {
    const t = watchlistBriefing(LIST, null).join(" ");
    expect(t).toContain("Alpha Ltd improved from hold to accumulate");
    expect(t).toContain("Gamma Ltd worsened from hold to reduce");
  });

  it("says plainly when nothing changed and when the list is empty", () => {
    const same = LIST.map((i) => ({ ...i, change: "unchanged" as const }));
    expect(watchlistBriefing(same, null).join(" ")).toContain("None of your stocks changed its research view");
    expect(watchlistBriefing([], null)).toEqual([]);
  });

  it("points out the biggest move and the strongest and weakest price readings, without trading words", () => {
    const out = watchlistBriefing(LIST, null).join(" ");
    expect(out).toContain("Biggest move in your list: Alpha Ltd (+3.0%)");
    expect(out).toContain("Strongest price reading in your list: Alpha Ltd (score 80). Weakest: Gamma Ltd (score 20)");
    expect(tradingWords(out)).toEqual([]);
  });
});

describe("company narrative", () => {
  const s = STOCK as unknown as StockDetail;
  const hist = HISTORY.items as HistoryPoint[];

  it("introduces the company, its price and its research view in plain sentences", () => {
    const t = companyNarrative(s, hist).join(" ");
    expect(t).toContain("Alpha Ltd is a large-cap Software company");
    expect(t).toContain("₹1,520.5");
    expect(t).toContain("+1.8% on the day and +6.2% over the past month");
    expect(t).toContain("research view is accumulate");
    expect(t).toContain("long-term score of 73");
  });

  it("weaves in what is going well, what to watch and any red flags", () => {
    const t = companyNarrative(s, hist).join(" ");
    expect(t).toContain("Going well: Strong cash conversion");
    expect(t).toContain("To watch: Customer concentration");
    expect(t).toContain("Red flags on record: Auditor resigned in FY25");
  });

  it("describes how the score has moved since the first reading", () => {
    const t = companyNarrative(s, hist).join(" ");
    expect(t).toContain("since 1 Nov 2026");
    expect(t).toContain("from 60 to 73");
    expect(t).toContain("hold to accumulate");
  });

  it("copes with an unrated company that has no history", () => {
    const bare = { ...s, rating: null, long_term_score: null, short_term_score: null, benefits: [], risks: [], red_flags: [], last_close: null, chg_1d_pct: null, chg_1m_pct: null, cap_class: null } as unknown as StockDetail;
    const t = companyNarrative(bare, []).join(" ");
    expect(t).toContain("has no research view yet");
    expect(t).not.toContain("null");
    expect(t).not.toContain("undefined");
  });

  it("always ends by saying it is a reading, not an instruction, and uses no trading words", () => {
    const out = companyNarrative(s, hist);
    expect(out[out.length - 1]).toMatch(/research reading, not an instruction/i);
    expect(tradingWords(out.join(" "))).toEqual([]);
  });
});

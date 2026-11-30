import { describe, expect, it } from "vitest";

import { researchSnapshot, scoreLeaders, sectorScorecard, breadth, gainersLosers, marketMood, sectorPriceStats, todayHighlights, sectorCapMatrix, strongestWeakest } from "../lib/market";
import type { StockItem } from "../lib/types";

const mk = (name: string, sector: string, cap: StockItem["cap_class"], p: number | null): StockItem => ({
  isin: name, name, nse_code: null, bse_code: null, sector, industry: null, cap_class: cap,
  price_long_score: p, price_short_score: null, long_term_score: null, short_term_score: null,
  confidence: null, rules_version: null, rating: null, label: "x", as_of: null, age_days: null, stale: false,
} as StockItem);

const ITEMS = [
  mk("A", "IT", "Large", 80), mk("B", "IT", "Large", 60), mk("C", "IT", "Mid", 30),
  mk("D", "Pharma", "Small", 90), mk("E", "Pharma", "Small", null), mk("F", "Pharma", null, 50),
];

describe("market helpers", () => {
  it("averages price score per sector and cap class, ignoring missing scores", () => {
    const m = sectorCapMatrix(ITEMS);
    expect(m["IT"]["Large"]).toEqual({ avg: 70, n: 2 });
    expect(m["IT"]["Mid"]).toEqual({ avg: 30, n: 1 });
    expect(m["Pharma"]["Small"]).toEqual({ avg: 90, n: 1 });
    expect(m["IT"]["Small"]).toBeUndefined();
    expect(m["Pharma"]["Unclassified"]).toEqual({ avg: 50, n: 1 });
  });

  it("counts breadth as strong at 60 or more, weak at 40 or less, and unscored separately", () => {
    expect(breadth(ITEMS)).toEqual({ strong: 3, neutral: 1, weak: 1, unscored: 1 });
  });

  it("returns the strongest and weakest scored companies", () => {
    const { strongest, weakest } = strongestWeakest(ITEMS, 2);
    expect(strongest.map((s) => s.name)).toEqual(["D", "A"]);
    expect(weakest.map((s) => s.name)).toEqual(["C", "F"]);
  });

  it("ranks gainers and losers by one-day change and skips companies without one", () => {
    const withChg = [["A", 2.5], ["B", -4], ["C", 0.5], ["D", null]].map(([n, c]) => ({ ...mk(n as string, "IT", "Large", 50), chg_1d_pct: c as number | null }));
    const { gainers, losers } = gainersLosers(withChg, 2);
    expect(gainers.map((s) => s.name)).toEqual(["A", "C"]);
    expect(losers.map((s) => s.name)).toEqual(["B", "C"]);
  });
});

describe("marketMood", () => {
  it("says strong when strong companies clearly outnumber weak ones", () => {
    const m = marketMood({ strong: 30, neutral: 10, weak: 10, unscored: 0 });
    expect(m.tone).toBe("strong");
    expect(m.text).toContain("30 of 50");
  });
  it("says weak when weak companies clearly outnumber strong ones", () => {
    expect(marketMood({ strong: 5, neutral: 10, weak: 35, unscored: 2 }).tone).toBe("weak");
  });
  it("says mixed when neither side leads", () => {
    expect(marketMood({ strong: 20, neutral: 10, weak: 20, unscored: 0 }).tone).toBe("mixed");
  });
  it("says not scored yet when nothing has a score", () => {
    const m = marketMood({ strong: 0, neutral: 0, weak: 0, unscored: 12 });
    expect(m.tone).toBe("none");
    expect(m.text).toContain("not scored");
  });
});

describe("sectorPriceStats", () => {
  const rows = [
    { ...mk("A", "IT", "Large", 80), chg_1d_pct: 2, chg_1m_pct: 10 },
    { ...mk("B", "IT", "Mid", 30), chg_1d_pct: -1, chg_1m_pct: null },
    { ...mk("C", "IT", "Mid", null), chg_1d_pct: null, chg_1m_pct: null },
    { ...mk("D", "Pharma", "Small", 50), chg_1d_pct: null, chg_1m_pct: null },
  ] as StockItem[];
  it("counts strong and weak companies and averages the daily and monthly change, skipping missing values", () => {
    const s = sectorPriceStats(rows);
    expect(s["IT"]).toEqual({ n: 3, scored: 2, strong: 1, weak: 1, avg1d: 0.5, avg1m: 10 });
    expect(s["Pharma"]).toEqual({ n: 1, scored: 1, strong: 0, weak: 0, avg1d: null, avg1m: null });
  });
});

describe("todayHighlights", () => {
  const r = (name: string, sector: string, p: number | null, d: number | null) =>
    ({ ...mk(name, sector, "Large", p), chg_1d_pct: d, chg_1m_pct: null }) as StockItem;
  const rows = [r("Alpha", "IT", 80, 3), r("Beta", "IT", 70, 1), r("Gamma", "Pharma", 20, -2), r("Delta", "Pharma", 30, -4), r("Eps", "FMCG", 50, 0)];

  it("gives up to three plain sentences: market mood, leading sector, biggest riser and faller", () => {
    const h = todayHighlights(rows);
    expect(h).toHaveLength(3);
    expect(h[0]).toMatch(/market looks mixed|market looks strong|market looks weak/i);
    expect(h[1]).toBe("IT is leading today, up 2.0% on average.");
    expect(h[2]).toBe("Alpha rose the most today (+3.0%) and Delta fell the most (-4.0%).");
  });

  it("says prices are not loaded when nothing has a score or a daily change", () => {
    const h = todayHighlights([r("A", "IT", null, null)]);
    expect(h).toEqual(["Prices and scores are not loaded yet. They fill in after the nightly price scoring."]);
  });
});

const rs = (name: string, sector: string, lt: number | null, rating: string | null, conf: string | null): StockItem =>
  ({ ...mk(name, sector, "Large", 50), long_term_score: lt, rating, confidence: conf } as StockItem);
const RESEARCH = [
  rs("A", "IT", 80, "accumulate", "medium"), rs("B", "IT", 60, "hold", "high"), rs("C", "IT", 30, "insufficient evidence", "low"),
  rs("D", "Pharma", 90, "insufficient evidence", "low"), rs("E", "Pharma", null, null, null),
];

describe("research helpers", () => {
  it("counts companies with a real rating against those without enough evidence", () => {
    expect(researchSnapshot(RESEARCH)).toEqual({ total: 5, rated: 2, insufficient: 3, scored: 4, byConfidence: { high: 1, medium: 1, low: 2, none: 1 } });
  });
  it("lists the highest and lowest long-term scores and flags low confidence", () => {
    const { top, bottom } = scoreLeaders(RESEARCH, 2);
    expect(top.map((s) => s.name)).toEqual(["D", "A"]);
    expect(bottom.map((s) => s.name)).toEqual(["C", "B"]);
  });
  it("summarises each sector with its average score and best and worst company", () => {
    const rows = sectorScorecard(RESEARCH);
    const it_ = rows.find((r) => r.sector === "IT")!;
    expect(it_).toMatchObject({ n: 3, avg: 56.7, best: "A", worst: "C" });
    expect(rows.find((r) => r.sector === "Pharma")).toMatchObject({ n: 1, avg: 90, best: "D", worst: "D" });
  });
});

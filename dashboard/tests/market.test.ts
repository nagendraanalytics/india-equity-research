import { describe, expect, it } from "vitest";

import { breadth, sectorCapMatrix, strongestWeakest } from "../lib/market";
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
});

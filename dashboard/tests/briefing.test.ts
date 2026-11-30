import { describe, expect, it } from "vitest";

import { dailyBriefing } from "../lib/briefing";
import type { StockItem } from "../lib/types";
import { STOCKS } from "./fixtures";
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

import { describe, expect, it } from "vitest";

import { marketReport, stocksCsv } from "../lib/report";
import type { StockItem } from "../lib/types";
import { STOCKS } from "./fixtures";
import { tradingWords } from "./helpers";

const base = STOCKS.items[0];
const co = (name: string, sector: string, cap: StockItem["cap_class"], long: number, short: number, rating: string | null, o: Partial<StockItem> = {}): StockItem =>
  ({ ...base, isin: name, name, sector, industry: null, cap_class: cap, price_long_score: long, price_short_score: short, rating,
     chg_1d_pct: null, chg_1m_pct: null, stale: false, ...o } as StockItem);
const ITEMS = [
  co("H1 Ltd", "Healthcare", "Large", 92, 60, "accumulate"), co("H2 Ltd", "Healthcare", "Large", 91, 90, "accumulate"),
  co("H3 Ltd", "Healthcare", "Mid", 90, 50, "hold"), co("H4 Ltd", "Healthcare", "Mid", 85, 85, "hold"),
  co("H5 Ltd", "Healthcare", "Small", 20, 25, "reduce"),
  co("S1 Ltd", "Software", "Large", 60, 60, "hold"), co("S2 Ltd", "Software", "Mid", 45, 45, "reduce"),
  co("S3 Ltd", "Software", "Small", 30, 70, "avoid"),
  co("C1 Ltd", "Chemicals", "Small", 5, 5, "avoid", { stale: true }), co("C2 Ltd", "Chemicals", null, 7, 7, null, { stale: true }),
].map((r, i) => (i < 1 ? { ...r, stale: true } : r));
const sec = (id: string) => marketReport(ITEMS).find((s) => s.id === id)!;
const words = (id: string) => sec(id).paragraphs.join(" ");

describe("market report", () => {
  it("has its sections in a fixed order", () => {
    expect(marketReport(ITEMS).map((s) => s.id)).toEqual(["overview", "ratings", "size", "sectors", "stands-out", "method"]);
  });

  it("overview: coverage, average and middle score, strong and weak shares and a score-band table", () => {
    const t = words("overview");
    expect(t).toContain("10 companies are tracked and 10 have a price score");
    expect(t).toContain("average score is 52.5");
    expect(t).toContain("middle company scores 52.5");
    expect(t).toContain("5 (50%) are strong");
    expect(t).toContain("4 (40%) are weak");
    expect(sec("overview").table!.rows).toEqual([["0–20", "2", "20%"], ["20–40", "2", "20%"], ["40–60", "1", "10%"], ["60–80", "1", "10%"], ["80–100", "4", "40%"]]);
  });

  it("ratings: how many companies carry each research rating", () => {
    expect(words("ratings")).toContain("9 companies carry a research rating: 2 accumulate, 3 hold, 2 reduce, 2 avoid");
  });

  it("size: compares large, mid and small and tabulates every group", () => {
    expect(words("size")).toContain("Large companies score highest (average 81.0) and Small companies lowest (average 18.3)");
    expect(sec("size").table!.rows.map((r) => r[0])).toEqual(["Large", "Mid", "Small", "Unclassified"]);
  });

  it("sectors: one table row and one paragraph per sector, best average first", () => {
    const rows = sec("sectors").table!.rows;
    expect(rows.map((r) => r[0])).toEqual(["Healthcare", "Software", "Chemicals"]);
    expect(rows[0].slice(0, 3)).toEqual(["Healthcare", "5", "75.6"]);
    const t = words("sectors");
    expect(t).toContain("Healthcare: 5 companies, average score 75.6");
    expect(t).toContain("Strongest: H1 Ltd (92); weakest: H5 Ltd (20)");
  });

  it("stands out: concentration, sector gap, dispersion, fading momentum and data gaps", () => {
    const t = words("stands-out");
    expect(t).toContain("Strength is concentrated: 3 of the 3 highest-scoring companies are in Healthcare, which is 50% of the companies tracked");
    expect(t).toContain("Weakness is concentrated: 2 of the 3 lowest-scoring companies are in Chemicals");
    expect(t).toContain("Healthcare (average 75.6) scores 69.6 points above Chemicals (average 6.0)");
    expect(t).toContain("Healthcare is a stock-by-stock story: scores run from 20 to 92");
    expect(t).toContain("2 companies have short-term scores well below their long-term scores");
    expect(t).toContain("1 company has the reverse");
    expect(t).toContain("3 of 10 companies have an older price");
    expect(t).toContain("0 of 10 companies have a daily price change");
  });

  it("method: says what strong and weak mean and that it is not advice", () => {
    expect(words("method")).toMatch(/not investment advice/i);
    expect(words("method")).toContain("60 or more");
  });

  it("uses no trading words anywhere", () => {
    const all = marketReport(ITEMS).flatMap((s) => [s.title, ...s.paragraphs, ...(s.table ? [...s.table.head, ...s.table.rows.flat()] : [])]).join(" ");
    expect(tradingWords(all)).toEqual([]);
  });

  it("returns nothing when no company is scored, and skips sections it cannot support", () => {
    expect(marketReport([])).toEqual([]);
    const one = [co("Solo Ltd", "Software", "Large", 70, 70, null)];
    const ids = marketReport(one).map((s) => s.id);
    expect(ids).toContain("overview");
    expect(ids).not.toContain("ratings");
  });
});

describe("csv export", () => {
  it("writes one header and one line per company and quotes commas and quotes", () => {
    const csv = stocksCsv([co('Odd, "Name" Ltd', "Software", "Large", 70, 60, "hold")]).split("\n");
    expect(csv).toHaveLength(2);
    expect(csv[0]).toBe("Name,NSE code,ISIN,Sector,Industry,Size,Price score (long),Price score (short),Long-term score,Short-term score,Rating,Confidence,Last close,1-day %,1-month %,Price date");
    expect(csv[1].startsWith('"Odd, ""Name"" Ltd",')).toBe(true);
  });

  it("leaves a missing value empty, not null", () => {
    const line = stocksCsv([co("A", "Software", null, 70, 60, null, { nse_code: null, last_close: null })]).split("\n")[1];
    expect(line).not.toContain("null");
  });
});

import { companyProfile, drillDown } from "../lib/report";

describe("drill-down", () => {
  it("groups size -> sector -> companies, best first", () => {
    const d = drillDown(ITEMS);
    expect(d.map((g) => g.size)).toEqual(["Large", "Mid", "Small", "Unclassified"]);
    const large = d[0];
    expect(large.sectors.map((s) => s.name)).toEqual(["Healthcare", "Software"]);
    expect(large.sectors[0].companies.map((c) => c.name)).toEqual(["H1 Ltd", "H2 Ltd"]);
  });

  it("profiles one company against its sector, size group and the market", () => {
    const h5 = ITEMS.find((s) => s.name === "H5 Ltd")!;
    const t = companyProfile(h5, ITEMS).join(" ");
    expect(t).toContain("ranks 5 of 5 in Healthcare");
    expect(t).toContain("55.6 points below the Healthcare average of 75.6");
    expect(t).toContain("market average of 52.5");
    expect(tradingWords(t)).toEqual([]);
  });

  it("says plainly when a company has no price score", () => {
    const none = co("Blank Ltd", "Software", "Mid", null as unknown as number, null as unknown as number, null);
    expect(companyProfile(none, [...ITEMS, none]).join(" ")).toMatch(/no price score yet/i);
  });
});

describe("price position up to the latest close", () => {
  const dated = (name: string, as_of: string | null, o: Partial<StockItem> = {}) =>
    co(name, "Software", "Large", 60, 60, "hold", { as_of, last_close: 1234.5, chg_1d_pct: -1.2, chg_1m_pct: 4.5, ...o });
  const rows = [dated("A Ltd", "2026-11-27"), dated("B Ltd", "2026-11-27"), dated("C Ltd", "2026-11-12")];

  it("states the close and the moves in a company profile", () => {
    const t = companyProfile(rows[0], rows).join(" ");
    expect(t).toContain("closed at ₹1,234.5 on 27 Nov 2026");
    expect(t).toContain("-1.2% on the day");
    expect(t).toContain("+4.5% over the past month");
  });

  it("warns when a company's price is older than the latest date in the data", () => {
    expect(companyProfile(rows[2], rows).join(" ")).toContain("15 days older than the latest price date in the data (27 Nov 2026)");
  });

  it("overview names the latest price date and how many companies are current to it", () => {
    const t = marketReport(rows).find((s) => s.id === "overview")!.paragraphs.join(" ");
    expect(t).toContain("Latest price date in the data: 27 Nov 2026; 2 of 3 companies are current to it.");
  });
});

describe("research coverage", () => {
  it("says a company with no research view has a price reading only", () => {
    const t = companyProfile(ITEMS.find((s) => s.name === "C2 Ltd")!, ITEMS).join(" ");
    expect(t).toContain("price reading only");
    expect(t).toContain("not yet researched");
  });

  it("explains that insufficient evidence means too little research, not a weak company", () => {
    const x = co("X Ltd", "Software", "Mid", 80, 80, "insufficient evidence");
    expect(companyProfile(x, [...ITEMS, x]).join(" ")).toContain("not a verdict on the company");
  });

  it("stands-out counts how many companies have a research view", () => {
    expect(words("stands-out")).toContain("9 of 10 companies have a research rating");
  });

  it("has no trading words in the new text", () => {
    const x = co("X Ltd", "Software", "Mid", 80, 80, "insufficient evidence");
    expect(tradingWords(companyProfile(x, [...ITEMS, x]).join(" "))).toEqual([]);
  });
});

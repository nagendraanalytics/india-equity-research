import { describe, it, expect } from "vitest";
import { metricName, joinClauses } from "../lib/names";

describe("metricName", () => {
  it("uses plain names for known indicators", () => {
    expect(metricName("rnd_intensity")).toBe("R&D spend");
    expect(metricName("price_vs_sma200")).toBe("Price vs 200-day average");
    expect(metricName("usfda_observations")).toBe("USFDA observations");
  });
  it("falls back to sentence case", () => {
    expect(metricName("operating_margin")).toBe("Operating margin");
  });
});

describe("joinClauses", () => {
  it("does not double up full stops", () => {
    expect(joinClauses(["Revenue grew 20%.", "Margin was 65%"])).toBe("Revenue grew 20%; Margin was 65%");
  });
});

import { periodNote } from "../lib/names";
import { caseSummary } from "../lib/case";

describe("periodNote", () => {
  it("flags figures from more than one period", () => {
    const n = periodNote(["Revenue grew in Q1 FY27.", "EBITDA fell in Q1 FY26."]);
    expect(n).toMatch(/Q1 FY26/);
    expect(n).toMatch(/Q1 FY27/);
    expect(n).toMatch(/older/i);
  });
  it("is empty when all figures share one period or none is named", () => {
    expect(periodNote(["A in Q1 FY27.", "B in Q1 FY27."])).toBe("");
    expect(periodNote(["No period here."])).toBe("");
  });
});

describe("ran-up note in the case summary", () => {
  const base = { name: "X", rating: "accumulate", confidence: "medium", long: 80, short: 80, drivers: [], trend: null };
  it("warns when the price is near its high after a big 1-year gain", () => {
    const out = caseSummary({ ...base, ranUp: { oneYear: 93, nearHigh: true } });
    expect(out.join(" ")).toMatch(/already risen 93% in a year/);
    expect(out.join(" ")).toMatch(/not a reason to buy now/i);
  });
  it("stays quiet otherwise", () => {
    expect(caseSummary({ ...base, ranUp: { oneYear: 20, nearHigh: true } }).join(" ")).not.toMatch(/already risen/);
    expect(caseSummary(base).join(" ")).not.toMatch(/already risen/);
  });
});

import { describe, expect, it } from "vitest";

import { caseSummary } from "../lib/case";
import type { Driver } from "../lib/types";

const d = (metric: string, value: number, benchmark: number, effect: number, horizon: "long" | "short" = "long"): Driver => ({
  metric, sub_score: "quality", horizon, value, benchmark, benchmark_source: "default", comparison: "higher_better", score: 50 + effect, weight: 1, effect });

describe("caseSummary", () => {
  const base = { name: "Alpha Ltd", rating: "accumulate", confidence: "high", long: 72, short: 60, trend: "The price is above its 50-day and 200-day averages, a steady uptrend." };

  it("states the view, the biggest supports, the biggest drags and the price trend", () => {
    const out = caseSummary({ ...base, drivers: [d("operating_margin", 28, 22, 6.8), d("roe", 18, 12, 4.1), d("debt_equity", 0.9, 0.3, -9), d("revenue_growth", 4, 10, -2), d("pe", 20, 25, 1), d("x", 1, 1, 0.5)] });
    expect(out[0]).toMatch(/Alpha Ltd.*accumulate.*high confidence/i);
    expect(out[0]).toContain("72");
    expect(out[1]).toMatch(/^What supports it: Operating margin 28 against a benchmark of 22 \(\+6\.8 points\)/);
    expect(out[1]).toContain("Roe");
    expect(out[1]).not.toContain("X 1");                       // only the three biggest
    expect(out[2]).toMatch(/^What counts against it: Debt equity 0\.9 against a benchmark of 0\.3 \(-9\.0 points\)/);
    expect(out[3]).toContain("steady uptrend");
  });

  it("says plainly when nothing supports or counts against the view", () => {
    const out = caseSummary({ ...base, trend: null, drivers: [] });
    expect(out.join(" ")).toMatch(/No indicator is adding to the score/i);
    expect(out.join(" ")).toMatch(/No indicator is pulling the score down/i);
  });

  it("handles an unrated company without inventing a rating", () => {
    const out = caseSummary({ ...base, rating: null, confidence: null, drivers: [] });
    expect(out[0]).toMatch(/not rated yet/i);
    expect(out.join(" ")).not.toMatch(/\b(buy|sell|order)\b/i);
  });
});

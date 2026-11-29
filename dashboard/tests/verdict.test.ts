import { describe, expect, it } from "vitest";

import { confidenceWords, firstItems, verdictOf } from "../lib/verdict";

describe("verdictOf", () => {
  it("turns each stance into a plain sentence with a tone", () => {
    expect(verdictOf("accumulate", false)).toMatchObject({ tone: "good", headline: "Looks favourable" });
    expect(verdictOf("hold", false)).toMatchObject({ tone: "neutral", headline: "Neutral, keep watching" });
    expect(verdictOf("reduce", false)).toMatchObject({ tone: "warn", headline: "Looks weak" });
    expect(verdictOf("avoid", false)).toMatchObject({ tone: "bad", headline: "Looks poor" });
  });
  it("says not enough evidence when the system has not rated it", () => {
    expect(verdictOf("insufficient evidence", false)).toMatchObject({ tone: "none", headline: "Not enough evidence yet" });
    expect(verdictOf(null, false).tone).toBe("none");
  });
  it("marks a lean from a score as provisional", () => {
    const v = verdictOf("hold", true);
    expect(v.headline).toBe("Leans neutral");
    expect(v.detail).toMatch(/not yet rated/i);
  });
});

describe("confidenceWords", () => {
  it("explains confidence in words", () => {
    expect(confidenceWords("high")).toMatch(/high confidence/i);
    expect(confidenceWords("low")).toMatch(/low confidence/i);
    expect(confidenceWords(null)).toMatch(/not recorded/i);
  });
});

describe("firstItems", () => {
  it("takes the first n strings from a list", () => {
    expect(firstItems(["a", "b", "c", "d"], 3)).toEqual(["a", "b", "c"]);
  });
  it("reads text from objects and ignores empty or unknown values", () => {
    expect(firstItems([{ text: "x" }, { reason: "y" }, { foo: 1 }, "", "z"], 5)).toEqual(["x", "y", "z"]);
    expect(firstItems(null, 3)).toEqual([]);
    expect(firstItems("not a list", 3)).toEqual([]);
  });
});

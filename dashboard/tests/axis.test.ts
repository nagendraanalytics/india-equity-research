import { describe, expect, it } from "vitest";
import { fullNum, niceTicks, shortNum, spreadIndices } from "../lib/axis";

describe("axis helpers", () => {
  it("gives round ticks inside the range", () => {
    expect(niceTicks(100, 159)).toEqual([100, 110, 120, 130, 140, 150]);
    expect(niceTicks(0, 60000).length).toBeGreaterThanOrEqual(5);
    expect(niceTicks(0, 60000).length).toBeLessThanOrEqual(8);
  });
  it("handles a flat range", () => expect(niceTicks(5, 5)).toEqual([5]));
  it("shortens big numbers", () => {
    expect(shortNum(10664300)).toBe("10.7M");
    expect(shortNum(60000)).toBe("60K");
    expect(shortNum(3506.8)).toBe("3507");
    expect(shortNum(12.34)).toBe("12.3");
    expect(shortNum(0.5)).toBe("0.5");
  });
  it("writes full numbers with separators", () => expect(fullNum(1234567.891)).toBe("12,34,567.89"));
  it("spreads x labels evenly with both ends", () => {
    expect(spreadIndices(126, 6)).toEqual([0, 25, 50, 75, 100, 125]);
    expect(spreadIndices(3, 6)).toEqual([0, 1, 2]);
  });
});

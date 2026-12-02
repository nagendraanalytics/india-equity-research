import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CandleChart } from "../components/CandleChart";
import { CandleBox } from "../components/CandleBox";
import type { CandlesResponse } from "../lib/types";
import { installFetch } from "./helpers";

const candles = Array.from({ length: 22 }, (_, i) => {
  const open = 100 + i, close = i % 2 ? open - 2 : open + 3;
  return { day: `2026-11-${String(i + 1).padStart(2, "0")}`, open, high: Math.max(open, close) + 2, low: Math.min(open, close) - 2, close, volume: 1000 + i };
});
const BODY: CandlesResponse = { isin: "INE000A01011", label: "research signal — not an order or investment advice", status: "ok", as_of: "2026-11-22", candles };

describe("CandleChart", () => {
  it("draws one candle per day, green when it closed up and red when down", () => {
    const { container } = render(<CandleChart candles={candles} />);
    expect(container.querySelectorAll("[data-candle]").length).toBe(22);
    expect(container.querySelectorAll("[data-candle='up']").length).toBe(11);
    expect(container.querySelectorAll("[data-candle='down']").length).toBe(11);
    expect(container.querySelectorAll("[data-candle] line").length).toBe(22);   // one wick each
  });
  it("labels price and date axes with several values", () => {
    render(<CandleChart candles={candles} />);
    expect(screen.getAllByTestId("y-tick").length).toBeGreaterThanOrEqual(4);
    expect(screen.getAllByTestId("x-tick").length).toBeGreaterThanOrEqual(4);
  });
  it("gives every candle a hover text with open, high, low, close and change", () => {
    const { container } = render(<CandleChart candles={candles} />);
    const t = container.querySelector("[data-candle='up'] title")!.textContent!;
    expect(t).toMatch(/2026-11-01/);
    expect(t).toMatch(/Open 100/); expect(t).toMatch(/High 105/); expect(t).toMatch(/Low 98/); expect(t).toMatch(/Close 103/);
    expect(t).toMatch(/\+3\.00%/);
  });
  it("says so when there is nothing to draw", () => {
    render(<CandleChart candles={[]} />);
    expect(screen.getByText(/no daily prices/i)).toBeInTheDocument();
  });
});

describe("CandleBox", () => {
  it("loads a week or a month on request", async () => {
    const { log } = installFetch({ "GET /stocks/INE000A01011/candles": BODY });
    render(<CandleBox isin="INE000A01011" />);
    const box = await screen.findByTestId("candle-box");
    await within(box).findByLabelText(/daily candles/i);
    expect(log.some((l) => l.includes("/candles?days=22"))).toBe(true);
    fireEvent.click(within(box).getByRole("button", { name: /1 week/i }));
    await within(box).findByLabelText(/daily candles/i);
    expect(log.some((l) => l.includes("/candles?days=5"))).toBe(true);
  });
});

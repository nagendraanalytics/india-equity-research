import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ForecastView } from "../components/ForecastView";
import { installFetch, tradingWords } from "./helpers";

vi.mock("next/navigation", () => ({ usePathname: () => "/forecast" }));

const R = (d: number, lo: number, hi: number) => ({ days: d, low_68: lo, high_68: hi, low_95: lo - 10, high_95: hi + 10 });
const BODY = {
  label: "typical-range estimate from past price moves, not a prediction or a price target",
  items: [
    { isin: "INE1", name: "Alpha Ltd", sector: "IT", rating: "accumulate", status: "ok", close: 1200, daily_move_pct: 1.2, trend: "up",
      ranges: [R(5, 1150, 1250), R(10, 1130, 1270), R(20, 1100, 1300)] },
    { isin: "INE2", name: "Beta Ltd", sector: "Auto", rating: null, status: "short_history", close: 50, daily_move_pct: null, trend: null, ranges: [] },
  ],
};

describe("forecast page", () => {
  it("shows the typical ranges, says it is not a prediction, and uses no order words", async () => {
    installFetch({ "GET /forecast": BODY });
    const { container } = render(<ForecastView />);
    const rows = await screen.findAllByTestId("forecast-row");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent(/1,150 to 1,250/);
    expect(rows[0]).toHaveTextContent(/recently rising/);
    expect(rows[1]).toHaveTextContent(/needs more price history/);
    expect(screen.getByText(/does not say whether the price will go up or down/i)).toBeInTheDocument();
    expect(tradingWords(container.textContent ?? "")).toEqual([]);
  });

  it("filters by company name", async () => {
    installFetch({ "GET /forecast": BODY });
    render(<ForecastView />);
    await screen.findAllByTestId("forecast-row");
    fireEvent.change(screen.getByLabelText("Find a company"), { target: { value: "beta" } });
    expect(screen.getAllByTestId("forecast-row")).toHaveLength(1);
  });
});

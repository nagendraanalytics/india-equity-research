import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { StockView } from "../components/StockView";
import { HISTORY, STOCK } from "./fixtures";
import { installFetch } from "./helpers";

const routes = (over: object = {}) => ({
  "GET /stocks/INE000A01011": { ...STOCK, ...over },
  "GET /stocks/INE000A01011/history": HISTORY,
});

describe("company page for a first-time reader", () => {
  it("opens with a verdict card: plain headline, confidence in words, price and change", async () => {
    installFetch(routes());
    render(<StockView isin="INE000A01011" />);
    const v = await screen.findByTestId("verdict");
    expect(within(v).getByText("Looks favourable")).toBeInTheDocument();
    expect(within(v).getByText(/high confidence/i)).toBeInTheDocument();
    expect(within(v).getByTestId("rating")).toHaveTextContent("accumulate");
    expect(within(v).getByTestId("v-price")).toHaveTextContent("1,520.5");
    expect(within(v).getByTestId("v-1d")).toHaveTextContent("+1.8%");
    expect(within(v).getByTestId("v-1d")).toHaveClass("sb-up");
  });

  it("calls an unrated stock a lean, not a rating", async () => {
    installFetch(routes({ rating: null }));
    render(<StockView isin="INE000A01011" />);
    const v = await screen.findByTestId("verdict");
    expect(within(v).getByText("Leans favourable")).toBeInTheDocument();
    expect(within(v).getByText(/not yet rated/i)).toBeInTheDocument();
  });

  it("lists up to three reasons for and three risks side by side", async () => {
    installFetch(routes({ benefits: ["a", "b", "c", "d"], risks: ["r1", "r2"] }));
    render(<StockView isin="INE000A01011" />);
    const good = await screen.findByTestId("why-good");
    expect(within(good).getAllByRole("listitem")).toHaveLength(3);
    expect(within(screen.getByTestId("why-risk")).getAllByRole("listitem")).toHaveLength(2);
  });

  it("shows one card per analyst that has data, and none for the ones that do not", async () => {
    installFetch(routes());
    render(<StockView isin="INE000A01011" />);
    const cards = await screen.findAllByTestId("analyst-card");
    const names = cards.map((c) => within(c).getByRole("heading").textContent);
    expect(names).toEqual(["Business quality", "Price trend", "Risk"]);
    expect(within(cards[0]).getByText(/growth/i)).toBeInTheDocument();
    expect(within(cards[0]).getByText("81")).toBeInTheDocument();
    expect(within(cards[1]).getByText(/64\.5/)).toBeInTheDocument();
    expect(within(cards[2]).getByText("Auditor resigned in FY25")).toBeInTheDocument();
  });

  it("keeps the detailed evidence behind a Show the evidence section and the analyst link", async () => {
    installFetch(routes());
    const { container } = render(<StockView isin="INE000A01011" />);
    await screen.findByTestId("verdict");
    const d = container.querySelector("details.evidence-box") as HTMLDetailsElement;
    expect(d).not.toBeNull();
    expect(d.open).toBe(false);
    expect(within(d).getByText("Show the evidence")).toBeInTheDocument();
    expect(within(d).getByRole("link", { name: /analyst view/i })).toHaveAttribute("href", "/analyst/5");
  });

  it("tells the story of the company in plain words above the detail", async () => {
    installFetch({ [`GET /stocks/${STOCK.isin}`]: STOCK, [`GET /stocks/${STOCK.isin}/history`]: HISTORY, "GET /watchlist": { items: [] },
      [`GET /stocks/${STOCK.isin}/algos`]: { isin: STOCK.isin, items: [] }, "GET /algos": { families: [], algos: [] } });
    render(<StockView isin={STOCK.isin} />);
    const story = await screen.findByTestId("company-story");
    expect(within(story).getByRole("heading", { name: "In plain words" })).toBeInTheDocument();
    expect(story).toHaveTextContent("Alpha Ltd is a large-cap Software company");
    expect(story).toHaveTextContent("Going well: Strong cash conversion");
    expect(story).toHaveTextContent(/research reading, not an instruction/i);
  });
});

import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { SectorsView } from "../components/SectorsView";
import { StockView } from "../components/StockView";
import { StocksView } from "../components/StocksView";
import { SECTORS, STOCK, STOCKS } from "./fixtures";
import { LABEL, installFetch } from "./helpers";

describe("sector table", () => {
  it("lists sectors with scores, confidence, freshness and a link to the stock list", async () => {
    installFetch({ "GET /sectors": SECTORS });
    render(<SectorsView />);
    const rows = await screen.findAllByTestId("sector-row");
    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByRole("link", { name: "Software" })).toHaveAttribute("href", "/stocks?sector=Software");
    expect(within(rows[0]).getByText("65.3")).toBeInTheDocument();
    expect(within(rows[0]).getByText("medium")).toBeInTheDocument();
    expect(within(rows[0]).getByTestId("freshness")).toHaveTextContent(/0 days old/);
    expect(within(rows[1]).getByTestId("freshness")).toHaveTextContent(/no data/i);
    expect(within(rows[1]).getByText(/stale/i)).toBeInTheDocument();
    expect(screen.getByTestId("threshold-note")).toHaveTextContent(/placeholder/i);
  });
  it("shows error state", async () => {
    installFetch({ "GET /sectors": { status: 500, body: { detail: "boom" } } });
    render(<SectorsView />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/boom/);
  });
});

describe("stock list", () => {
  it("is sortable through the sort param and filtered by sector", async () => {
    const { log } = installFetch({ "GET /stocks": STOCKS });
    const user = userEvent.setup();
    render(<StocksView sector="Software" />);
    await screen.findAllByTestId("stock-row");
    expect(log.at(-1)).toBe("GET /stocks?sector=Software&sort=name");
    await user.click(screen.getByRole("button", { name: /sort by long-term score/i }));
    await screen.findAllByTestId("stock-row");
    expect(log.at(-1)).toBe("GET /stocks?sector=Software&sort=long_term_score");
    await user.click(screen.getByRole("button", { name: /sort by long-term score/i }));
    await screen.findAllByTestId("stock-row");
    expect(log.at(-1)).toBe("GET /stocks?sector=Software&sort=-long_term_score");
    const rows = screen.getAllByTestId("stock-row");
    expect(within(rows[0]).getByRole("link", { name: "Alpha Ltd" })).toHaveAttribute("href", "/stocks/INE000A01011");
    expect(within(rows[0]).getByTestId("freshness")).toHaveTextContent(/as of 2026-11-06/i);
    expect(within(rows[1]).getByTestId("freshness")).toHaveTextContent(/no data/i);
    expect(within(rows[1]).getAllByText(/no rating/i).length).toBeGreaterThan(0);
  });
});

describe("stock page", () => {
  it("shows scores, rating label, freshness and red flags; links to the analyst view", async () => {
    installFetch({ "GET /stocks/INE000A01011": STOCK });
    render(<StockView isin="INE000A01011" />);
    expect(await screen.findByRole("heading", { name: /Alpha Ltd/ })).toBeInTheDocument();
    expect(screen.getByText("Auditor resigned in FY25")).toBeInTheDocument();
    expect(screen.getAllByText(LABEL).length).toBeGreaterThan(0);
    expect(screen.getByTestId("freshness")).toHaveTextContent(/as of 2026-11-06/i);
    expect(screen.getByTestId("rating")).toHaveTextContent("accumulate");
    expect(screen.getByRole("link", { name: /analyst view/i })).toHaveAttribute("href", "/analyst/5");
  });
  it("shows 404 as a visible message", async () => {
    installFetch({ "GET /stocks/NOPE": { status: 404, body: { detail: "unknown ISIN 'NOPE'" } } });
    render(<StockView isin="NOPE" />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/unknown ISIN/);
  });
});

describe("stock list cap class", () => {
  it("shows a cap badge per stock and filters by cap class", async () => {
    const { log } = installFetch({ "GET /stocks": STOCKS });
    const user = userEvent.setup();
    render(<StocksView sector="Software" />);
    const rows = await screen.findAllByTestId("stock-row");
    expect(within(rows[0]).getByTestId("cap")).toHaveTextContent("Large");
    expect(within(rows[1]).getByTestId("cap")).toHaveTextContent("Unclassified");
    await user.selectOptions(screen.getByLabelText(/market cap/i), "Large");
    await screen.findAllByTestId("stock-row");
    expect(log.at(-1)).toBe("GET /stocks?sector=Software&cap=Large&sort=name");
    await user.selectOptions(screen.getByLabelText(/market cap/i), "unclassified");
    await screen.findAllByTestId("stock-row");
    expect(log.at(-1)).toBe("GET /stocks?sector=Software&cap=unclassified&sort=name");
    await user.selectOptions(screen.getByLabelText(/market cap/i), "");
    await screen.findAllByTestId("stock-row");
    expect(log.at(-1)).toBe("GET /stocks?sector=Software&sort=name");
  });
});

describe("stock list price scores", () => {
  it("shows price-based scores in their own labelled columns and sorts by them", async () => {
    const { log } = installFetch({ "GET /stocks": STOCKS });
    const user = userEvent.setup();
    render(<StocksView sector="Software" />);
    const rows = await screen.findAllByTestId("stock-row");
    expect(within(rows[0]).getByTestId("price-long")).toHaveTextContent("64.5");
    expect(within(rows[0]).getByTestId("price-short")).toHaveTextContent("41");
    expect(within(rows[1]).getByTestId("price-long")).toHaveTextContent("—");
    await user.click(screen.getByRole("button", { name: /sort by price score \(long-term\)/i }));
    await screen.findAllByTestId("stock-row");
    expect(log.at(-1)).toBe("GET /stocks?sector=Software&sort=price_long_score");
  });
});

describe("stock list layout", () => {
  const many = (n: number) => ({
    ...STOCKS, count: n,
    items: Array.from({ length: n }, (_, i) => ({ ...STOCKS.items[0], isin: `INE${String(i).padStart(3, "0")}A01011`, name: `Company ${String(i).padStart(2, "0")}`, nse_code: `C${i}` })),
  });

  it("pages the list so it fits one screen and keeps the range readable", async () => {
    installFetch({ "GET /stocks": many(30) });
    const user = userEvent.setup();
    render(<StocksView />);
    expect(await screen.findAllByTestId("stock-row")).toHaveLength(12);
    expect(screen.getByTestId("st-range")).toHaveTextContent("1–12 of 30");
    expect(screen.getByRole("button", { name: "Previous page" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Next page" }));
    expect(screen.getByTestId("st-range")).toHaveTextContent("13–24 of 30");
    await user.click(screen.getByRole("button", { name: "Next page" }));
    expect(screen.getAllByTestId("stock-row")).toHaveLength(6);
    expect(screen.getByRole("button", { name: "Next page" })).toBeDisabled();
  });

  it("searches by name or code on the page without another request and goes back to page 1", async () => {
    const { log } = installFetch({ "GET /stocks": many(30) });
    const user = userEvent.setup();
    render(<StocksView />);
    await screen.findAllByTestId("stock-row");
    await user.click(screen.getByRole("button", { name: "Next page" }));
    const before = log.length;
    await user.type(screen.getByLabelText("Search"), "company 07");
    expect(screen.getAllByTestId("stock-row")).toHaveLength(1);
    expect(screen.getByTestId("st-range")).toHaveTextContent("1–1 of 1");
    expect(log.length).toBe(before);
  });

  it("shows the last price and the daily and monthly change in green or red", async () => {
    installFetch({ "GET /stocks": STOCKS });
    render(<StocksView sector="Software" />);
    const rows = await screen.findAllByTestId("stock-row");
    expect(within(rows[0]).getByTestId("price")).toHaveTextContent("1,520.5");
    expect(within(rows[0]).getByTestId("chg-1d")).toHaveTextContent("+1.8%");
    expect(within(rows[0]).getByTestId("chg-1d")).toHaveClass("sb-up");
    expect(within(rows[0]).getByTestId("chg-1m")).toHaveTextContent("+6.2%");
    expect(within(rows[1]).getByTestId("price")).toHaveTextContent("—");
  });
});

describe("sector page price view", () => {
  const stocks = { ...STOCKS, items: [
    { ...STOCKS.items[0], sector: "Software", cap_class: "Large", price_long_score: 70, chg_1d_pct: 2, chg_1m_pct: 5 },
    { ...STOCKS.items[0], isin: "INE9", name: "Gamma", sector: "Software", cap_class: "Small", price_long_score: 30, chg_1d_pct: -1, chg_1m_pct: 3 },
  ] };

  it("adds price strength, strong and weak counts, daily change and a sector by market-cap heatmap", async () => {
    installFetch({ "GET /sectors": SECTORS, "GET /stocks": stocks });
    render(<SectorsView />);
    const rows = await screen.findAllByTestId("sector-row");
    expect(within(rows[0]).getByTestId("sec-strong")).toHaveTextContent("1");
    expect(within(rows[0]).getByTestId("sec-weak")).toHaveTextContent("1");
    expect(within(rows[0]).getByTestId("sec-1d")).toHaveTextContent("+0.5%");
    expect(await screen.findByRole("img", { name: "Average price score by sector and market cap" })).toBeInTheDocument();
    expect(screen.getAllByTestId("board-help").length).toBeGreaterThanOrEqual(2);
  });

  it("still lists the sectors when the stock prices are not available", async () => {
    installFetch({ "GET /sectors": SECTORS });
    render(<SectorsView />);
    const rows = await screen.findAllByTestId("sector-row");
    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByTestId("sec-1d")).toHaveTextContent("—");
  });
});

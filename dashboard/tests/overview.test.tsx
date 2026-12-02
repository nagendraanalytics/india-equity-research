import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { OverviewView } from "../components/OverviewView";
import { RatingBar, Scatter, Sparkline } from "../components/charts";
import { SECTORS, STOCKS } from "./fixtures";
import { installFetch } from "./helpers";

const MORE = {
  ...STOCKS, count: 3,
  items: [...STOCKS.items,
    { ...STOCKS.items[0], isin: "INE000C01013", name: "Gamma Ltd", sector: "Hardware", industry: "Devices",
      long_term_score: 28, short_term_score: 40, rating: "avoid", confidence: "high" }],
};

describe("overview", () => {
  it("shows tiles, charts and one row per stock, best long-term score first", async () => {
    installFetch({ "GET /stocks": MORE, "GET /sectors": SECTORS });
    render(<OverviewView mode="analysis" />);
    await screen.findByText("Highest long-term scores");
    expect(screen.getAllByRole("img").length).toBeGreaterThanOrEqual(4);
    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(3);
    expect(rows[0].textContent).toContain("Alpha Ltd");
    expect(rows[2].textContent).toContain("Beta Ltd");   // unscored sorts last
  });

  it("filters by search, sector and rating", async () => {
    installFetch({ "GET /stocks": MORE, "GET /sectors": SECTORS });
    render(<OverviewView mode="analysis" />);
    await screen.findByText("Highest long-term scores");
    fireEvent.change(screen.getByLabelText("Rating"), { target: { value: "avoid" } });
    expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(2);
    fireEvent.change(screen.getByLabelText("Rating"), { target: { value: "" } });
    fireEvent.change(screen.getByLabelText("Sector"), { target: { value: "Software" } });
    expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(3);
    fireEvent.change(screen.getByLabelText("Search"), { target: { value: "zzz" } });
    expect(screen.getByText("No stocks match these filters.")).toBeTruthy();
  });

  it("keeps the research-signal label and uncalibrated caveat visible", async () => {
    installFetch({ "GET /stocks": STOCKS, "GET /sectors": SECTORS });
    render(<OverviewView mode="analysis" />);
    await screen.findByText("Highest long-term scores");
    expect(screen.getByText(/not an order or investment advice/)).toBeTruthy();
    expect(screen.getByText(/not been\s+calibrated/)).toBeTruthy();
  });

  it("shows an error and an empty state", async () => {
    installFetch({ "GET /stocks": { status: 500, body: { detail: "db down" } }, "GET /sectors": SECTORS });
    render(<OverviewView />);
    expect(await screen.findByRole("alert")).toBeTruthy();
  });
});

describe("charts", () => {
  it("rating bar describes its counts; empty input says so", () => {
    const { unmount } = render(<RatingBar counts={{ accumulate: 2, avoid: 1 }} />);
    expect(screen.getByRole("img").getAttribute("aria-label")).toContain("2 accumulate");
    unmount();
    render(<RatingBar counts={{}} />);
    expect(screen.getByText("No stocks to chart.")).toBeTruthy();
  });
  it("scatter and sparkline handle empty and gapped data", () => {
    const a = render(<Scatter dots={[]} />);
    expect(screen.getByText(/No stock has both scores/)).toBeTruthy();
    a.unmount();
    const b = render(<Sparkline label="h" points={[{ date: "d1", value: null }, { date: "d2", value: 50 }, { date: "d3", value: 60 }]} />);
    expect(b.container.querySelector("path")?.getAttribute("d")).toMatch(/^M[\d. ]+L/);
    b.unmount();
    render(<Sparkline label="h" points={[{ date: "d1", value: null }]} />);
    expect(screen.getByText("no history")).toBeTruthy();
  });
});

describe("overview market cap and price scores", () => {
  it("filters by market cap and shows market cap and price scores per stock", async () => {
    installFetch({ "GET /stocks": MORE, "GET /sectors": SECTORS });
    render(<OverviewView mode="analysis" />);
    await screen.findByText("Highest long-term scores");
    const rows = () => within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rows()[0].textContent).toContain("Large");
    expect(rows()[0].textContent).toContain("64.5");           // price long-term score
    fireEvent.change(screen.getByLabelText("Market cap"), { target: { value: "unclassified" } });
    expect(rows()).toHaveLength(1);
    expect(rows()[0].textContent).toContain("Beta Ltd");
    fireEvent.change(screen.getByLabelText("Market cap"), { target: { value: "Large" } });
    expect(rows()).toHaveLength(2);                            // Alpha and Gamma are Large in the fixture
  });
});

describe("overview market board", () => {
  it("shows the heatmap, the score spread chart, ranking lists and tabs that follow the filters", async () => {
    installFetch({ "GET /stocks": MORE, "GET /sectors": SECTORS });
    render(<OverviewView />);
    const board = await screen.findByTestId("market-board");
    expect(within(board).getByRole("img", { name: "Average price score by sector and market cap" })).toBeTruthy();
    expect(within(board).getByRole("img", { name: "Price score distribution" })).toBeTruthy();
    expect(within(board).getAllByTestId("board-li").length).toBeGreaterThan(0);
    const ranking = within(screen.getByRole("group", { name: "Ranking" }));
    fireEvent.click(ranking.getByRole("button", { name: "Weakest" }));
    expect(within(screen.getByTestId("market-board")).getAllByTestId("board-li").length).toBeGreaterThan(0);
    fireEvent.click(ranking.getByRole("button", { name: "Strongest" }));
    expect(within(screen.getByTestId("market-board")).getAllByTestId("board-li").length).toBeGreaterThan(0);
    const tbl = within(screen.getByRole("group", { name: "Overview table" }));
    fireEvent.click(tbl.getByRole("button", { name: "Weakest" }));
    expect(within(screen.getByTestId("market-board")).getAllByTestId("board-row").length).toBeGreaterThan(0);
    fireEvent.click(within(screen.getByRole("group", { name: "Filter by market cap" })).getByRole("button", { name: "Large" }));
    expect((screen.getByLabelText("Market cap") as HTMLSelectElement).value).toBe("Large");
  });

  it("opens with a plain-English market mood line and explains each card", async () => {
    installFetch({ "GET /stocks": MORE, "GET /sectors": SECTORS });
    render(<OverviewView />);
    const board = await screen.findByTestId("market-board");
    const mood = within(board).getByTestId("board-mood");
    expect(mood.textContent).toMatch(/scored companies are strong/);
    expect(within(board).getAllByTestId("board-help").length).toBeGreaterThanOrEqual(4);
  });

  it("keeps the board on the market page and the long tables on the analysis page", async () => {
    installFetch({ "GET /stocks": MORE, "GET /sectors": SECTORS });
    const m = render(<OverviewView />);
    await screen.findByTestId("market-board");
    expect(screen.queryByRole("table", { name: /./ })).toBeNull();
    expect(screen.queryByText("All stocks")).toBeNull();
    m.unmount();
    render(<OverviewView mode="analysis" />);
    await screen.findByText("All stocks");
    expect(screen.queryByTestId("market-board")).toBeNull();
  });

  it("explains the full analysis section in plain words below the board", async () => {
    installFetch({ "GET /stocks": MORE, "GET /sectors": SECTORS });
    render(<OverviewView mode="analysis" />);
    const help = await screen.findByTestId("ov-help");
    expect(help.textContent).toMatch(/full analysis/i);
  });

  it("has Top gainers and Top losers tabs showing the daily change", async () => {
    installFetch({ "GET /stocks": MORE, "GET /sectors": SECTORS });
    render(<OverviewView />);
    const board = await screen.findByTestId("market-board");
    const ranking = within(screen.getByRole("group", { name: "Ranking" }));
    fireEvent.click(ranking.getByRole("button", { name: "Top gainers" }));
    const li = within(board).getAllByTestId("board-li");
    expect(li[0].textContent).toContain("Alpha Ltd");
    expect(li[0].textContent).toContain("+1.8%");
    fireEvent.click(ranking.getByRole("button", { name: "Top losers" }));
    expect(within(board).getAllByTestId("board-li")[0].textContent).toContain("Alpha Ltd");
  });
});

describe("overview market index", () => {
  const points = Array.from({ length: 80 }, (_, i) => ({ day: new Date(Date.UTC(2026, 8, 1 + i)).toISOString().slice(0, 10), value: 100 + i }));
  const INDEX = { cap: "all", series: "ier_market_all", note: "Research view: equal-weighted average.", points };

  it("draws the equal-weighted index, follows the market cap pills and the range pills", async () => {
    const { log } = installFetch({ "GET /stocks": MORE, "GET /sectors": SECTORS, "GET /market/index": INDEX });
    render(<OverviewView />);
    const board = await screen.findByTestId("market-board");
    expect(await within(board).findByRole("img", { name: "Market index" })).toBeTruthy();
    expect(within(board).getByTestId("index-change").textContent).toContain("+79.0%");     // whole series, 100 -> 179
    fireEvent.click(within(board).getByRole("button", { name: "1M" }));
    expect(within(board).getByTestId("index-change").textContent).toContain("+13.3%");     // last 22 points: 158 -> 179
    fireEvent.click(within(screen.getByRole("group", { name: "Filter by market cap" })).getByRole("button", { name: "Mid" }));
    await waitFor(() => expect(log).toContain("GET /market/index?cap=Mid"));
    expect(within(board).getByText("Research view: equal-weighted average.")).toBeTruthy();
  });

  it("labels the index with several values and dates, and a readout for every day", async () => {
    installFetch({ "GET /stocks": MORE, "GET /sectors": SECTORS, "GET /market/index": INDEX });
    render(<OverviewView />);
    const board = await screen.findByTestId("market-board");
    await within(board).findByRole("img", { name: "Market index" });
    expect(within(board).getAllByTestId("y-tick").length).toBeGreaterThanOrEqual(4);
    expect(within(board).getAllByTestId("x-tick").length).toBeGreaterThanOrEqual(5);
    const first = board.querySelector("[data-testid=hover-strips] title")!.textContent!;
    expect(first).toMatch(/since the start/);
  });

  it("explains when the index is not built yet", async () => {
    installFetch({ "GET /stocks": MORE, "GET /sectors": SECTORS, "GET /market/index": { cap: "all", series: "x", note: "n", points: [] } });
    render(<OverviewView />);
    const board = await screen.findByTestId("market-board");
    expect(await within(board).findByText(/index is not available yet/i)).toBeTruthy();
  });
});


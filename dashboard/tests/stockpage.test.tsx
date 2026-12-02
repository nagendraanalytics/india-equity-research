import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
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
      [`GET /stocks/${STOCK.isin}/algos`]: { isin: STOCK.isin, items: [], composite: null, rules: { long: null, short: null }, with_algorithms: { long: null, short: null, weight: 0 } }, "GET /algos": { families: [], algos: [] } });
    render(<StockView isin={STOCK.isin} />);
    const story = await screen.findByTestId("company-story");
    expect(within(story).getByRole("heading", { name: "In plain words" })).toBeInTheDocument();
    expect(story).toHaveTextContent("Alpha Ltd is a large-cap Software company");
    expect(story).toHaveTextContent("Going well: Strong cash conversion");
    expect(story).toHaveTextContent(/research reading, not an instruction/i);
  });
});

const DRIVERS = {
  isin: "INE000A01011", rules_version: "it-1", long_term: 62, short_term: 48, label: "x", notes: [],
  drivers: [
    { metric: "operating_margin", sub_score: "quality", horizon: "long", value: 28, benchmark: 22, benchmark_source: "default", comparison: "higher_better", score: 63.6, weight: 1, effect: 6.8 },
    { metric: "debt_equity", sub_score: "balance_sheet", horizon: "long", value: 0.4, benchmark: 0.1, benchmark_source: "industry median", comparison: "lower_better", score: 0, weight: 1, effect: -25 },
  ],
  missing: [{ metric: "attrition" }],
  changes: { run_date: "2026-11-30", previous_run_date: "2026-11-23", long_delta: -8, short_delta: -2,
    sub_scores: [{ name: "growth", previous: 70, current: 40, delta: -30 }] },
};

describe("what moves this score", () => {
  it("lists each indicator with its effect, the missing data and what changed since the last run", async () => {
    installFetch({ ...routes(), "GET /stocks/INE000A01011/drivers": DRIVERS });
    render(<StockView isin="INE000A01011" />);
    const panel = await screen.findByTestId("drivers");
    const rows = within(panel).getAllByTestId("driver-row");
    expect(rows[0]).toHaveTextContent("Debt equity");           // biggest effect first
    expect(rows[0]).toHaveTextContent("-25.0");
    expect(rows[0]).toHaveClass("drv-down");
    expect(rows[1]).toHaveTextContent("Operating margin");
    expect(rows[1]).toHaveTextContent("+6.8");
    expect(within(panel).getByTestId("drivers-missing")).toHaveTextContent("Attrition");
    const ch = within(panel).getByTestId("drivers-changes");
    expect(ch).toHaveTextContent(/long-term -8\.0/i);
    expect(ch).toHaveTextContent(/growth 70 to 40/i);
  });

  it("stays out of the way when the drivers cannot be loaded", async () => {
    installFetch(routes());
    render(<StockView isin="INE000A01011" />);
    await screen.findByTestId("verdict");
    expect(screen.queryByTestId("drivers")).not.toBeInTheDocument();
  });
});

const CHART = { dates: ["2026-11-27", "2026-11-28", "2026-11-29", "2026-11-30"], markers: [], as_of: "2026-11-30",
  caption: "Closing price, last 4 trading days",
  panels: [{ title: "Price", kind: "price", y_bands: [], series: [
    { name: "Close", values: [100, 102, 101, 105], style: "line" }, { name: "50-day average", values: [null, null, 100, 101], style: "dashed" }] }] };

describe("price chart on the company page", () => {
  it("shows the price chart up front, not only inside the evidence box, and lets the reader change the range", async () => {
    const { log } = installFetch({ ...routes(), "GET /stocks/INE000A01011/chart": CHART });
    render(<StockView isin="INE000A01011" />);
    const box = await screen.findByTestId("stock-chart");
    expect(box.closest("details")).toBeNull();
    expect(await within(box).findByRole("img", { name: /closing price/i })).toBeInTheDocument();
    await userEvent.click(within(box).getByRole("button", { name: "3 years" }));
    expect(log.some((l) => l.includes("/chart?points=756"))).toBe(true);
  });

  it("says so when there is no price history yet", async () => {
    installFetch({ ...routes(), "GET /stocks/INE000A01011/chart": { dates: [], panels: [], markers: [], caption: "needs daily prices", as_of: null } });
    render(<StockView isin="INE000A01011" />);
    expect(await within(await screen.findByTestId("stock-chart")).findByText(/needs daily prices/i)).toBeInTheDocument();
  });
});

const READ = { isin: "INE000A01011", label: "x", as_of: "2026-11-30", close: 105, status: "ok", note: "",
  trend: { state: "up", text: "The price is above its 50-day and 200-day averages: the recent direction is up (a description, not a forecast)." },
  returns: { "1m": 4.2, "3m": 9.1, "6m": null, "1y": 22.5 }, range: null, drawdown_pct: -3.1, volatility: null, volume: null,
  lines: ["The price is above its 50-day and 200-day averages: the recent direction is up (a description, not a forecast).", "Change over 1 month +4.2%, 3 months +9.1%, 1 year +22.5%."] };

describe("price read on the company page", () => {
  it("lists the plain-words lines and a returns strip", async () => {
    installFetch({ ...routes(), "GET /stocks/INE000A01011/price-read": READ });
    render(<StockView isin="INE000A01011" />);
    const box = await screen.findByTestId("price-read");
    expect(box).toHaveTextContent(/recent direction is up/i);
    expect(within(box).getByTestId("pr-returns")).toHaveTextContent(/1 month.*\+4\.2%/);
    expect(within(box).getByTestId("pr-returns")).toHaveTextContent(/1 year.*\+22\.5%/);
    expect(within(box).getByTestId("pr-returns")).toHaveClass("pr-returns");
    expect(within(box).queryByText(/6 months/)).not.toBeInTheDocument();
  });

  it("shows the note instead when history is short, and hides when nothing loads", async () => {
    installFetch({ ...routes(), "GET /stocks/INE000A01011/price-read": { ...READ, status: "short_history", trend: null, lines: ["Change over 1 month +4.2%."], note: "Only 30 daily prices; need 200 for the 200-day average and a full trend read." } });
    render(<StockView isin="INE000A01011" />);
    expect(await screen.findByTestId("price-read")).toHaveTextContent(/need 200/i);
  });

  it("stays out of the way when it cannot be loaded", async () => {
    installFetch(routes());
    render(<StockView isin="INE000A01011" />);
    await screen.findByTestId("verdict");
    expect(screen.queryByTestId("price-read")).not.toBeInTheDocument();
  });
});

describe("the case for the view", () => {
  const hist = { isin: "INE000A01011", label: "x", items: [
    { run_date: "2026-11-16", long_term_score: 55, short_term_score: 40, confidence: "high", rating: "hold" },
    { run_date: "2026-11-23", long_term_score: 62, short_term_score: 48, confidence: "high", rating: "accumulate" }] };

  it("sums up the view, charts what lifts and drags the score, and charts the score over time", async () => {
    installFetch({ ...routes(), "GET /stocks/INE000A01011/drivers": DRIVERS, "GET /stocks/INE000A01011/price-read": READ,
                   "GET /stocks/INE000A01011/history": hist });
    render(<StockView isin="INE000A01011" />);
    const box = await screen.findByTestId("case");
    expect(await within(box).findByTestId("case-summary")).toHaveTextContent(/our view is "accumulate".*What supports it: Operating margin 28/s);
    expect(within(box).getByTestId("case-summary")).toHaveTextContent(/What counts against it: Debt equity 0\.4/);
    expect(within(box).getByTestId("case-summary")).toHaveTextContent(/recent direction is up/);
    expect(within(box).getByRole("img", { name: /what lifts and what drags the score/i })).toBeInTheDocument();
    expect(within(box).getByRole("img", { name: /score over time/i })).toBeInTheDocument();
    expect(box).toHaveTextContent(/not a guarantee/i);
  });

  it("still shows the summary when the drivers cannot be loaded", async () => {
    installFetch(routes());
    render(<StockView isin="INE000A01011" />);
    expect(await screen.findByTestId("case-summary")).toHaveTextContent(/our view is/i);
    expect(screen.queryByRole("img", { name: /what lifts and what drags/i })).not.toBeInTheDocument();
  });
});

const INVAL = {
  isin: "INE000A01011", label: "x",
  price: { as_of: "2026-11-30", close: 1520.5, levels: [], status: "above", note: "The short-term view weakens if the price closes below the 50-day average (1,480.00), 2.7% under the last close.",
    review_level: { id: "sma50", label: "50-day average", value: 1480, distance_pct: -2.7 } },
  long_term: [{ metric: "operating_margin", sub_score: "quality", value: 28, benchmark: 22, effect: 6.8, turns_when: "falls below", gap: 6 }],
  red_flags: [{ metric: "promoter_pledging", rule: "above 25", threshold: 25, value: 3, triggered: false }],
};

describe("what would make this view wrong", () => {
  it("shows the price review level, the long-term strengths to watch and the red-flag lines", async () => {
    installFetch({ ...routes(), "GET /stocks/INE000A01011/invalidation": INVAL });
    render(<StockView isin="INE000A01011" />);
    const panel = await screen.findByTestId("invalidation");
    expect(within(panel).getByTestId("inv-price")).toHaveTextContent(/closes below the 50-day average/i);
    expect(within(panel).getByTestId("inv-long")).toHaveTextContent(/operating margin.*falls below 22/i);
    expect(within(panel).getByTestId("inv-flags")).toHaveTextContent(/promoter pledging.*above 25/i);
  });

  it("stays out of the way when it cannot be loaded", async () => {
    installFetch(routes());
    render(<StockView isin="INE000A01011" />);
    await screen.findByTestId("verdict");
    expect(screen.queryByTestId("invalidation")).not.toBeInTheDocument();
  });
});

describe("group and corporate actions", () => {
  const CORP = { isin: "INE000A01011", status: "merged",
    links: [{ relation: "parent", related_name: "Globex Inc", ownership_pct: 75, note: null, source_url: null }],
    events: [{ kind: "open_offer", status: "pending", title: "Open offer by Globex", event_date: "2026-12-05", source_url: null }] };

  it("shows a closed-company banner, the foreign parent and pending events", async () => {
    installFetch({ ...routes(), "GET /stocks/INE000A01011/corporate": CORP });
    render(<StockView isin="INE000A01011" />);
    const panel = await screen.findByTestId("corporate");
    expect(within(panel).getByTestId("corp-status")).toHaveTextContent(/merged/i);
    expect(within(panel).getByTestId("corp-link")).toHaveTextContent("Globex Inc");
    expect(within(panel).getByTestId("corp-link")).toHaveTextContent("75%");
    const ev = within(panel).getByTestId("corp-event");
    expect(ev).toHaveTextContent("Open offer by Globex");
    expect(ev).toHaveTextContent(/pending/i);
  });

  it("is hidden for an active company with no group ties or events", async () => {
    installFetch({ ...routes(), "GET /stocks/INE000A01011/corporate": { ...CORP, status: "active", links: [], events: [] } });
    render(<StockView isin="INE000A01011" />);
    await screen.findByTestId("verdict");
    expect(screen.queryByTestId("corporate")).not.toBeInTheDocument();
  });
});

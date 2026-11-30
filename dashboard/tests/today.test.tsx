import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { TodayView } from "../components/TodayView";
import { STOCKS } from "./fixtures";
import { installFetch } from "./helpers";

const base = STOCKS.items[0];
const ITEMS = {
  ...STOCKS, count: 4,
  items: [
    { ...base, isin: "A", name: "Alpha Ltd", sector: "Software", price_long_score: 80, chg_1d_pct: 3 },
    { ...base, isin: "B", name: "Beta Ltd", sector: "Software", price_long_score: 70, chg_1d_pct: 1 },
    { ...base, isin: "C", name: "Gamma Ltd", sector: "Hardware", price_long_score: 20, chg_1d_pct: -2 },
    { ...base, isin: "D", name: "Delta Ltd", sector: "Hardware", price_long_score: 30, chg_1d_pct: -4 },
  ],
};
const INDEX = { cap: "all", series: "ier_market_all", note: "n", points: Array.from({ length: 30 }, (_, i) => ({ day: `2026-10-${String(i + 1).padStart(2, "0")}`, value: 100 + i })) };

describe("Today page", () => {
  it("opens with a plain market summary, three things to know and the biggest movers", async () => {
    installFetch({ "GET /stocks": ITEMS, "GET /market/index": INDEX });
    render(<TodayView />);
    expect(await screen.findByRole("heading", { name: "Today" })).toBeInTheDocument();
    const points = await screen.findAllByTestId("today-point");
    expect(points).toHaveLength(3);
    expect(points[1]).toHaveTextContent("Software is leading today");
    const risers = screen.getByTestId("today-risers");
    expect(within(risers).getAllByRole("listitem")[0]).toHaveTextContent("Alpha Ltd");
    expect(within(risers).getByRole("link", { name: "Alpha Ltd" })).toHaveAttribute("href", "/stocks/A");
    const fallers = screen.getByTestId("today-fallers");
    expect(within(fallers).getAllByRole("listitem")[0]).toHaveTextContent("Delta Ltd");
    expect(within(fallers).getAllByRole("listitem")[0]).toHaveTextContent("-4.0%");
  });

  it("shows the market index line and links on to the full lists", async () => {
    installFetch({ "GET /stocks": ITEMS, "GET /market/index": INDEX });
    render(<TodayView />);
    expect(await screen.findByRole("img", { name: "Market index" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See all stocks" })).toHaveAttribute("href", "/stocks");
    expect(screen.getByRole("link", { name: "See sectors" })).toHaveAttribute("href", "/sectors");
  });

  it("says why when there is no data yet and shows errors", async () => {
    installFetch({ "GET /stocks": { ...STOCKS, items: [] }, "GET /market/index": INDEX });
    const a = render(<TodayView />);
    expect(await screen.findByText(/not loaded yet/i)).toBeInTheDocument();
    a.unmount();
    installFetch({ "GET /stocks": { status: 500, body: { detail: "db down" } } });
    render(<TodayView />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/db down/);
  });

  it("adds a narrated daily briefing with a section each for market, sectors, size, closer look and data", async () => {
    installFetch({ "GET /stocks": ITEMS, "GET /market/index": INDEX, "GET /watchlist": { items: [] } });
    render(<TodayView />);
    expect(await screen.findByRole("heading", { name: "Today's briefing" })).toBeInTheDocument();
    const market = screen.getByTestId("briefing-market");
    expect(within(market).getByRole("heading", { name: "The market" })).toBeInTheDocument();
    expect(market).toHaveTextContent("2 are strong, 0 are neutral and 2 are weak");
    expect(screen.getByTestId("briefing-sectors")).toHaveTextContent("Software led, up 2.0% on average");
    expect(screen.getByTestId("briefing-watch")).toHaveTextContent("research readings, not instructions");
    expect(screen.getByTestId("briefing-data")).toHaveTextContent(/not investment advice/i);
  });

  it("shows no briefing when nothing is scored yet", async () => {
    installFetch({ "GET /stocks": { ...STOCKS, items: [] }, "GET /market/index": INDEX });
    render(<TodayView />);
    await screen.findByText(/not loaded yet/i);
    expect(screen.queryByRole("heading", { name: "Today's briefing" })).toBeNull();
  });

  it("shows how the people's own stocks did today, and what changed for them", async () => {
    const item = (o: object) => ({ ...ITEMS.items[0], added_at: "2026-11-01", previous_rating: "hold", change: "unchanged", ...o });
    installFetch({ "GET /stocks": ITEMS, "GET /market/index": INDEX,
      "GET /watchlist": { items: [item({ isin: "A", name: "Alpha Ltd", rating: "accumulate", change: "improved", chg_1d_pct: 3 }), item({ isin: "C", name: "Gamma Ltd", chg_1d_pct: -2 })] } });
    render(<TodayView />);
    const card = await screen.findByTestId("today-watchlist");
    expect(within(card).getByRole("heading", { name: "Your watchlist today" })).toBeInTheDocument();
    expect(card).toHaveTextContent("You follow 2 stocks");
    expect(card).toHaveTextContent("Alpha Ltd improved from hold to accumulate");
    expect(within(card).getByRole("link", { name: "Open your watchlist" })).toHaveAttribute("href", "/watchlist");
  });

  it("invites people with an empty watchlist to follow some stocks", async () => {
    installFetch({ "GET /stocks": ITEMS, "GET /market/index": INDEX, "GET /watchlist": { items: [] } });
    render(<TodayView />);
    const card = await screen.findByTestId("today-watchlist");
    expect(card).toHaveTextContent(/not following any stock yet/i);
    expect(within(card).getByRole("link", { name: "Browse stocks" })).toHaveAttribute("href", "/stocks");
  });

  it("leaves the watchlist card out, and still shows the market, if the watchlist cannot be loaded", async () => {
    installFetch({ "GET /stocks": ITEMS, "GET /market/index": INDEX, "GET /watchlist": { status: 500, body: { detail: "down" } } });
    render(<TodayView />);
    expect(await screen.findByRole("heading", { name: "Today" })).toBeInTheDocument();
    expect(screen.queryByTestId("today-watchlist")).toBeNull();
  });

  it("adds research cards: rating coverage, top and bottom scores and a sector scorecard", async () => {
    const scored = { ...ITEMS, items: ITEMS.items.map((x, k) => ({ ...x, long_term_score: 80 - k * 20, rating: k === 0 ? "accumulate" : "insufficient evidence", confidence: k === 0 ? "medium" : "low", sector: k < 2 ? "Software" : "Hardware" })) };
    installFetch({ "GET /stocks": scored, "GET /market/index": INDEX });
    render(<TodayView />);
    const snap = await screen.findByTestId("today-research");
    expect(snap).toHaveTextContent(/1 of 4 companies have a research rating/i);
    expect(snap).toHaveTextContent(/3 .*not enough evidence/i);
    const top = screen.getByTestId("today-top-scores");
    expect(within(top).getAllByRole("listitem")[0]).toHaveTextContent("Alpha Ltd");
    expect(within(top).getAllByRole("listitem")[0]).toHaveTextContent("80");
    const bottom = screen.getByTestId("today-bottom-scores");
    expect(within(bottom).getAllByRole("listitem")[0]).toHaveTextContent("Delta Ltd");
    const sectors = screen.getByTestId("today-sector-scores");
    expect(within(sectors).getAllByRole("row").length).toBeGreaterThan(1);
    expect(within(sectors).getByRole("link", { name: "Software" })).toHaveAttribute("href", "/stocks?sector=Software");
  });

  it("lists recent corporate actions with a link to each company, and hides the card when there are none", async () => {
    const events = { items: [{ isin: "A", name: "Alpha Ltd", sector: "Software", kind: "open_offer", status: "pending", title: "Open offer by Globex", event_date: "2026-11-28", source_url: null }] };
    installFetch({ "GET /stocks": ITEMS, "GET /market/index": INDEX, "GET /market/events": events });
    const { unmount } = render(<TodayView />);
    const card = await screen.findByTestId("today-events");
    expect(within(card).getByRole("link", { name: "Alpha Ltd" })).toHaveAttribute("href", "/stocks/A");
    expect(card).toHaveTextContent(/open offer/i);
    expect(card).toHaveTextContent(/pending/i);
    unmount();
    installFetch({ "GET /stocks": ITEMS, "GET /market/index": INDEX, "GET /market/events": { items: [] } });
    render(<TodayView />);
    await screen.findByTestId("today-research");
    expect(screen.queryByTestId("today-events")).not.toBeInTheDocument();
  });
});

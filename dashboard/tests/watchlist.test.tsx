import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Nav } from "../components/Nav";
import { StockView } from "../components/StockView";
import { WatchlistView } from "../components/WatchlistView";
import { HISTORY, STOCK, STOCKS } from "./fixtures";
import { installFetch } from "./helpers";

vi.mock("next/navigation", () => ({ usePathname: () => "/watchlist" }));

const ITEM = (over: object = {}) => ({ ...STOCKS.items[0], added_at: "2026-11-01T08:00:00Z", previous_rating: null, change: "unchanged", ...over });
const LIST = (items: object[]) => ({ items });

describe("watchlist page", () => {
  it("starts with a plain invitation when nothing is followed", async () => {
    installFetch({ "GET /watchlist": LIST([]) });
    render(<WatchlistView />);
    expect(await screen.findByText(/not following any stock yet/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /browse stocks/i })).toHaveAttribute("href", "/stocks");
  });

  it("leads with what changed, in words", async () => {
    installFetch({ "GET /watchlist": LIST([
      ITEM({ previous_rating: "hold", change: "improved" }),
      ITEM({ isin: "INE000B01012", name: "Beta Ltd", rating: "reduce", previous_rating: "hold", change: "worsened" }),
      ITEM({ isin: "INE000C01013", name: "Gamma Ltd", change: "unchanged" }),
    ]) });
    render(<WatchlistView />);
    const digest = await screen.findByTestId("wl-changes");
    expect(within(digest).getByText(/Alpha Ltd.*improved.*hold.*accumulate/i)).toBeInTheDocument();
    expect(within(digest).getByText(/Beta Ltd.*worsened.*hold.*reduce/i)).toBeInTheDocument();
    expect(within(digest).queryByText(/Gamma/)).toBeNull();
  });

  it("says nothing changed when nothing did", async () => {
    installFetch({ "GET /watchlist": LIST([ITEM()]) });
    render(<WatchlistView />);
    expect(await screen.findByText(/no changes in your list/i)).toBeInTheDocument();
  });

  it("lists each followed stock with price and links to its page", async () => {
    installFetch({ "GET /watchlist": LIST([ITEM()]) });
    render(<WatchlistView />);
    const rows = await screen.findAllByTestId("wl-row");
    expect(within(rows[0]).getByRole("link", { name: "Alpha Ltd" })).toHaveAttribute("href", "/stocks/INE000A01011");
    expect(within(rows[0]).getByText(/1,520.5/)).toBeInTheDocument();
  });

  it("removes a stock and shows the refreshed list", async () => {
    let items = [ITEM()];
    const { log } = installFetch({
      "GET /watchlist": () => LIST(items),
      "DELETE /watchlist/INE000A01011": () => { items = []; return { isin: "INE000A01011", watching: false }; },
    });
    render(<WatchlistView />);
    fireEvent.click(await screen.findByRole("button", { name: "Remove Alpha Ltd" }));
    expect(await screen.findByText(/not following any stock yet/i)).toBeInTheDocument();
    expect(log).toContain("DELETE /watchlist/INE000A01011");
  });
});

describe("follow button on the company page", () => {
  const base = { "GET /stocks/INE000A01011": STOCK, "GET /stocks/INE000A01011/history": HISTORY };

  it("adds the stock to the watchlist", async () => {
    let items: object[] = [];
    const { log } = installFetch({
      ...base,
      "GET /watchlist": () => LIST(items),
      "PUT /watchlist/INE000A01011": () => { items = [ITEM()]; return { isin: "INE000A01011", watching: true }; },
    });
    render(<StockView isin="INE000A01011" />);
    fireEvent.click(await screen.findByRole("button", { name: "Add to watchlist" }));
    expect(await screen.findByRole("button", { name: "Following" })).toBeInTheDocument();
    expect(log).toContain("PUT /watchlist/INE000A01011");
  });

  it("stops following when pressed again", async () => {
    let items: object[] = [ITEM()];
    const { log } = installFetch({
      ...base,
      "GET /watchlist": () => LIST(items),
      "DELETE /watchlist/INE000A01011": () => { items = []; return { isin: "INE000A01011", watching: false }; },
    });
    render(<StockView isin="INE000A01011" />);
    fireEvent.click(await screen.findByRole("button", { name: "Following" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Add to watchlist" })).toBeInTheDocument());
    expect(log).toContain("DELETE /watchlist/INE000A01011");
  });

  it("hides the button instead of breaking when the watchlist cannot be loaded", async () => {
    installFetch(base);
    render(<StockView isin="INE000A01011" />);
    await screen.findByTestId("verdict");
    expect(screen.queryByRole("button", { name: /watchlist|following/i })).toBeNull();
  });
});

describe("navigation", () => {
  it("has a Watchlist link under Market", () => {
    render(<Nav />);
    expect(screen.getByRole("link", { name: "Watchlist" })).toHaveAttribute("href", "/watchlist");
  });
});

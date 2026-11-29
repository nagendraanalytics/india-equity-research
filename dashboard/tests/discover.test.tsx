import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DiscoverView } from "../components/DiscoverView";
import { Nav } from "../components/Nav";
import { discoverLists } from "../lib/market";
import type { StockItem } from "../lib/types";
import { STOCKS } from "./fixtures";
import { installFetch, tradingWords } from "./helpers";

vi.mock("next/navigation", () => ({ usePathname: () => "/discover" }));

const mk = (name: string, o: Partial<StockItem> = {}): StockItem => ({
  isin: name, name, nse_code: null, bse_code: null, sector: "IT", industry: null, cap_class: "Large",
  price_long_score: null, price_short_score: null, last_close: 100, chg_1d_pct: 0, chg_1m_pct: 0,
  long_term_score: null, short_term_score: null, confidence: null, rules_version: null, rating: null,
  label: "x", as_of: null, age_days: null, stale: false, ...o,
} as StockItem);

const names = (l: { items: StockItem[] }) => l.items.map((s) => s.name);

describe("discoverLists", () => {
  const rows = [
    mk("Strong1", { long_term_score: 80, confidence: "high" }),
    mk("Strong2", { long_term_score: 65, confidence: "high" }),
    mk("StrongLowConf", { long_term_score: 90, confidence: "low" }),
    mk("Mid", { long_term_score: 50, confidence: "high" }),
    mk("Riser1", { chg_1m_pct: 12 }), mk("Riser2", { chg_1m_pct: 4 }), mk("Flat", { chg_1m_pct: 0 }),
    mk("Weak1", { rating: "avoid", long_term_score: 20 }),
    mk("Weak2", { rating: "reduce", long_term_score: 35 }),
  ];
  const by = (id: string) => discoverLists(rows).find((l) => l.id === id)!;

  it("steady list needs a strong score and high confidence, best first", () => {
    expect(names(by("steady"))).toEqual(["Strong1", "Strong2"]);
  });
  it("rising list keeps only month gains, biggest first", () => {
    expect(names(by("rising"))).toEqual(["Riser1", "Riser2"]);
  });
  it("weak list holds reduce/avoid labels, weakest first", () => {
    expect(names(by("weak"))).toEqual(["Weak1", "Weak2"]);
  });
  it("caps each list at six", () => {
    const many = Array.from({ length: 10 }, (_, i) => mk(`R${i}`, { chg_1m_pct: i + 1 }));
    expect(discoverLists(many).find((l) => l.id === "rising")!.items).toHaveLength(6);
  });
});

describe("discover page", () => {
  it("shows each idea list with a plain explanation and links to the company", async () => {
    installFetch({ "GET /stocks": STOCKS });
    render(<DiscoverView />);
    const lists = await screen.findAllByTestId("discover-list");
    expect(lists).toHaveLength(3);
    expect(within(lists[0]).getByRole("heading", { name: "Strong and steady" })).toBeInTheDocument();
    expect(within(lists[1]).getByRole("link", { name: "Alpha Ltd" })).toHaveAttribute("href", "/stocks/INE000A01011");
  });

  it("says so when a list is empty and uses no trading words", async () => {
    installFetch({ "GET /stocks": { ...STOCKS, items: [] } });
    const { container } = render(<DiscoverView />);
    expect((await screen.findAllByText(/nothing here right now/i)).length).toBe(3);
    expect(tradingWords(container.textContent ?? "")).toEqual([]);
  });

  it("is in the sidebar under Market", () => {
    render(<Nav />);
    expect(screen.getByRole("link", { name: "Discover" })).toHaveAttribute("href", "/discover");
  });
});

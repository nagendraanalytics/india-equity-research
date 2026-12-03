import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ForecastView } from "../components/ForecastView";
import { installFetch, tradingWords } from "./helpers";

vi.mock("next/navigation", () => ({ usePathname: () => "/forecast" }));
beforeEach(() => localStorage.clear());

const R = (d: number, lo: number, hi: number) => ({ days: d, low_68: lo, high_68: hi, low_95: lo - 10, high_95: hi + 10 });
const recent = (a: number) => Array.from({ length: 60 }, (_, i) => a + i * 0.5);
const ITEMS = [
  { isin: "INE1", name: "Alpha Ltd", sector: "IT", rating: "accumulate", status: "ok", close: 1200, daily_move_pct: 1.2, trend: "up",
    long_term_score: 88, short_term_score: 61, recent: recent(1170), ranges: [R(5, 1150, 1250), R(10, 1130, 1270), R(20, 1100, 1300)] },
  { isin: "INE2", name: "Beta Ltd", sector: "Auto", rating: "hold", status: "ok", close: 500, daily_move_pct: 2.8, trend: "down",
    long_term_score: 55, short_term_score: 40, recent: recent(480), ranges: [R(5, 470, 530), R(10, 450, 550), R(20, 420, 580)] },
  { isin: "INE3", name: "Gamma Ltd", sector: "Auto", rating: null, status: "short_history", close: 50, daily_move_pct: null, trend: null,
    long_term_score: null, short_term_score: null, recent: [], ranges: [] },
];
const BODY = { label: "typical-range estimate from past price moves, not a prediction or a price target", items: ITEMS };
const DETAIL = { ...ITEMS[0], label: BODY.label, history: recent(1170).map((c, i) => ({ day: `2026-10-${String(i % 28 + 1).padStart(2, "0")}`, close: c })),
  cone: Array.from({ length: 20 }, (_, i) => ({ day: i + 1, low_68: 1190 - i, high_68: 1210 + i, low_95: 1180 - 2 * i, high_95: 1220 + 2 * i })) };

function routes(followed: string[] = []) {
  const state = { followed: [...followed] };
  return { state, routes: {
    "GET /forecast": BODY,
    "GET /forecast/INE1": DETAIL,
    "GET /watchlist": () => ({ items: state.followed.map((isin) => ({ ...ITEMS.find((i) => i.isin === isin)!, added_at: "x", previous_rating: null, change: "unchanged" })) }),
    "PUT /watchlist/INE1": () => { state.followed.push("INE1"); return { ok: true }; },
    "DELETE /watchlist/INE1": () => { state.followed = state.followed.filter((x) => x !== "INE1"); return { ok: true }; },
  } };
}

describe("forecast page", () => {
  it("shows a card per company with its score, a range chart, highlights, and no order words", async () => {
    const { container } = (() => { installFetch(routes().routes); return render(<ForecastView />); })();
    const cards = await screen.findAllByTestId("forecast-card");
    expect(cards).toHaveLength(3);
    expect(within(cards[0]).getByText("88")).toBeInTheDocument();
    expect(screen.queryAllByRole("img", { name: /range/i }).filter((e) => e.classList.contains("fc-cone"))).toHaveLength(0);
    expect(within(cards[2]).getByText(/needs more price history/i)).toBeInTheDocument();
    expect(screen.getByTestId("hi-score")).toHaveTextContent(/Alpha Ltd/);
    expect(screen.getByTestId("hi-calm")).toHaveTextContent(/Alpha Ltd/);
    expect(screen.getByTestId("hi-bumpy")).toHaveTextContent(/Beta Ltd/);
    expect(screen.getByText(/does not say whether the price will go up or down/i)).toBeInTheDocument();
    expect(tradingWords(container.textContent ?? "")).toEqual([]);
  });

  it("adds and removes a company from the watchlist from its card", async () => {
    const r = routes();
    const { log } = installFetch(r.routes);
    render(<ForecastView />);
    const first = (await screen.findAllByTestId("forecast-card"))[0];
    fireEvent.click(within(first).getByRole("button", { name: "Add to watchlist" }));
    await waitFor(() => expect(within(screen.getAllByTestId("forecast-card")[0]).getByRole("button", { name: "Following" })).toBeInTheDocument());
    expect(log).toContain("PUT /watchlist/INE1");
    fireEvent.click(within(screen.getAllByTestId("forecast-card")[0]).getByRole("button", { name: "Following" }));
    await waitFor(() => expect(within(screen.getAllByTestId("forecast-card")[0]).getByRole("button", { name: "Add to watchlist" })).toBeInTheDocument());
    expect(log).toContain("DELETE /watchlist/INE1");
  });

  it("asks a logged-out person to log in instead of following", async () => {
    installFetch({ ...routes().routes, "GET /watchlist": { status: 401, body: { detail: "login required" } } });
    render(<ForecastView />);
    await screen.findAllByTestId("forecast-card");
    expect((await screen.findAllByRole("link", { name: "Log in to follow" })).length).toBeGreaterThan(0);
  });

  it("filters by name, sector and watchlist, and sorts by calmest or highest score", async () => {
    installFetch(routes(["INE2"]).routes);
    render(<ForecastView />);
    await screen.findAllByTestId("forecast-card");
    fireEvent.change(screen.getByLabelText("Find a company"), { target: { value: "beta" } });
    expect(screen.getAllByTestId("forecast-card")).toHaveLength(1);
    fireEvent.change(screen.getByLabelText("Find a company"), { target: { value: "" } });
    fireEvent.change(screen.getByLabelText("Sector"), { target: { value: "Auto" } });
    expect(screen.getAllByTestId("forecast-card")).toHaveLength(2);
    fireEvent.change(screen.getByLabelText("Sector"), { target: { value: "" } });
    fireEvent.click(screen.getByRole("checkbox", { name: /my watchlist only/i }));
    await waitFor(() => expect(screen.getAllByTestId("forecast-card")).toHaveLength(1));
    fireEvent.click(screen.getByRole("checkbox", { name: /my watchlist only/i }));
    fireEvent.change(screen.getByLabelText("Sort by"), { target: { value: "bumpy" } });
    expect(within(screen.getAllByTestId("forecast-card")[0]).getByText("Beta Ltd")).toBeInTheDocument();
  });

  it("opens a larger chart with the day-by-day range for one company", async () => {
    const { log } = installFetch(routes().routes);
    render(<ForecastView />);
    const first = (await screen.findAllByTestId("forecast-card"))[0];
    fireEvent.click(within(first).getByRole("button", { name: /open chart/i }));
    expect(await screen.findByRole("img", { name: /last 60 trading days and the range for each of the next 20/i })).toBeInTheDocument();
    expect(log).toContain("GET /forecast/INE1");
    expect(document.querySelectorAll(".fc-cone")).toHaveLength(1);
    fireEvent.click(within(screen.getAllByTestId("forecast-card")[0]).getByRole("button", { name: /close chart/i }));
    expect(document.querySelectorAll(".fc-cone")).toHaveLength(0);
  });
});

import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Nav } from "../components/Nav";
import { PlanView } from "../components/PlanView";
import type { PlanResponse } from "../lib/types";
import { installFetch, LABEL, tradingWords } from "./helpers";

vi.mock("next/navigation", () => ({ usePathname: () => "/plan" }));

const PLAN: PlanResponse = {
  label: LABEL, amount: 50000, cash_reserved: 5000, investable: 45000, invested: 43700, cash_left: 6300,
  picks: [
    { isin: "INE1", name: "Alpha Ltd", sector: "Information Technology", price: 1200, shares: 9, amount: 10800, weight_pct: 21.6,
      long_term_score: 88, confidence: "high", reasons: ["Margins strong"], cautions: [] },
    { isin: "INE2", name: "Gland Pharma", sector: "Healthcare", price: 3506.8, shares: 1, amount: 3506.8, weight_pct: 7.0,
      long_term_score: 89, confidence: "medium", reasons: [], cautions: ["The price has already risen 93% in a year."] },
  ],
  sectors: [
    { sector: "Information Technology", candidates: 3, picked: 1, note: "Only 1 company passes the filters here." },
    { sector: "Healthcare", candidates: 2, picked: 1, note: "" },
    { sector: "FMCG", candidates: 0, picked: 0, note: "No company here passes the filters right now." },
  ],
  notes: [], filters: ["Rating is accumulate with high or medium confidence"],
  check: { status: "caution", items: [
    { id: "has_picks", ok: true, text: "2 companies in the plan." },
    { id: "run_ups", ok: false, text: "1 of 2 picks have already run up near their 52-week high." },
  ] },
  week: [
    { isin: "INE1", name: "Alpha Ltd", status: "ready", text: "Company score and price trend both look fine this week." },
    { isin: "INE2", name: "Gland Pharma", status: "in_parts", text: "The price has run up. Consider adding in parts." },
  ],
};

describe("plan page", () => {
  it("shows a plan health check with a pass or caution mark per item", async () => {
    installFetch({ "GET /plan": PLAN });
    const { container } = render(<PlanView />);
    const rows = await screen.findAllByTestId("check-row");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent(/2 companies in the plan/);
    expect(rows[1]).toHaveTextContent(/run up.*caution/i);
    expect(screen.getByTestId("check-status")).toHaveTextContent(/caution/i);
    expect(tradingWords(container.textContent ?? "")).toEqual([]);
  });

  it("shows a this-week timing line for each pick, in plain words", async () => {
    installFetch({ "GET /plan": PLAN });
    const { container } = render(<PlanView />);
    const rows = await screen.findAllByTestId("week-row");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent(/Alpha Ltd.*ready/i);
    expect(rows[1]).toHaveTextContent(/Gland Pharma.*in parts/i);
    expect(tradingWords(container.textContent ?? "")).toEqual([]);
  });

  it("asks for the plan with the chosen amount and shows picks, cash and sector notes", async () => {
    const { log } = installFetch({ "GET /plan": PLAN });
    render(<PlanView />);
    const rows = await screen.findAllByTestId("plan-pick");
    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByRole("link", { name: "Alpha Ltd" })).toHaveAttribute("href", "/stocks/INE1");
    expect(rows[0]).toHaveTextContent(/9 shares/);
    expect(rows[1]).toHaveTextContent(/risen 93%/);
    expect(screen.getByTestId("plan-cash")).toHaveTextContent(/6,300/);
    expect(screen.getByText(/No company here passes the filters/)).toBeInTheDocument();
    expect(log[0]).toMatch(/\/plan\?.*amount=50000/);
  });

  it("re-asks when the amount changes", async () => {
    const { log } = installFetch({ "GET /plan": PLAN });
    render(<PlanView />);
    await screen.findAllByTestId("plan-pick");
    fireEvent.change(screen.getByLabelText(/amount/i), { target: { value: "100000" } });
    fireEvent.click(screen.getByRole("button", { name: /update plan/i }));
    await vi.waitFor(() => expect(log.some((l) => l.includes("amount=100000"))).toBe(true));
  });

  it("says so when nothing qualifies, and uses no trading words", async () => {
    installFetch({ "GET /plan": { ...PLAN, picks: [], invested: 0, cash_left: 50000, notes: ["No company passes the filters."] } });
    const { container } = render(<PlanView />);
    expect(await screen.findByText(/No company passes the filters\./)).toBeInTheDocument();
    expect(tradingWords(container.textContent ?? "")).toEqual([]);
  });

  it("is in the sidebar under Market", () => {
    render(<Nav />);
    expect(screen.getByRole("link", { name: "My plan" })).toHaveAttribute("href", "/plan");
  });
});

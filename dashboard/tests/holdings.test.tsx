import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { BrokerSettings } from "../components/BrokerSettings";
import { HoldingsView } from "../components/HoldingsView";
import { installFetch, tradingWords } from "./helpers";

vi.mock("next/navigation", () => ({ usePathname: () => "/holdings" }));
beforeEach(() => localStorage.clear());

const STATE = { vault_ready: true, linked: false, api_key_hint: null, session_active: false, session_expires: null, login_url: null };
const PORTFOLIO = {
  label: "your own account, shown read-only: nothing here can be changed from this tool", as_of: "2026-12-02T10:00:00Z",
  holdings: [
    { symbol: "INFY", exchange: "NSE", isin: "INE009A01021", units: 10, average_price: 1500, last_price: 1650, value: 16500, profit_loss: 1500, covered: true, name: "Infosys Ltd.", rating: "hold", long_term_score: 71 },
    { symbol: "ZZZ", exchange: "NSE", isin: "INE999999999", units: 3, average_price: 10, last_price: 12, value: 36, profit_loss: 6, covered: false, name: null, rating: null, long_term_score: null }],
  positions: [], activity: [{ id: "1", symbol: "INFY", exchange: "NSE", side: "bought", units: 10, filled_units: 10, price: 1500, average_price: 1499.5, status: "COMPLETE", kind: "LIMIT", product: "CNC", time: "2026-12-02 10:15:00" }],
  totals: { value: 16536, profit_loss: 1506 },
};

describe("zerodha link on the account page", () => {
  it("asks for the person's own keys and sends them", async () => {
    let body: any = null;
    installFetch({
      "GET /account/broker": STATE,
      "PUT /account/broker": (_u: URL, init?: RequestInit) => { body = JSON.parse(String(init?.body)); return { ...STATE, linked: true, api_key_hint: "1234", login_url: "https://kite.zerodha.com/connect/login?v=3&api_key=abcd1234" }; },
    });
    render(<BrokerSettings />);
    fireEvent.change(await screen.findByLabelText("Kite Connect API key"), { target: { value: "abcd1234" } });
    fireEvent.change(screen.getByLabelText("Kite Connect API secret"), { target: { value: "s3cr3t" } });
    fireEvent.click(screen.getByRole("button", { name: "Save keys" }));
    expect(await screen.findByText("1234")).toBeInTheDocument();
    expect(body).toEqual({ api_key: "abcd1234", api_secret: "s3cr3t" });
    expect(screen.getByRole("link", { name: "Log in to Zerodha" })).toHaveAttribute("href", expect.stringContaining("api_key=abcd1234"));
  });

  it("says plainly when the server is not set up for it", async () => {
    installFetch({ "GET /account/broker": { ...STATE, vault_ready: false } });
    render(<BrokerSettings />);
    expect(await screen.findByText(/not switched on/i)).toBeInTheDocument();
    expect(screen.queryByLabelText("Kite Connect API key")).toBeNull();
  });
});

describe("my holdings", () => {
  it("shows holdings with our research view and no trading words", async () => {
    installFetch({ "GET /account/broker/portfolio": PORTFOLIO });
    const { container } = render(<HoldingsView />);
    expect(await screen.findByText("Infosys Ltd.")).toBeInTheDocument();
    expect(screen.getByText("hold")).toBeInTheDocument();
    expect(screen.getByText("not in our research")).toBeInTheDocument();
    expect(screen.getByText("bought")).toBeInTheDocument();
    expect(tradingWords(container.textContent ?? "")).toEqual([]);
  });

  it("sends a person with no session today to the account page", async () => {
    installFetch({ "GET /account/broker/portfolio": () => new Response(JSON.stringify({ detail: "log in to Zerodha from the Account page to see your holdings" }), { status: 409 }) });
    render(<HoldingsView />);
    expect(await screen.findByText(/not connected for today/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /go to account/i })).toHaveAttribute("href", "/account");
  });
});

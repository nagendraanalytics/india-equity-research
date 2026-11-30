import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { LoginView } from "../components/LoginView";
import { Nav } from "../components/Nav";
import { StockView } from "../components/StockView";
import { WatchlistView } from "../components/WatchlistView";
import { getToken, setToken } from "../lib/auth";
import { HISTORY, STOCK } from "./fixtures";
import { installFetch } from "./helpers";

const push = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ usePathname: () => "/login", useRouter: () => ({ push }) }));

const denied = { status: 401, body: { detail: "log in to continue" } };
const session = { token: "tok123", user: { id: 1, email: "a@example.com" } };

const fill = (email: string, pw: string) => {
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: email } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: pw } });
};

beforeEach(() => { localStorage.clear(); push.mockClear(); });

describe("login page", () => {
  it("logs in, keeps the token and sends it on later requests", async () => {
    const seen: Array<string | null> = [];
    installFetch({
      "POST /auth/login": session,
      "GET /watchlist": (_u: URL, init?: RequestInit) => { seen.push(new Headers(init?.headers).get("X-IER-Token")); return { items: [] }; },
    });
    render(<LoginView />);
    fill("a@example.com", "correct horse");
    fireEvent.click(screen.getByRole("button", { name: "Log in" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/watchlist"));
    expect(getToken()).toBe("tok123");
    render(<WatchlistView />);
    await screen.findByText(/not following any stock yet/i);
    expect(seen).toEqual(["tok123"]);
  });

  it("creates an account from the same page", async () => {
    const { log } = installFetch({ "POST /auth/signup": session });
    render(<LoginView />);
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));
    fill("a@example.com", "correct horse");
    fireEvent.click(screen.getByRole("checkbox", { name: /not investment advice/i }));
    fireEvent.click(screen.getByRole("button", { name: "Sign up" }));
    await waitFor(() => expect(getToken()).toBe("tok123"));
    expect(log).toContain("POST /auth/signup");
  });

  it("asks for consent before an account can be created and sends it with the sign-up", async () => {
    let body: any = null;
    installFetch({ "POST /auth/signup": (_u: URL, init?: RequestInit) => { body = JSON.parse(String(init?.body)); return session; } });
    render(<LoginView />);
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(screen.getByRole("checkbox", { name: /not investment advice/i })).toBeRequired();
    expect(screen.getByRole("checkbox", { name: /not investment advice/i })).not.toBeChecked();
    fill("a@example.com", "correct horse");
    fireEvent.click(screen.getByRole("checkbox", { name: /not investment advice/i }));
    fireEvent.click(screen.getByRole("button", { name: "Sign up" }));
    await waitFor(() => expect(body).not.toBeNull());
    expect(body).toEqual({ email: "a@example.com", password: "correct horse", accepted_terms: true });
  });

  it("shows the server's reason and keeps you on the page when it fails", async () => {
    installFetch({ "POST /auth/login": { status: 401, body: { detail: "wrong email or password" } } });
    render(<LoginView />);
    fill("a@example.com", "nope nope nope");
    fireEvent.click(screen.getByRole("button", { name: "Log in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("wrong email or password");
    expect(push).not.toHaveBeenCalled();
    expect(getToken()).toBeNull();
  });
});

describe("pages that need a login", () => {
  it("watchlist asks you to log in", async () => {
    installFetch({ "GET /watchlist": denied });
    render(<WatchlistView />);
    expect(await screen.findByRole("link", { name: /log in/i })).toHaveAttribute("href", "/login");
  });

  it("company page offers a log-in link in place of the follow button", async () => {
    installFetch({ "GET /stocks/INE000A01011": STOCK, "GET /stocks/INE000A01011/history": HISTORY, "GET /watchlist": denied });
    render(<StockView isin="INE000A01011" />);
    expect(await screen.findByRole("link", { name: "Log in to follow" })).toHaveAttribute("href", "/login");
  });
});

describe("sidebar account link", () => {
  it("offers Log in when signed out", () => {
    render(<Nav />);
    expect(screen.getByRole("link", { name: "Log in" })).toHaveAttribute("href", "/login");
  });

  it("offers Log out when signed in and ends the session", async () => {
    setToken("tok123");
    const { log } = installFetch({ "POST /auth/logout": { ok: true } });
    render(<Nav />);
    fireEvent.click(screen.getByRole("button", { name: "Log out" }));
    await waitFor(() => expect(getToken()).toBeNull());
    expect(log).toContain("POST /auth/logout");
    expect(screen.getByRole("link", { name: "Log in" })).toBeInTheDocument();
  });
});

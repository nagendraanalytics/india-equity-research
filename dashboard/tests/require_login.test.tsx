import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { RequireLogin } from "../components/RequireLogin";
import { installFetch } from "./helpers";

const nav = vi.hoisted(() => ({ path: "/today", replace: vi.fn() }));
vi.mock("next/navigation", () => ({ usePathname: () => nav.path, useRouter: () => ({ replace: nav.replace }) }));

const ME = { id: 1, email: "a@b.co", whatsapp_number: null, digest_opt_in: false, email_digest_opt_in: false, role: "customer" };

beforeEach(() => { localStorage.clear(); nav.replace.mockClear(); nav.path = "/today"; });

describe("login required", () => {
  it("sends a signed-out visitor to the login page and shows none of the page", async () => {
    installFetch({});
    render(<RequireLogin><p>market data</p></RequireLogin>);
    await waitFor(() => expect(nav.replace).toHaveBeenCalledWith("/login"));
    expect(screen.queryByText("market data")).toBeNull();
  });

  it("shows the page to a signed-in customer", async () => {
    localStorage.setItem("ier-token", "tok");
    installFetch({ "GET /auth/me": ME });
    render(<RequireLogin><p>market data</p></RequireLogin>);
    expect(await screen.findByText("market data")).toBeInTheDocument();
    expect(nav.replace).not.toHaveBeenCalled();
  });

  it("lets a signed-out visitor see the login page itself", async () => {
    nav.path = "/login";
    installFetch({});
    render(<RequireLogin><p>login form</p></RequireLogin>);
    expect(await screen.findByText("login form")).toBeInTheDocument();
    expect(nav.replace).not.toHaveBeenCalled();
  });

  it("treats a rejected token as signed out", async () => {
    localStorage.setItem("ier-token", "old");
    installFetch({ "GET /auth/me": { status: 401, body: { detail: "log in to continue" } } });
    render(<RequireLogin><p>market data</p></RequireLogin>);
    await waitFor(() => expect(nav.replace).toHaveBeenCalledWith("/login"));
    expect(screen.queryByText("market data")).toBeNull();
  });
});

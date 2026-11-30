import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Nav } from "../components/Nav";
import { installFetch } from "./helpers";

const path = vi.hoisted(() => ({ value: "/overview" }));
vi.mock("next/navigation", () => ({ usePathname: () => path.value }));

const ME = { id: 1, email: "a@b.co", whatsapp_number: null, digest_opt_in: false, email_digest_opt_in: false };

/** Sign in as `role` (or stay signed out when null) before the sidebar renders. */
function as(role: "admin" | "customer" | null) {
  localStorage.clear();
  if (role) localStorage.setItem("ier-token", "tok");
  installFetch({ "GET /auth/me": { ...ME, role: role ?? "customer" } });
}

describe("sidebar navigation", () => {
  it("shows the customer menus and keeps the operations menus behind an Admin toggle", async () => {
    path.value = "/overview";
    as("admin");
    render(<Nav />);
    const nav = screen.getByRole("navigation", { name: "Main" });
    await screen.findByRole("button", { name: "Admin" });
    expect(within(nav).getByText("Market")).toBeInTheDocument();
    for (const l of ["Today", "Overview", "Sectors", "Stocks", "Signals"]) expect(within(nav).getByRole("link", { name: l })).toBeInTheDocument();
    for (const l of ["Algorithms", "Agent console", "Fleet", "Pipeline", "Sources"]) expect(within(nav).queryByRole("link", { name: l })).toBeNull();
    const admin = within(nav).getByRole("button", { name: "Admin" });
    expect(admin).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(admin);
    expect(admin).toHaveAttribute("aria-expanded", "true");
    expect(within(nav).getByRole("link", { name: "Agent console" })).toHaveAttribute("href", "/console");
    for (const l of ["Algorithms", "Fleet", "Pipeline", "Sources"]) expect(within(nav).getByRole("link", { name: l })).toBeInTheDocument();
  });

  it("shows no Admin menu to customers or to people who are signed out", async () => {
    path.value = "/overview";
    for (const who of ["customer", null] as const) {
      as(who);
      const { unmount } = render(<Nav />);
      await screen.findByRole("link", { name: who ? "Account" : "Log in" });
      expect(screen.queryByRole("button", { name: "Admin" })).toBeNull();
      expect(screen.queryByRole("link", { name: "Fleet" })).toBeNull();
      unmount();
    }
  });

  it("opens the Admin group by itself on an admin page", async () => {
    path.value = "/fleet";
    as("admin");
    render(<Nav />);
    await screen.findByRole("button", { name: "Admin" });
    expect(screen.getByRole("button", { name: "Admin" })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("link", { name: "Fleet" })).toHaveAttribute("aria-current", "page");
  });

  it("opens the Overview submenu with Market board and Full analysis, and marks the current one", () => {
    path.value = "/overview/analysis";
    render(<Nav />);
    expect(screen.getByRole("link", { name: "Market board" })).toHaveAttribute("href", "/overview");
    expect(screen.getByRole("link", { name: "Market board" })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("link", { name: "Full analysis" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Overview" })).toHaveAttribute("aria-current", "true");
  });

  it("shows the algorithm families as a submenu on algorithm pages only", async () => {
    path.value = "/algorithms/family/momentum";
    as("admin");
    const first = render(<Nav />);
    expect(await screen.findByRole("link", { name: "Momentum" })).toHaveAttribute("href", "/algorithms/family/momentum");
    expect(screen.getByRole("link", { name: "Momentum" })).toHaveAttribute("aria-current", "page");
    first.unmount();
    path.value = "/stocks";
    render(<Nav />);
    expect(screen.queryByRole("link", { name: "Momentum" })).toBeNull();
  });

  it("has a Menu button that opens and closes the drawer on small screens", () => {
    path.value = "/stocks";
    render(<Nav />);
    const btn = screen.getByRole("button", { name: "Menu" });
    expect(btn).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(btn);
    expect(btn).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(screen.getByRole("link", { name: "Sectors" }));
    expect(btn).toHaveAttribute("aria-expanded", "false");
  });
});

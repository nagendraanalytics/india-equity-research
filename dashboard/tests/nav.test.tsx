import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Nav } from "../components/Nav";

const path = vi.hoisted(() => ({ value: "/overview" }));
vi.mock("next/navigation", () => ({ usePathname: () => path.value }));

describe("sidebar navigation", () => {
  it("groups the menus under Market, Analysis and Operations", () => {
    path.value = "/overview";
    render(<Nav />);
    const nav = screen.getByRole("navigation", { name: "Main" });
    for (const g of ["Market", "Analysis", "Operations"]) expect(within(nav).getByText(g)).toBeInTheDocument();
    for (const l of ["Overview", "Sectors", "Stocks", "Signals", "Algorithms", "Agent console", "Fleet", "Pipeline", "Sources"])
      expect(within(nav).getByRole("link", { name: l })).toBeInTheDocument();
  });

  it("opens the Overview submenu with Market board and Full analysis, and marks the current one", () => {
    path.value = "/overview/analysis";
    render(<Nav />);
    expect(screen.getByRole("link", { name: "Market board" })).toHaveAttribute("href", "/overview");
    expect(screen.getByRole("link", { name: "Market board" })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("link", { name: "Full analysis" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Overview" })).toHaveAttribute("aria-current", "true");
  });

  it("shows the algorithm families as a submenu on algorithm pages only", () => {
    path.value = "/algorithms/family/momentum";
    const first = render(<Nav />);
    expect(screen.getByRole("link", { name: "Momentum" })).toHaveAttribute("href", "/algorithms/family/momentum");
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

import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Nav } from "../components/Nav";

vi.mock("next/navigation", () => ({ usePathname: () => "/today" }));

describe("Today in the menu", () => {
  it("is the first menu under Market and is current on /today", () => {
    render(<Nav />);
    const links = within(screen.getByRole("navigation", { name: "Main" })).getAllByRole("link");
    expect(links[0]).toHaveTextContent("Today");
    expect(links[0]).toHaveAttribute("aria-current", "page");
  });
});

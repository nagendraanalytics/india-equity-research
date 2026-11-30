import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { Shell } from "../components/Shell";
import { installFetch } from "./helpers";

const nav = vi.hoisted(() => ({ path: "/login" }));
vi.mock("next/navigation", () => ({ usePathname: () => nav.path, useRouter: () => ({ replace: vi.fn(), push: vi.fn() }) }));

beforeEach(() => { localStorage.clear(); installFetch({}); });

describe("page shell", () => {
  it("shows the login page on its own, with no side menu", () => {
    nav.path = "/login";
    render(<Shell><p>login form</p></Shell>);
    expect(screen.getByText("login form")).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Main" })).toBeNull();
    expect(screen.queryByText("India equity research")).toBeNull();
  });

  it("keeps the side menu on every other page", () => {
    nav.path = "/today";
    render(<Shell><p>page</p></Shell>);
    expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
  });
});

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { AdminGate } from "../components/AdminGate";
import { ConsoleView } from "../components/ConsoleView";
import { SUMMARY, TREE } from "./fixtures";
import { installEventSource, installFetch } from "./helpers";

const ME = { id: 1, email: "a@b.co", whatsapp_number: null, digest_opt_in: false, email_digest_opt_in: false };

function as(role: "admin" | "customer" | null) {
  localStorage.clear();
  if (role) localStorage.setItem("ier-token", "tok");
  installFetch({ "GET /auth/me": { ...ME, role: role ?? "customer" } });
}

describe("admin gate", () => {
  it("shows the page to an admin", async () => {
    as("admin");
    render(<AdminGate><p>secret ops</p></AdminGate>);
    expect(await screen.findByText("secret ops")).toBeInTheDocument();
  });

  it("tells a customer this area is for administrators and renders nothing of the page", async () => {
    as("customer");
    render(<AdminGate><p>secret ops</p></AdminGate>);
    expect(await screen.findByText(/for administrators/i)).toBeInTheDocument();
    expect(screen.queryByText("secret ops")).toBeNull();
  });

  it("sends a signed-out visitor to the login page", async () => {
    as(null);
    render(<AdminGate><p>secret ops</p></AdminGate>);
    expect(await screen.findByRole("link", { name: "Log in" })).toHaveAttribute("href", "/login");
    expect(screen.queryByText("secret ops")).toBeNull();
  });

  it("opens the live stream with the login token because EventSource cannot send headers", async () => {
    localStorage.setItem("ier-token", "tok-123");
    const ES = installEventSource();
    installFetch({ "GET /agents/tree": TREE, "GET /agents/summary": SUMMARY });
    render(<ConsoleView />);
    await screen.findByText("Information Technology");
    expect(ES.instances.at(-1)!.url).toContain("token=tok-123");
  });
});

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AccountView } from "../components/AccountView";
import { Nav } from "../components/Nav";
import { setToken } from "../lib/auth";
import { installFetch, tradingWords } from "./helpers";

vi.mock("next/navigation", () => ({ usePathname: () => "/account" }));

const ME = { id: 1, email: "a@example.com", whatsapp_number: null, digest_opt_in: false };

beforeEach(() => localStorage.clear());

describe("account page", () => {
  it("shows who you are and saves the WhatsApp number with consent", async () => {
    let body: any = null;
    installFetch({
      "GET /auth/me": ME,
      "PUT /auth/whatsapp": (_u: URL, init?: RequestInit) => { body = JSON.parse(String(init?.body)); return { ...ME, whatsapp_number: "919845012345", digest_opt_in: true }; },
    });
    const { container } = render(<AccountView />);
    expect(await screen.findByText("a@example.com")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("WhatsApp number"), { target: { value: "+91 98450 12345" } });
    fireEvent.click(screen.getByLabelText("Send me a daily WhatsApp summary"));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Saved")).toBeInTheDocument();
    expect(body).toEqual({ number: "+91 98450 12345", opt_in: true });
    expect(tradingWords(container.textContent ?? "")).toEqual([]);
  });

  it("starts from the saved settings", async () => {
    installFetch({ "GET /auth/me": { ...ME, whatsapp_number: "919845012345", digest_opt_in: true } });
    render(<AccountView />);
    expect(await screen.findByLabelText("WhatsApp number")).toHaveValue("919845012345");
    expect(screen.getByLabelText("Send me a daily WhatsApp summary")).toBeChecked();
  });

  it("shows the server's reason when the number is not accepted", async () => {
    installFetch({ "GET /auth/me": ME, "PUT /auth/whatsapp": { status: 422, body: { detail: "enter your WhatsApp number with the country code" } } });
    render(<AccountView />);
    await screen.findByText("a@example.com");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("country code");
  });

  it("asks you to log in when signed out", async () => {
    installFetch({ "GET /auth/me": { status: 401, body: { detail: "log in to continue" } } });
    render(<AccountView />);
    expect(await screen.findByRole("link", { name: /log in/i })).toHaveAttribute("href", "/login");
  });
});

describe("sidebar", () => {
  it("shows an Account link only when signed in", async () => {
    const { unmount } = render(<Nav />);
    expect(screen.queryByRole("link", { name: "Account" })).toBeNull();
    unmount();
    setToken("t");
    render(<Nav />);
    await waitFor(() => expect(screen.getByRole("link", { name: "Account" })).toHaveAttribute("href", "/account"));
  });
});

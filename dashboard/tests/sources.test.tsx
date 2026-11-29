import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { SourcesView } from "../components/SourcesView";
import { installFetch } from "./helpers";

const item = (over: object) => ({
  id: "fx_usdinr", segment: "macro", name: "USD/INR", kind: "frankfurter", terms: "public API",
  refresh_minutes: 360, status: "not_checked", detail: null, last_checked_at: null, last_ok_at: null,
  count: null, latest: null, ...over,
});
const body = (status: string, detail: string | null) => ({
  segments: [{ id: "macro", name: "Macro", note: null, connected: status === "connected" ? 1 : 0, total: 1,
               sources: [item({ status, detail })] }],
  connected: status === "connected" ? 1 : 0, total: 1, affects_score: false,
  note: "Display only: no source changes any score until it has been calibrated.",
});

describe("sources view", () => {
  it("shows status per source, says display-only, and Test refreshes the row", async () => {
    let checked = false;
    const { log } = installFetch({
      "GET /sources": () => (checked ? body("connected", "USD/INR 88.4") : body("not_checked", null)),
      "POST /sources/fx_usdinr/check": () => { checked = true; return item({ status: "connected", detail: "USD/INR 88.4" }); },
    });
    render(<SourcesView />);
    const row = await screen.findByTestId("source-row");
    expect(screen.getByTestId("sources-note")).toHaveTextContent(/display only/i);
    expect(within(row).getByTestId("source-status")).toHaveTextContent("not checked yet");
    await userEvent.click(within(row).getByRole("button", { name: "Test" }));
    expect(await screen.findByText("connected")).toBeInTheDocument();
    expect(screen.getByText("USD/INR 88.4")).toBeInTheDocument();
    expect(log).toContain("POST /sources/fx_usdinr/check");
  });

  it("shows an error message when the API is unreachable", async () => {
    installFetch({});
    render(<SourcesView />);
    expect(await screen.findByText(/no such route|HTTP 404/i)).toBeInTheDocument();
  });

  it("shows one segment at a time with tabs, counts what needs attention and explains the page", async () => {
    const two = {
      segments: [
        { id: "macro", name: "Macro", note: null, connected: 1, total: 2, sources: [
          item({ id: "a", name: "Source A", status: "connected" }), item({ id: "b", name: "Source B", status: "needs_key" })] },
        { id: "news", name: "News", note: "Headlines only", connected: 0, total: 1, sources: [item({ id: "c", name: "Source C", status: "error", segment: "news" })] },
      ],
      connected: 1, total: 3, affects_score: false, note: "Display only: no source changes any score.",
    };
    installFetch({ "GET /sources": two });
    render(<SourcesView />);
    expect(await screen.findAllByTestId("source-row")).toHaveLength(2);
    expect(screen.getByTestId("src-connected")).toHaveTextContent("1");
    expect(screen.getByTestId("src-attention")).toHaveTextContent("2");
    expect(screen.queryByText("Source C")).toBeNull();
    await userEvent.click(within(screen.getByRole("group", { name: "Source group" })).getByRole("button", { name: /News/ }));
    expect(screen.getAllByTestId("source-row")).toHaveLength(1);
    expect(screen.getByText("Source C")).toBeInTheDocument();
    expect(screen.getByText("Headlines only")).toBeInTheDocument();
    expect(screen.getByTestId("board-help").textContent).toMatch(/connected/i);
  });
});

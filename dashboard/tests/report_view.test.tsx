import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ReportView } from "../components/ReportView";
import { STOCKS } from "./fixtures";
import { installFetch } from "./helpers";

describe("ReportView", () => {
  it("shows the report sections with tables from the stocks list", async () => {
    installFetch({ "GET /stocks": STOCKS });
    render(<ReportView />);
    expect(await screen.findByRole("heading", { level: 1, name: "Market report" })).toBeInTheDocument();
    expect(screen.getByTestId("report-overview")).toBeInTheDocument();
    expect(within(screen.getByTestId("report-overview")).getByRole("table")).toBeInTheDocument();
    expect(screen.getByTestId("report-method")).toBeInTheDocument();
  });

  it("downloads the data as a CSV file", async () => {
    installFetch({ "GET /stocks": STOCKS });
    const create = vi.fn(() => "blob:x");
    Object.assign(URL, { createObjectURL: create, revokeObjectURL: vi.fn() });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    render(<ReportView />);
    fireEvent.click(await screen.findByRole("button", { name: "Download data (CSV)" }));
    expect(create).toHaveBeenCalledTimes(1);
    expect(click).toHaveBeenCalledTimes(1);
  });

  it("explains when nothing is scored yet", async () => {
    installFetch({ "GET /stocks": { ...STOCKS, items: [] } });
    render(<ReportView />);
    expect(await screen.findByText(/No company has a price score yet/)).toBeInTheDocument();
  });
});

describe("company drill-down", () => {
  it("opens size, sector and company, then loads that company's detail", async () => {
    const { STOCK, HISTORY } = await import("./fixtures");
    const first = STOCKS.items.find((s: any) => s.price_long_score !== null)!;
    const log: string[] = [];
    installFetch({ "GET /stocks": STOCKS, [`GET /stocks/${first.isin}`]: STOCK, [`GET /stocks/${first.isin}/history`]: HISTORY }, log);
    const { container } = render(<ReportView />);
    await screen.findByTestId("report-companies");
    expect(log.some((l) => l.includes(`/stocks/${first.isin}`))).toBe(false);
    container.querySelectorAll("details").forEach((d) => { d.open = true; d.dispatchEvent(new Event("toggle")); });
    expect(await screen.findAllByText(/Open the full company page/)).not.toHaveLength(0);
    expect(log.some((l) => l.startsWith(`GET /stocks/${first.isin}`))).toBe(true);
  });
});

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

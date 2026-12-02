import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { PriceChart } from "../components/PriceChart";
import type { ChartSpec } from "../lib/types";

const N = 60;
const dates = Array.from({ length: N }, (_, i) => `2026-0${1 + Math.floor(i / 30)}-${String((i % 30) + 1).padStart(2, "0")}`);
const SPEC: ChartSpec = {
  dates, caption: "Close with averages", as_of: dates[N - 1], markers: [],
  panels: [
    { title: "Price", kind: "price", y_bands: [], series: [
      { name: "Close", style: "line", values: dates.map((_, i) => 100 + i) },
      { name: "50-day average", style: "dashed", values: dates.map((_, i) => 90 + i) }] },
    { title: "Volume", kind: "bars", y_bands: [], series: [{ name: "Volume", style: "bar", values: dates.map((_, i) => 1000 * (i + 1)) }] },
  ],
} as ChartSpec;

describe("chart axes", () => {
  it("labels several values on each y axis and several dates on the x axis", () => {
    render(<PriceChart spec={SPEC} />);
    expect(screen.getAllByTestId("y-tick").length).toBeGreaterThanOrEqual(8);   // 4+ per panel, 2 panels
    expect(screen.getAllByTestId("x-tick").length).toBeGreaterThanOrEqual(5);
    expect(screen.getAllByTestId("x-tick")[0]).toHaveTextContent("2026-01-01");
  });
  it("writes big numbers in readable units", () => {
    render(<PriceChart spec={SPEC} />);
    const labels = screen.getAllByTestId("y-tick").map((t) => t.textContent);
    expect(labels.some((t) => /K|M/.test(t ?? ""))).toBe(true);
    expect(labels.join(" ")).not.toMatch(/\d{6,}/);
  });
});

describe("chart hover", () => {
  const hover = (clientX: number) => {
    const hit = screen.getByTestId("chart-hit");
    hit.getBoundingClientRect = () => ({ left: 0, top: 0, width: 720, height: 300, right: 720, bottom: 300, x: 0, y: 0, toJSON() {} }) as DOMRect;
    fireEvent.pointerMove(hit, { clientX, clientY: 50 });
  };
  it("shows the date and every series value for the point under the pointer", () => {
    render(<PriceChart spec={SPEC} />);
    expect(screen.queryByRole("tooltip")).toBeNull();
    hover(46);                                    // far left of the plot = first day
    const tip = screen.getByRole("tooltip");
    expect(tip).toHaveTextContent("2026-01-01");
    expect(within(tip).getByText(/Close/)).toBeInTheDocument();
    expect(tip).toHaveTextContent(/100/);
    expect(tip).toHaveTextContent(/50-day average/);
    expect(tip).toHaveTextContent(/Volume/);
  });
  it("follows the pointer to a later day and hides when it leaves", () => {
    render(<PriceChart spec={SPEC} />);
    hover(720 - 12);                              // far right = last day
    expect(screen.getByRole("tooltip")).toHaveTextContent(dates[N - 1]);
    fireEvent.pointerLeave(screen.getByTestId("chart-hit"));
    expect(screen.queryByRole("tooltip")).toBeNull();
  });
});

import { Columns, Histogram, StackedArea } from "../components/charts2";
import { Dial, Gauge, Radar } from "../components/charts3";
import { ScoreOverTime } from "../components/WhyRating";

const hist = (n: number) => Array.from({ length: n }, (_, i) => ({
  run_date: `2026-11-${String(i + 1).padStart(2, "0")}`, long_term_score: 50 + i, short_term_score: 40 + i,
})) as any;

describe("other charts: axes and hover", () => {
  it("score over time has five y values, several dates and a readout per run", () => {
    const { container } = render(<ScoreOverTime items={hist(8)} />);
    expect(screen.getAllByTestId("y-tick")).toHaveLength(5);
    expect(screen.getAllByTestId("x-tick").length).toBeGreaterThanOrEqual(4);
    const titles = Array.from(container.querySelectorAll("[data-testid=hover-strips] title")).map((t) => t.textContent);
    expect(titles).toHaveLength(8);
    expect(titles[0]).toMatch(/2026-11-01: long-term 50, short-term 40/);
  });
  it("histogram labels both axes more fully", () => {
    render(<Histogram values={[10, 20, 30, 55, 80, 90]} title="Scores" />);
    expect(screen.getAllByTestId("x-tick")).toHaveLength(6);
    expect(screen.getAllByTestId("y-tick").length).toBeGreaterThanOrEqual(3);
  });
  it("columns label the y axis and spread the x labels", () => {
    render(<Columns labels={["a", "b", "c", "d", "e", "f", "g"]} values={[1, 2, 3, 4, 5, 6, 7]} title="t" />);
    expect(screen.getAllByTestId("y-tick").length).toBeGreaterThanOrEqual(3);
    expect(screen.getAllByTestId("x-tick").length).toBeGreaterThanOrEqual(5);
  });
  it("stacked area gives a readout per day", () => {
    const { container } = render(<StackedArea labels={["d1", "d2", "d3"]} series={[{ key: "ok", color: "#0f0", values: [1, 2, 3] }, { key: "bad", color: "#f00", values: [0, 1, 0] }]} title="t" />);
    const titles = Array.from(container.querySelectorAll("[data-testid=hover-strips] title")).map((t) => t.textContent);
    expect(titles[1]).toBe("d2: ok 2, bad 1");
  });
  it("radar, dial and gauge carry hover text", () => {
    const r = render(<Radar title="Family" labels={["trend", "momentum"]} values={[62, null]} />);
    expect(Array.from(r.container.querySelectorAll("title")).map((t) => t.textContent)).toContain("trend: 62");
    r.unmount();
    const d = render(<Dial title="Score" value={71.4} />);
    expect(d.container.querySelector("title")!.textContent).toBe("Score: 71.4 of 100");
    d.unmount();
    const g = render(<Gauge title="g" value={5} min={0} max={10} zones={[{ from: 0, to: 5, label: "low" }, { from: 5, to: 10, label: "high" }]} />);
    expect(Array.from(g.container.querySelectorAll("title")).map((t) => t.textContent)).toContain("low: 0 to 5");
  });
});

import { Scatter } from "../components/charts";
it("scatter shows 0 to 100 on both axes", () => {
  render(<Scatter dots={[{ label: "A", x: 80, y: 60, rating: "accumulate" } as any]} />);
  expect(screen.getAllByTestId("x-tick")).toHaveLength(5);
  expect(screen.getAllByTestId("y-tick")).toHaveLength(5);
});

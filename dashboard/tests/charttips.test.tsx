import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ChartTips } from "../components/ChartTips";

function Demo() {
  return (
    <div>
      <ChartTips />
      <svg role="img" aria-label="demo">
        <rect data-testid="bar" width="10" height="10"><title>Margin: 24 points</title></rect>
        <rect data-testid="plain" width="10" height="10" />
      </svg>
    </div>
  );
}

describe("ChartTips", () => {
  it("shows the title text in a styled tooltip on hover and hides it on leave", () => {
    render(<Demo />);
    const bar = screen.getByTestId("bar");
    fireEvent.pointerOver(bar, { clientX: 20, clientY: 30 });
    expect(screen.getByRole("tooltip")).toHaveTextContent("Margin: 24 points");
    fireEvent.pointerOut(bar);
    expect(screen.queryByRole("tooltip")).toBeNull();
  });
  it("blanks the native tooltip while its own is showing, then restores it", () => {
    render(<Demo />);
    const bar = screen.getByTestId("bar");
    fireEvent.pointerOver(bar, { clientX: 1, clientY: 1 });
    expect(bar.querySelector("title")!.textContent).toBe("");
    fireEvent.pointerOut(bar);
    expect(bar.querySelector("title")!.textContent).toBe("Margin: 24 points");
  });
  it("ignores elements without a title", () => {
    render(<Demo />);
    fireEvent.pointerOver(screen.getByTestId("plain"), { clientX: 1, clientY: 1 });
    expect(screen.queryByRole("tooltip")).toBeNull();
  });
  it("also shows on tap (pointerdown) for touch screens", () => {
    render(<Demo />);
    fireEvent.pointerDown(screen.getByTestId("bar"), { clientX: 5, clientY: 5, pointerType: "touch" });
    expect(screen.getByRole("tooltip")).toHaveTextContent("Margin");
  });
});

import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { LearnView } from "../components/LearnView";
import { Nav } from "../components/Nav";
import { tradingWords } from "./helpers";

vi.mock("next/navigation", () => ({ usePathname: () => "/learn" }));

describe("learn page", () => {
  it("explains how to read a view in plain words, one line per label", () => {
    render(<LearnView />);
    const s = screen.getByTestId("learn-labels");
    for (const label of ["accumulate", "hold", "reduce", "avoid", "insufficient evidence"]) {
      expect(within(s).getByText(label)).toBeInTheDocument();
    }
    expect(within(s).getByText(/Looks favourable/)).toBeInTheDocument();
  });

  it("explains confidence, scores and price changes", () => {
    render(<LearnView />);
    for (const term of ["Confidence", "Score (0-100)", "Today and Month", "Large, Mid and Small cap", "Market mood"]) {
      expect(screen.getByText(term, { selector: "dt" })).toBeInTheDocument();
    }
  });

  it("states plainly what this tool is not", () => {
    render(<LearnView />);
    const s = screen.getByTestId("learn-not");
    expect(within(s).getByText(/not investment advice/i)).toBeInTheDocument();
    expect(within(s).getByText(/does not place trades/i)).toBeInTheDocument();
    expect(within(s).getByText(/you make the decision/i)).toBeInTheDocument();
  });

  it("uses no trading wording", () => {
    const { container } = render(<LearnView />);
    expect(tradingWords(container.textContent ?? "")).toEqual([]);
  });

  it("is in the sidebar under Market", () => {
    render(<Nav />);
    expect(screen.getByRole("link", { name: "Learn" })).toHaveAttribute("href", "/learn");
  });
});

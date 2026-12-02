"use client";
import { useState } from "react";

import { useApi } from "../lib/useApi";
import type { ChartSpec } from "../lib/types";
import { PriceChart } from "./PriceChart";

const RANGES = [{ label: "6 months", points: 126 }, { label: "1 year", points: 252 }, { label: "3 years", points: 756 }];

/** The share price with its 50- and 200-day averages and volume, shown up front on the company page. */
export function StockChart({ isin }: { isin: string }) {
  const [points, setPoints] = useState(252);
  const res = useApi<ChartSpec>(`/stocks/${encodeURIComponent(isin)}/chart`, { points: String(points) });
  return (
    <div className="sb-card" data-testid="stock-chart">
      <h2>Price</h2>
      <div role="group" aria-label="Chart range">
        {RANGES.map((r) => (
          <button key={r.points} type="button" aria-pressed={points === r.points} className={`wl-follow${points === r.points ? " on" : ""}`}
                  onClick={() => setPoints(r.points)}>{r.label}</button>
        ))}
      </div>
      {res.state === "ok" ? <PriceChart spec={res.data} /> : <p className="muted">{res.state === "loading" ? "Loading chart…" : "The chart could not be loaded."}</p>}
      <p className="muted">Dashed lines are the 50-day and 200-day averages. Shown for context, not as a forecast.</p>
    </div>
  );
}

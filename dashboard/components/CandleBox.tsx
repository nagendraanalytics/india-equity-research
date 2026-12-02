"use client";
import { useState } from "react";

import { useApi } from "../lib/useApi";
import type { CandlesResponse } from "../lib/types";
import { CandleChart } from "./CandleChart";

const RANGES = [{ label: "1 week", days: 5 }, { label: "1 month", days: 22 }, { label: "3 months", days: 66 }];

/** Day-by-day candlesticks for the last week, month or three months, on the company page. */
export function CandleBox({ isin }: { isin: string }) {
  const [days, setDays] = useState(22);
  const res = useApi<CandlesResponse>(`/stocks/${encodeURIComponent(isin)}/candles`, { days: String(days) });
  return (
    <div className="sb-card" data-testid="candle-box">
      <h2>Daily candles</h2>
      <div role="group" aria-label="Candle range">
        {RANGES.map((r) => (
          <button key={r.days} type="button" aria-pressed={days === r.days} className={`wl-follow${days === r.days ? " on" : ""}`}
                  onClick={() => setDays(r.days)}>{r.label}</button>
        ))}
      </div>
      {res.state === "ok" ? <CandleChart candles={res.data.candles} /> : <p className="muted">{res.state === "loading" ? "Loading candles…" : "The candles could not be loaded."}</p>}
      <p className="muted">Each candle is one trading day: the thick part runs from open to close, the thin line from low to high. Green closed higher than it opened, red lower. Touch a candle for its numbers.</p>
    </div>
  );
}

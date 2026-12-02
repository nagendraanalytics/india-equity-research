"use client";
import { useApi } from "../lib/useApi";
import type { PriceReadResponse } from "../lib/types";

const PERIODS: Array<["1m" | "3m" | "6m" | "1y", string]> = [["1m", "1 month"], ["3m", "3 months"], ["6m", "6 months"], ["1y", "1 year"]];

/** The price history in plain words, under the chart. */
export function PriceRead({ isin }: { isin: string }) {
  const res = useApi<PriceReadResponse>(`/stocks/${encodeURIComponent(isin)}/price-read`);
  if (res.state !== "ok" || res.data.status === "no_data") return null;
  const d = res.data;
  const shown = PERIODS.filter(([k]) => d.returns[k] !== null);
  return (
    <div className="sb-card" data-testid="price-read">
      <h2>The price in plain words</h2>
      {shown.length > 0 ? (
        <ul className="pr-returns" data-testid="pr-returns">
          {shown.map(([k, label]) => {
            const v = d.returns[k] as number;
            return <li key={k}><span>{label}</span><b className={v >= 0 ? "sb-up" : "sb-down"}>{v >= 0 ? "+" : ""}{v.toFixed(1)}%</b></li>;
          })}
        </ul>
      ) : null}
      <ul>{d.lines.map((t, i) => <li key={i}>{t}</li>)}</ul>
      {d.note ? <p className="muted">{d.note}</p> : null}
      <p className="muted">A description of what the price has done, not a forecast.</p>
    </div>
  );
}

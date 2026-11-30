"use client";
import Link from "next/link";

import { CAP_COLS, STRONG_AT, WEAK_AT, pct, sectorCapMatrix, sectorPriceStats } from "../lib/market";
import { useApi } from "../lib/useApi";
import type { SectorsResponse, StocksResponse } from "../lib/types";
import { Help } from "./board";
import { Heatmap } from "./charts2";
import { Freshness, ThresholdNote } from "./Freshness";
import { Empty, ErrorBox, Loading, fmt } from "./ui";

function industryLine(inds: string[]): string {
  const uniq = [...new Set(inds)];
  if (uniq.length === 0) return "—";
  return uniq.length <= 2 ? uniq.join(", ") : `${uniq.slice(0, 2).join(", ")} +${uniq.length - 2} more`;
}

const chg = (v: number | null) => (v === null ? "" : v >= 0 ? "sb-up" : "sb-down");

export function SectorsView() {
  const res = useApi<SectorsResponse>("/sectors");
  const stocks = useApi<StocksResponse>("/stocks");
  const items = stocks.state === "ok" ? stocks.data.items : [];
  const stats = sectorPriceStats(items);
  const matrix = sectorCapMatrix(items);
  const heatRows = Object.keys(matrix).sort();
  return (
    <section className="sec-page">
      <div className="st-head">
        <div>
          <h1>Sectors</h1>
          <Help>How each sector is doing. Strong and weak count companies by price score (strong is {STRONG_AT}+, weak is {WEAK_AT} or less; placeholder thresholds). The change columns are the average move across the sector. Click a sector to see its stocks.</Help>
        </div>
      </div>
      {res.state === "ok" ? <p className="label-banner">{res.data.label}</p> : null}
      {res.state === "loading" ? <Loading what="sectors" /> : null}
      {res.state === "error" ? <ErrorBox message={res.message} /> : null}
      {res.state === "ok" ? (
        <>
          <ThresholdNote days={res.data.stale_threshold_days} status={res.data.stale_threshold_status} />
          {res.data.items.length === 0 ? <Empty>No sector data yet.</Empty> : (
            <div className="sec-grid">
              <div className="st-card sec-scroll">
                <table>
                  <thead><tr><th>Sector</th><th>Stocks</th><th>Strong</th><th>Weak</th><th>1 day</th><th>1 month</th>
                    <th>Long-term</th><th>Short-term</th><th>Confidence</th><th>Signals</th><th>Freshness</th></tr></thead>
                  <tbody>
                    {res.data.items.map((s) => {
                      const p = stats[s.sector];
                      return (
                        <tr key={s.sector} data-testid="sector-row">
                          <td><Link href={`/stocks?sector=${encodeURIComponent(s.sector)}`}>{s.sector}</Link><div className="muted sec-ind" title={s.industries.join(", ")}>{industryLine(s.industries)}</div></td>
                          <td>{s.stock_count} ({s.scored_count})</td>
                          <td data-testid="sec-strong" className="num sb-up">{p ? p.strong : "—"}</td>
                          <td data-testid="sec-weak" className="num sb-down">{p ? p.weak : "—"}</td>
                          <td data-testid="sec-1d" className={`num ${chg(p?.avg1d ?? null)}`}>{pct(p?.avg1d ?? null)}</td>
                          <td data-testid="sec-1m" className={`num ${chg(p?.avg1m ?? null)}`}>{pct(p?.avg1m ?? null)}</td>
                          <td className="num">{fmt(s.avg_long_term_score)}</td>
                          <td className="num">{fmt(s.avg_short_term_score)}</td>
                          <td>{s.confidence ?? "—"}</td>
                          <td className="sec-signals">{Object.entries(s.signal_counts).map(([k, v]) => <div key={k}>{k}: {v}</div>)}{Object.keys(s.signal_counts).length === 0 ? "—" : null}</td>
                          <td><Freshness as_of={s.as_of} age_days={s.age_days} stale={s.stale} /></td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {heatRows.length > 0 ? (
                <div className="sb-card sec-heat">
                  <h3>Strength by market cap</h3>
                  <Help>Average price score per sector and company size. Green is strong, red is weak.</Help>
                  <Heatmap title="Average price score by sector and market cap" rows={heatRows} cols={[...CAP_COLS]}
                    cell={(r, c) => {
                      const v = matrix[r]?.[c]?.avg ?? 0;
                      return { value: v, color: v >= STRONG_AT ? "#2bf0a0" : v <= WEAK_AT ? "#ff5c7a" : "#ffb547" };
                    }} />
                </div>
              ) : null}
            </div>
          )}
        </>
      ) : null}
    </section>
  );
}

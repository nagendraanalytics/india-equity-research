"use client";
import { useApi } from "../lib/useApi";
import type { InvalidationResponse } from "../lib/types";

const words = (m: string) => { const t = m.replace(/_/g, " "); return t.charAt(0).toUpperCase() + t.slice(1); };
const num = (v: number) => (Math.abs(v) >= 100 ? v.toFixed(0) : String(Math.round(v * 100) / 100));

/** Where each view would stop holding: a price review level and the strengths the long-term view leans on. */
export function InvalidationPanel({ isin }: { isin: string }) {
  const res = useApi<InvalidationResponse>(`/stocks/${encodeURIComponent(isin)}/invalidation`);
  if (res.state !== "ok") return null;
  const d = res.data;
  const watched = d.red_flags;
  if (d.price.status === "no_data" && d.long_term.length === 0 && watched.length === 0) return null;
  return (
    <div className="sb-card inv" data-testid="invalidation">
      <h3>What would make this view wrong</h3>
      <p className="muted">A review level is a prompt to look again, not an instruction.</p>
      {d.price.status !== "no_data" ? <p data-testid="inv-price"><b>Short-term.</b> {d.price.note}</p> : null}
      {d.long_term.length > 0 ? (
        <div data-testid="inv-long">
          <b>Long-term.</b> The view weakens if these slip:
          <ul>
            {d.long_term.map((x) => (
              <li key={x.metric}>{words(x.metric)} {x.turns_when} {num(x.benchmark)} (now {num(x.value)})</li>
            ))}
          </ul>
        </div>
      ) : null}
      {watched.length > 0 ? (
        <div data-testid="inv-flags">
          <b>Warning lines.</b>
          <ul>
            {watched.map((f) => (
              <li key={f.metric} className={f.triggered ? "drv-down" : undefined}>
                {words(f.metric)} {f.rule}{f.value !== null ? ` (now ${num(f.value)})` : " (no data yet)"}{f.triggered ? " — crossed" : ""}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

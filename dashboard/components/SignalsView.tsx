"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { useApi } from "../lib/useApi";
import type { SignalsResponse } from "../lib/types";
import { Help } from "./board";
import { Freshness, ThresholdNote } from "./Freshness";
import { Empty, ErrorBox, Loading } from "./ui";

export const RATINGS = ["accumulate", "hold", "reduce", "avoid", "insufficient evidence"];
const PAGE = 7;

export function SignalsView() {
  const [sector, setSector] = useState("");
  const [rating, setRating] = useState("");
  const seen = useRef<Set<string>>(new Set());
  const [sectors, setSectors] = useState<string[]>([]);
  const res = useApi<SignalsResponse>("/signals", { sector, rating });
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [page, setPage] = useState(0);
  useEffect(() => setPage(0), [sector, rating]);
  useEffect(() => {
    if (res.state !== "ok" || rating) return;
    const c: Record<string, number> = {};
    for (const i of res.data.items) c[i.rating] = (c[i.rating] ?? 0) + 1;
    setCounts(c);
  }, [res, rating]);

  useEffect(() => {
    if (res.state !== "ok") return;
    const before = seen.current.size;
    for (const i of res.data.items) if (i.sector) seen.current.add(i.sector);
    if (seen.current.size !== before) setSectors([...seen.current].sort());
  }, [res]);

  const all = res.state === "ok" ? res.data.items : [];
  const pages = Math.max(1, Math.ceil(all.length / PAGE));
  const at = Math.min(page, pages - 1);
  const rows = all.slice(at * PAGE, at * PAGE + PAGE);
  return (
    <section className="sg-page">
      <div className="st-head">
        <div>
          <h1>Signals</h1>
          <Help>A research label for each company, from fixed rules applied to sourced data: accumulate, hold, reduce or avoid. Insufficient evidence means there is not enough data to rate it. Click a count to filter. They are research labels only.</Help>
        </div>
        <div className="filters st-tools">
          <label>Sector{" "}
            <select value={sector} onChange={(e) => setSector(e.target.value)}>
              <option value="">all sectors</option>
              {sectors.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </label>
          <label>Rating{" "}
            <select value={rating} onChange={(e) => setRating(e.target.value)}>
              <option value="">all ratings</option>
              {RATINGS.map((r) => <option key={r} value={r}>{r}</option>)}
            </select>
          </label>
        </div>
      </div>
      <p data-testid="signals-label" className="label-banner">
        {res.state === "ok" ? res.data.label : "research signal — not an order or investment advice"}
      </p>
      <div className="sg-counts" role="group" aria-label="Filter by signal">
        {RATINGS.map((r) => (
          <button key={r} type="button" aria-pressed={rating === r} className={`sg-count rating-${r.replace(/\s+/g, "-")}${rating === r ? " on" : ""}`}
                  onClick={() => setRating(rating === r ? "" : r)}>
            <b data-testid={`sg-count-${r.replace(/\s+/g, "-")}`}>{counts[r] ?? 0}</b><span>{r}</span>
          </button>
        ))}
      </div>
      {res.state === "loading" ? <Loading what="signals" /> : null}
      {res.state === "error" ? <ErrorBox message={res.message} /> : null}
      {res.state === "ok" ? (
        <>
          <ThresholdNote days={res.data.stale_threshold_days} status={res.data.stale_threshold_status} />
          {res.data.items.length === 0 ? <Empty>No signals match these filters (or none have been computed yet).</Empty> : (
            <div className="st-card">
              <table>
                <thead>
                  <tr><th>Stock</th><th>Sector</th><th>Rating</th><th>Confidence</th><th>Freshness</th><th>Rules version</th><th>Reasons</th></tr>
                </thead>
                <tbody>
                  {rows.map((i) => (
                    <tr key={i.isin} data-testid="signal-row">
                      <td><Link href={`/stocks/${encodeURIComponent(i.isin)}`}>{i.name}</Link><div className="muted">{i.isin}</div></td>
                      <td>{i.sector ?? "—"}<div className="muted">{i.industry ?? ""}</div></td>
                      <td>
                        <span data-testid="rating" className={`badge rating rating-${i.rating.replace(/\s+/g, "-")}`}>{i.rating}</span>
                        <div className="label-row">{i.label}</div>
                      </td>
                      <td data-testid="confidence">{i.confidence ?? "not recorded"}</td>
                      <td><Freshness as_of={i.as_of} age_days={i.age_days} stale={i.stale} /></td>
                      <td>{i.rules_version}</td>
                      <td><ul>{i.reasons.map((r, k) => <li key={k}>{r}</li>)}</ul></td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="st-pager">
                <span data-testid="sg-range">{at * PAGE + 1}–{at * PAGE + rows.length} of {all.length}</span>
                <span>
                  <button type="button" className="btn" aria-label="Previous page" disabled={at === 0} onClick={() => setPage(at - 1)}>Previous</button>{" "}
                  <button type="button" className="btn" aria-label="Next page" disabled={at >= pages - 1} onClick={() => setPage(at + 1)}>Next</button>
                </span>
              </div>
            </div>
          )}
        </>
      ) : null}
    </section>
  );
}

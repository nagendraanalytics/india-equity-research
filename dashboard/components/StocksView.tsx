"use client";
import Link from "next/link";
import { useEffect, useState } from "react";

import { pct } from "../lib/market";

import { useApi } from "../lib/useApi";
import type { StocksResponse } from "../lib/types";
import { Freshness, ThresholdNote } from "./Freshness";
import { ScoreCell } from "./charts";
import { Empty, ErrorBox, Loading, RatingBadge, fmt } from "./ui";

const COLUMNS: Array<{ key: string; label: string }> = [
  { key: "name", label: "Stock" }, { key: "sector", label: "Sector" },
  { key: "chg_1d_pct", label: "1 day" }, { key: "chg_1m_pct", label: "1 month" },
  { key: "price_long_score", label: "Price score (long-term)" }, { key: "price_short_score", label: "Price score (short-term)" },
  { key: "long_term_score", label: "Long-term score" }, { key: "short_term_score", label: "Short-term score" },
  { key: "as_of", label: "Freshness" },
];
const PAGE = 12;
const chgClass = (v: number | null) => (v === null ? "" : v >= 0 ? "sb-up" : "sb-down");

export function StocksView({ sector, industry }: { sector?: string; industry?: string }) {
  const [sort, setSort] = useState("name");
  const [cap, setCap] = useState("");
  const res = useApi<StocksResponse>("/stocks", { sector, industry, cap, sort });
  const toggle = (key: string) => setSort(sort === key ? `-${key}` : key);
  const arrow = (key: string) => (sort === key ? " ▲" : sort === `-${key}` ? " ▼" : "");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  useEffect(() => setPage(0), [q, cap, sort, sector, industry]);
  const needle = q.trim().toLowerCase();
  const all = res.state === "ok" ? res.data.items : [];
  const shown = needle ? all.filter((s) => `${s.name} ${s.nse_code ?? ""} ${s.bse_code ?? ""} ${s.isin}`.toLowerCase().includes(needle)) : all;
  const pages = Math.max(1, Math.ceil(shown.length / PAGE));
  const at = Math.min(page, pages - 1);
  const rows = shown.slice(at * PAGE, at * PAGE + PAGE);
  return (
    <section className="st-page">
      <div className="st-head">
        <div>
          <h1>Stocks{sector ? ` · ${sector}` : ""}{industry ? ` · ${industry}` : ""}</h1>
          <p className="sb-help">Every company with its latest price and score. Price score (0-100) comes from price history alone; higher is a stronger trend. Long-term and short-term scores come from the full AI analysis. Click a column name to sort.</p>
        </div>
        <div className="st-tools">
          <label>Search <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="name or code" /></label>
          <label>Market cap{" "}
            <select value={cap} onChange={(e) => setCap(e.target.value)}>
              <option value="">All</option><option value="Large">Large</option><option value="Mid">Mid</option>
              <option value="Small">Small</option><option value="unclassified">Unclassified</option>
            </select>
          </label>
          <Link href="/sectors">Sectors</Link>
        </div>
      </div>
      {res.state === "loading" ? <Loading what="stocks" /> : null}
      {res.state === "error" ? <ErrorBox message={res.message} /> : null}
      {res.state === "ok" ? (
        <>
          <ThresholdNote days={res.data.stale_threshold_days} status={res.data.stale_threshold_status} />
          {shown.length === 0 ? <Empty>No stocks match.</Empty> : (
            <div className="st-card">
              <table>
                <thead>
                  <tr>
                    {COLUMNS.slice(0, 2).map((c) => (
                      <th key={c.key}><button type="button" className="link" aria-label={`Sort by ${c.label}`} onClick={() => toggle(c.key)}>{c.label}{arrow(c.key)}</button></th>
                    ))}
                    <th>Market cap</th><th>Price</th>
                    {COLUMNS.slice(2).map((c) => (
                      <th key={c.key}><button type="button" className="link" aria-label={`Sort by ${c.label}`} onClick={() => toggle(c.key)}>{c.label}{arrow(c.key)}</button></th>
                    ))}
                    <th>Rating</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((s) => (
                    <tr key={s.isin} data-testid="stock-row">
                      <td><Link href={`/stocks/${encodeURIComponent(s.isin)}`}>{s.name}</Link><div className="muted">{s.nse_code ?? s.isin}</div></td>
                      <td>{s.sector ?? "—"}<div className="muted">{s.industry ?? ""}</div></td>
                      <td data-testid="cap">{s.cap_class ?? "Unclassified"}</td>
                      <td data-testid="price" className="num">{s.last_close === null ? "—" : s.last_close.toLocaleString("en-IN", { maximumFractionDigits: 2 })}</td>
                      <td data-testid="chg-1d" className={`num ${chgClass(s.chg_1d_pct)}`}>{pct(s.chg_1d_pct)}</td>
                      <td data-testid="chg-1m" className={`num ${chgClass(s.chg_1m_pct)}`}>{pct(s.chg_1m_pct)}</td>
                      <td data-testid="price-long">{s.price_long_score === null ? "—" : <ScoreCell v={s.price_long_score} />}</td>
                      <td data-testid="price-short">{s.price_short_score === null ? "—" : <ScoreCell v={s.price_short_score} />}</td>
                      <td>{fmt(s.long_term_score)}</td><td>{fmt(s.short_term_score)}</td>
                      <td><Freshness as_of={s.as_of} age_days={s.age_days} stale={s.stale} /></td>
                      <td><RatingBadge rating={s.rating} />{s.rating ? <div className="label-row">{s.label}</div> : null}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="st-pager">
                <span data-testid="st-range">{at * PAGE + 1}–{at * PAGE + rows.length} of {shown.length}</span>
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

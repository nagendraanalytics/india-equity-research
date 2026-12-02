"use client";
import Link from "next/link";

import { useApi } from "../lib/useApi";
import type { HeldRow, PortfolioResponse } from "../lib/types";
import { ErrorBox, Loading, RatingBadge } from "./ui";

const inr = (v: number | null | undefined) => (v === null || v === undefined ? "—" : v.toLocaleString("en-IN", { maximumFractionDigits: 2 }));
const tone = (v: number | null | undefined) => (v === null || v === undefined || v === 0 ? "" : v > 0 ? "sb-up" : "sb-down");

function Rows({ rows }: { rows: HeldRow[] }) {
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>Share</th><th>Units</th><th>Average price</th><th>Last price</th><th>Value</th><th>Profit or loss</th><th>Our research view</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={`${r.exchange}-${r.symbol}-${r.product ?? ""}`}>
              <td>{r.isin && r.covered ? <Link href={`/stocks/${r.isin}`}>{r.name ?? r.symbol}</Link> : r.symbol}</td>
              <td>{r.units}</td><td>{inr(r.average_price)}</td><td>{inr(r.last_price)}</td>
              <td>{inr(r.value ?? (r.last_price !== null ? r.last_price * r.units : null))}</td>
              <td className={tone(r.profit_loss)}>{inr(r.profit_loss)}</td>
              <td>{r.covered ? <><RatingBadge rating={r.rating} /> {r.long_term_score !== null ? <span className="muted">long-term {Math.round(r.long_term_score)}</span> : null}</> : <span className="muted">not in our research</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function HoldingsView() {
  const res = useApi<PortfolioResponse>("/account/broker/portfolio");
  if (res.state === "loading") return <Loading what="your Zerodha account" />;
  if (res.state === "error" && res.status === 401) return <section className="lg-page sb fit"><div className="sb-card"><h3>Log in to see your holdings</h3><p><Link href="/login">Log in</Link></p></div></section>;
  if (res.state === "error" && res.status === 409) {
    return (
      <section className="lg-page sb fit">
        <div className="sb-card"><h3>Zerodha is not connected for today</h3><p>{res.message}</p>
          <p><Link href="/account">Go to Account to connect</Link></p></div>
      </section>
    );
  }
  if (res.state === "error") return <ErrorBox message={res.message} />;
  const p = res.data;
  return (
    <section className="lg-page sb fit">
      <div className="sb-head"><div>
        <h1 className="sb-title">My holdings</h1>
        <p className="sb-sub">{p.label}</p>
      </div></div>
      <div className="sb-card">
        <p>Value <b>{inr(p.totals.value)}</b> · Profit or loss <b className={tone(p.totals.profit_loss)}>{inr(p.totals.profit_loss)}</b></p>
      </div>
      <h2>Holdings</h2>
      {p.holdings.length ? <Rows rows={p.holdings} /> : <p className="note">You hold no shares in this account.</p>}
      {p.positions.length ? <><h2>Open positions today</h2><Rows rows={p.positions} /></> : null}
      <h2>Today&apos;s activity</h2>
      {p.activity.length ? (
        <div className="table-wrap"><table>
          <thead><tr><th>Time</th><th>Share</th><th>Side</th><th>Units</th><th>Filled</th><th>Price</th><th>Status</th></tr></thead>
          <tbody>{p.activity.map((a) => (
            <tr key={a.id}><td>{a.time ?? "—"}</td><td>{a.symbol}</td><td>{a.side}</td><td>{a.units}</td><td>{a.filled_units}</td>
              <td>{inr(a.average_price ?? a.price)}</td><td>{a.status}</td></tr>))}</tbody>
        </table></div>
      ) : <p className="note">Nothing placed today.</p>}
    </section>
  );
}

"use client";
import Link from "next/link";
import { useState } from "react";

import { useApi } from "../lib/useApi";
import type { ForecastItem, ForecastResponse } from "../lib/types";
import { ErrorBox, Loading, RatingBadge } from "./ui";

const num = (v: number) => v.toLocaleString("en-IN", { maximumFractionDigits: 2 });
const TREND: Record<string, string> = { up: "recently rising", down: "recently falling", mixed: "mixed" };

function Row({ it }: { it: ForecastItem }) {
  const r = (d: number) => it.ranges.find((x) => x.days === d);
  const cell = (d: number) => { const x = r(d); return x ? `${num(x.low_68)} to ${num(x.high_68)}` : "—"; };
  return (
    <tr data-testid="forecast-row">
      <td><Link href={`/stocks/${encodeURIComponent(it.isin)}`}>{it.name}</Link><div className="muted">{it.sector}</div></td>
      <td><RatingBadge rating={it.rating} /></td>
      <td>{it.close === null ? "—" : num(it.close)}</td>
      <td>{it.status === "ok" ? cell(5) : <span className="muted">needs more price history</span>}</td>
      <td>{it.status === "ok" ? cell(10) : ""}</td>
      <td>{it.status === "ok" ? cell(20) : ""}</td>
      <td>{it.trend ? TREND[it.trend] ?? it.trend : "—"}</td>
    </tr>
  );
}

export function ForecastView() {
  const res = useApi<ForecastResponse>("/forecast");
  const [q, setQ] = useState("");
  if (res.state === "loading") return <Loading what="the price ranges" />;
  if (res.state === "error") return <ErrorBox message={res.message} />;
  const items = res.data.items.filter((i) => i.name.toLowerCase().includes(q.trim().toLowerCase()));
  return (
    <section className="lg-page sb fit">
      <div className="sb-head"><div>
        <h1 className="sb-title">Forecast</h1>
        <p className="sb-sub">Where each share&apos;s price has typically stayed over the next 5, 10 and 20 trading days, judged from its own past moves. It does not say whether the price will go up or down.</p>
      </div></div>
      <p className="note">Each range is where the price stayed about two times in three. Moves outside it happen more often than that in real markets. {res.data.label}.</p>
      <label>Find a company<input value={q} onChange={(e) => setQ(e.target.value)} /></label>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Company</th><th>Our label</th><th>Last price</th><th>5 days</th><th>10 days</th><th>20 days</th><th>Recent price direction</th></tr></thead>
          <tbody>{items.map((it) => <Row key={it.isin} it={it} />)}</tbody>
        </table>
      </div>
      {items.length === 0 ? <p className="note">No company matches.</p> : null}
    </section>
  );
}

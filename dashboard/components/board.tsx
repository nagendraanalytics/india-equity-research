"use client";
import Link from "next/link";
import { useId, useState } from "react";

import { CAP_COLS, STRONG_AT, WEAK_AT, breadth, capLabel, gainersLosers, pct, sectorCapMatrix, strongestWeakest } from "../lib/market";
import type { StockItem } from "../lib/types";
import { Heatmap } from "./charts2";

const PALETTE = ["#8b5cf6", "#f0a23a", "#101a3d", "#2fb67c", "#e0575b", "#3b82f6"];

export function Avatar({ name }: { name: string }) {
  const i = [...name].reduce((a, c) => a + c.charCodeAt(0), 0) % PALETTE.length;
  const letters = name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
  return <span className="sb-avatar" style={{ background: PALETTE[i] }} aria-hidden="true">{letters}</span>;
}

const fmt1 = (v: number | null) => (v === null ? "—" : String(Math.round(v * 10) / 10));

/** Smooth area chart of how many companies fall in each 10-point band of the price score. */
export function AreaChart({ values, title }: { values: number[]; title: string }) {
  const gid = useId().replace(/:/g, "");
  const W = 640, H = 220, padL = 28, padR = 10, top = 24, bottom = 30;
  const max = Math.max(1, ...values);
  const x = (i: number) => padL + (i * (W - padL - padR)) / (values.length - 1);
  const y = (v: number) => top + (1 - v / max) * (H - top - bottom);
  const pts = values.map((v, i) => [x(i), y(v)] as const);
  let d = `M${pts[0][0]},${pts[0][1]}`;
  for (let i = 1; i < pts.length; i++) {
    const mx = (pts[i - 1][0] + pts[i][0]) / 2;
    d += ` C${mx},${pts[i - 1][1]} ${mx},${pts[i][1]} ${pts[i][0]},${pts[i][1]}`;
  }
  const peak = values.indexOf(Math.max(...values));
  const label = `${peak * 10}-${peak * 10 + 10}`;
  return (
    <figure className="sb-chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title}>
        <defs><linearGradient id={gid} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#a678f5" stopOpacity="0.45" /><stop offset="100%" stopColor="#a678f5" stopOpacity="0.02" />
        </linearGradient></defs>
        {[0, 0.5, 1].map((f) => <line key={f} x1={padL} x2={W - padR} y1={top + f * (H - top - bottom)} y2={top + f * (H - top - bottom)} stroke="#ece8f6" strokeDasharray="4 4" />)}
        <path d={`${d} L${pts[pts.length - 1][0]},${H - bottom} L${pts[0][0]},${H - bottom} Z`} fill={`url(#${gid})`} />
        <path d={d} fill="none" stroke="#9a62f0" strokeWidth="2.5" />
        {values.map((v, i) => <circle key={i} cx={x(i)} cy={y(v)} r={i === peak ? 5 : 2.5} fill={i === peak ? "#101a3d" : "#9a62f0"}><title>{`${i * 10}-${i * 10 + 10}: ${v} companies`}</title></circle>)}
        <g transform={`translate(${Math.min(Math.max(pts[peak][0] - 52, 4), W - 110)},${Math.max(pts[peak][1] - 40, 2)})`}>
          <rect width="104" height="30" rx="8" fill="#101a3d" /><text x="52" y="12" textAnchor="middle" fontSize="9" fill="#b8bfd8">{label}</text>
          <text x="52" y="25" textAnchor="middle" fontSize="12" fontWeight="600" fill="#fff">{values[peak]} companies</text>
        </g>
        {values.map((_, i) => <text key={i} x={x(i)} y={H - 10} textAnchor="middle" fontSize="10" fill="#8a90a6">{i * 10}</text>)}
      </svg>
    </figure>
  );
}

function Tabs<T extends string>({ value, onChange, options, label }: { value: T; onChange: (v: T) => void; options: Array<[T, string]>; label: string }) {
  return (
    <div className="sb-tabs" role="group" aria-label={label}>
      {options.map(([k, text]) => (
        <button key={k} type="button" aria-pressed={value === k} className={value === k ? "on" : ""} onClick={() => onChange(k)}>{text}</button>
      ))}
    </div>
  );
}

export function MarketBoard({ rows, cap, setCap }: { rows: StockItem[]; cap: string; setCap: (c: string) => void }) {
  const [listTab, setListTab] = useState<"strongest" | "weakest" | "gainers" | "losers">("strongest");
  const [tableTab, setTableTab] = useState<"active" | "strongest" | "weakest">("active");
  const b = breadth(rows);
  const matrix = sectorCapMatrix(rows);
  const sectors = Object.keys(matrix).sort();
  const buckets = Array.from({ length: 10 }, () => 0);
  for (const s of rows) if (s.price_long_score !== null) buckets[Math.min(9, Math.floor(s.price_long_score / 10))] += 1;
  const { strongest, weakest } = strongestWeakest(rows, 8);
  const { gainers, losers } = gainersLosers(rows, 8);
  const list = listTab === "strongest" ? strongest : listTab === "weakest" ? weakest : listTab === "gainers" ? gainers : losers;
  const byChange = listTab === "gainers" || listTab === "losers";
  const scored = rows.filter((s) => s.price_long_score !== null);
  const table = tableTab === "strongest" ? strongestWeakest(rows, 10).strongest
    : tableTab === "weakest" ? strongestWeakest(rows, 10).weakest : [...rows].sort((a, b) => a.name.localeCompare(b.name)).slice(0, 10);
  return (
    <div className="sb" data-testid="market-board">
      <div className="sb-head">
        <div>
          <h2 className="sb-title">Market overview</h2>
          <p className="sb-sub">Review every IT, Healthcare and FMCG company by sector and market cap.</p>
        </div>
      </div>
      <div className="sb-main">
        <div className="sb-left">
          <div className="sb-kpis">
            <div className="sb-kpi sb-orange"><span>Companies tracked</span><b>{rows.length}</b></div>
            <div className="sb-kpi sb-purple"><span>Strong price score ({STRONG_AT}+)</span><b>{b.strong}</b></div>
            <div className="sb-kpi sb-navy"><span>Weak price score ({WEAK_AT} or less)</span><b>{b.weak}</b></div>
          </div>
          <div className="sb-card">
            <div className="sb-card-head">
              <div><h3>Price strength spread</h3><p className="sb-sub">{scored.length} of {rows.length} companies scored · long-term price score, 0-100</p></div>
              <Tabs label="Filter by market cap" value={cap} onChange={setCap} options={[["", "All"], ["Large", "Large"], ["Mid", "Mid"], ["Small", "Small"]]} />
            </div>
            <AreaChart values={buckets} title="Price score distribution" />
          </div>
          <div className="sb-card">
            <div className="sb-card-head">
              <h3>Overview</h3>
              <Tabs label="Overview table" value={tableTab} onChange={setTableTab} options={[["active", "All"], ["strongest", "Strongest"], ["weakest", "Weakest"]]} />
            </div>
            <div className="sb-grid sb-grid-head"><span>Stock</span><span>Sector</span><span>Market cap</span><span>Price</span><span>1D</span><span>Price score (long)</span><span>Price score (short)</span></div>
            {table.map((s) => (
              <div className="sb-grid" key={s.isin} data-testid="board-row">
                <span className="sb-name"><Avatar name={s.name} /><Link href={`/stocks/${encodeURIComponent(s.isin)}`}>{s.name}</Link></span>
                <span>{s.sector ?? "—"}</span><span>{capLabel(s)}</span>
                <span>{s.last_close === null ? "—" : s.last_close.toLocaleString("en-IN", { maximumFractionDigits: 2 })}</span>
                <span className={s.chg_1d_pct === null ? "" : s.chg_1d_pct >= 0 ? "sb-up" : "sb-down"}>{pct(s.chg_1d_pct)}</span>
                <span className={`sb-score ${s.price_long_score !== null && s.price_long_score >= STRONG_AT ? "up" : s.price_long_score !== null && s.price_long_score <= WEAK_AT ? "down" : ""}`}>{fmt1(s.price_long_score)}</span>
                <span>{fmt1(s.price_short_score)}</span>
              </div>
            ))}
            <p className="sb-sub"><Link href="/stocks">See all stocks</Link></p>
          </div>
        </div>
        <div className="sb-right">
          <div className="sb-card">
            <Tabs label="Ranking" value={listTab} onChange={setListTab} options={[["strongest", "Strongest"], ["weakest", "Weakest"], ["gainers", "Top gainers"], ["losers", "Top losers"]]} />
            {list.length === 0 ? <p className="sb-sub">{byChange ? "No daily price changes yet." : "Nothing scored yet."}</p> : list.map((s) => (
              <div className="sb-li" key={s.isin} data-testid="board-li">
                <Avatar name={s.name} />
                <div><Link href={`/stocks/${encodeURIComponent(s.isin)}`}>{s.name}</Link><small>{s.nse_code ?? s.isin} · {capLabel(s)}</small></div>
                <b className={byChange ? ((s.chg_1d_pct ?? 0) >= 0 ? "sb-up" : "sb-down") : ""}>{byChange ? pct(s.chg_1d_pct) : fmt1(s.price_long_score)}</b>
              </div>
            ))}
          </div>
          <div className="sb-card">
            <h3>Sector strength by market cap</h3>
            <Heatmap title="Average price score by sector and market cap" rows={sectors} cols={[...CAP_COLS]}
              cell={(r, c) => {
                const v = matrix[r]?.[c]?.avg ?? 0;
                return { value: v, color: v >= STRONG_AT ? "#2fb67c" : v <= WEAK_AT ? "#e0575b" : "#f0a23a" };
              }} />
            <p className="sb-sub">Average price score per sector and market-cap class. Strong is {STRONG_AT} or more, weak is {WEAK_AT} or less (placeholder thresholds).</p>
          </div>
        </div>
      </div>
    </div>
  );
}

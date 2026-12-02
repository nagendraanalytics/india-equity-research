"use client";
import { niceTicks, shortNum, spreadIndices } from "../lib/axis";
import { HoverStrips } from "./HoverStrips";
import Link from "next/link";
import { useId, useState, type ReactNode } from "react";

import { CAP_COLS, STRONG_AT, WEAK_AT, breadth, capLabel, gainersLosers, marketMood, pct, sectorCapMatrix, strongestWeakest } from "../lib/market";
import { useApi } from "../lib/useApi";
import type { MarketIndexResponse, StockItem } from "../lib/types";
import { Heatmap } from "./charts2";

const PALETTE = ["#6d4df2", "#0fa5c0", "#c2358a", "#12a672", "#d9822b", "#3a63e0"];

export function Help({ children }: { children: ReactNode }) {
  return <p className="sb-help" data-testid="board-help">{children}</p>;
}

export function Avatar({ name }: { name: string }) {
  const i = [...name].reduce((a, c) => a + c.charCodeAt(0), 0) % PALETTE.length;
  const letters = name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
  return <span className="sb-avatar" style={{ background: PALETTE[i] }} aria-hidden="true">{letters}</span>;
}

const fmt1 = (v: number | null) => (v === null ? "—" : String(Math.round(v * 10) / 10));

/** Smooth area chart of how many companies fall in each 10-point band of the price score. */
export function AreaChart({ values, title }: { values: number[]; title: string }) {
  const gid = useId().replace(/:/g, "");
  const W = 640, H = 220, padL = 34, padR = 10, top = 24, bottom = 30;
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
          <stop offset="0%" stopColor="#8b6cff" stopOpacity="0.55" /><stop offset="100%" stopColor="#8b6cff" stopOpacity="0.02" />
        </linearGradient></defs>
        {[0, 0.25, 0.5, 0.75, 1].map((f) => (
          <g key={f}>
            <line x1={padL} x2={W - padR} y1={top + f * (H - top - bottom)} y2={top + f * (H - top - bottom)} stroke="#1d2a4a" strokeDasharray="4 4" />
            <text data-testid="y-tick" x={padL - 4} y={top + f * (H - top - bottom) + 3} textAnchor="end" fontSize="9" fill="#6f82a8">{shortNum(max * (1 - f))}</text>
          </g>
        ))}
        <path d={`${d} L${pts[pts.length - 1][0]},${H - bottom} L${pts[0][0]},${H - bottom} Z`} fill={`url(#${gid})`} />
        <path d={d} fill="none" stroke="#a48bff" strokeWidth="2.5" className="sb-glow" />
        {values.map((v, i) => <circle key={i} cx={x(i)} cy={y(v)} r={i === peak ? 5 : 2.5} fill={i === peak ? "#22e1ff" : "#a48bff"}><title>{`${i * 10}-${i * 10 + 10}: ${v} companies`}</title></circle>)}
        <g transform={`translate(${Math.min(Math.max(pts[peak][0] - 52, 4), W - 110)},${Math.max(pts[peak][1] - 40, 2)})`}>
          <rect width="104" height="30" rx="8" fill="#0b1226" stroke="#22e1ff" strokeOpacity="0.5" /><text x="52" y="12" textAnchor="middle" fontSize="9" fill="#8fa3c8">{label}</text>
          <text x="52" y="25" textAnchor="middle" fontSize="12" fontWeight="600" fill="#e8f4ff">{values[peak]} companies</text>
        </g>
        {values.map((_, i) => <text key={i} x={x(i)} y={H - 10} textAnchor="middle" fontSize="10" fill="#6f82a8">{i * 10}</text>)}
      </svg>
    </figure>
  );
}

const RANGES: Array<[string, string, number]> = [["1M", "1M", 22], ["3M", "3M", 66], ["6M", "6M", 132], ["1Y", "1Y", 260]];

/** Line chart of the equal-weighted market index for the chosen market-cap class and range. */
export function IndexCard({ cap }: { cap: string }) {
  const [range, setRange] = useState("1Y");
  const res = useApi<MarketIndexResponse>("/market/index", { cap: cap === "unclassified" ? "all" : cap || "all" });
  const gid = useId().replace(/:/g, "");
  const body = () => {
    if (res.state === "loading") return <p className="sb-sub">Loading the market index…</p>;
    if (res.state === "error" || res.data.points.length < 2)
      return <p className="sb-sub">The market index is not available yet. It is built from price history by the nightly price scoring.</p>;
    const n = RANGES.find((r) => r[0] === range)?.[2] ?? 260;
    const pts = res.data.points.slice(-n);
    const base = pts[0].value;
    const vals = pts.map((p) => (p.value / base) * 100);
    const W = 640, H = 230, padL = 38, padR = 10, top = 14, bottom = 28;
    const lo = Math.min(...vals), hi = Math.max(...vals), span = hi - lo || 1;
    const x = (i: number) => padL + (i * (W - padL - padR)) / (vals.length - 1);
    const y = (v: number) => top + (1 - (v - lo) / span) * (H - top - bottom);
    const line = vals.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
    const change = vals[vals.length - 1] - 100;
    const up = change >= 0;
    const ticks = spreadIndices(vals.length, 6);
    return (
      <>
        <p className="sb-index-head"><b data-testid="index-change" className={up ? "sb-up" : "sb-down"}>{pct(change)}</b>
          <span className="sb-sub"> over the range · now {pts[pts.length - 1].value.toFixed(1)} (starts at 100 when the series began)</span></p>
        <figure className="sb-chart">
          <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Market index">
            <defs><linearGradient id={gid} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={up ? "#2bf0a0" : "#ff5c7a"} stopOpacity="0.35" /><stop offset="100%" stopColor={up ? "#2bf0a0" : "#ff5c7a"} stopOpacity="0.02" />
            </linearGradient></defs>
            {niceTicks(lo, hi, 5).map((t) => <g key={t}><line x1={padL} x2={W - padR} y1={y(t)} y2={y(t)} stroke="#1d2a4a" strokeDasharray="4 4" />
              <text data-testid="y-tick" x={padL - 6} y={y(t) + 3} textAnchor="end" fontSize="10" fill="#6f82a8">{shortNum(t)}</text></g>)}
            <path d={`${line} L${x(vals.length - 1)},${H - bottom} L${x(0)},${H - bottom} Z`} fill={`url(#${gid})`} />
            <path d={line} fill="none" stroke={up ? "#2bf0a0" : "#ff5c7a"} strokeWidth="2.2" className="sb-glow" />
            <circle cx={x(vals.length - 1)} cy={y(vals[vals.length - 1])} r="4.5" fill="#22e1ff"><title>{`${pts[pts.length - 1].day}: ${pts[pts.length - 1].value.toFixed(1)}`}</title></circle>
            <HoverStrips n={vals.length} x={x} top={top} height={H - top - bottom} left={padL} right={W - padR}
                         text={(i) => `${pts[i].day}: ${pts[i].value.toFixed(1)} (${pct((vals[i] / 100 - 1) * 100)} since the start)`} />
            {ticks.map((i) => <text key={i} data-testid="x-tick" x={x(i)} y={H - 8} textAnchor={i === 0 ? "start" : i === vals.length - 1 ? "end" : "middle"} fontSize="10" fill="#6f82a8">{pts[i].day}</text>)}
          </svg>
        </figure>
        <p className="sb-sub">{res.data.note}</p>
      </>
    );
  };
  return (
    <div className="sb-card">
      <div className="sb-card-head">
        <div><h3>Market index</h3><Help>Where prices have moved on average. Rising line means the group is going up. Equal-weighted, {cap && cap !== "unclassified" ? `${cap} caps` : "all companies"}.</Help></div>
        <Tabs label="Index range" value={range} onChange={setRange} options={RANGES.map((r) => [r[0], r[1]] as [string, string])} />
      </div>
      {body()}
    </div>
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
  const mood = marketMood(b);
  const matrix = sectorCapMatrix(rows);
  const sectors = Object.keys(matrix).sort();
  const buckets = Array.from({ length: 10 }, () => 0);
  for (const s of rows) if (s.price_long_score !== null) buckets[Math.min(9, Math.floor(s.price_long_score / 10))] += 1;
  const { strongest, weakest } = strongestWeakest(rows, 6);
  const { gainers, losers } = gainersLosers(rows, 6);
  const list = listTab === "strongest" ? strongest : listTab === "weakest" ? weakest : listTab === "gainers" ? gainers : losers;
  const byChange = listTab === "gainers" || listTab === "losers";
  const scored = rows.filter((s) => s.price_long_score !== null);
  const table = tableTab === "strongest" ? strongestWeakest(rows, 5).strongest
    : tableTab === "weakest" ? strongestWeakest(rows, 5).weakest : [...rows].sort((a, b) => a.name.localeCompare(b.name)).slice(0, 5);
  return (
    <div className="sb" data-testid="market-board">
      <div className="sb-head">
        <div>
          <h2 className="sb-title">Market overview</h2>
          <p className="sb-sub">Every IT, Healthcare and FMCG company, by sector and market cap.</p>
        </div>
        <div className="sb-head-right">
          <Tabs label="Filter by market cap" value={cap} onChange={setCap} options={[["", "All"], ["Large", "Large"], ["Mid", "Mid"], ["Small", "Small"]]} />
          <div className={`sb-mood sb-mood-${mood.tone}`} data-testid="board-mood">
            <span className="sb-mood-label">Market mood: {mood.label}</span>
            <span className="sb-mood-text">{mood.text}</span>
          </div>
        </div>
      </div>
      <div className="sb-main">
        <div className="sb-left">
          <div className="sb-kpis">
            <div className="sb-kpi sb-cyan"><span>Companies tracked</span><b>{rows.length}</b><small>in the current filter</small></div>
            <div className="sb-kpi sb-green"><span>Strong ({STRONG_AT}+)</span><b>{b.strong}</b><small>price trend looks healthy</small></div>
            <div className="sb-kpi sb-red"><span>Weak ({WEAK_AT} or less)</span><b>{b.weak}</b><small>price trend looks poor</small></div>
          </div>
          <div className="sb-charts">
          <IndexCard cap={cap} />
          <div className="sb-card">
            <div className="sb-card-head">
              <div><h3>Price strength spread</h3><Help>How many companies sit at each score from 0 to 100. A hump on the right means more strong companies. {scored.length} of {rows.length} scored.</Help></div>
            </div>
            <AreaChart values={buckets} title="Price score distribution" />
          </div>
          </div>
          <div className="sb-card">
            <div className="sb-card-head">
              <div><h3>Companies</h3><Help>Price score is 0-100: higher is a stronger price trend. Long is the longer view, short is the recent view.</Help></div>
              <Tabs label="Overview table" value={tableTab} onChange={setTableTab} options={[["active", "All"], ["strongest", "Strongest"], ["weakest", "Weakest"]]} />
            </div>
            <div className="sb-grid sb-grid-head"><span>Stock</span><span>Sector</span><span>Market cap</span><span>Price</span><span>1D</span><span>Long score</span><span>Short score</span></div>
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
          <div className="sb-card sb-rank">
            <Help>Pick a list. Strongest and weakest use the long price score; gainers and losers use today's change.</Help>
            <Tabs label="Ranking" value={listTab} onChange={setListTab} options={[["strongest", "Strongest"], ["weakest", "Weakest"], ["gainers", "Top gainers"], ["losers", "Top losers"]]} />
            {list.length === 0 ? <p className="sb-sub">{byChange ? "No daily price changes yet." : "Nothing scored yet."}</p> : list.map((s) => (
              <div className="sb-li" key={s.isin} data-testid="board-li">
                <Avatar name={s.name} />
                <div><Link href={`/stocks/${encodeURIComponent(s.isin)}`}>{s.name}</Link><small>{s.nse_code ?? s.isin} · {capLabel(s)}</small></div>
                <b className={byChange ? ((s.chg_1d_pct ?? 0) >= 0 ? "sb-up" : "sb-down") : ""}>{byChange ? pct(s.chg_1d_pct) : fmt1(s.price_long_score)}</b>
              </div>
            ))}
          </div>
          <div className="sb-card sb-heat">
            <h3>Sector strength by market cap</h3><Help>Each box is the average price score for a sector and size. Green is strong, red is weak.</Help>
            <Heatmap title="Average price score by sector and market cap" rows={sectors} cols={[...CAP_COLS]}
              cell={(r, c) => {
                const v = matrix[r]?.[c]?.avg ?? 0;
                return { value: v, color: v >= STRONG_AT ? "#2bf0a0" : v <= WEAK_AT ? "#ff5c7a" : "#ffb547" };
              }} />
            <p className="sb-sub">Strong is {STRONG_AT} or more, weak is {WEAK_AT} or less (placeholder thresholds).</p>
          </div>
        </div>
      </div>
    </div>
  );
}

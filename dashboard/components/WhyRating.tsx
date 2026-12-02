"use client";
import { spreadIndices } from "../lib/axis";
import { HoverStrips } from "./HoverStrips";
import { caseSummary } from "../lib/case";
import { useApi } from "../lib/useApi";
import type { DriversResponse, HistoryResponse, PriceReadResponse, StockDetail } from "../lib/types";

import { metricName as words } from "../lib/names";

/** Horizontal bars either side of zero: green lifts the score, red pulls it down. */
function EffectChart({ drivers }: { drivers: DriversResponse["drivers"] }) {
  const rows = [...drivers].sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect)).slice(0, 8);
  const W = 360, labelW = 120, h = 22, mid = labelW + (W - labelW - 20) / 2, half = (W - labelW - 20) / 2 - 24;
  const max = Math.max(1e-9, ...rows.map((r) => Math.abs(r.effect)));
  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${W} ${rows.length * h + 18}`} role="img" aria-label="What lifts and what drags the score, in points" style={{ maxWidth: W * 1.5 }}>
        <line x1={mid} x2={mid} y1={0} y2={rows.length * h} className="c-grid" />
        {rows.map((r, i) => {
          const w = (Math.abs(r.effect) / max) * half;
          const up = r.effect >= 0;
          return (
            <g key={r.metric + r.horizon} transform={`translate(0 ${i * h})`}>
              <text x={labelW - 6} y={15} textAnchor="end" fontSize="11" className="c-ink">{words(r.metric).slice(0, 18)}</text>
              <rect x={up ? mid : mid - w} y={4} width={Math.max(1, w)} height={13} rx={3} fill={up ? "var(--accent)" : "var(--warn)"}>
                <title>{`${words(r.metric)}: ${up ? "+" : ""}${r.effect.toFixed(1)} points`}</title>
              </rect>
              <text x={up ? mid + w + 4 : mid - w - 4} y={15} textAnchor={up ? "start" : "end"} fontSize="10" className="c-muted">{`${up ? "+" : ""}${r.effect.toFixed(1)}`}</text>
            </g>
          );
        })}
        <text x={mid} y={rows.length * h + 12} textAnchor="middle" fontSize="9" className="c-dim">0 = at benchmark</text>
      </svg>
    </figure>
  );
}

/** Long- and short-term scores run by run, with the neutral 50 line. */
export function ScoreOverTime({ items }: { items: HistoryResponse["items"] }) {
  const W = 360, H = 140, L = 28, R = 10, T = 8, B = 22;
  const pts = items.filter((p) => p.long_term_score !== null || p.short_term_score !== null);
  const x = (i: number) => (pts.length === 1 ? (L + W - R) / 2 : L + (i / (pts.length - 1)) * (W - L - R));
  const y = (v: number) => T + (1 - Math.min(100, Math.max(0, v)) / 100) * (H - T - B);
  const path = (get: (p: (typeof pts)[number]) => number | null) => {
    let d = "", pen = false;
    pts.forEach((p, i) => { const v = get(p); if (v === null) { pen = false; return; } d += `${pen ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)} `; pen = true; });
    return d.trim();
  };
  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Score over time, long-term and short-term" style={{ maxWidth: W * 1.5 }}>
        {[0, 25, 50, 75, 100].map((g) => (<g key={g}><line x1={L} x2={W - R} y1={y(g)} y2={y(g)} className="c-grid" strokeDasharray={g === 50 ? "4 3" : undefined} /><text data-testid="y-tick" x={L - 4} y={y(g) + 3} textAnchor="end" fontSize="9" className="c-dim">{g}</text></g>))}
        <path d={path((p) => p.long_term_score)} fill="none" stroke="var(--accent)" strokeWidth="2" />
        <path d={path((p) => p.short_term_score)} fill="none" stroke="var(--warn)" strokeWidth="2" strokeDasharray="5 3" />
        {pts.map((p, i) => p.long_term_score === null ? null : <circle key={i} cx={x(i)} cy={y(p.long_term_score)} r={2.5} fill="var(--accent)"><title>{`${p.run_date}: long-term ${p.long_term_score.toFixed(0)}`}</title></circle>)}
        <HoverStrips n={pts.length} x={x} top={T} height={H - T - B} left={L} right={W - R}
                     text={(i) => `${pts[i].run_date}: long-term ${pts[i].long_term_score === null ? "n/a" : Math.round(pts[i].long_term_score!)}, short-term ${pts[i].short_term_score === null ? "n/a" : Math.round(pts[i].short_term_score!)}`} />
        {spreadIndices(pts.length, 5).map((i, k, arr) => (
          <text key={i} data-testid="x-tick" x={x(i)} y={H - 6} fontSize="9" className="c-dim"
                textAnchor={k === 0 ? "start" : k === arr.length - 1 ? "end" : "middle"}>{pts[i].run_date}</text>
        ))}
      </svg>
      <figcaption className="muted">Solid line: long-term. Dashed line: short-term. Dotted line: 50, the neutral point.</figcaption>
    </figure>
  );
}

/** The justification for the current view: a short summary and the graphs that back it. */
export function WhyRating({ s, hist }: { s: StockDetail; hist: HistoryResponse | null }) {
  const drivers = useApi<DriversResponse>(`/stocks/${encodeURIComponent(s.isin)}/drivers`);
  const read = useApi<PriceReadResponse>(`/stocks/${encodeURIComponent(s.isin)}/price-read`);
  const rows = drivers.state === "ok" ? drivers.data.drivers : [];
  const trend = read.state === "ok" ? read.data.lines[0] ?? null : null;
  const summary = caseSummary({ name: s.name, rating: s.rating, confidence: s.confidence, long: s.long_term_score, short: s.short_term_score, drivers: rows, trend,
    ranUp: read.state === "ok" ? { oneYear: read.data.returns["1y"], nearHigh: read.data.lines.some((l) => /at its 52-week high|near its 52-week high/i.test(l)) } : undefined });
  const items = hist?.items ?? [];
  return (
    <div className="sb-card" data-testid="case">
      <h2>The case for this view</h2>
      <div data-testid="case-summary">{summary.map((t, i) => <p key={i}>{t}</p>)}</div>
      {rows.length > 0 ? <><h3>What lifts and what drags the score</h3><EffectChart drivers={rows} /></> : null}
      {items.length > 0 ? <><h3>How the score has moved</h3><ScoreOverTime items={items} /></> : null}
      <p className="muted">This is the evidence behind a research view, not a guarantee of what the price will do. Benchmarks are placeholders until reviewed.</p>
    </div>
  );
}

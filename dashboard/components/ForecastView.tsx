"use client";
import Link from "next/link";
import { useMemo, useState } from "react";

import { apiDelete, apiPut } from "../lib/api";
import { useApi } from "../lib/useApi";
import type { ForecastDetailResponse, ForecastItem, ForecastResponse, WatchlistResponse } from "../lib/types";
import { ConeChart, fanFrom, ScoreRing } from "./ConeChart";
import { ErrorBox, Loading, RatingBadge } from "./ui";

const num = (v: number) => v.toLocaleString("en-IN", { maximumFractionDigits: 2 });
const TREND: Record<string, string> = { up: "recently rising", down: "recently falling", mixed: "mixed" };
type Sort = "score" | "calm" | "bumpy" | "name";
const SORTS: Array<[Sort, string]> = [["score", "Highest long-term score"], ["calm", "Calmest price"], ["bumpy", "Most volatile"], ["name", "Name"]];

function sorted(items: ForecastItem[], by: Sort): ForecastItem[] {
  const nullsLast = (a: number | null, b: number | null, dir: 1 | -1) => (a === null ? 1 : b === null ? -1 : dir * (a - b));
  return [...items].sort((a, b) => by === "name" ? a.name.localeCompare(b.name)
    : by === "score" ? nullsLast(a.long_term_score, b.long_term_score, -1) || a.name.localeCompare(b.name)
    : by === "calm" ? nullsLast(a.daily_move_pct, b.daily_move_pct, 1) || a.name.localeCompare(b.name)
    : nullsLast(a.daily_move_pct, b.daily_move_pct, -1) || a.name.localeCompare(b.name));
}

function Highlight({ id, title, item, value }: { id: string; title: string; item: ForecastItem | undefined; value: string }) {
  return (
    <div className="fc-tile" data-testid={id}>
      <span className="fc-tile-k">{title}</span>
      {item ? <><b><Link href={`/stocks/${encodeURIComponent(item.isin)}`}>{item.name}</Link></b><span className="fc-tile-v">{value}</span></> : <b className="muted">—</b>}
    </div>
  );
}

function Detail({ isin }: { isin: string }) {
  const res = useApi<ForecastDetailResponse>(`/forecast/${encodeURIComponent(isin)}`);
  if (res.state === "loading") return <Loading what="the chart" />;
  if (res.state === "error") return <ErrorBox message={res.message} />;
  const d = res.data;
  return (
    <div className="fc-detail">
      <ConeChart history={d.history.map((h) => h.close)} fan={d.cone} width={640} height={240} axes
        label="Price over the last 60 trading days and the range for each of the next 20" />
      <ul className="fc-ranges">
        {d.ranges.map((r) => (
          <li key={r.days}><b>{r.days} days</b><span>{num(r.low_68)} to {num(r.high_68)}</span><span className="muted">wider band: {num(r.low_95)} to {num(r.high_95)}</span></li>
        ))}
      </ul>
    </div>
  );
}

function Card({ it, follow, open, onOpen }: { it: ForecastItem; follow: React.ReactNode; open: boolean; onOpen: () => void }) {
  const ok = it.status === "ok" && it.close !== null && it.daily_move_pct !== null && it.recent.length > 1;
  const ten = it.ranges.find((r) => r.days === 10);
  return (
    <article className={`fc-card${open ? " fc-open" : ""}`} data-testid="forecast-card">
      <header className="fc-head">
        <div>
          <Link href={`/stocks/${encodeURIComponent(it.isin)}`} className="fc-name">{it.name}</Link>
          <div className="muted">{it.sector}</div>
        </div>
        {follow}
      </header>
      <div className="fc-scores">
        <ScoreRing value={it.long_term_score} label="Long-term score" />
        <div className="fc-scorecopy">
          <span className="muted">Long-term score</span>
          <RatingBadge rating={it.rating} />
        </div>
        <div className="fc-short" aria-label={`Short-term score ${it.short_term_score === null ? "not scored" : Math.round(it.short_term_score)}`}>
          <span className="muted">Short-term</span>
          <div className="fc-bar"><i style={{ width: `${it.short_term_score ?? 0}%` }} /></div>
          <b>{it.short_term_score === null ? "–" : Math.round(it.short_term_score)}</b>
        </div>
      </div>
      {ok ? (
        <>
          <ConeChart history={it.recent} fan={fanFrom(it.recent[it.recent.length - 1], it.daily_move_pct!)}
            label="Recent price and the typical range for the next 20 trading days" />
          <div className="fc-foot">
            <span><b>{num(it.close!)}</b> now</span>
            {ten ? <span className="fc-range">{num(ten.low_68)} to {num(ten.high_68)} in 10 days</span> : null}
            <span className={`fc-trend fc-trend-${it.trend ?? "none"}`}>{it.trend ? TREND[it.trend] ?? it.trend : ""}</span>
          </div>
          <button type="button" className="fc-more" aria-expanded={open} onClick={onOpen}>{open ? "Close chart" : "Open chart"}</button>
          {open ? <Detail isin={it.isin} /> : null}
        </>
      ) : <p className="muted fc-none">Needs more price history before a range can be drawn.</p>}
    </article>
  );
}

export function ForecastView() {
  const res = useApi<ForecastResponse>("/forecast");
  const [tick, setTick] = useState(0);
  const wl = useApi<WatchlistResponse>("/watchlist", { r: String(tick) });
  const [busy, setBusy] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [sector, setSector] = useState("");
  const [by, setBy] = useState<Sort>("score");
  const [mine, setMine] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const items = res.state === "ok" ? res.data.items : [];
  const loggedOut = wl.state === "error" && wl.status === 401;
  const followed = useMemo(() => new Set(wl.state === "ok" ? wl.data.items.map((i) => i.isin) : []), [wl]);
  const sectors = useMemo(() => [...new Set(items.map((i) => i.sector).filter((s): s is string => !!s))].sort(), [items]);
  const ready = items.filter((i) => i.status === "ok" && i.daily_move_pct !== null);
  const topScore = [...ready].filter((i) => i.long_term_score !== null).sort((a, b) => b.long_term_score! - a.long_term_score!)[0];
  const calm = [...ready].sort((a, b) => a.daily_move_pct! - b.daily_move_pct!)[0];
  const bumpy = [...ready].sort((a, b) => b.daily_move_pct! - a.daily_move_pct!)[0];

  const toggle = async (isin: string) => {
    setBusy(isin);
    try { await (followed.has(isin) ? apiDelete : apiPut)(`/watchlist/${encodeURIComponent(isin)}`); } catch { /* the list reloads and shows the true state */ }
    setBusy(null);
    setTick((n) => n + 1);
  };
  const followBtn = (isin: string) => loggedOut
    ? <Link href="/login" className="wl-follow">Log in to follow</Link>
    : wl.state !== "ok" ? null
    : <button type="button" className={`wl-follow${followed.has(isin) ? " on" : ""}`} disabled={busy === isin} onClick={() => toggle(isin)}>
        {followed.has(isin) ? "Following" : "Add to watchlist"}</button>;

  if (res.state === "loading") return <Loading what="the price ranges" />;
  if (res.state === "error") return <ErrorBox message={res.message} />;
  const shown = sorted(items.filter((i) => i.name.toLowerCase().includes(q.trim().toLowerCase())
    && (!sector || i.sector === sector) && (!mine || followed.has(i.isin))), by);
  return (
    <section className="lg-page fc-page">
      <div className="fc-hero">
        <h1 className="sb-title">Forecast</h1>
        <p className="sb-sub">Where each share&apos;s price has typically stayed over the next 20 trading days, judged from its own past moves. It does not say whether the price will go up or down.</p>
        <p className="note">The darker band is where the price stayed about two times in three; the lighter band, about 19 times in 20. Moves outside them happen more often in real markets. {res.data.label}.</p>
      </div>
      <div className="fc-tiles">
        <Highlight id="hi-score" title="Strongest long-term score" item={topScore} value={topScore ? `${Math.round(topScore.long_term_score!)} out of 100` : ""} />
        <Highlight id="hi-calm" title="Calmest price" item={calm} value={calm ? `about ${calm.daily_move_pct}% a day` : ""} />
        <Highlight id="hi-bumpy" title="Most volatile price" item={bumpy} value={bumpy ? `about ${bumpy.daily_move_pct}% a day` : ""} />
        <div className="fc-tile"><span className="fc-tile-k">Companies shown</span><b>{shown.length}</b><span className="fc-tile-v">of {items.length}</span></div>
      </div>
      <div className="filters fc-filters">
        <label>Find a company<input value={q} onChange={(e) => setQ(e.target.value)} /></label>
        <label>Sector<select value={sector} onChange={(e) => setSector(e.target.value)}>
          <option value="">All sectors</option>{sectors.map((s) => <option key={s} value={s}>{s}</option>)}</select></label>
        <label>Sort by<select value={by} onChange={(e) => setBy(e.target.value as Sort)}>
          {SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
        {loggedOut ? null : <label className="fc-check"><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} /> My watchlist only</label>}
      </div>
      <div className="fc-grid-cards">
        {shown.map((it) => <Card key={it.isin} it={it} follow={followBtn(it.isin)} open={open === it.isin} onOpen={() => setOpen(open === it.isin ? null : it.isin)} />)}
      </div>
      {shown.length === 0 ? <p className="note">No company matches.</p> : null}
    </section>
  );
}

"use client";
import { periodNote } from "../lib/names";
import Link from "next/link";
import { useState } from "react";

import { companyNarrative } from "../lib/briefing";
import { pct } from "../lib/market";
import { signalOf } from "../lib/signal";
import { confidenceWords, firstItems, verdictOf } from "../lib/verdict";
import { useApi } from "../lib/useApi";
import { apiDelete, apiPut } from "../lib/api";
import { Help } from "./board";
import { Sparkline, ScoreCell } from "./charts";
import type { HistoryResponse, StockDetail, WatchlistResponse } from "../lib/types";
import { AlgoCard } from "./AlgoCard";
import { CorporatePanel } from "./CorporatePanel";
import { DriversPanel } from "./DriversPanel";
import { InvalidationPanel } from "./InvalidationPanel";
import { StockChart } from "./StockChart";
import { CandleBox } from "./CandleBox";
import { PriceRead } from "./PriceRead";
import { WhyRating } from "./WhyRating";
import { Freshness } from "./Freshness";
import { ErrorBox, Loading, RatingBadge, Value, fmt } from "./ui";

const chg = (v: number | null) => (v === null ? "" : v >= 0 ? "sb-up" : "sb-down");

function numericEntries(v: unknown): Array<[string, number]> {
  if (!v || typeof v !== "object" || Array.isArray(v)) return [];
  return Object.entries(v as Record<string, unknown>).filter((e): e is [string, number] => typeof e[1] === "number");
}

function FollowButton({ isin }: { isin: string }) {
  const [tick, setTick] = useState(0);
  const [busy, setBusy] = useState(false);
  const wl = useApi<WatchlistResponse>("/watchlist", { r: String(tick) });
  if (wl.state === "error" && wl.status === 401) return <Link href="/login" className="wl-follow">Log in to follow</Link>;
  if (wl.state !== "ok") return null;
  const following = wl.data.items.some((i) => i.isin === isin);
  const toggle = async () => {
    setBusy(true);
    try { await (following ? apiDelete : apiPut)(`/watchlist/${encodeURIComponent(isin)}`); } catch { /* list reloads below and shows the true state */ }
    setBusy(false);
    setTick((n) => n + 1);
  };
  return (
    <button type="button" className={`wl-follow${following ? " on" : ""}`} onClick={toggle} disabled={busy}>
      {following ? "Following" : "Add to watchlist"}
    </button>
  );
}

export function StockView({ isin }: { isin: string }) {
  const res = useApi<StockDetail>(`/stocks/${encodeURIComponent(isin)}`);
  const hist = useApi<HistoryResponse>(`/stocks/${encodeURIComponent(isin)}/history`);
  if (res.state === "loading") return <Loading what="stock" />;
  if (res.state === "error") return <ErrorBox message={res.message} />;
  const s = res.data;
  const sig = signalOf(s);
  const v = s.rating === "insufficient evidence" ? verdictOf("insufficient evidence", false) : verdictOf(sig.stance, sig.provisional);
  const good = firstItems(s.benefits, 3);
  const bad = firstItems(s.risks, 3);
  const quality = numericEntries(s.sub_scores);
  const flags = firstItems(s.red_flags, 10);
  const hasPrice = s.price_long_score !== null || s.price_short_score !== null;
  const riskCount = firstItems(s.risks, 100).length;
  return (
    <section className="co-page fit">
      <div className="co-head">
        <h1>{s.name} <small className="muted">{s.nse_code ?? s.isin}</small> <FollowButton isin={s.isin} /></h1>
        <p className="muted">{[s.sector, s.industry, s.cap_class && `${s.cap_class} cap`].filter(Boolean).join(" · ")}</p>
      </div>
      <div className={`co-verdict co-${v.tone}`} data-testid="verdict">
        <div>
          <p className="co-kicker">Our view</p>
          <p className="co-headline">{v.headline}</p>
          <p className="co-detail">{v.detail}</p>
          <p className="co-detail">{confidenceWords(s.confidence)}</p>
          <p><RatingBadge rating={s.rating} /> <Freshness as_of={s.as_of} age_days={s.age_days} stale={s.stale} /></p>
        </div>
        <div className="co-nums">
          <p className="co-kicker">Latest price</p>
          <p className="co-price" data-testid="v-price">{s.last_close === null ? "—" : s.last_close.toLocaleString("en-IN", { maximumFractionDigits: 2 })}</p>
          <p>Today <b data-testid="v-1d" className={chg(s.chg_1d_pct)}>{pct(s.chg_1d_pct)}</b> · Month <b data-testid="v-1m" className={chg(s.chg_1m_pct)}>{pct(s.chg_1m_pct)}</b></p>
        </div>
      </div>
      <p className="label-banner">{s.label}</p>
      <StockChart isin={isin} />
      <CandleBox isin={isin} />
      <PriceRead isin={isin} />
      <WhyRating s={s} hist={hist.state === "ok" ? hist.data : null} />
      <article className="sb-card co-story" data-testid="company-story" aria-labelledby="co-story-h">
        <h2 id="co-story-h">In plain words</h2>
        {companyNarrative(s, hist.state === "ok" ? hist.data.items : []).map((p, i) => <p key={i}>{p}</p>)}
      </article>

      <div className="co-why">
        <div className="sb-card" data-testid="why-good"><h2>What is going well</h2>
          {good.length ? <ul>{good.map((t, i) => <li key={i}>{t}</li>)}</ul> : <p className="muted">Nothing recorded yet.</p>}
          {periodNote([...good, ...bad]) ? <p className="muted" data-testid="period-note">{periodNote([...good, ...bad])}</p> : null}</div>
        <div className="sb-card" data-testid="why-risk"><h2>What to watch</h2>
          {bad.length ? <ul>{bad.map((t, i) => <li key={i}>{t}</li>)}</ul> : <p className="muted">Nothing recorded yet.</p>}</div>
      </div>

      <h2 className="co-sub">What each analyst says</h2>
      <Help>Each analyst looks at one side of the company. Only analysts with checked data are shown.</Help>
      <div className="co-cards">
        {quality.length > 0 ? (
          <div className="sb-card" data-testid="analyst-card"><h3>Business quality</h3>
            <p className="muted">How healthy the business is, scored 0-100.</p>
            <ul className="co-kv">{quality.map(([k, n]) => <li key={k}><span>{k.replace(/_/g, " ")}</span><b>{Math.round(n)}</b></li>)}</ul></div>
        ) : null}
        {hasPrice ? (
          <div className="sb-card" data-testid="analyst-card"><h3>Price trend</h3>
            <p className="muted">How the share price has behaved. Higher means a stronger trend.</p>
            <ul className="co-kv"><li><span>Long view</span><ScoreCell v={s.price_long_score} /></li><li><span>Recent view</span><ScoreCell v={s.price_short_score} /></li></ul></div>
        ) : null}
        {flags.length > 0 || riskCount > 0 ? (
          <div className="sb-card" data-testid="analyst-card"><h3>Risk</h3>
            <p className="muted">{riskCount} risk{riskCount === 1 ? "" : "s"} noted. Red flags are the serious ones.</p>
            {flags.length ? <ul className="flags">{flags.map((t, i) => <li key={i}>{t}</li>)}</ul> : <p className="muted">No red flags.</p>}</div>
        ) : null}
      </div>

      <CorporatePanel isin={isin} />
      <DriversPanel isin={isin} />
      <InvalidationPanel isin={isin} />

      <details className="evidence-box">
        <summary>Show the evidence</summary>
        <p>Long-term score {fmt(s.long_term_score)} · short-term score {fmt(s.short_term_score)} · rules version {s.rules_version ?? "none"}</p>
        {s.signal ? (<><h3>Why this rating</h3><Value v={s.signal.reasons} /></>) : <p className="empty">No signal has been computed for this stock yet.</p>}
        <h3>Score history</h3>
        {hist.state === "ok" && hist.data.items.length > 0 ? (
          <p>
            Long-term <Sparkline label="Long-term score history" points={hist.data.items.map((p) => ({ date: p.run_date, value: p.long_term_score }))} />{" "}
            Short-term <Sparkline label="Short-term score history" points={hist.data.items.map((p) => ({ date: p.run_date, value: p.short_term_score }))} />
          </p>
        ) : <p className="muted">{hist.state === "loading" ? "Loading history…" : "No score history yet."}</p>}
        <AlgoCard isin={isin} />
        {s.agent_id !== null ? <p><Link href={`/analyst/${s.agent_id}`}>Analyst view (findings, evidence, run history)</Link></p> : null}
      </details>
      <p><Link href="/stocks">All stocks</Link></p>
    </section>
  );
}

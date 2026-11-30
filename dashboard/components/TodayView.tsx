"use client";
import Link from "next/link";

import { dailyBriefing, watchlistBriefing } from "../lib/briefing";
import { breadth, gainersLosers, marketMood, pct, researchSnapshot, scoreLeaders, sectorScorecard, todayHighlights } from "../lib/market";
import { useApi } from "../lib/useApi";
import type { MarketEventsResponse, StockItem, StocksResponse, WatchlistResponse } from "../lib/types";
import { Avatar, Help, IndexCard } from "./board";
import { ErrorBox, Loading } from "./ui";

function Movers({ title, rows, testid }: { title: string; rows: StockItem[]; testid: string }) {
  return (
    <div className="sb-card" data-testid={testid}>
      <h3>{title}</h3>
      {rows.length === 0 ? <p className="sb-sub">No daily changes yet.</p> : (
        <ul className="td-list">
          {rows.map((s) => (
            <li key={s.isin}>
              <Avatar name={s.name} />
              <span><Link href={`/stocks/${encodeURIComponent(s.isin)}`}>{s.name}</Link><small>{s.sector ?? ""}</small></span>
              <b className={(s.chg_1d_pct ?? 0) >= 0 ? "sb-up" : "sb-down"}>{pct(s.chg_1d_pct)}</b>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Scores({ title, rows, testid }: { title: string; rows: StockItem[]; testid: string }) {
  return (
    <div className="sb-card" data-testid={testid}>
      <h3>{title}</h3>
      {rows.length === 0 ? <p className="sb-sub">No research scores yet.</p> : (
        <ul className="td-list">
          {rows.map((s) => (
            <li key={s.isin}>
              <Avatar name={s.name} />
              <span><Link href={`/stocks/${encodeURIComponent(s.isin)}`}>{s.name}</Link><small>{s.rating ?? "no rating"}{s.confidence === "low" ? " · low confidence" : ""}</small></span>
              <b>{Math.round(s.long_term_score as number)}</b>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Home page for a first-time reader: how the market is doing, in plain words. */
export function TodayView() {
  const res = useApi<StocksResponse>("/stocks");
  const wl = useApi<WatchlistResponse>("/watchlist");
  const ev = useApi<MarketEventsResponse>("/market/events", { days: "30" });
  if (res.state === "loading") return <Loading what="today's market" />;
  if (res.state === "error") return <ErrorBox message={res.message} />;
  const rows = res.data.items;
  const mood = marketMood(breadth(rows));
  const points = todayHighlights(rows);
  const { gainers, losers } = gainersLosers(rows, 5);
  const briefing = dailyBriefing(rows);
  const days = rows.map((s) => s.chg_1d_pct).filter((v): v is number => v !== null);
  const marketAvg = days.length ? days.reduce((a, b) => a + b, 0) / days.length : null;
  const snap = researchSnapshot(rows);
  const leaders = scoreLeaders(rows, 5);
  const sectorRows = sectorScorecard(rows);
  const mine = wl.state === "ok" ? watchlistBriefing(wl.data.items, marketAvg) : [];
  return (
    <section className="td-page sb">
      <div className="sb-head">
        <div>
          <h1 className="sb-title">Today</h1>
          <p className="sb-sub">The market in plain words. Start here, then open any company for the full picture.</p>
        </div>
        <div className={`sb-mood sb-mood-${mood.tone}`}>
          <span className="sb-mood-label">Market mood: {mood.label}</span>
          <span className="sb-mood-text">{mood.text}</span>
        </div>
      </div>
      <div className="td-grid">
        <div className="td-left">
          <div className="sb-card">
            <h3>3 things to know today</h3>
            <ol className="td-points">{points.map((p, i) => <li key={i} data-testid="today-point">{p}</li>)}</ol>
          </div>
          <IndexCard cap="" />
        </div>
        <div className="td-right">
          <Movers title="Biggest risers today" rows={gainers} testid="today-risers" />
          <Movers title="Biggest fallers today" rows={losers} testid="today-fallers" />
          <Help>Daily changes come from the latest close. Open a company to see why it looks the way it does.</Help>
          <p className="td-links"><Link href="/stocks">See all stocks</Link> <Link href="/sectors">See sectors</Link></p>
        </div>
      </div>
      <div className="sb-card td-brief" data-testid="today-research">
        <h2>Research snapshot</h2>
        <p>{snap.rated} of {snap.total} companies have a research rating. {snap.insufficient} still have not enough evidence, so their scores are shown with low confidence. Confidence: {snap.byConfidence.high} high, {snap.byConfidence.medium} medium, {snap.byConfidence.low} low.</p>
      </div>
      <div className="td-grid">
        <Scores title="Highest long-term scores" rows={leaders.top} testid="today-top-scores" />
        <Scores title="Lowest long-term scores" rows={leaders.bottom} testid="today-bottom-scores" />
      </div>
      {ev.state === "ok" && ev.data.items.length > 0 ? (
        <div className="sb-card td-brief" data-testid="today-events">
          <h2>Corporate actions, last 30 days</h2>
          <p className="muted">Mergers, offers, acquisitions and delistings picked up from exchange announcements. A headline is not a confirmed outcome; open the company to read the source.</p>
          <ul className="td-list">
            {ev.data.items.slice(0, 8).map((e, i) => (
              <li key={i}>
                <Avatar name={e.name} />
                <span><Link href={`/stocks/${encodeURIComponent(e.isin)}`}>{e.name}</Link><small>{e.kind.replace(/_/g, " ")} ({e.status}) · {e.title}</small></span>
                <b>{e.event_date ?? ""}</b>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {sectorRows.length > 0 ? (
        <div className="sb-card td-brief" data-testid="today-sector-scores">
          <h2>Sector scorecard</h2>
          <div className="sec-scroll">
            <table>
              <thead><tr><th>Sector</th><th>Scored</th><th>Avg long-term</th><th>Best</th><th>Weakest</th></tr></thead>
              <tbody>
                {sectorRows.map((r) => (
                  <tr key={r.sector}>
                    <td><Link href={`/stocks?sector=${encodeURIComponent(r.sector)}`}>{r.sector}</Link></td>
                    <td className="num">{r.n}</td><td className="num">{r.avg}</td><td>{r.best}</td><td>{r.worst}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}
      {wl.state === "ok" ? (
        <article className="sb-card td-brief" data-testid="today-watchlist" aria-labelledby="td-wl-h">
          <h2 id="td-wl-h">Your watchlist today</h2>
          {wl.data.items.length === 0 ? (
            <>
              <p>You are not following any stock yet. Follow a few companies to see how they did today and what changed for them.</p>
              <p className="td-links"><Link href="/stocks">Browse stocks</Link></p>
            </>
          ) : (
            <>
              {mine.map((p, i) => <p key={i}>{p}</p>)}
              <p className="td-links"><Link href="/watchlist">Open your watchlist</Link></p>
            </>
          )}
        </article>
      ) : null}
      {briefing.length > 0 ? (
        <article className="sb-card td-brief" aria-labelledby="td-brief-h">
          <h2 id="td-brief-h">Today&apos;s briefing</h2>
          {briefing.map((s) => (
            <div key={s.id} data-testid={`briefing-${s.id}`}>
              <h3>{s.title}</h3>
              {s.paragraphs.map((p, i) => <p key={i}>{p}</p>)}
            </div>
          ))}
          <p><Link href="/report">Read the full market report</Link></p>
        </article>
      ) : null}
    </section>
  );
}

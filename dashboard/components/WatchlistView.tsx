"use client";
import Link from "next/link";
import { useState } from "react";

import { apiDelete } from "../lib/api";
import { pct } from "../lib/market";
import { useApi } from "../lib/useApi";
import type { WatchlistItem, WatchlistResponse } from "../lib/types";
import { Avatar, Help } from "./board";
import { ErrorBox, Loading, RatingBadge } from "./ui";

const sentence = (i: WatchlistItem) =>
  `${i.name} ${i.change} — from ${i.previous_rating} to ${i.rating}.`;

/** The stocks you follow, led by what changed since their last research label. */
export function WatchlistView() {
  const [tick, setTick] = useState(0);
  const res = useApi<WatchlistResponse>("/watchlist", { r: String(tick) });
  const [error, setError] = useState<string | null>(null);
  if (res.state === "loading") return <Loading what="your watchlist" />;
  if (res.state === "error" && res.status === 401) {
    return (
      <section className="wl-page sb fit">
        <div className="sb-card">
          <h3>Log in to see your watchlist</h3>
          <p className="sb-sub">Your watchlist is saved to your account.</p>
          <p><Link href="/login">Log in or create an account</Link></p>
        </div>
      </section>
    );
  }
  if (res.state === "error") return <ErrorBox message={res.message} />;
  const items = res.data.items;
  const changed = items.filter((i) => i.change !== "unchanged");
  const remove = async (i: WatchlistItem) => {
    setError(null);
    try { await apiDelete(`/watchlist/${encodeURIComponent(i.isin)}`); } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    setTick((n) => n + 1);
  };
  return (
    <section className="wl-page sb fit">
      <div className="sb-head">
        <div>
          <h1 className="sb-title">Watchlist</h1>
          <p className="sb-sub">The stocks you follow. We tell you first what changed.</p>
        </div>
      </div>
      {error ? <ErrorBox message={error} /> : null}
      {items.length === 0 ? (
        <div className="sb-card">
          <p>You are not following any stock yet.</p>
          <Help>Open any company and press “Add to watchlist”. It will show up here with its latest view.</Help>
          <p><Link href="/stocks">Browse stocks</Link></p>
        </div>
      ) : (
        <>
          <div className="sb-card" data-testid="wl-changes">
            <h3>What changed</h3>
            {changed.length === 0 ? <p className="sb-sub">No changes in your list since the last update.</p> : (
              <ul className="wl-changes">
                {changed.map((i) => <li key={i.isin} className={i.change === "improved" ? "sb-up" : "sb-down"}>{sentence(i)}</li>)}
              </ul>
            )}
          </div>
          <div className="sb-card">
            <h3>Your stocks</h3>
            <ul className="td-list wl-list">
              {items.map((i) => (
                <li key={i.isin} data-testid="wl-row">
                  <Avatar name={i.name} />
                  <span>
                    <Link href={`/stocks/${encodeURIComponent(i.isin)}`}>{i.name}</Link>
                    <small>{i.sector ?? ""} · <RatingBadge rating={i.rating} /></small>
                  </span>
                  <span className="wl-right">
                    <b>{i.last_close === null ? "—" : i.last_close.toLocaleString("en-IN", { maximumFractionDigits: 2 })}</b>
                    <small className={(i.chg_1d_pct ?? 0) >= 0 ? "sb-up" : "sb-down"}>{pct(i.chg_1d_pct)}</small>
                    <button type="button" className="wl-remove" aria-label={`Remove ${i.name}`} onClick={() => remove(i)}>Remove</button>
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </>
      )}
    </section>
  );
}

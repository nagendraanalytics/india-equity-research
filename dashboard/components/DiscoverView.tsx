"use client";
import Link from "next/link";

import { discoverLists, pct } from "../lib/market";
import { useApi } from "../lib/useApi";
import type { StocksResponse } from "../lib/types";
import { Avatar } from "./board";
import { ErrorBox, Loading, RatingBadge } from "./ui";

/** Ready-made lists to start from. Each name opens the full company page. */
export function DiscoverView() {
  const res = useApi<StocksResponse>("/stocks");
  if (res.state === "loading") return <Loading what="ideas" />;
  if (res.state === "error") return <ErrorBox message={res.message} />;
  const lists = discoverLists(res.data.items);
  return (
    <section className="dc-page sb fit">
      <div className="sb-head">
        <div>
          <h1 className="sb-title">Discover</h1>
          <p className="sb-sub">Not sure where to start? Open any name for the full picture, then add it to your watchlist.</p>
        </div>
      </div>
      <div className="dc-grid">
        {lists.map((l) => (
          <div className="sb-card" key={l.id} data-testid="discover-list">
            <h3>{l.title}</h3>
            <p className="sb-sub">{l.help}</p>
            {l.items.length === 0 ? <p className="sb-sub">Nothing here right now.</p> : (
              <ul className="td-list">
                {l.items.map((s) => (
                  <li key={s.isin}>
                    <Avatar name={s.name} />
                    <span>
                      <Link href={`/stocks/${encodeURIComponent(s.isin)}`}>{s.name}</Link>
                      <small>{s.sector ?? ""} · <RatingBadge rating={s.rating} /></small>
                    </span>
                    <b className={(s.chg_1m_pct ?? 0) >= 0 ? "sb-up" : "sb-down"}>{pct(s.chg_1m_pct)}</b>
                  </li>
                ))}
              </ul>
            )}
          </div>
        ))}
      </div>
    </section>
  );
}

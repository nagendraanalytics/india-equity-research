"use client";
import { useApi } from "../lib/useApi";
import type { CorporateResponse } from "../lib/types";

const words = (t: string) => { const s = t.replace(/_/g, " "); return s.charAt(0).toUpperCase() + s.slice(1); };
const RELATION: Record<string, string> = { parent: "Parent company", subsidiary: "Subsidiary", associate: "Associate" };

/** Foreign parent and group ties, corporate events and listing status for one company. */
export function CorporatePanel({ isin }: { isin: string }) {
  const res = useApi<CorporateResponse>(`/stocks/${encodeURIComponent(isin)}/corporate`);
  if (res.state !== "ok") return null;
  const { status, links, events } = res.data;
  if (status === "active" && links.length === 0 && events.length === 0) return null;
  const parent = links.some((l) => l.relation === "parent");
  return (
    <div className="sb-card corp" data-testid="corporate">
      <h3>Group and corporate actions</h3>
      {status !== "active" ? <p className="corp-closed" data-testid="corp-status">This company is {status}. It is no longer ranked; its history is kept.</p> : null}
      {links.length > 0 ? (
        <ul className="corp-list">
          {links.map((l) => (
            <li key={l.relation + l.related_name} data-testid="corp-link">
              <b>{RELATION[l.relation] ?? words(l.relation)}:</b> {l.related_name}{l.ownership_pct !== null ? ` (${l.ownership_pct}%)` : ""}
              {l.note ? <span className="muted"> · {l.note}</span> : null}
            </li>
          ))}
        </ul>
      ) : null}
      {parent ? <p className="muted">Decisions by the parent, such as royalty rates, stake sales or demergers, can move this stock without any change in its own business.</p> : null}
      {events.length > 0 ? (
        <ul className="corp-list">
          {events.map((e, i) => (
            <li key={i} data-testid="corp-event">
              <b>{words(e.kind)}</b> ({e.status}){e.event_date ? ` · ${e.event_date}` : ""}: {e.title}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

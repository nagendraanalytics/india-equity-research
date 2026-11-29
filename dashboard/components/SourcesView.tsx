"use client";
import { useEffect, useState } from "react";

import { apiGet, apiPost } from "../lib/api";
import type { SourceItem, SourcesResponse } from "../lib/types";
import { Help } from "./board";
import { ErrorBox, Loading } from "./ui";

export const STATUS_TEXT: Record<string, string> = {
  connected: "connected",
  needs_key: "needs key or login",
  waiting_for_file: "waiting for data or a file",
  stale: "connected, data is old",
  error: "error",
  not_checked: "not checked yet",
};

export function SourcesView() {
  const [data, setData] = useState<SourcesResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [seg, setSeg] = useState("");

  const load = () => apiGet<SourcesResponse>("/sources").then(setData, (e) => setError(e instanceof Error ? e.message : String(e)));
  useEffect(() => { void load(); }, []);

  async function test(id: string) {
    setBusy(id);
    setError(null);
    try {
      const one = await apiPost<SourceItem>(`/sources/${encodeURIComponent(id)}/check`);
      setData((d) => d && {
        ...d,
        segments: d.segments.map((s) => {
          const sources = s.sources.map((x) => (x.id === id ? one : x));
          return { ...s, sources, connected: sources.filter((x) => x.status === "connected").length };
        }),
      });
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }

  if (error && !data) return <ErrorBox message={error} />;
  if (!data) return <Loading what="sources" />;
  const attention = data.total - data.connected;
  const current = data.segments.find((x) => x.id === seg) ?? data.segments[0];
  return (
    <section className="src-page">
      <div className="st-head">
        <div>
          <h1>Sources</h1>
          <Help>Where the data comes from. A connected source is delivering data; the others need a key, a login, a file or a fix. Press Test to check one now. Sources are shown for reference and do not change any score.</Help>
        </div>
      </div>
      <p className="note" data-testid="sources-note">{data.note} {data.connected} of {data.total} sources connected.</p>
      {error ? <ErrorBox message={error} /> : null}
      <div className="sg-counts">
        <div className="sg-count rating-accumulate"><b data-testid="src-connected">{data.connected}</b><span>sources connected</span></div>
        <div className="sg-count rating-avoid"><b data-testid="src-attention">{attention}</b><span>need attention</span></div>
        <div className="sg-count"><b>{data.total}</b><span>in total</span></div>
      </div>
      <div className="sb-tabs src-tabs" role="group" aria-label="Source group">
        {data.segments.map((x) => (
          <button key={x.id} type="button" aria-pressed={current?.id === x.id} className={current?.id === x.id ? "on" : ""} onClick={() => setSeg(x.id)}>
            {x.name} {x.connected}/{x.total}
          </button>
        ))}
      </div>
      {current ? (
        <div data-testid="segment" className="st-card">
          <h2>{current.name} <span className="badge">{current.connected} of {current.total} connected</span></h2>
          {current.note ? <p className="note">{current.note}</p> : null}
          <table>
            <thead><tr><th>Source</th><th>Status</th><th>Detail</th><th>Last checked</th><th>Terms</th><th></th></tr></thead>
            <tbody>
              {current.sources.map((s) => (
                <tr key={s.id} data-testid="source-row">
                  <td>{s.name}<div className="muted">{s.refresh_minutes ? `every ${s.refresh_minutes} min while the watcher runs` : "on demand"}</div></td>
                  <td><span className={`badge ${s.status === "connected" ? "" : "badge-stale"}`} data-testid="source-status">{STATUS_TEXT[s.status] ?? s.status}</span></td>
                  <td>{s.detail ?? ""}</td>
                  <td>{s.last_checked_at ? new Date(s.last_checked_at).toLocaleString() : "never"}</td>
                  <td className="note">{s.terms ?? ""}</td>
                  <td><button className="btn" disabled={busy === s.id} onClick={() => test(s.id)}>{busy === s.id ? "Testing…" : "Test"}</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  );
}

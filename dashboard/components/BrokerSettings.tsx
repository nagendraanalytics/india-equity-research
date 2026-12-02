"use client";
import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { apiDelete, apiGet, apiPostJson, apiPutJson } from "../lib/api";
import type { BrokerState } from "../lib/types";

/** Connect your own Zerodha (Kite Connect) app so the Holdings page can show your account, read-only. */
export function BrokerSettings() {
  const [st, setSt] = useState<BrokerState | null>(null);
  const [key, setKey] = useState("");
  const [secret, setSecret] = useState("");
  const [redirect, setRedirect] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try { setSt(await apiGet<BrokerState>("/account/broker")); } catch { setSt(null); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const run = async (fn: () => Promise<BrokerState | unknown>) => {
    setBusy(true); setError(null);
    try {
      const out = await fn();
      if (out && typeof out === "object" && "linked" in out) setSt(out as BrokerState); else await load();
    } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  };

  const save = (e: FormEvent) => { e.preventDefault(); void run(async () => { const s = await apiPutJson<BrokerState>("/account/broker", { api_key: key, api_secret: secret }); setKey(""); setSecret(""); return s; }); };
  const connect = (e: FormEvent) => { e.preventDefault(); void run(async () => { const s = await apiPostJson<BrokerState>("/account/broker/session", { redirect }); setRedirect(""); return s; }); };
  const remove = () => void run(async () => { await apiDelete("/account/broker"); setSt(null); await load(); return null; });

  if (!st) return null;
  return (
    <div className="sb-card lg-form">
      <h3>Zerodha account (read-only)</h3>
      <p className="sb-sub">See your holdings next to our research. This only reads your account: nothing can be placed, changed or cancelled from here. You use your own Kite Connect app, and your secret is stored encrypted.</p>
      {!st.vault_ready ? <p className="note">Connecting Zerodha is not switched on for this server yet.</p> : null}
      {st.vault_ready && !st.linked ? (
        <form onSubmit={save}>
          <label>Kite Connect API key
            <input autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} />
          </label>
          <label>Kite Connect API secret
            <input type="password" autoComplete="off" value={secret} onChange={(e) => setSecret(e.target.value)} />
          </label>
          <button type="submit" className="wl-follow" disabled={busy || !key || !secret}>Save keys</button>
        </form>
      ) : null}
      {st.linked ? (
        <>
          <p>Key ending <b>{st.api_key_hint}</b>. {st.session_active
            ? <span className="sb-up">Logged in until {new Date(st.session_expires ?? "").toLocaleString()}.</span>
            : <span>Not logged in today.</span>}</p>
          {st.session_active ? <p><Link href="/holdings">Open my holdings</Link></p> : (
            <form onSubmit={connect}>
              <ol className="note">
                <li><a href={st.login_url ?? "#"} target="_blank" rel="noreferrer">Log in to Zerodha</a> (opens Zerodha&apos;s own page).</li>
                <li>After logging in you are sent to your app&apos;s redirect address. Copy the whole address from the browser bar.</li>
                <li>Paste it below. Zerodha sessions end every morning, so you repeat this once a day.</li>
              </ol>
              <label>Address you were sent to
                <input autoComplete="off" value={redirect} onChange={(e) => setRedirect(e.target.value)} />
              </label>
              <button type="submit" className="wl-follow" disabled={busy || !redirect}>Finish login</button>
            </form>
          )}
          <button type="button" className="side-link" disabled={busy} onClick={remove}>Remove my Zerodha link</button>
        </>
      ) : null}
      {error ? <p role="alert" className="sb-down">{error}</p> : null}
    </div>
  );
}

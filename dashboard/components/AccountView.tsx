"use client";
import Link from "next/link";
import { useState, type FormEvent } from "react";

import { apiPutJson } from "../lib/api";
import { useApi } from "../lib/useApi";
import type { Me } from "../lib/types";
import { BrokerSettings } from "./BrokerSettings";
import { ErrorBox, Loading } from "./ui";

function Settings({ me }: { me: Me }) {
  const [number, setNumber] = useState(me.whatsapp_number ?? "");
  const [optIn, setOptIn] = useState(me.digest_opt_in);
  const [state, setState] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState<string | null>(null);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setState("saving");
    setError(null);
    try {
      await apiPutJson<Me>("/auth/whatsapp", { number, opt_in: optIn });
      setState("saved");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setState("idle");
    }
  };

  return (
    <form className="sb-card lg-form" onSubmit={save}>
      <h3>Daily WhatsApp summary</h3>
      <p className="sb-sub">Once a day, only when something on your watchlist changed its view. Turn it off any time.</p>
      <label>WhatsApp number
        <input type="tel" autoComplete="tel" placeholder="+91 98450 12345" value={number} onChange={(e) => { setNumber(e.target.value); setState("idle"); }} />
      </label>
      <label className="ac-check">
        <input type="checkbox" checked={optIn} onChange={(e) => { setOptIn(e.target.checked); setState("idle"); }} />
        Send me a daily WhatsApp summary
      </label>
      {error ? <p role="alert" className="sb-down">{error}</p> : null}
      <button type="submit" className="wl-follow" disabled={state === "saving"}>Save</button>
      {state === "saved" ? <p className="sb-up">Saved</p> : null}
    </form>
  );
}

function EmailSettings({ me }: { me: Me }) {
  const [on, setOn] = useState(me.email_digest_opt_in);
  const [state, setState] = useState<"idle" | "saving">("idle");
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  const change = async (next: boolean) => {
    setOn(next);
    setState("saving");
    setError(null);
    setNote(null);
    try {
      const saved = await apiPutJson<Me>("/auth/email-digest", { opt_in: next });
      setOn(saved.email_digest_opt_in);
      setNote(saved.email_digest_opt_in ? "Email summaries are on" : "Email summaries are off");
    } catch (err) {
      setOn(!next);
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setState("idle");
    }
  };

  return (
    <div className="sb-card lg-form">
      <h3>Email summary</h3>
      <p className="sb-sub">A short summary of your watchlist every morning and evening, sent to {me.email}. Turn it off any time.</p>
      <label className="ac-check">
        <input type="checkbox" checked={on} disabled={state === "saving"} onChange={(e) => change(e.target.checked)} />
        Send me a morning and evening email summary
      </label>
      {error ? <p role="alert" className="sb-down">{error}</p> : null}
      {note ? <p className="sb-up">{note}</p> : null}
    </div>
  );
}

export function AccountView() {
  const res = useApi<Me>("/auth/me");
  if (res.state === "loading") return <Loading what="your account" />;
  if (res.state === "error" && res.status === 401) {
    return (
      <section className="lg-page sb fit">
        <div className="sb-card">
          <h3>Log in to see your account</h3>
          <p><Link href="/login">Log in or create an account</Link></p>
        </div>
      </section>
    );
  }
  if (res.state === "error") return <ErrorBox message={res.message} />;
  return (
    <section className="lg-page sb fit">
      <div className="sb-head">
        <div>
          <h1 className="sb-title">Account</h1>
          <p className="sb-sub">Signed in as <b>{res.data.email}</b></p>
        </div>
      </div>
      <Settings me={res.data} />
      <EmailSettings me={res.data} />
      <BrokerSettings />
    </section>
  );
}

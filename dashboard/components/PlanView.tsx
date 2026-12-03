"use client";
import Link from "next/link";
import { useState } from "react";

import { useApi } from "../lib/useApi";
import type { PlanResponse } from "../lib/types";
import { ErrorBox, Loading } from "./ui";

const rupees = (v: number) => "₹" + Math.round(v).toLocaleString("en-IN");

/** A starting shortlist and split for a sum of money. A proposal to check, never an instruction. */
export function PlanView() {
  const [amount, setAmount] = useState("50000");
  const [perSector, setPerSector] = useState("2");
  const [applied, setApplied] = useState({ amount: "50000", per: "2" });
  const res = useApi<PlanResponse>("/plan", { amount: applied.amount, per_sector: applied.per });
  return (
    <section className="sb fit pl-page">
      <div className="sb-head"><div>
        <h1 className="sb-title">My plan</h1>
        <p className="sb-sub">A starting shortlist and split for your money, from the research views. You decide; check each company before acting.</p>
      </div></div>
      <form className="sb-card pl-form" onSubmit={(e) => { e.preventDefault(); setApplied({ amount, per: perSector }); }}>
        <label>Amount (₹)<input type="number" inputMode="numeric" min={5000} step={1000} value={amount} onChange={(e) => setAmount(e.target.value)} /></label>
        <label>Companies per sector<select value={perSector} onChange={(e) => setPerSector(e.target.value)}>
          {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((n) => <option key={n} value={n}>{n}</option>)}</select></label>
        <button type="submit">Update plan</button>
      </form>
      {res.state === "loading" ? <Loading what="your plan" /> : null}
      {res.state === "error" ? <ErrorBox message={res.message} /> : null}
      {res.state === "ok" ? <PlanBody p={res.data} /> : null}
    </section>
  );
}

const WEEK_LABEL = { ready: "Ready to add", in_parts: "Add in parts", wait: "Wait" } as const;

function PlanBody({ p }: { p: PlanResponse }) {
  return (
    <>
      <div className="sb-card" data-testid="plan-summary">
        <h2>Where the money goes</h2>
        <ul className="co-kv">
          <li><span>Total</span><b>{rupees(p.amount)}</b></li>
          <li><span>Put into shares</span><b>{rupees(p.invested)}</b></li>
          <li data-testid="plan-cash"><span>Kept as cash</span><b>{rupees(p.cash_left)}</b></li>
        </ul>
        <p className="muted">Whole shares only, so a little extra stays as cash. Brokerage and taxes are not included.</p>
      </div>
      {p.notes.map((n, i) => <p className="note" key={i}>{n}</p>)}
      {p.picks.length > 0 ? (
        <div className="sb-card">
          <h2>The shortlist</h2>
          <ul className="pl-list">
            {p.picks.map((k) => (
              <li key={k.isin} data-testid="plan-pick">
                <div className="pl-top">
                  <Link href={`/stocks/${encodeURIComponent(k.isin)}`}>{k.name}</Link>
                  <b>{rupees(k.amount)}</b>
                </div>
                <div className="muted">{k.sector} · {k.shares} shares at {rupees(k.price)} · {k.weight_pct}% of the total · long-term score {Math.round(k.long_term_score)} ({k.confidence} confidence)</div>
                {k.cautions.map((c, i) => <div className="pl-caution" key={i}>{c}</div>)}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {p.check ? (
        <div className="sb-card">
          <h2>Plan health check <b data-testid="check-status" className={p.check.status === "pass" ? "chk-pass" : "chk-caution"}>{p.check.status === "pass" ? "Pass" : "Caution"}</b></h2>
          <p className="muted">A read of the mix, not a block. You decide what to do with it.</p>
          <ul className="pl-list">
            {p.check.items.map((i) => (
              <li key={i.id} data-testid="check-row">
                <div className="pl-top"><span>{i.text}</span><b className={i.ok ? "chk-pass" : "chk-caution"}>{i.ok ? "Pass" : "Caution"}</b></div>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {p.week && p.week.length > 0 ? (
        <div className="sb-card">
          <h2>This week</h2>
          <p className="muted">What each pick&apos;s price has been doing. A description, not a forecast.</p>
          <ul className="pl-list">
            {p.week.map((w) => (
              <li key={w.isin} data-testid="week-row">
                <div className="pl-top"><span>{w.name}</span><b>{WEEK_LABEL[w.status]}</b></div>
                <div className="muted">{w.text}</div>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      <div className="sb-card">
        <h2>By sector</h2>
        <ul className="pl-list">
          {p.sectors.map((s) => (
            <li key={s.sector}>
              <div className="pl-top"><span>{s.sector}</span><b>{s.picked} of {s.candidates} passing</b></div>
              {s.note ? <div className="muted">{s.note}</div> : null}
            </li>
          ))}
        </ul>
      </div>
      <div className="sb-card">
        <h2>How this was chosen</h2>
        <ul>{p.filters.map((f, i) => <li key={i}>{f}</li>)}</ul>
        <p className="muted">The rules are placeholders until reviewed, and the data covers one market period. Putting the money in over several weeks is safer than all at once.</p>
        <p className="muted">{p.label}</p>
      </div>
    </>
  );
}

"use client";
import { useState } from "react";
import Link from "next/link";

import { companyNarrative } from "../lib/briefing";
import { companyProfile, drillDown, marketReport, stocksCsv } from "../lib/report";
import { useApi } from "../lib/useApi";
import type { HistoryResponse, StockDetail, StockItem, StocksResponse } from "../lib/types";
import { Empty, ErrorBox, Loading } from "./ui";

function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

/** Loaded only when a company is opened: the stored detail (strengths, risks, red flags) and score history. */
function CompanyDeep({ s }: { s: StockItem }) {
  const id = encodeURIComponent(s.isin);
  const det = useApi<StockDetail>(`/stocks/${id}`);
  const hist = useApi<HistoryResponse>(`/stocks/${id}/history`);
  if (det.state === "loading") return <Loading what="company detail" />;
  if (det.state === "error") return <ErrorBox message={det.message} />;
  return <>{companyNarrative(det.data, hist.state === "ok" ? hist.data.items : []).map((p, i) => <p key={i}>{p}</p>)}</>;
}

function CompanyRow({ s, all }: { s: StockItem; all: StockItem[] }) {
  const [open, setOpen] = useState(false);
  return (
    <details className="rp-co" onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}>
      <summary>{s.name}<span>{s.price_long_score === null ? "no score" : `score ${Math.round(s.price_long_score)}`}{s.rating ? ` · ${s.rating}` : " · price only"}</span></summary>
      {open ? (
        <div className="rp-co-body">
          {companyProfile(s, all).map((p, i) => <p key={i}>{p}</p>)}
          <CompanyDeep s={s} />
          <p><Link href={`/stocks/${encodeURIComponent(s.isin)}`}>Open the full company page</Link></p>
        </div>
      ) : null}
    </details>
  );
}

/** The full written market report: every company, size group and sector, with what stands out. */
export function ReportView() {
  const res = useApi<StocksResponse>("/stocks");
  if (res.state === "loading") return <Loading what="the market report" />;
  if (res.state === "error") return <ErrorBox message={res.message} />;
  const items = res.data.items;
  const sections = marketReport(items);
  return (
    <section className="rp-page sb">
      <div className="sb-head">
        <div>
          <h1 className="sb-title">Market report</h1>
          <p className="sb-sub">All {items.length} tracked companies, by size and sector, with what stands out.</p>
        </div>
        <button type="button" className="sb-btn" onClick={() => download("market-data.csv", stocksCsv(items))}>Download data (CSV)</button>
      </div>
      {sections.length === 0 ? (
        <Empty>No company has a price score yet. The report fills in after the nightly price scoring.</Empty>
      ) : sections.map((s) => (
        <article className="sb-card rp-section" key={s.id} data-testid={`report-${s.id}`}>
          <h2>{s.title}</h2>
          {s.paragraphs.map((p, i) => <p key={i}>{p}</p>)}
          {s.table ? (
            <div className="rp-scroll">
              <table className="rp-table">
                <thead><tr>{s.table.head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
                <tbody>{s.table.rows.map((r) => <tr key={r[0]}>{r.map((c, i) => <td key={i}>{c}</td>)}</tr>)}</tbody>
              </table>
            </div>
          ) : null}
        </article>
      ))}
      {sections.length > 0 ? (
        <article className="sb-card rp-section" data-testid="report-companies">
          <h2>Company by company</h2>
          <p>Open a size group, then a sector, then a company for its summary. The summary covers price and score today, how it compares with its sector and the market, and the strengths, risks and red flags on record.</p>
          {drillDown(items).map((g) => (
            <details className="rp-size" key={g.size}>
              <summary>{g.size}<span>{g.sectors.reduce((n, x) => n + x.companies.length, 0)} companies</span></summary>
              {g.sectors.map((sec) => (
                <details className="rp-sector" key={sec.name}>
                  <summary>{sec.name}<span>{sec.companies.length} · {sec.avg === null ? "no average" : `average ${sec.avg.toFixed(1)}`}</span></summary>
                  {sec.companies.map((c) => <CompanyRow key={c.isin} s={c} all={items} />)}
                </details>
              ))}
            </details>
          ))}
        </article>
      ) : null}
    </section>
  );
}

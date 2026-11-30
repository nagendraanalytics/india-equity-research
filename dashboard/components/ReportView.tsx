"use client";
import { marketReport, stocksCsv } from "../lib/report";
import { useApi } from "../lib/useApi";
import type { StocksResponse } from "../lib/types";
import { Empty, ErrorBox, Loading } from "./ui";

function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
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
    </section>
  );
}

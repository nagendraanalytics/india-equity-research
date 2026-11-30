"use client";
import { useApi } from "../lib/useApi";
import type { DriversResponse } from "../lib/types";

const words = (m: string) => { const t = m.replace(/_/g, " "); return t.charAt(0).toUpperCase() + t.slice(1); };
const signed = (v: number) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}`;
const num = (v: number) => (Math.abs(v) >= 100 ? v.toFixed(0) : String(Math.round(v * 100) / 100));

/** Why the score is where it is: each indicator, how far it is from its benchmark and what it adds or takes away. */
export function DriversPanel({ isin }: { isin: string }) {
  const res = useApi<DriversResponse>(`/stocks/${encodeURIComponent(isin)}/drivers`);
  if (res.state !== "ok") return null;
  const d = res.data;
  const ch = d.changes;
  if (d.drivers.length === 0 && d.missing.length === 0 && !ch) return null;
  const moved = ch ? [ch.long_delta !== null && `long-term ${signed(ch.long_delta)}`, ch.short_delta !== null && `short-term ${signed(ch.short_delta)}`].filter(Boolean) : [];
  return (
    <div className="sb-card drv" data-testid="drivers">
      <h3>What moves this score</h3>
      <p className="muted">Each indicator is compared with a benchmark. Points show how much it lifts (+) or pulls down (−) the score for its time horizon. Benchmarks are placeholders until reviewed.</p>
      {ch ? (
        <p data-testid="drivers-changes">
          Since {ch.previous_run_date}: {moved.length ? moved.join(", ") : "no change in the scores"}.
          {ch.sub_scores.length ? ` Biggest moves: ${ch.sub_scores.slice(0, 3).map((x) => `${x.name.replace(/_/g, " ")} ${Math.round(x.previous)} to ${Math.round(x.current)}`).join("; ")}.` : ""}
        </p>
      ) : null}
      {d.drivers.length > 0 ? (
        <table>
          <thead><tr><th>Indicator</th><th>Horizon</th><th>Value</th><th>Benchmark</th><th>Effect (points)</th></tr></thead>
          <tbody>
            {[...d.drivers].sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect)).map((x) => (
              <tr key={x.metric} data-testid="driver-row" className={x.effect >= 0 ? "drv-up" : "drv-down"}>
                <td>{words(x.metric)}<div className="muted">{words(x.sub_score)}</div></td>
                <td>{x.horizon === "long" ? "Long-term" : "Short-term"}</td>
                <td className="num">{num(x.value)}</td>
                <td className="num">{num(x.benchmark)}<div className="muted">{x.benchmark_source}</div></td>
                <td className="num"><b>{signed(x.effect)}</b></td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : <p className="muted">No indicator could be scored yet.</p>}
      {d.missing.length > 0 ? (
        <p className="muted" data-testid="drivers-missing">Not scored yet (no data): {d.missing.map((m) => words(m.metric)).join(", ")}.</p>
      ) : null}
    </div>
  );
}

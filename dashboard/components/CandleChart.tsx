import { fullNum, niceTicks, shortNum, spreadIndices } from "../lib/axis";
import type { Candle } from "../lib/types";

const W = 720, H = 240, L = 46, R = 12, T = 10, B = 22;

/** Daily candlesticks: a body from open to close (green if it closed higher, red if lower) and a thin wick from low to high. */
export function CandleChart({ candles }: { candles: Candle[] }) {
  if (candles.length === 0) return <p className="empty">No daily prices to draw yet.</p>;
  const n = candles.length;
  let lo = Math.min(...candles.map((c) => c.low)), hi = Math.max(...candles.map((c) => c.high));
  if (!(hi > lo)) { lo -= 1; hi += 1; }
  const pad = (hi - lo) * 0.04; lo -= pad; hi += pad;
  const y = (v: number) => T + (H - T - B) - ((v - lo) / (hi - lo)) * (H - T - B);
  const slot = (W - L - R) / n;
  const x = (i: number) => L + slot * (i + 0.5);
  const bw = Math.max(2, Math.min(18, slot * 0.6));
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Daily candles" className="candles">
      <rect x={L} y={T} width={W - L - R} height={H - T - B} className="c-plot" />
      {niceTicks(lo, hi, 5).map((t) => (
        <g key={t}>
          <line x1={L} x2={W - R} y1={y(t)} y2={y(t)} className="c-grid" strokeDasharray="2 4" strokeOpacity={0.6} />
          <text data-testid="y-tick" x={L - 4} y={y(t) + 3} textAnchor="end" fontSize="9" className="c-dim">{shortNum(t)}</text>
        </g>
      ))}
      {candles.map((c, i) => {
        const up = c.close >= c.open;
        const colour = up ? "var(--accent)" : "var(--warn)";
        const top = y(Math.max(c.open, c.close)), bottom = y(Math.min(c.open, c.close));
        const change = c.open ? ((c.close - c.open) / c.open) * 100 : 0;
        const tip = `${c.day}\nOpen ${fullNum(c.open)}  High ${fullNum(c.high)}\nLow ${fullNum(c.low)}  Close ${fullNum(c.close)}\n`
          + `Day change ${change >= 0 ? "+" : ""}${change.toFixed(2)}%${c.volume != null ? `\nVolume ${fullNum(c.volume)}` : ""}`;
        return (
          <g key={c.day} data-candle={up ? "up" : "down"} aria-label={`${c.day} ${up ? "up" : "down"}`}>
            <title>{tip}</title>
            <rect x={x(i) - slot / 2} y={T} width={slot} height={H - T - B} fill="transparent" />
            <line x1={x(i)} x2={x(i)} y1={y(c.high)} y2={y(c.low)} stroke={colour} strokeWidth={1.2} />
            <rect x={x(i) - bw / 2} y={top} width={bw} height={Math.max(1.5, bottom - top)} fill={colour} fillOpacity={up ? 0.85 : 0.85} />
          </g>
        );
      })}
      {spreadIndices(n, 5).map((i, k, arr) => (
        <text key={i} data-testid="x-tick" x={x(i)} y={H - 6} fontSize="9" className="c-dim"
              textAnchor={k === 0 ? "start" : k === arr.length - 1 ? "end" : "middle"}>{candles[i].day.slice(5)}</text>
      ))}
    </svg>
  );
}

import type { ForecastDay } from "../lib/types";

export const FAN_DAYS = 20;

/** The same maths as the server: no drift, size set by the daily move, widening with the square root of the days. */
export function fanFrom(last: number, dailyMovePct: number, days = FAN_DAYS): ForecastDay[] {
  const sigma = dailyMovePct / 100;
  return Array.from({ length: days }, (_, k) => {
    const d = k + 1, s = sigma * Math.sqrt(d);
    return { day: d, low_68: last * Math.exp(-s), high_68: last * Math.exp(s), low_95: last * Math.exp(-2 * s), high_95: last * Math.exp(2 * s) };
  });
}

type Props = { history: number[]; fan: ForecastDay[]; width?: number; height?: number; axes?: boolean; label: string };

/** Recent price as a glowing line, then the typical range as two widening bands to the right of "today". */
export function ConeChart({ history, fan, width = 320, height = 120, axes = false, label }: Props) {
  if (history.length < 2 || fan.length === 0) return null;
  const padL = axes ? 46 : 4, padR = 6, padT = 6, padB = axes ? 18 : 4;
  const n = history.length, total = n + fan.length;
  const lo = Math.min(...history, ...fan.map((f) => f.low_95)), hi = Math.max(...history, ...fan.map((f) => f.high_95));
  const span = hi - lo || 1;
  const x = (i: number) => padL + (i / (total - 1)) * (width - padL - padR);
  const y = (v: number) => padT + (1 - (v - lo) / span) * (height - padT - padB);
  const last = history[n - 1];
  const line = history.map((v, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const band = (up: (f: ForecastDay) => number, down: (f: ForecastDay) => number) => {
    const top = fan.map((f, k) => `L${x(n + k).toFixed(1)},${y(up(f)).toFixed(1)}`).join(" ");
    const bottom = [...fan].reverse().map((f, k) => `L${x(n + fan.length - 1 - k).toFixed(1)},${y(down(f)).toFixed(1)}`).join(" ");
    return `M${x(n - 1).toFixed(1)},${y(last).toFixed(1)} ${top} ${bottom} Z`;
  };
  const ticks = axes ? [hi, (hi + lo) / 2, lo] : [];
  return (
    <svg className="fc-cone" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label} preserveAspectRatio="none">
      {ticks.map((t, i) => (
        <g key={i}>
          <line x1={padL} x2={width - padR} y1={y(t)} y2={y(t)} className="fc-grid" />
          <text x={padL - 5} y={y(t) + 3} textAnchor="end" className="fc-axis">{t.toLocaleString("en-IN", { maximumFractionDigits: 0 })}</text>
        </g>
      ))}
      <line x1={x(n - 1)} x2={x(n - 1)} y1={padT} y2={height - padB} className="fc-today" />
      <path d={band((f) => f.high_95, (f) => f.low_95)} className="fc-band95" />
      <path d={band((f) => f.high_68, (f) => f.low_68)} className="fc-band68" />
      <path d={line} className="fc-line" fill="none" />
      <circle cx={x(n - 1)} cy={y(last)} r={3} className="fc-dot" />
      {axes ? (
        <>
          <text x={padL} y={height - 4} className="fc-axis">60 days ago</text>
          <text x={x(n - 1)} y={height - 4} textAnchor="middle" className="fc-axis">today</text>
          <text x={width - padR} y={height - 4} textAnchor="end" className="fc-axis">+20 days</text>
        </>
      ) : null}
    </svg>
  );
}

/** A circular gauge for a 0-100 score. */
export function ScoreRing({ value, label }: { value: number | null; label: string }) {
  const r = 20, c = 2 * Math.PI * r;
  const v = value === null ? 0 : Math.max(0, Math.min(100, value));
  const tone = value === null ? "none" : value >= 70 ? "hi" : value >= 50 ? "mid" : "lo";
  return (
    <svg className={`fc-ring fc-ring-${tone}`} viewBox="0 0 52 52" role="img" aria-label={`${label}: ${value === null ? "not scored" : Math.round(value)} out of 100`}>
      <circle cx="26" cy="26" r={r} className="fc-ring-track" />
      <circle cx="26" cy="26" r={r} className="fc-ring-arc" strokeDasharray={`${(v / 100) * c} ${c}`} transform="rotate(-90 26 26)" />
      <text x="26" y="30" textAnchor="middle" className="fc-ring-text">{value === null ? "–" : Math.round(value)}</text>
    </svg>
  );
}

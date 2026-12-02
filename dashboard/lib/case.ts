import type { Driver } from "./types";

import { metricName as words } from "./names";
const num = (v: number) => (Math.abs(v) >= 100 ? v.toFixed(0) : String(Math.round(v * 100) / 100));
const pts = (v: number) => `${v >= 0 ? "+" : "-"}${Math.abs(v).toFixed(1)} points`;

export interface CaseInput {
  name: string; rating: string | null; confidence: string | null; long: number | null; short: number | null;
  drivers: Driver[]; trend: string | null; ranUp?: { oneYear: number | null; nearHigh: boolean };
}

const phrase = (x: Driver) => `${words(x.metric)} ${num(x.value)} against a benchmark of ${num(x.benchmark)} (${pts(x.effect)})`;

/** The case for the current view in a few plain sentences, built only from the stored scores and drivers. */
export function caseSummary(c: CaseInput): string[] {
  const score = (v: number | null) => (v === null ? "not scored" : `${Math.round(v)} out of 100`);
  const head = c.rating
    ? `${c.name}: our view is "${c.rating}"${c.confidence ? ` with ${c.confidence} confidence` : ""}. Long-term score ${score(c.long)}, short-term score ${score(c.short)}.`
    : `${c.name} is not rated yet. Long-term score ${score(c.long)}, short-term score ${score(c.short)}.`;
  const up = c.drivers.filter((x) => x.effect > 0).sort((a, b) => b.effect - a.effect).slice(0, 3);
  const down = c.drivers.filter((x) => x.effect < 0).sort((a, b) => a.effect - b.effect).slice(0, 3);
  const out = [head,
    up.length ? `What supports it: ${up.map(phrase).join("; ")}.` : "What supports it: no indicator is adding to the score yet.",
    down.length ? `What counts against it: ${down.map(phrase).join("; ")}.` : "What counts against it: no indicator is pulling the score down."];
  if (c.trend) out.push(`Price: ${c.trend}`);
  if (c.ranUp && c.ranUp.nearHigh && c.ranUp.oneYear !== null && c.ranUp.oneYear >= 50) {
    out.push(`Caution: the price has already risen ${Math.round(c.ranUp.oneYear)}% in a year and sits near its 52-week high. A high score is not a reason to buy now.`);
  }
  return out;
}

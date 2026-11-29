export type VerdictTone = "good" | "neutral" | "warn" | "bad" | "none";
export interface Verdict { tone: VerdictTone; headline: string; detail: string }

const BY_STANCE: Record<string, Verdict> = {
  accumulate: { tone: "good", headline: "Looks favourable", detail: "Business and price signals mostly point the right way." },
  hold: { tone: "neutral", headline: "Neutral, keep watching", detail: "Signals are mixed. Nothing stands out either way." },
  reduce: { tone: "warn", headline: "Looks weak", detail: "More signals point the wrong way than the right way." },
  avoid: { tone: "bad", headline: "Looks poor", detail: "Most signals point the wrong way." },
};
const NONE: Verdict = { tone: "none", headline: "Not enough evidence yet", detail: "There is not enough checked data to give a view." };

/** A plain-English reading of a research stance. `provisional` means it is only a lean taken from a score. */
export function verdictOf(stance: string | null, provisional: boolean): Verdict {
  const v = stance ? BY_STANCE[stance] : undefined;
  if (!v) return NONE;
  if (!provisional) return v;
  return { tone: v.tone, headline: `Leans ${v.headline.split(",")[0].replace(/^Looks /, "").toLowerCase()}`, detail: `Not yet rated. ${v.detail}` };
}

export function confidenceWords(c: string | null): string {
  if (c === "high") return "High confidence: the data behind this is strong and recent.";
  if (c === "medium") return "Medium confidence: some data is missing or older.";
  if (c === "low") return "Low confidence: treat this as a rough guide only.";
  return "Confidence not recorded.";
}

/** First n readable lines from a list of strings or {text|reason|claim|summary} objects. */
export function firstItems(v: unknown, n: number): string[] {
  if (!Array.isArray(v)) return [];
  const out: string[] = [];
  for (const x of v) {
    let t = "";
    if (typeof x === "string") t = x;
    else if (x && typeof x === "object") {
      const o = x as Record<string, unknown>;
      const k = ["text", "reason", "claim", "summary"].find((key) => typeof o[key] === "string");
      t = k ? (o[k] as string) : "";
    }
    if (t.trim()) out.push(t.trim());
    if (out.length === n) break;
  }
  return out;
}

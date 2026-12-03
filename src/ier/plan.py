"""A starting allocation for a sum of money, built only from the stored research views.

Human decides: this proposes a shortlist and a split, it never places anything. Pure function: the API
gathers the candidate facts, this decides. Rules are PLACEHOLDERS, uncalibrated.
"""
from __future__ import annotations

import math

LABEL = "research shortlist — not an order or investment advice"
MAX_PLEDGING = 5.0        # percent of promoter holding pledged; above this a company is left out
RAN_UP_PCT = 50.0         # one-year gain at or above this, near the 52-week high, is a caution
RAN_UP_WEIGHT = 0.5       # such a company gets half the normal share of the money
OK_CONFIDENCE = ("high", "medium")
MAX_SECTOR_PCT = 50.0     # a sector above this share of the invested money is flagged
PRICE_BLEND = 0.3         # share of the ranking taken by the price-trend score, when there is one
WEAK_TREND = 40.0         # a price-trend score below this is shown as a caution


def _clean(c: dict) -> bool:
    return (c.get("rating") == "accumulate" and c.get("confidence") in OK_CONFIDENCE and not c.get("red_flags")
            and not c.get("stale") and c.get("price") and c["price"] > 0 and c.get("long_score") is not None
            and (c.get("pledging") is None or c["pledging"] <= MAX_PLEDGING))


def _rank_score(c: dict) -> float:
    p = c.get("price_long")
    return c["long_score"] if p is None else (1 - PRICE_BLEND) * c["long_score"] + PRICE_BLEND * p


def _ran_up(c: dict) -> bool:
    r = c.get("return_1y")
    return bool(c.get("near_high") and r is not None and r >= RAN_UP_PCT)


def _cautions(c: dict) -> list[str]:
    out = []
    if c.get("pledging") is None:
        out.append("Promoter pledging was not checked for this company.")
    if _ran_up(c):
        out.append(f"The price has already risen {round(c['return_1y'])}% in a year and sits near its 52-week high, "
                   "so it gets a smaller share; consider adding in parts.")
    if c.get("price_long") is not None and c["price_long"] < WEAK_TREND:
        out.append("The recent price trend is weak, even though the company scores well.")
    if c.get("confidence") == "medium":
        out.append("Medium confidence: some data is missing or older.")
    return out


def week_status(c: dict) -> tuple[str, str]:
    """A plain-words timing read for a pick: what the price has been doing, not a forecast."""
    if _ran_up(c):
        return "in_parts", "The price has run up and sits near its 52-week high. If you add, consider doing it in parts over the coming weeks."
    if c.get("price_long") is not None and c["price_long"] < WEAK_TREND:
        return "wait", "The price trend is weak right now. You may want to wait for it to steady before adding."
    return "ready", "Company score and price trend both look fine this week. Add on your own schedule."


def health_check(picks: list[dict], by_isin: dict[str, dict], invested: float, n_sectors: int) -> dict:
    """A plain pass / caution read of the finished plan. It only describes the mix; it never blocks anything."""
    items: list[dict] = []
    if not picks:
        items.append({"id": "has_picks", "ok": False, "text": "No company passes the filters, so nothing is placed."})
        return {"status": "caution", "items": items}
    items.append({"id": "has_picks", "ok": True, "text": f"{len(picks)} companies in the plan."})
    held: dict[str, float] = {}
    for p in picks:
        held[p["sector"]] = held.get(p["sector"], 0.0) + p["amount"]
    top, top_amt = max(held.items(), key=lambda kv: kv[1])
    share = round(top_amt / invested * 100) if invested else 0
    spread_ok = n_sectors <= 1 or share <= MAX_SECTOR_PCT
    items.append({"id": "sector_spread", "ok": spread_ok,
                  "text": (f"No sector takes more than {MAX_SECTOR_PCT:g}% of the money." if spread_ok
                           else f"{top} takes {share}% of the money, more than {MAX_SECTOR_PCT:g}% in one sector.")})
    medium = sum(1 for p in picks if p["confidence"] == "medium")
    ev_ok = medium * 2 <= len(picks)
    items.append({"id": "evidence", "ok": ev_ok,
                  "text": ("Most picks rest on high-confidence data." if ev_ok
                           else f"{medium} of {len(picks)} picks have only medium-confidence data.")})
    ran = sum(1 for p in picks if _ran_up(by_isin[p["isin"]]))
    ru_ok = ran * 3 <= len(picks)
    items.append({"id": "run_ups", "ok": ru_ok,
                  "text": ("Few picks have already run up near their 52-week high." if ru_ok
                           else f"{ran} of {len(picks)} picks have already run up near their 52-week high.")})
    return {"status": "pass" if all(i["ok"] for i in items) else "caution", "items": items}


def build_plan(cands: list[dict], amount: float, per_sector: int = 2, cash_pct: float = 10.0,
               sectors: list[str] | None = None) -> dict:
    cash_reserved = round(amount * cash_pct / 100.0, 2)
    investable = round(amount - cash_reserved, 2)
    notes: list[str] = []
    by_sector: dict[str, list[dict]] = {}
    for c in cands:
        if _clean(c) and c.get("sector"):
            by_sector.setdefault(c["sector"], []).append(c)
    names = list(sectors) if sectors else sorted(by_sector)
    chosen: list[dict] = []
    sector_rows = []
    for sec in names:
        pool = sorted(by_sector.get(sec, []), key=lambda c: (_ran_up(c), -_rank_score(c), c["isin"]))
        take = pool[:per_sector]
        chosen.extend(take)
        note = ""
        if not pool:
            note = "No company here passes the filters right now, so nothing is put in this sector."
        elif len(take) < per_sector:
            note = f"Only {len(take)} company passes the filters here; no one was added just to fill the slot."
        sector_rows.append({"sector": sec, "candidates": len(pool), "picked": len(take), "note": note})

    def split(group: list[dict]) -> dict[str, float]:
        w = {c["isin"]: (RAN_UP_WEIGHT if _ran_up(c) else 1.0) for c in group}
        tot = sum(w.values())
        return {k: investable * v / tot for k, v in w.items()} if tot else {}

    alloc = split(chosen)
    dropped = [c for c in chosen if alloc[c["isin"]] < c["price"]]
    for c in dropped:
        notes.append(f"{c['name']} costs more than its share of the money ({c['price']:.0f} a share), so it was left out.")
    chosen = [c for c in chosen if c not in dropped]
    alloc = split(chosen)
    picks = []
    for c in chosen:
        shares = int(math.floor(alloc[c["isin"]] / c["price"]))
        if shares < 1:
            continue
        amt = round(shares * c["price"], 2)
        picks.append({
            "isin": c["isin"], "name": c["name"], "sector": c["sector"], "price": c["price"], "shares": shares,
            "amount": amt, "weight_pct": 0.0, "long_term_score": c["long_score"], "confidence": c["confidence"],
            "reasons": list(c.get("reasons") or []), "cautions": _cautions(c)})
    by_isin = {c["isin"]: c for c in chosen}
    week = []
    for p in picks:
        status, text = week_status(by_isin[p["isin"]])
        week.append({"isin": p["isin"], "name": p["name"], "status": status, "text": text})
    invested = round(sum(p["amount"] for p in picks), 2)
    for p in picks:
        p["weight_pct"] = round(p["amount"] / amount * 100, 1) if amount else 0.0
    held: dict[str, float] = {}
    for p in picks:
        held[p["sector"]] = held.get(p["sector"], 0.0) + p["amount"]
    if len(held) == 1 and len(names) > 1:
        notes.append(f"The whole plan is all in one sector ({next(iter(held))}); no company in the other sectors "
                     "passes the filters right now.")
    elif invested:
        for sec, amt in sorted(held.items()):
            if amt / invested * 100 > MAX_SECTOR_PCT:
                notes.append(f"{sec} takes {round(amt / invested * 100)}% of the money; "
                             "consider whether you want that much in one sector.")
    if not picks:
        notes.append("No company passes the filters (accumulate rating, medium or high confidence, no red flags, "
                     "pledging at most 5%, recent data), so the whole sum stays in cash.")
    return {"label": LABEL, "amount": round(amount, 2), "cash_reserved": cash_reserved, "investable": investable,
            "invested": invested, "cash_left": round(amount - invested, 2), "picks": picks,
            "sectors": sector_rows, "notes": notes, "week": week,
            "check": health_check(picks, by_isin, invested, len(names)),
            "filters": [f"Rating is accumulate with {' or '.join(OK_CONFIDENCE)} confidence",
                        "No red flags and data not stale", f"Promoter pledging at most {MAX_PLEDGING:g}% (or unknown, flagged)",
                        f"Ranked by company score ({round((1 - PRICE_BLEND) * 100)}%) and price-trend score ({round(PRICE_BLEND * 100)}%)",
                        f"Prices up {RAN_UP_PCT:g}% or more in a year near a 52-week high get half a share"]}

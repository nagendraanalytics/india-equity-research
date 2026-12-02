"""Re-score stored scorecards from the facts as they are now, without any model call.

A company re-run needs LLM tokens (to re-read filings and re-write claims). When only the numbers
changed (e.g. corrected period dates), the scores and signals can be recomputed from stored facts.
The written claims (benefits, risks, confidence) are left exactly as they were.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ier.agents.technicals import extract_technicals
from ier.algos.blend import blend_scores
from ier.db.models import Instrument, Scorecard
from ier.graph.company import rules_path_for
from ier.rules.engine import evaluate
from ier.signals.compute import signal_hook


def rescore_all(session: Session, local_dir: str | None = None) -> int:
    """Refresh the newest scorecard of every company and recompute its signal. Returns the count.

    With `local_dir` (the price-file folder) each company's price indicators are re-read first, so a
    newly added indicator is available to the rules. That step is plain arithmetic, no model call."""
    latest: dict[int, Scorecard] = {}
    cards = session.scalars(select(Scorecard).order_by(Scorecard.run_date, Scorecard.id))
    for card in cards:
        latest[card.instrument_id] = card
    for iid, card in latest.items():
        if local_dir:
            inst = session.get(Instrument, iid)
            extract_technicals(session, iid, inst.isin, local_dir)
        rr = evaluate(iid, rules_path_for(session, iid), session)
        weight = card.algo_weight or 0.0
        card.rules_long_score = rr.long_term
        card.rules_short_score = rr.short_term
        card.long_term_score = blend_scores(rr.long_term, card.algo_long_score, weight)
        card.short_term_score = blend_scores(rr.short_term, card.algo_short_score, weight)
        card.sub_scores = rr.sub_scores
        card.red_flags = rr.red_flags
        card.rules_version = rr.rules_version
        session.flush()
        signal_hook(session, iid, card.id)
    return len(latest)

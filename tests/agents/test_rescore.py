from datetime import date

from ier import rescore
from ier.db.models import Instrument, Scorecard, Signal
from ier.rules.engine import RuleResult


def _card(session, run_date, long=89.0, short=82.0):
    inst = Instrument(isin="INE068V01023", name="Gland Pharma Ltd.")
    session.add(inst)
    session.flush()
    c = Scorecard(instrument_id=inst.id, run_date=run_date, long_term_score=long, short_term_score=short,
                  confidence="medium", sub_scores={"quality": 90.0}, benefits=[{"text": "kept"}], risks=[],
                  red_flags=[], rules_version="pharma-1", rules_long_score=long, rules_short_score=short,
                  algo_long_score=60.0, algo_short_score=60.0, algo_weight=0.0)
    session.add(c)
    session.flush()
    return inst, c


def test_rescore_updates_scores_from_current_facts_and_keeps_the_written_claims(session, monkeypatch):
    inst, card = _card(session, date(2026, 12, 2))
    rr = RuleResult(sub_scores={"quality": 55.0}, long_term=64.0, short_term=70.0, red_flags=["x"], rules_version="pharma-2")
    monkeypatch.setattr(rescore, "evaluate", lambda iid, path, s, **kw: rr)
    monkeypatch.setattr(rescore, "rules_path_for", lambda s, iid: None)
    n = rescore.rescore_all(session)
    session.refresh(card)
    assert n == 1
    assert (card.long_term_score, card.short_term_score) == (64.0, 70.0)
    assert card.sub_scores == {"quality": 55.0} and card.red_flags == ["x"] and card.rules_version == "pharma-2"
    assert card.benefits == [{"text": "kept"}] and card.confidence == "medium"     # claims untouched
    assert session.query(Signal).filter_by(scorecard_id=card.id).count() == 1       # label recomputed


def test_rescore_blends_the_stored_algorithm_score_at_its_stored_weight(session, monkeypatch):
    inst, card = _card(session, date(2026, 12, 2))
    card.algo_weight = 0.2
    rr = RuleResult(sub_scores={}, long_term=50.0, short_term=50.0, red_flags=[], rules_version="v")
    monkeypatch.setattr(rescore, "evaluate", lambda iid, path, s, **kw: rr)
    monkeypatch.setattr(rescore, "rules_path_for", lambda s, iid: None)
    rescore.rescore_all(session)
    session.refresh(card)
    assert card.long_term_score == 52.0            # 0.8*50 + 0.2*60


def test_only_the_newest_scorecard_of_each_company_is_rescored(session, monkeypatch):
    inst, new = _card(session, date(2026, 12, 2))
    old = Scorecard(instrument_id=inst.id, run_date=date(2026, 12, 1), long_term_score=71.0, short_term_score=71.0, confidence="low")
    session.add(old); session.flush()
    rr = RuleResult(sub_scores={}, long_term=10.0, short_term=10.0, red_flags=[], rules_version="v")
    monkeypatch.setattr(rescore, "evaluate", lambda iid, path, s, **kw: rr)
    monkeypatch.setattr(rescore, "rules_path_for", lambda s, iid: None)
    assert rescore.rescore_all(session) == 1
    session.refresh(old)
    assert old.long_term_score == 71.0


def test_rescore_refreshes_price_indicators_first_when_given_the_price_folder(session, monkeypatch):
    inst, card = _card(session, date(2026, 12, 2))
    seen = []
    monkeypatch.setattr(rescore, "extract_technicals", lambda s, iid, isin, d: seen.append((iid, isin, d)) or {})
    rr = RuleResult(sub_scores={}, long_term=50.0, short_term=50.0, red_flags=[], rules_version="v")
    monkeypatch.setattr(rescore, "evaluate", lambda iid, path, s, **kw: rr)
    monkeypatch.setattr(rescore, "rules_path_for", lambda s, iid: None)
    rescore.rescore_all(session, local_dir="/prices")
    assert seen == [(inst.id, "INE068V01023", "/prices")]
    seen.clear()
    rescore.rescore_all(session)                                             # no folder: nothing to refresh
    assert seen == []

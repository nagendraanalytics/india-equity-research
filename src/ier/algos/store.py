"""Persistence for algorithm scores. Flushes, never commits (the caller owns the transaction)."""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ier.algos.composite import Composite, compute_composite
from ier.algos.core import AlgoResult
from ier.algos.registry import all_algorithms
from ier.algos.runner import load_all
from ier.db.models import AlgoScore, Instrument


def save_results(session: Session, instrument_id: int, as_of: date, results: dict[str, AlgoResult],
                 source_id: int | None, run_id: str | None) -> int:
    existing = {r.algo_id: r for r in session.scalars(
        select(AlgoScore).where(AlgoScore.instrument_id == instrument_id, AlgoScore.as_of == as_of))}
    for algo_id, res in results.items():
        row = existing.get(algo_id)
        if row is None:
            session.add(AlgoScore(instrument_id=instrument_id, algo_id=algo_id, as_of=as_of, score=res.score,
                                  value=res.value, reason=res.reason, source_id=source_id, run_id=run_id))
        else:
            row.score, row.value, row.reason, row.source_id, row.run_id = res.score, res.value, res.reason, source_id, run_id
    session.flush()
    return len(results)


def latest_results(session: Session, instrument_id: int) -> dict[str, AlgoScore]:
    out: dict[str, AlgoScore] = {}
    rows = session.scalars(select(AlgoScore).where(AlgoScore.instrument_id == instrument_id)
                           .order_by(AlgoScore.as_of.desc(), AlgoScore.id.desc()))
    for r in rows:
        out.setdefault(r.algo_id, r)
    return out


def latest_composite(session: Session, instrument_id: int, cfg: dict) -> Composite | None:
    rows = latest_results(session, instrument_id)
    if not rows:
        return None
    load_all()
    enabled = cfg.get("enabled_families")
    algos = [a for a in all_algorithms() if not enabled or a.family in enabled]
    return compute_composite({k: AlgoResult(v.score, v.value, v.reason) for k, v in rows.items()}, algos,
                             cfg.get("composite_weights"))


def peer_momentum(session: Session, macro_sector: str) -> dict[str, float]:
    """isin -> latest 6-month return value for companies in the macro sector."""
    out: dict[str, float] = {}
    q = (select(Instrument.isin, AlgoScore.value, AlgoScore.as_of)
         .join(AlgoScore, AlgoScore.instrument_id == Instrument.id)
         .where(Instrument.macro_sector == macro_sector, AlgoScore.algo_id == "mom_6m", AlgoScore.value.is_not(None))
         .order_by(AlgoScore.as_of.desc()))
    for isin, value, _ in session.execute(q):
        out.setdefault(isin, value)
    return out


def latest_composites(session: Session, cfg: dict) -> dict[int, Composite]:
    """instrument_id -> price-based composite from each algorithm's newest stored result."""
    from sqlalchemy.dialects.postgresql import distinct_on
    rows = session.scalars(select(AlgoScore).ext(distinct_on(AlgoScore.instrument_id, AlgoScore.algo_id))
                           .order_by(AlgoScore.instrument_id, AlgoScore.algo_id,
                                     AlgoScore.as_of.desc(), AlgoScore.id.desc()))
    by_inst: dict[int, dict[str, AlgoResult]] = {}
    for r in rows:
        by_inst.setdefault(r.instrument_id, {})[r.algo_id] = AlgoResult(r.score, r.value, r.reason)
    load_all()
    enabled = cfg.get("enabled_families")
    algos = [a for a in all_algorithms() if not enabled or a.family in enabled]
    return {i: compute_composite(res, algos, cfg.get("composite_weights")) for i, res in by_inst.items()}


def eps_quarters(session: Session, instrument_id: int, as_of: date) -> list[tuple[date, float]]:
    """Quarterly EPS (period_end, rupees per share), oldest first: only figures public by `as_of`
    (no stated filing date counts as public), one per quarter, conflicting figures left out."""
    from ier.db.models import Fact
    rows = session.execute(
        select(Fact.period_end, Fact.value).where(
            Fact.instrument_id == instrument_id, Fact.metric == "eps", Fact.period_end.is_not(None),
            Fact.conflict.is_(False),
            (Fact.available_from.is_(None)) | (Fact.available_from <= as_of))
        .order_by(Fact.period_end, Fact.id)).all()
    out: dict[date, float] = {}
    for end, value in rows:
        out.setdefault(end, float(value))
    return sorted(out.items())

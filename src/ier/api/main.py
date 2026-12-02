"""Read-only HTTP API for the dashboard (Task 15).

SECURITY / DEPLOYMENT NOTE: this is a local, single-user tool with NO authentication. Bind it
to loopback only (127.0.0.1, which `python -m ier.api` does by default) and never expose it to a
network or the public internet: anyone who can reach it can read every research output and queue
agent reruns. CORS admits only the local dashboard origin http://localhost:3000.

The API cannot place orders and has no such concept. The only write is POST /agents/{id}/rerun,
which enqueues a research job through the existing queue. Signal ratings are research labels
(accumulate / hold / reduce / avoid / insufficient evidence), never instructions.

Live stream: GET /stream is server-sent events. Each frame is `id: <agent_events.id>`,
`event: agent_event`, `data: <json>`. A client that reconnects sends `Last-Event-ID` (or
`?last_event_id=`) and receives exactly the events with a greater id, in id order. To resync
fully, GET /agents/tree returns the status tree plus `last_event_id`; open the stream with that
id. (The tree is read after that id, so it is at least as new; replayed events are idempotent.)
Sequence ids are assigned before commit, so a later id can become visible before an earlier one;
the stream holds back events behind such a gap for `gap_grace` seconds before moving on, so a
slow transaction's event is not skipped.

Delivery guarantee: `queued` events and a job's terminal events are written in the job's own
transaction (so they cannot outlive a rollback) and are streamed live only if that transaction
commits within gap_grace of the insert. Clients (the dashboard) MUST resync from GET
/agents/tree on reconnect and periodically; the stream is a latency optimisation, not the
source of truth.
"""
from __future__ import annotations

import asyncio
import json
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from importlib import resources
from typing import Callable, Literal

import yaml
from anyio import to_thread
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_, select, text
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from ier.agents.claim_filter import clean_benefits
from ier.algos import registry as algo_registry
from ier.algos.config import load_algo_config
from ier.algos.core import Ctx
from ier.algos.runner import load_all
from ier.algos.series import load_index_bars, load_price_bars
from ier.algos.store import latest_composite, latest_composites, latest_results, peer_momentum
from ier import digest as D
from ier.api import auth as A
from ier.api import schemas as S
from ier.tools.exchange_filings import load_config as load_filings_config
from ier.db.models import (BrokerLink, CorporateEvent, CorporateLink, Agent, AgentEvent, AlgoScore, Chunk, EvidenceLink, Fact, Instrument, Job, RunLog,
                           Scorecard, SeriesPoint, Signal, Source, User, AuthToken, WatchlistItem)
from ier.runtime.events import AgentNode, tree
from ier.runtime.queue import QUEUED, tier_names, tier_number
from ier.runtime.triggers import MANUAL, on_manual

API_CONFIG = "config/api.yaml"      # package data of ier.api (see pyproject package-data)
DASHBOARD_ORIGIN = "http://localhost:3000"
# Roles whose jobs have a registered handler (ier.graph.company.register_default_handlers).
RERUNNABLE_ROLES = ("company", "sector", "industry", "source", "segment")
RATING = Literal["accumulate", "hold", "reduce", "avoid", "insufficient evidence"]
UNCLASSIFIED = "unclassified"
CAP_FILTERS = ("Large", "Mid", "Small", UNCLASSIFIED)
SORT_KEYS = ("name", "sector", "industry", "long_term_score", "short_term_score", "as_of",
             "price_long_score", "price_short_score", "chg_1d_pct", "chg_1m_pct")
CONF_RANK = {"low": 0, "medium": 1, "high": 2}
STREAM_BATCH = 500
MAX_EVENT_ID = 2**63 - 1      # bigint


def load_api_config() -> dict:
    path = resources.files("ier.api").joinpath(API_CONFIG)
    cfg = yaml.safe_load(path.read_text()) or {}
    days = cfg.get("stale_after_days")
    if isinstance(days, bool) or not isinstance(days, int) or days < 0:
        raise ValueError(f"{path}: stale_after_days must be a non-negative integer")
    return cfg


# --- helpers ----------------------------------------------------------------------------

def _event_out(e: AgentEvent) -> dict:
    return {"id": e.id, "agent_id": e.agent_id, "kind": e.kind, "payload": e.payload,
            "cost": float(e.cost or 0.0),
            "created_at": e.created_at.isoformat() if e.created_at else None}


def _node(n: AgentNode) -> dict:
    return {"id": n.id, "tier": n.tier, "name": n.name, "status": n.status,
            "current_task": n.current_task, "last_run": n.last_run,
            "cost_today": n.cost_today, "children": [_node(c) for c in n.children]}


def _flatten(n: AgentNode) -> list[int]:
    out = [n.id]
    for c in n.children:
        out += _flatten(c)
    return out


def release(rows: list[int], last_id: int, gap: tuple[int, float] | None, now: float,
            grace: float) -> tuple[list[int], tuple[int, float] | None]:
    """Pure gap logic for the stream. `rows`: visible event ids > last_id, ascending.
    Returns (ids safe to emit now, gap state as (missing id, first seen)). Ids are released
    while contiguous; a missing id holds the rest back until it has been missing for `grace`
    seconds (then it is treated as a rolled-back id and skipped). The contiguity check
    continues after a skipped id: a later gap starts its own grace period."""
    out: list[int] = []
    expected = last_id + 1
    for rid in rows:
        if rid != expected:
            if gap is None or gap[0] != expected:
                return out, (expected, now)
            if now - gap[1] < grace:
                return out, gap
            gap = None                   # expired: skip the missing id(s), keep checking
        out.append(rid)
        expected = rid + 1
    return out, None if out or gap is None else gap


def settled_watermark(s: Session, grace: float) -> int:
    """Largest event id W such that every id <= W is either visible or an old (> `grace` s)
    permanent gap. Ids are assigned before commit, so a RECENT missing id may still be in
    flight: the watermark stops just below the lowest such gap. Reads one snapshot."""
    # Newest id older than the grace window, found by walking the primary key BACKWARDS and
    # stopping at the first match (cheap: only recent rows are visited, never the whole table).
    # Relies on created_at being the insert time (clock_timestamp default, migration 0009).
    row = s.execute(text(
        "select coalesce((select id from agent_events"
        " where created_at <= clock_timestamp() - make_interval(secs => :g)"
        " order by id desc limit 1), 0)"), {"g": grace}).scalar_one()
    base = int(row)
    recent = s.scalars(select(AgentEvent.id).where(AgentEvent.id > base)
                       .order_by(AgentEvent.id)).all()
    w = base
    for rid in recent:
        if rid != w + 1:
            break
        w = rid
    return w


# --- app factory ------------------------------------------------------------------------

def create_app(session_factory: Callable[[], Session] | None = None, *, poll_interval: float = 0.5,
               keepalive_interval: float = 15.0, gap_grace: float = 2.0,
               today: Callable[[], date] = date.today, config: dict | None = None,
               admin_guard: bool = True, login_required: bool = True) -> FastAPI:
    """Build the API. `session_factory` (default: ier.db.session.get_session, resolved on first
    use so importing needs no database) is called per request / per stream poll."""
    cfg = {**load_api_config(), **(config or {})}
    threshold = int(cfg["stale_after_days"])
    if session_factory is None:
        def session_factory() -> Session:
            from ier.db.session import get_session
            return get_session()

    app = FastAPI(title="India equity research API (read-only, local use only)")
    app.state.session_factory = session_factory
    app.add_middleware(CORSMiddleware, allow_origins=[DASHBOARD_ORIGIN], allow_methods=["GET", "POST", "PUT", "DELETE"],
                       allow_headers=["Last-Event-ID", "Content-Type", "Authorization", "X-IER-Token"])

    def db():
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    # who is calling -----------------------------------------------------------------------
    def bearer_token(authorization: str | None, ier_token: str | None = None) -> str | None:
        """The dashboard sends X-IER-Token; a Bearer header still works for scripts."""
        if ier_token and ier_token.strip():
            return ier_token.strip()
        if authorization and authorization.lower().startswith("bearer "):
            return authorization[7:].strip() or None
        return None

    def user_for(s: Session, raw: str | None) -> User | None:
        if not raw:
            return None
        return s.scalar(select(User).join(AuthToken, AuthToken.user_id == User.id)
                        .where(AuthToken.token_hash == A.token_hash(raw),
                               AuthToken.expires_at > datetime.now(timezone.utc)))

    def current_user(authorization: str | None = Header(default=None),
                     x_ier_token: str | None = Header(default=None), s: Session = Depends(db)) -> User:
        user = user_for(s, bearer_token(authorization, x_ier_token))
        if user is None:
            raise HTTPException(401, "log in to continue")
        return user

    def require_admin(user: User = Depends(current_user)) -> User:
        if user.role != "admin":
            raise HTTPException(403, "this area is for administrators")
        return user

    def stream_admin(authorization: str | None = Header(default=None),
                     x_ier_token: str | None = Header(default=None), token: str | None = Query(None)) -> None:
        """The browser's EventSource cannot set headers, so the stream also accepts ?token=.
        It uses its own short session: nothing is held open for the life of the stream."""
        with session_factory() as s:
            user = user_for(s, bearer_token(authorization, x_ier_token) or (token or "").strip() or None)
            if user is None:
                raise HTTPException(401, "log in to continue")
            if user.role != "admin":
                raise HTTPException(403, "this area is for administrators")

    def gate(request: Request, authorization: str | None = Header(default=None),
             x_ier_token: str | None = Header(default=None)) -> None:
        """Every route needs a signed-in user except sign-up/log-in and the stream (which checks
        its own ?token=). Short session: nothing is held open while the request runs."""
        path = request.url.path
        if request.method == "OPTIONS" or path.startswith("/auth/") or path == "/stream":
            return
        with session_factory() as s:
            if user_for(s, bearer_token(authorization, x_ier_token)) is None:
                raise HTTPException(401, "log in to continue")

    if login_required:
        app.router.dependencies.append(Depends(gate))

    admin = [Depends(require_admin)] if admin_guard else []
    admin_stream = [Depends(stream_admin)] if admin_guard else []

    def fresh(as_of: date | None) -> dict:
        if as_of is None:
            return {"as_of": None, "age_days": None, "stale": True}
        age = (today() - as_of).days
        return {"as_of": as_of, "age_days": age, "stale": age > threshold}

    def meta(n: int) -> dict:
        return {"count": n, "stale_threshold_days": threshold, "stale_threshold_status": "PLACEHOLDER"}

    # latest scorecard / signal per instrument -------------------------------------------
    def latest_cards():
        return (select(Scorecard).ext(distinct_on(Scorecard.instrument_id))
                .order_by(Scorecard.instrument_id, Scorecard.run_date.desc(), Scorecard.id.desc())
                .subquery())

    def latest_signals():
        return (select(Signal).ext(distinct_on(Signal.instrument_id))
                .order_by(Signal.instrument_id, Signal.run_date.desc(), Signal.id.desc())
                .subquery())

    def stock_rows(s: Session, sector=None, industry=None, cap=None):
        sc, sg = latest_cards(), latest_signals()
        q = (select(Instrument, sc.c.long_term_score, sc.c.short_term_score, sc.c.confidence,
                    sc.c.rules_version, sc.c.run_date, sc.c.sub_scores, sc.c.benefits, sc.c.risks,
                    sc.c.red_flags, sg.c.rating, sg.c.reasons, sg.c.rules_version.label("sig_rules"),
                    sg.c.run_date.label("sig_date"), sg.c.scorecard_id.label("sig_card"))
             .outerjoin(sc, sc.c.instrument_id == Instrument.id)
             .outerjoin(sg, sg.c.instrument_id == Instrument.id))
        if sector is not None:
            q = q.where(Instrument.sector == sector)
        if industry is not None:
            q = q.where(Instrument.industry == industry)
        if cap == UNCLASSIFIED:
            q = q.where(Instrument.cap_class.is_(None))
        elif cap is not None:
            q = q.where(Instrument.cap_class == cap)
        return q, sc

    def stock_item(r) -> dict:
        i = r[0]
        return {"isin": i.isin, "name": i.name, "nse_code": i.nse_code, "bse_code": i.bse_code,
                "sector": i.sector, "industry": i.industry, "cap_class": i.cap_class,
                "last_close": i.last_close, "chg_1d_pct": i.chg_1d_pct, "chg_1m_pct": i.chg_1m_pct,
                "long_term_score": r.long_term_score, "short_term_score": r.short_term_score, "confidence": r.confidence,
                "rules_version": r.rules_version, **fresh(r.run_date), "rating": r.rating}

    def signal_out(r, conf) -> dict:
        i = r[0]
        return {"isin": i.isin, "name": i.name, "sector": i.sector, "industry": i.industry,
                "rating": r.rating, "reasons": list(r.reasons or []), "confidence": conf,
                "rules_version": r.sig_rules, **fresh(r.sig_date)}

    # agents ------------------------------------------------------------------------------
    @app.get("/agents/tree", response_model=S.TreeOut, dependencies=admin)
    def agents_tree(s: Session = Depends(db)):
        # one REPEATABLE READ snapshot for watermark and tree: the tree is exactly as new as
        # the watermark, and an in-flight lower id is never covered by it
        s.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        last = settled_watermark(s, gap_grace)
        try:
            root = tree(s)
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from None
        return {"last_event_id": last, "tree": _node(root)}

    @app.get("/agents/summary", response_model=S.SummaryOut, dependencies=admin)
    def agents_summary(s: Session = Depends(db)):
        """Console header numbers. Declared before /agents/{agent_id} so 'summary' is not parsed
        as an id. 'Today' = since UTC midnight (same boundary as the tree's cost_today)."""
        s.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        midnight = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        queue_depth = s.scalar(select(func.count()).select_from(Job).where(Job.status == QUEUED))
        tok, secs = s.execute(select(
            func.coalesce(func.sum(func.coalesce(RunLog.prompt_tokens, 0)
                                   + func.coalesce(RunLog.completion_tokens, 0)), 0),
            func.coalesce(func.sum(RunLog.model_seconds), 0.0))
            .where(RunLog.created_at >= midnight)).one()
        failures = s.scalar(select(func.count()).select_from(AgentEvent)
                            .where(AgentEvent.kind == "failed", AgentEvent.created_at >= midnight))
        return {"queue_depth": int(queue_depth), "compute_tokens_today": int(tok),
                "compute_model_seconds_today": float(secs), "failures_today": int(failures),
                "last_event_id": settled_watermark(s, gap_grace)}

    @app.get("/agents/metrics", response_model=S.MetricsOut, dependencies=admin)
    def agents_metrics(s: Session = Depends(db)):
        """Chart series for the fleet dashboard (declared before /agents/{agent_id})."""
        s.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        now = datetime.now(timezone.utc)
        minute = now.replace(second=0, microsecond=0)
        hour = now.replace(minute=0, second=0, microsecond=0)
        m0, h0 = minute - timedelta(minutes=59), hour - timedelta(hours=23)
        mt = func.date_trunc("minute", AgentEvent.created_at)
        mins: dict[datetime, Counter] = {}
        for t, kind, n in s.execute(select(mt, AgentEvent.kind, func.count()).where(
                AgentEvent.created_at >= m0, AgentEvent.kind.in_(("started", "completed", "failed")))
                .group_by(mt, AgentEvent.kind)):
            mins.setdefault(t, Counter())[kind] = n
        events = []
        for i in range(60):
            t = m0 + timedelta(minutes=i)
            c = mins.get(t, Counter())
            events.append({"t": t, "started": c["started"], "completed": c["completed"], "failed": c["failed"]})
        ht = func.date_trunc("hour", RunLog.created_at)
        hrs = {t: (int(tok), float(sec)) for t, tok, sec in s.execute(
            select(ht, func.coalesce(func.sum(func.coalesce(RunLog.prompt_tokens, 0)
                                              + func.coalesce(RunLog.completion_tokens, 0)), 0),
                   func.coalesce(func.sum(RunLog.model_seconds), 0.0))
            .where(RunLog.created_at >= h0).group_by(ht))}
        tokens = [{"t": h0 + timedelta(hours=i), "tokens": hrs.get(h0 + timedelta(hours=i), (0, 0.0))[0],
                   "model_seconds": hrs.get(h0 + timedelta(hours=i), (0, 0.0))[1]} for i in range(24)]
        jobs = {"queued": 0, "running": 0, "done": 0, "failed": 0}
        for st, n in s.execute(select(Job.status, func.count()).group_by(Job.status)):
            jobs[st] = int(n)
        fails = s.scalars(select(AgentEvent).where(AgentEvent.kind == "failed")
                          .order_by(AgentEvent.id.desc()).limit(10)).all()
        return {"events_by_minute": events, "tokens_by_hour": tokens, "jobs_by_status": jobs,
                "recent_failures": [{"event_id": e.id, "agent_id": e.agent_id, "created_at": e.created_at,
                                     "error": (e.payload or {}).get("error") if isinstance(e.payload, dict) else None}
                                    for e in fails],
                "last_event_id": settled_watermark(s, gap_grace)}

    @app.get("/agents/activity", response_model=S.EventsOut, dependencies=admin)
    def agents_activity(limit: int = Query(400, ge=1, le=2000), s: Session = Depends(db)):
        """Recent lifecycle events across ALL agents, newest first (pipeline dashboard).
        Declared before /agents/{agent_id}."""
        rows = s.scalars(select(AgentEvent).where(AgentEvent.kind.in_(("queued", "started", "completed", "failed")))
                         .order_by(AgentEvent.id.desc()).limit(limit)).all()
        return {"events": [_event_out(e) for e in rows]}

    def agent_or_404(s: Session, agent_id: int) -> Agent:
        a = s.get(Agent, agent_id)
        if a is None:
            raise HTTPException(404, f"unknown agent id {agent_id}")
        return a

    @app.get("/agents/{agent_id}", response_model=S.AgentDetail, dependencies=admin)
    def agent_detail(agent_id: int, s: Session = Depends(db)):
        a = agent_or_404(s, agent_id)
        node = tree(s, agent_id)
        ids = _flatten(node)
        tokens = s.execute(select(
            func.coalesce(func.sum(RunLog.prompt_tokens), 0),
            func.coalesce(func.sum(RunLog.completion_tokens), 0),
            func.coalesce(func.sum(RunLog.model_seconds), 0.0)).where(RunLog.agent_id.in_(ids))).one()
        ev_cost = s.scalar(select(func.coalesce(func.sum(AgentEvent.cost), 0.0))
                           .where(AgentEvent.agent_id.in_(ids)))

        def latest(kind):
            return s.scalar(select(AgentEvent).where(AgentEvent.agent_id == agent_id,
                                                     AgentEvent.kind == kind)
                            .order_by(AgentEvent.id.desc()).limit(1))
        out, err = latest("output"), latest("failed")
        inst = s.get(Instrument, a.scope_instrument_id) if a.scope_instrument_id else None
        names = tier_names()
        return {
            "id": a.id, "tier": a.tier, "tier_name": names[a.tier - 1], "role": a.role,
            "name": node.name, "parent_id": a.parent_id, "scope_sector": a.scope_name,
            "isin": inst.isin if inst else None, "status": node.status,
            "current_task": node.current_task, "last_run": node.last_run,
            "rerunnable": a.role in RERUNNABLE_ROLES,
            "cost": {"cost_today": node.cost_today, "event_cost_total": float(ev_cost),
                     "prompt_tokens": int(tokens[0]), "completion_tokens": int(tokens[1]),
                     "total_tokens": int(tokens[0]) + int(tokens[1]),
                     "model_seconds": float(tokens[2])},
            "last_output": None if out is None else {
                "event_id": out.id, "created_at": out.created_at, "payload": out.payload},
            "last_error": None if err is None else {
                "event_id": err.id, "created_at": err.created_at, "payload": err.payload,
                "message": (err.payload or {}).get("error") if isinstance(err.payload, dict) else None},
        }

    @app.get("/agents/{agent_id}/events", response_model=S.EventsOut, dependencies=admin)
    def agent_events(agent_id: int, limit: int = Query(100, ge=1, le=500),
                     before_id: int | None = Query(None, ge=0), s: Session = Depends(db)):
        """Newest first; page backwards with before_id."""
        agent_or_404(s, agent_id)
        q = select(AgentEvent).where(AgentEvent.agent_id == agent_id)
        if before_id is not None:
            q = q.where(AgentEvent.id < before_id)
        rows = s.scalars(q.order_by(AgentEvent.id.desc()).limit(limit)).all()
        return {"events": [_event_out(e) for e in rows]}

    @app.post("/agents/{agent_id}/rerun", response_model=S.RerunOut, dependencies=admin)
    def agent_rerun(agent_id: int, s: Session = Depends(db)):
        a = agent_or_404(s, agent_id)
        if a.role not in RERUNNABLE_ROLES:
            raise HTTPException(409, f"agent {agent_id} (role {a.role!r}) cannot be rerun; "
                                     f"only {', '.join(RERUNNABLE_ROLES)} agents can")
        jobs = on_manual(s, agent_id)
        if jobs:
            job, already = jobs[0], False
            ev = s.scalar(select(AgentEvent.id).where(AgentEvent.agent_id == agent_id,
                                                      AgentEvent.kind == "queued")
                          .order_by(AgentEvent.id.desc()).limit(1))
        else:   # a manual job is already queued: report it instead of stacking another
            job = s.scalar(select(Job).where(Job.agent_id == agent_id, Job.trigger == MANUAL,
                                             Job.status == QUEUED).order_by(Job.id).limit(1))
            already, ev = True, None
        s.commit()
        return {"job_id": job.id, "agent_id": agent_id, "already_queued": already, "event_id": ev}

    # sources -----------------------------------------------------------------------------
    @app.get("/sources", response_model=S.SourcesOut, dependencies=admin)
    def sources(s: Session = Depends(db)):
        from ier.sources.service import list_sources
        out = list_sources(s)
        return {**out, "affects_score": False,
                "note": "Display only: no source changes any score until it has been calibrated."}

    @app.post("/sources/{source_id}/check", response_model=S.SourceOut, dependencies=admin)
    def source_check(source_id: str, s: Session = Depends(db)):
        """Run one source's connection check now (the Test button). Calls only the allow-listed
        hosts in ier.sources.connectors, GET only."""
        from ier.sources.registry import get_source, load_registry
        from ier.sources.service import check_source, list_sources
        reg = load_registry()
        src = get_source(reg, source_id)
        if src is None:
            raise HTTPException(404, f"unknown source {source_id!r}")
        check_source(s, src)
        s.commit()
        one = next(o for seg in list_sources(s, reg)["segments"] for o in seg["sources"] if o["id"] == source_id)
        return one

    # stream ------------------------------------------------------------------------------
    @app.get("/stream", dependencies=admin_stream)
    async def stream(request: Request,
                     last_event_id_header: str | None = Header(None, alias="Last-Event-ID"),
                     last_event_id: str | None = Query(None)):
        raw = last_event_id_header if last_event_id_header not in (None, "") else last_event_id
        start: int | None = None
        if raw is not None and raw != "":
            try:
                start = int(raw)
                if not 0 <= start <= MAX_EVENT_ID:
                    raise ValueError
            except ValueError:
                raise HTTPException(422, f"Last-Event-ID must be an integer between 0 and {MAX_EVENT_ID}") from None

        def fetch(after: int) -> list[dict]:
            with session_factory() as s:       # short-lived: no transaction held across yields
                rows = s.scalars(select(AgentEvent).where(AgentEvent.id > after)
                                 .order_by(AgentEvent.id).limit(STREAM_BATCH)).all()
                return [_event_out(e) for e in rows]

        def current_max() -> int:
            with session_factory() as s:
                s.connection(execution_options={"isolation_level": "REPEATABLE READ"})
                return settled_watermark(s, gap_grace)

        # fixed before the response starts, so every event committed after the client sees the
        # response headers is delivered (no connect-time race)
        first = start if start is not None else await to_thread.run_sync(current_max)

        async def gen():
            last = first
            gap = None
            yield ": connected\n\n"
            beat = time.monotonic()
            while True:
                if await request.is_disconnected():
                    return
                rows = await to_thread.run_sync(fetch, last)
                now = time.monotonic()
                ids, gap = release([r["id"] for r in rows], last, gap, now, gap_grace)
                allowed = set(ids)
                for r in rows:
                    if r["id"] in allowed:
                        yield (f"id: {r['id']}\nevent: agent_event\n"
                               f"data: {json.dumps(r, default=str)}\n\n")
                        last = r["id"]
                if ids:
                    beat = now
                    if len(rows) >= STREAM_BATCH:
                        continue
                elif now - beat >= keepalive_interval:
                    yield ": keep-alive\n\n"
                    beat = now
                await asyncio.sleep(poll_interval)

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # analyst -----------------------------------------------------------------------------
    @app.get("/analysts/{agent_id}", response_model=S.AnalystOut, dependencies=admin)
    def analyst(agent_id: int, s: Session = Depends(db)):
        a = agent_or_404(s, agent_id)
        company = a
        if a.role not in ("company",) and a.parent_id is not None and a.tier == tier_number("worker"):
            company = s.get(Agent, a.parent_id)          # a worker analyses its company's stock
        if company is None or company.scope_instrument_id is None:
            raise HTTPException(404, f"agent {agent_id} is not a company or worker analyst")
        inst = s.get(Instrument, company.scope_instrument_id)
        card = s.scalar(select(Scorecard).where(Scorecard.instrument_id == inst.id)
                        .order_by(Scorecard.run_date.desc(), Scorecard.id.desc()).limit(1))
        ids = _flatten(tree(s, company.id))     # the company's whole history, also for a worker
        logs = s.scalars(select(RunLog).where(RunLog.agent_id.in_(ids))
                         .order_by(RunLog.id.desc()).limit(100)).all()
        evidence = []
        if card is not None:
            for link in s.scalars(select(EvidenceLink).where(EvidenceLink.scorecard_id == card.id)
                                  .order_by(EvidenceLink.id)):
                fact = s.get(Fact, link.fact_id) if link.fact_id else None
                chunk = s.get(Chunk, link.chunk_id) if link.chunk_id else None
                sid = link.source_id or (fact.source_id if fact else None) or (
                    chunk.source_id if chunk else None)
                src = s.get(Source, sid) if sid else None
                evidence.append({
                    "claim_type": link.claim_type, "claim_ref": link.claim_ref,
                    "chunk_id": link.chunk_id,
                    "fact": None if fact is None else {
                        "id": fact.id, "metric": fact.metric, "value": fact.value,
                        "unit": fact.unit, "period": fact.period, "as_of": fact.period_end,
                        "conflict": bool(fact.conflict)},
                    "source": None if src is None else {
                        "id": src.id, "url": src.url, "type": src.type, "tier": src.tier,
                        "publish_date": src.publish_date, "fetched_at": src.fetch_date}})
        history = []
        for lg in logs:
            p, c = lg.prompt_tokens or 0, lg.completion_tokens or 0
            outs = lg.outputs if isinstance(lg.outputs, dict) else {}
            history.append({"run_log_id": lg.id, "run_id": lg.run_id, "role": lg.role,
                            "model_version": lg.model_version, "status": outs.get("status"),
                            "created_at": lg.created_at, "prompt_tokens": p,
                            "completion_tokens": c, "total_tokens": p + c,
                            "model_seconds": float(lg.model_seconds or 0.0)})
        findings = None if card is None else {
            "scorecard_id": card.id, "long_term_score": card.long_term_score,
            "short_term_score": card.short_term_score, "confidence": card.confidence,
            "sub_scores": card.sub_scores, "benefits": card.benefits, "risks": card.risks,
            "red_flags": card.red_flags}
        return {
            "agent_id": agent_id, "role": a.role, "name": inst.name, "isin": inst.isin,
            "findings": findings, "confidence": card.confidence if card else None,
            "rules_version": card.rules_version if card else None,
            "freshness": fresh(card.run_date if card else None),
            "evidence": evidence, "run_history": history,
            "rule_inputs": {
                "rules_version": card.rules_version if card else None,
                "scorecard_run_date": card.run_date if card else None,
                "scorecard_inputs": {} if card is None else {
                    "sub_scores": card.sub_scores, "long_term_score": card.long_term_score,
                    "short_term_score": card.short_term_score, "red_flags": card.red_flags,
                    "confidence": card.confidence},
                "latest_run_inputs": logs[0].inputs if logs else None}}

    # stocks / sectors / signals ----------------------------------------------------------
    @app.get("/stocks", response_model=S.StocksOut)
    def stocks(sector: str | None = None, industry: str | None = None, cap: str | None = None,
               sort: str = Query("name"), include_closed: bool = False, s: Session = Depends(db)):
        if cap is not None and cap not in CAP_FILTERS:
            raise HTTPException(422, f"unknown cap {cap!r}; expected one of {list(CAP_FILTERS)}")
        desc = sort.startswith("-")
        key = sort[1:] if desc else sort
        if key not in SORT_KEYS:
            raise HTTPException(422, f"unknown sort key {key!r}; expected one of {list(SORT_KEYS)} "
                                     "(prefix '-' for descending)")
        q, sc = stock_rows(s, sector, industry, cap)
        if not include_closed:      # merged, delisted and suspended companies keep their own page only
            q = q.where(or_(Instrument.status == "active", Instrument.status.is_(None)))
        col = {"price_long_score": None, "price_short_score": None, "chg_1d_pct": Instrument.chg_1d_pct,
               "chg_1m_pct": Instrument.chg_1m_pct, "name": Instrument.name, "sector": Instrument.sector,
               "industry": Instrument.industry, "long_term_score": sc.c.long_term_score,
               "short_term_score": sc.c.short_term_score, "as_of": sc.c.run_date}[key]
        price_sort = key in ("price_long_score", "price_short_score")
        if price_sort:
            q = q.order_by(Instrument.name, Instrument.isin)
        else:
            q = q.order_by((col.desc() if desc else col.asc()).nulls_last(), Instrument.name,
                           Instrument.isin)
        comps = latest_composites(s, load_algo_config())
        items = []
        for r in s.execute(q):
            it = stock_item(r)
            c = comps.get(r[0].id)
            it["price_long_score"] = c.long if c else None
            it["price_short_score"] = c.short if c else None
            items.append(it)
        if price_sort:
            have = sorted((i for i in items if i[key] is not None), key=lambda i: i[key], reverse=desc)
            items = have + [i for i in items if i[key] is None]
        return {"items": items, **meta(len(items))}

    @app.get("/market/index", response_model=S.MarketIndexOut)
    def market_index(cap: str = Query("all"), s: Session = Depends(db)):
        if cap not in ("all", "Large", "Mid", "Small"):
            raise HTTPException(422, f"unknown cap {cap!r}; expected one of ['all', 'Large', 'Mid', 'Small']")
        sid = f"ier_market_{cap.lower()}"
        rows = s.execute(select(SeriesPoint.day, SeriesPoint.value).where(SeriesPoint.series_id == sid)
                         .order_by(SeriesPoint.day)).all()
        return {"cap": cap, "series": sid, "points": [{"day": d, "value": v} for d, v in rows],
                "note": "Research view: equal-weighted average of the loaded companies' daily price moves, "
                        "starting at 100. Not a published index."}

    # accounts ----------------------------------------------------------------------------
    def clean_email(email: str) -> str:
        e = email.strip().lower()
        if "@" not in e or e.startswith("@") or e.endswith("@") or len(e) > 254 or " " in e:
            raise HTTPException(422, "enter a valid email address")
        return e

    def open_session(s: Session, user: User) -> dict:
        raw, hashed = A.new_token()
        s.add(AuthToken(user_id=user.id, token_hash=hashed,
                        expires_at=datetime.now(timezone.utc) + timedelta(days=A.TOKEN_DAYS)))
        s.commit()
        return {"token": raw, "user": user_out(user)}

    def user_out(user: User) -> dict:
        return {"id": user.id, "email": user.email, "whatsapp_number": user.whatsapp_number,
                "digest_opt_in": user.digest_opt_in, "email_digest_opt_in": user.email_digest_opt_in,
                "role": user.role}

    @app.post("/auth/signup", response_model=S.SessionOut)
    def signup(body: S.SignupIn, s: Session = Depends(db)):
        if not body.accepted_terms:
            raise HTTPException(422, "please accept the terms to create an account")
        email = clean_email(body.email)
        if len(body.password) < A.MIN_PASSWORD:
            raise HTTPException(422, f"password must be at least {A.MIN_PASSWORD} characters")
        if s.scalar(select(User.id).where(User.email == email)) is not None:
            raise HTTPException(409, "an account with this email already exists")
        user = User(email=email, password_hash=A.hash_password(body.password),
                    terms_accepted_at=datetime.now(timezone.utc))
        s.add(user)
        s.flush()
        return open_session(s, user)

    @app.post("/auth/login", response_model=S.SessionOut)
    def login(body: S.Credentials, s: Session = Depends(db)):
        user = s.scalar(select(User).where(User.email == body.email.strip().lower()))
        if user is None or not A.verify_password(body.password, user.password_hash):
            raise HTTPException(401, "wrong email or password")
        return open_session(s, user)

    @app.post("/auth/logout", response_model=S.OkOut)
    def logout(authorization: str | None = Header(default=None),
               x_ier_token: str | None = Header(default=None), s: Session = Depends(db)):
        raw = bearer_token(authorization, x_ier_token)
        if raw:
            s.query(AuthToken).filter(AuthToken.token_hash == A.token_hash(raw)).delete()
            s.commit()
        return {"ok": True}

    @app.get("/auth/me", response_model=S.UserOut)
    def me(user: User = Depends(current_user)):
        return user_out(user)

    @app.put("/auth/whatsapp", response_model=S.UserOut)
    def whatsapp_settings(body: S.WhatsAppSettings, user: User = Depends(current_user), s: Session = Depends(db)):
        digits = "".join(ch for ch in body.number if ch.isdigit())
        if body.opt_in and not (8 <= len(digits) <= 15 and digits[0] != "0"):
            raise HTTPException(422, "enter your WhatsApp number with the country code, for example +91 98450 12345")
        user.whatsapp_number = digits or None
        user.digest_opt_in = body.opt_in
        s.commit()
        return user_out(user)

    @app.put("/auth/email-digest", response_model=S.UserOut)
    def email_digest_settings(body: S.EmailDigestSettings, user: User = Depends(current_user), s: Session = Depends(db)):
        user.email_digest_opt_in = body.opt_in
        s.commit()
        return user_out(user)

    # read-only Zerodha link: each person brings their own Kite Connect app --------------------------
    def broker_state(link: BrokerLink | None) -> dict:
        from ier import vault
        from ier.tools import zerodha as Z
        out = {"vault_ready": vault.configured(), "linked": link is not None, "api_key_hint": None,
               "session_active": False, "session_expires": None, "login_url": None}
        if link is None:
            return out
        try:
            key = vault.unseal(link.api_key_sealed)
        except vault.VaultError:
            return out
        out["api_key_hint"] = key[-4:]
        out["login_url"] = Z.login_url(key)
        if link.access_token_sealed and link.token_expires_at and link.token_expires_at > datetime.now(timezone.utc):
            out["session_active"] = True
            out["session_expires"] = link.token_expires_at
        return out

    def broker_link(s: Session, user: User) -> BrokerLink | None:
        return s.scalar(select(BrokerLink).where(BrokerLink.user_id == user.id))

    def need_vault() -> None:
        from ier import vault
        if not vault.configured():
            raise HTTPException(503, "connecting a broker is not set up on this server yet")

    @app.get("/account/broker", response_model=S.BrokerOut)
    def broker_get(user: User = Depends(current_user), s: Session = Depends(db)):
        return broker_state(broker_link(s, user))

    @app.put("/account/broker", response_model=S.BrokerOut)
    def broker_save(body: S.BrokerIn, user: User = Depends(current_user), s: Session = Depends(db)):
        from ier import vault
        need_vault()
        key, secret = body.api_key.strip(), body.api_secret.strip()
        if not (4 <= len(key) <= 64 and 4 <= len(secret) <= 128):
            raise HTTPException(422, "enter the API key and API secret from your Kite Connect app")
        link = broker_link(s, user)
        if link is None:
            link = BrokerLink(user_id=user.id, api_key_sealed="", api_secret_sealed="")
            s.add(link)
        link.api_key_sealed, link.api_secret_sealed = vault.seal(key), vault.seal(secret)
        link.access_token_sealed, link.token_expires_at = None, None       # a new key means a new login
        link.updated_at = datetime.now(timezone.utc)
        s.commit()
        return broker_state(link)

    @app.post("/account/broker/session", response_model=S.BrokerOut)
    def broker_session(body: S.BrokerSessionIn, user: User = Depends(current_user), s: Session = Depends(db)):
        from ier import vault
        from ier.tools import zerodha as Z
        need_vault()
        link = broker_link(s, user)
        if link is None:
            raise HTTPException(409, "save your Kite Connect API key and secret first")
        try:
            req = Z.request_token_from(body.redirect)
        except Z.KiteError as exc:
            raise HTTPException(422, str(exc)) from None
        try:
            token = Z.exchange_request_token(vault.unseal(link.api_key_sealed), vault.unseal(link.api_secret_sealed), req)
        except Z.KiteError as exc:
            raise HTTPException(422, str(exc)) from None
        now = datetime.now(timezone.utc)
        link.access_token_sealed, link.token_expires_at, link.updated_at = vault.seal(token), Z.next_expiry(now), now
        s.commit()
        return broker_state(link)

    @app.delete("/account/broker", response_model=S.OkOut)
    def broker_remove(user: User = Depends(current_user), s: Session = Depends(db)):
        s.query(BrokerLink).filter(BrokerLink.user_id == user.id).delete()
        s.commit()
        return {"ok": True}

    @app.get("/account/broker/portfolio", response_model=S.PortfolioOut)
    def broker_portfolio(user: User = Depends(current_user), s: Session = Depends(db)):
        """Holdings, open positions and today's activity from the person's own Zerodha account. Read-only."""
        from ier import vault
        from ier.tools import kite_account as KA
        from ier.tools import zerodha as Z
        link = broker_link(s, user)
        state = broker_state(link)
        if link is None or not state["session_active"]:
            raise HTTPException(409, "log in to Zerodha from the Account page to see your holdings")
        try:
            acct = KA.KiteAccount(vault.unseal(link.api_key_sealed), vault.unseal(link.access_token_sealed))
            holdings, positions, activity = acct.holdings(), acct.positions(), acct.activity()
        except Z.KiteSessionExpired:
            link.access_token_sealed, link.token_expires_at = None, None
            s.commit()
            raise HTTPException(409, "your Zerodha session has ended: log in to Zerodha again") from None
        except (Z.KiteError, vault.VaultError) as exc:
            raise HTTPException(502, str(exc)) from None
        q, _ = stock_rows(s)
        by_isin, by_code = {}, {}
        for r in s.execute(q).all():
            by_isin[r[0].isin] = r
            if r[0].nse_code:
                by_code[r[0].nse_code] = r

        def covered(row: dict) -> dict:
            r = by_isin.get(row.get("isin")) or by_code.get(row.get("symbol"))
            if r is None:
                return {**row, "covered": False, "name": None, "rating": None, "long_term_score": None}
            item = stock_item(r)
            return {**row, "covered": True, "name": item["name"], "isin": item["isin"], "rating": item["rating"],
                    "long_term_score": item["long_term_score"]}

        rows = [covered(h) for h in holdings]
        value = round(sum(h["value"] or 0 for h in holdings), 2)
        pnl = round(sum(h["profit_loss"] or 0 for h in holdings), 2)
        return {"label": "your own account, shown read-only: nothing here can be changed from this tool",
                "as_of": datetime.now(timezone.utc), "holdings": rows,
                "positions": [covered(p) for p in positions], "activity": activity,
                "totals": {"value": value, "profit_loss": pnl}}

    @app.get("/watchlist", response_model=S.WatchlistOut)
    def watchlist(user: User = Depends(current_user), s: Session = Depends(db)):
        q, _ = stock_rows(s)
        rows = s.execute(q.add_columns(WatchlistItem.added_at)
                         .join(WatchlistItem, WatchlistItem.instrument_id == Instrument.id)
                         .where(WatchlistItem.user_id == user.id)
                         .order_by(WatchlistItem.added_at.desc(), Instrument.name)).all()
        items = []
        for r in rows:
            ratings = s.scalars(select(Signal.rating).where(Signal.instrument_id == r[0].id)
                                .order_by(Signal.run_date.desc(), Signal.id.desc())).all()
            prev, change = D.change_of(list(ratings))
            items.append({**stock_item(r), "added_at": r.added_at,
                          "previous_rating": prev, "change": change})
        return {"items": items}

    @app.put("/watchlist/{isin}", response_model=S.WatchingOut)
    def watchlist_add(isin: str, user: User = Depends(current_user), s: Session = Depends(db)):
        inst = s.scalar(select(Instrument).where(Instrument.isin == isin))
        if inst is None:
            raise HTTPException(404, f"unknown ISIN {isin!r}")
        if s.scalar(select(WatchlistItem.id).where(WatchlistItem.instrument_id == inst.id,
                                                   WatchlistItem.user_id == user.id)) is None:
            s.add(WatchlistItem(user_id=user.id, instrument_id=inst.id))
            s.commit()
        return {"isin": isin, "watching": True}

    @app.delete("/watchlist/{isin}", response_model=S.WatchingOut)
    def watchlist_remove(isin: str, user: User = Depends(current_user), s: Session = Depends(db)):
        inst_id = s.scalar(select(Instrument.id).where(Instrument.isin == isin))
        if inst_id is not None:
            s.query(WatchlistItem).filter(WatchlistItem.instrument_id == inst_id,
                                          WatchlistItem.user_id == user.id).delete()
            s.commit()
        return {"isin": isin, "watching": False}

    @app.get("/stocks/{isin}", response_model=S.StockDetail)
    def stock(isin: str, s: Session = Depends(db)):
        q, _ = stock_rows(s)
        r = s.execute(q.where(Instrument.isin == isin)).first()
        if r is None:
            raise HTTPException(404, f"unknown ISIN {isin!r}")
        agent_id = s.scalar(select(Agent.id).where(Agent.role == "company",
                                                   Agent.scope_instrument_id == r[0].id)
                            .order_by(Agent.id).limit(1))
        sig = None
        if r.rating is not None:
            conf = s.scalar(select(Scorecard.confidence).where(Scorecard.id == r.sig_card))
            sig = signal_out(r, conf)
        return {**stock_item(r), "agent_id": agent_id, "sub_scores": r.sub_scores,
                "benefits": clean_benefits(r.benefits or []), "risks": r.risks,
                "red_flags": r.red_flags, "signal": sig}

    @app.get("/market/events", response_model=S.MarketEventsOut)
    def market_events(days: int = Query(30, ge=1, le=365), s: Session = Depends(db)):
        """Corporate actions (mergers, offers, delistings...) recorded in the last `days` days, newest first."""
        since = today() - timedelta(days=days)
        rows = s.execute(
            select(CorporateEvent, Instrument).join(Instrument, Instrument.id == CorporateEvent.instrument_id)
            .where(CorporateEvent.event_date >= since)
            .order_by(CorporateEvent.event_date.desc(), CorporateEvent.id.desc()).limit(100)).all()
        return {"items": [{"isin": i.isin, "name": i.name, "sector": i.sector, "kind": e.kind, "status": e.status,
                           "title": e.title, "event_date": e.event_date, "source_url": e.source_url} for e, i in rows]}

    @app.get("/stocks/{isin}/corporate", response_model=S.CorporateOut)
    def stock_corporate(isin: str, s: Session = Depends(db)):
        """Foreign parent and other group ties, corporate events (mergers, offers) and listing status."""
        inst = s.scalar(select(Instrument).where(Instrument.isin == isin))
        if inst is None:
            raise HTTPException(404, f"unknown ISIN {isin!r}")
        links = s.scalars(select(CorporateLink).where(CorporateLink.instrument_id == inst.id)
                          .order_by(CorporateLink.relation, CorporateLink.related_name)).all()
        events = s.scalars(select(CorporateEvent).where(CorporateEvent.instrument_id == inst.id)
                           .order_by(CorporateEvent.event_date.desc().nulls_last(), CorporateEvent.id.desc())).all()
        return {"isin": isin, "status": inst.status, "links": links, "events": events}

    @app.get("/stocks/{isin}/drivers", response_model=S.DriversOut)
    def stock_drivers(isin: str, s: Session = Depends(db)):
        """Which indicators move this company's score, and what changed since the previous run."""
        from ier.graph.company import rules_path_for
        from ier.rules.engine import evaluate
        inst = s.scalar(select(Instrument).where(Instrument.isin == isin))
        if inst is None:
            raise HTTPException(404, f"unknown ISIN {isin!r}")
        res = evaluate(inst.id, rules_path_for(s, inst.id), s)
        cards = s.scalars(select(Scorecard).where(Scorecard.instrument_id == inst.id)
                          .order_by(Scorecard.run_date.desc()).limit(2)).all()
        changes = None
        if len(cards) == 2:
            new, old = cards
            def delta(a, b):
                return None if a is None or b is None else round(a - b, 1)
            subs = []
            for name, cur in (new.sub_scores or {}).items():
                prev = (old.sub_scores or {}).get(name)
                if cur is not None and prev is not None and round(cur - prev, 1) != 0:
                    subs.append({"name": name, "previous": prev, "current": cur,
                                 "delta": round(cur - prev, 1)})
            subs.sort(key=lambda d: abs(d["delta"]), reverse=True)
            changes = {"run_date": new.run_date, "previous_run_date": old.run_date,
                       "long_delta": delta(new.long_term_score, old.long_term_score),
                       "short_delta": delta(new.short_term_score, old.short_term_score),
                       "sub_scores": subs}
        drivers = sorted(res.details, key=lambda d: abs(d["effect"]), reverse=True)
        return {"isin": isin, "rules_version": res.rules_version, "long_term": res.long_term,
                "short_term": res.short_term, "drivers": drivers,
                "missing": [{"metric": m} for m in res.missing], "notes": res.notes,
                "changes": changes}

    @app.get("/stocks/{isin}/chart", response_model=S.ChartOut)
    def stock_chart(isin: str, points: int = Query(252, ge=20, le=756), s: Session = Depends(db)):
        """Closing price with its 50- and 200-day averages, and daily volume, for the company page."""
        from ier.algos._common import P, S as Ser
        from ier.algos.maths import sma_series
        instrument_or_404(s, isin)
        local_dir = cfg.get("local_dir", load_filings_config().get("local_dir"))
        bars, _ = load_price_bars(isin, local_dir or None)
        if not bars:
            return {"dates": [], "panels": [], "markers": [], "caption": "needs daily prices", "as_of": None}
        closes = [b.close for b in bars]
        k = min(points, len(bars))
        tail = lambda xs: [None if v is None else round(float(v), 2) for v in xs[-k:]]
        panels = [P("Price", "price", [Ser("Close", tail(closes)),
                                       Ser("50-day average", tail(sma_series(closes, 50)), "dashed"),
                                       Ser("200-day average", tail(sma_series(closes, 200)), "dashed")]),
                  P("Volume", "bars", [Ser("Volume", [b.volume for b in bars][-k:], "bar")])]
        return {"dates": [b.day.isoformat() for b in bars][-k:], "panels": panels, "markers": [],
                "caption": f"Closing price, last {k} trading days", "as_of": bars[-1].day.isoformat()}

    @app.get("/plan", response_model=S.PlanOut)
    def plan(amount: float = Query(50000, ge=5000, le=100000000), per_sector: int = Query(2, ge=1, le=10),
             cash_pct: float = Query(10, ge=0, le=50), s: Session = Depends(db)):
        """A starting shortlist and split for a sum of money, from the stored research views only."""
        from ier.plan import build_plan
        from ier.price_read import near_high, price_read
        q, _ = stock_rows(s)
        q = q.where(or_(Instrument.status == "active", Instrument.status.is_(None)),
                    Instrument.macro_sector.is_not(None), Instrument.last_close.is_not(None))
        rows = s.execute(q).all()
        ids = [r[0].id for r in rows if r.rating == "accumulate"]
        pledge: dict[int, float] = {}
        if ids:
            for iid, val in s.execute(select(Fact.instrument_id, Fact.value).where(
                    Fact.instrument_id.in_(ids), Fact.metric == "promoter_pledging", Fact.conflict.is_(False))
                    .order_by(Fact.period_end.asc().nulls_first(), Fact.id)):
                pledge[iid] = float(val)           # the latest period wins
        local_dir = cfg.get("local_dir", load_filings_config().get("local_dir"))
        comps = latest_composites(s, load_algo_config())
        cands = []
        for r in rows:
            i = r[0]
            ret, near = None, False
            if r.rating == "accumulate":
                bars, _ = load_price_bars(i.isin, local_dir or None)
                pr = price_read(bars) if bars else {}
                ret = (pr.get("returns") or {}).get("1y")
                near = near_high(pr)
            cands.append({"isin": i.isin, "name": i.name, "sector": i.macro_sector, "price": i.last_close,
                          "rating": r.rating, "confidence": r.confidence, "long_score": r.long_term_score,
                          "red_flags": list(r.red_flags or []), "pledging": pledge.get(i.id),
                          "return_1y": ret, "near_high": near,
                          "price_long": getattr(comps.get(i.id), "long", None), "stale": fresh(r.run_date)["stale"],
                          "reasons": list(r.reasons or [])})
        sectors = sorted({c["sector"] for c in cands})
        return build_plan(cands, amount, per_sector=per_sector, cash_pct=cash_pct, sectors=sectors)

    @app.get("/forecast", response_model=S.ForecastOut)
    def forecast_list(s: Session = Depends(db)):
        """For each active company, the range its price has typically moved over the next 5, 10 and 20 trading days."""
        from ier.forecast import LABEL, forecast
        from ier.price_read import price_read
        q, _ = stock_rows(s)
        q = q.where(or_(Instrument.status == "active", Instrument.status.is_(None))).order_by(Instrument.name)
        local_dir = cfg.get("local_dir", load_filings_config().get("local_dir"))
        items = []
        for r in s.execute(q).all():
            i = r[0]
            bars, _ = load_price_bars(i.isin, local_dir or None)
            f = forecast([b.close for b in bars]) if bars else {"status": "no_data", "close": None, "daily_move_pct": None, "ranges": []}
            tr = (price_read(bars).get("trend") or {}).get("state") if bars else None
            items.append({"isin": i.isin, "name": i.name, "sector": i.sector, "rating": r.rating, "status": f["status"],
                          "close": f["close"], "daily_move_pct": f["daily_move_pct"], "trend": tr,
                          "long_term_score": r.long_term_score, "short_term_score": r.short_term_score,
                          "recent": [round(float(b.close), 2) for b in bars[-60:]], "ranges": f["ranges"]})
        return {"label": LABEL, "items": items}

    @app.get("/forecast/{isin}", response_model=S.ForecastDetail)
    def forecast_detail(isin: str, s: Session = Depends(db)):
        """One company: its last 60 closes and the day-by-day range fan for the next 20 trading days."""
        from ier.forecast import LABEL, cone, forecast
        from ier.price_read import price_read
        i = instrument_or_404(s, isin)
        q, _ = stock_rows(s)
        r = s.execute(q.where(Instrument.id == i.id)).first()
        local_dir = cfg.get("local_dir", load_filings_config().get("local_dir"))
        bars, _ = load_price_bars(i.isin, local_dir or None)
        closes = [b.close for b in bars]
        f = forecast(closes) if bars else {"status": "no_data", "close": None, "daily_move_pct": None, "ranges": []}
        tr = (price_read(bars).get("trend") or {}).get("state") if bars else None
        return {"isin": i.isin, "name": i.name, "sector": i.sector, "rating": r.rating if r else None, "status": f["status"],
                "close": f["close"], "daily_move_pct": f["daily_move_pct"], "trend": tr,
                "long_term_score": r.long_term_score if r else None, "short_term_score": r.short_term_score if r else None,
                "label": LABEL, "history": [{"day": b.day.isoformat(), "close": round(float(b.close), 2)} for b in bars[-60:]],
                "cone": cone(closes), "ranges": f["ranges"]}

    @app.get("/stocks/{isin}/candles", response_model=S.CandlesOut)
    def stock_candles(isin: str, days: int = Query(22, ge=5, le=260), s: Session = Depends(db)):
        """Daily open-high-low-close for the last `days` trading days (candlestick chart)."""
        from ier.algos.series import load_ohlc
        instrument_or_404(s, isin)
        local_dir = cfg.get("local_dir", load_filings_config().get("local_dir"))
        rows = load_ohlc(isin, local_dir or None)[-days:]
        return {"isin": isin, "status": "ok" if rows else "no_data", "as_of": rows[-1]["day"] if rows else None,
                "candles": rows}

    @app.get("/stocks/{isin}/price-read", response_model=S.PriceReadOut)
    def stock_price_read(isin: str, s: Session = Depends(db)):
        """The share's price history in plain words: trend, returns, 52-week range, bumpiness, volume."""
        from ier.price_read import price_read
        instrument_or_404(s, isin)
        local_dir = cfg.get("local_dir", load_filings_config().get("local_dir"))
        bars, _ = load_price_bars(isin, local_dir or None)
        return {"isin": isin, **price_read(bars)}

    @app.get("/stocks/{isin}/invalidation", response_model=S.InvalidationOut)
    def stock_invalidation(isin: str, s: Session = Depends(db)):
        """Where each view would stop holding: a price review level and the long-term strengths to watch."""
        from ier import invalidation
        from ier.graph.company import rules_path_for
        from ier.rules.engine import evaluate, load_rules
        inst = s.scalar(select(Instrument).where(Instrument.isin == isin))
        if inst is None:
            raise HTTPException(404, f"unknown ISIN {isin!r}")
        path = rules_path_for(s, inst.id)
        res = evaluate(inst.id, path, s)
        local_dir = cfg.get("local_dir", load_filings_config().get("local_dir"))
        bars, _ = load_price_bars(isin, local_dir or None)
        values = {d["metric"]: d["value"] for d in res.details}
        return {"isin": isin, "price": invalidation.price_levels(bars),
                "long_term": invalidation.long_term_watch(res.details),
                "red_flags": invalidation.red_flag_watch(load_rules(path).get("red_flags") or [], values)}

    @app.get("/stocks/{isin}/history", response_model=S.HistoryOut)
    def stock_history(isin: str, limit: int = Query(60, ge=1, le=365), s: Session = Depends(db)):
        inst = s.scalar(select(Instrument).where(Instrument.isin == isin))
        if inst is None:
            raise HTTPException(404, f"unknown ISIN {isin!r}")
        rows = s.execute(
            select(Scorecard.run_date, Scorecard.long_term_score, Scorecard.short_term_score,
                   Scorecard.confidence, Signal.rating)
            .outerjoin(Signal, Signal.scorecard_id == Scorecard.id)
            .where(Scorecard.instrument_id == inst.id)
            .order_by(Scorecard.run_date.desc()).limit(limit)).all()
        points = [{"run_date": r.run_date, "long_term_score": r.long_term_score,
                   "short_term_score": r.short_term_score, "confidence": r.confidence,
                   "rating": r.rating} for r in reversed(rows)]
        return {"isin": isin, "items": points, **meta(len(points))}

    @app.get("/sectors", response_model=S.SectorsOut)
    def sectors(s: Session = Depends(db)):
        q, _ = stock_rows(s)
        groups: dict[str, list] = {}
        for r in s.execute(q.where(Instrument.sector.is_not(None))):
            groups.setdefault(r[0].sector, []).append(r)
        items = []
        for name in sorted(groups):
            rows = groups[name]
            scored = [r for r in rows if r.run_date is not None]
            longs = [r.long_term_score for r in scored if r.long_term_score is not None]
            shorts = [r.short_term_score for r in scored if r.short_term_score is not None]
            confs = [r.confidence for r in scored if r.confidence]
            versions = sorted({r.rules_version for r in scored if r.rules_version})
            newest = max(scored, key=lambda r: r.run_date) if scored else None
            oldest = min((r.run_date for r in scored), default=None)
            items.append({
                "sector": name,
                "industries": sorted({r[0].industry for r in rows if r[0].industry}),
                "stock_count": len(rows), "scored_count": len(scored),
                "avg_long_term_score": sum(longs) / len(longs) if longs else None,
                "avg_short_term_score": sum(shorts) / len(shorts) if shorts else None,
                "confidence": min(confs, key=lambda c: CONF_RANK.get(c, -1)) if confs else None,
                "confidence_counts": dict(Counter(confs)),
                "signal_counts": dict(Counter(r.rating for r in rows if r.rating)),
                "rules_version": newest.rules_version if newest else None,
                "rules_versions": versions, **fresh(oldest)})
        return {"items": items, **meta(len(items))}

    @app.get("/signals", response_model=S.SignalsOut)
    def signals(sector: str | None = None, rating: RATING | None = None,
                s: Session = Depends(db)):
        q, _ = stock_rows(s, sector)
        confs = {}
        items = []
        rows = [r for r in s.execute(q) if r.rating is not None and (rating is None or r.rating == rating)]
        card_ids = {r.sig_card for r in rows if r.sig_card}
        if card_ids:
            confs = dict(s.execute(select(Scorecard.id, Scorecard.confidence)
                                   .where(Scorecard.id.in_(card_ids))).all())
        for r in sorted(rows, key=lambda r: (r[0].name, r[0].isin)):
            items.append(signal_out(r, confs.get(r.sig_card)))
        return {"items": items, **meta(len(items))}

    # algorithm library -------------------------------------------------------------------
    def algo_info(a) -> dict:
        return {"id": a.id, "name": a.name, "family": a.family, "horizon": a.horizon,
                "min_history": a.min_history, "description": a.description,
                "band": list(a.band) if a.band else None, "has_chart": a.chart is not None}

    def algo_or_404(algo_id: str):
        load_all()
        try:
            return algo_registry.get(algo_id)
        except KeyError:
            raise HTTPException(404, f"unknown algorithm {algo_id!r}") from None

    def composite_out(c) -> dict | None:
        return None if c is None else {"long": c.long, "short": c.short, "confidence": c.confidence,
                                       "agreement": c.agreement, "n_available": c.n_available, "n_total": c.n_total}

    def instrument_or_404(s: Session, isin: str) -> Instrument:
        inst = s.scalar(select(Instrument).where(Instrument.isin == isin))
        if inst is None:
            raise HTTPException(404, f"unknown ISIN {isin!r}")
        return inst

    @app.get("/algos", response_model=S.AlgoCatalogue)
    def algos_catalogue(s: Session = Depends(db)):
        load_all()
        a_cfg = load_algo_config()
        items = [algo_info(a) for a in algo_registry.all_algorithms()]
        return {"items": items, "count": len(items), "blend_weight": a_cfg["blend_weight"],
                "max_blend_weight": a_cfg["max_blend_weight"], "notes": a_cfg["notes"],
                "macro_sectors": list(s.scalars(select(Instrument.macro_sector).where(Instrument.macro_sector.is_not(None))
                                                .distinct().order_by(Instrument.macro_sector)))}

    @app.get("/stocks/{isin}/algos", response_model=S.StockAlgosOut)
    def stock_algos(isin: str, s: Session = Depends(db)):
        inst = instrument_or_404(s, isin)
        load_all()
        rows = latest_results(s, inst.id)
        a_cfg = load_algo_config()
        card = s.scalars(select(Scorecard).where(Scorecard.instrument_id == inst.id)
                         .order_by(Scorecard.run_date.desc(), Scorecard.id.desc()).limit(1)).first()
        items = []
        for algo in algo_registry.all_algorithms():
            r = rows.get(algo.id)
            if r is not None:
                items.append({"algo_id": algo.id, "name": algo.name, "family": algo.family, "horizon": algo.horizon,
                              "score": r.score, "value": r.value, "reason": r.reason, "as_of": r.as_of})
        as_of = max((r.as_of for r in rows.values()), default=None)
        return {"isin": isin, **fresh(as_of),
                "composite": composite_out(latest_composite(s, inst.id, a_cfg)),
                "rules": {"long": card.rules_long_score if card else None, "short": card.rules_short_score if card else None},
                "with_algorithms": {"long": card.long_term_score if card else None,
                                    "short": card.short_term_score if card else None,
                                    "weight": card.algo_weight if card else None},
                "items": items}

    @app.get("/stocks/{isin}/algos/{algo_id}/series", response_model=S.ChartOut)
    def algo_series(isin: str, algo_id: str, points: int = Query(252, ge=20, le=756), s: Session = Depends(db)):
        inst = instrument_or_404(s, isin)
        algo = algo_or_404(algo_id)
        a_cfg = load_algo_config()
        local_dir = cfg.get("local_dir", load_filings_config().get("local_dir"))
        bars, _ = load_price_bars(isin, local_dir or None)
        index_id = a_cfg["sector_index"].get(inst.macro_sector) if inst.macro_sector else None
        ctx = Ctx(bars=bars, isin=isin, cfg={**a_cfg, "points": points},
                  index_bars=load_index_bars(s, index_id) if index_id else None,
                  peer_momentum=peer_momentum(s, inst.macro_sector) if inst.macro_sector else None)
        if not bars:
            return {"dates": [], "panels": [], "markers": [], "caption": "needs daily prices", "as_of": None}
        if algo.chart is None:
            return {"dates": [], "panels": [], "markers": [], "caption": algo.compute(ctx).reason, "as_of": None}
        return algo.chart(ctx)

    @app.get("/sectors/{macro}/algos", response_model=S.SectorAlgosOut)
    def sector_algos(macro: str, s: Session = Depends(db)):
        load_all()
        a_cfg = load_algo_config()
        insts = s.scalars(select(Instrument).where(Instrument.macro_sector == macro).order_by(Instrument.name, Instrument.isin)).all()
        items = []
        for inst in insts:
            rows = latest_results(s, inst.id)
            fam: dict[str, list[float]] = {}
            for algo_id, r in rows.items():
                if r.score is not None:
                    fam.setdefault(algo_registry.get(algo_id).family, []).append(r.score)
            items.append({"isin": inst.isin, "name": inst.name, "as_of": max((r.as_of for r in rows.values()), default=None),
                          "composite": composite_out(latest_composite(s, inst.id, a_cfg)),
                          "family_scores": {k: round(sum(v) / len(v), 2) for k, v in sorted(fam.items())}})
        return {"macro_sector": macro, "items": items, "count": len(items)}

    @app.get("/algos/{algo_id}/universe", response_model=S.UniverseOut)
    def algo_universe(algo_id: str, s: Session = Depends(db)):
        algo = algo_or_404(algo_id)
        q = (select(Instrument, AlgoScore).join(AlgoScore, AlgoScore.instrument_id == Instrument.id)
             .where(AlgoScore.algo_id == algo_id).order_by(AlgoScore.as_of.desc(), AlgoScore.id.desc()))
        seen: dict[int, tuple] = {}
        for inst, row in s.execute(q):
            seen.setdefault(inst.id, (inst, row))
        items = [{"isin": i.isin, "name": i.name, "macro_sector": i.macro_sector, "score": r.score, "value": r.value,
                  "reason": r.reason, "as_of": r.as_of} for i, r in seen.values()]
        items.sort(key=lambda x: (-(x["score"] if x["score"] is not None else -1), x["name"]))
        return {"algo": algo_info(algo), "items": items, "count": len(items)}

    return app


app = create_app()

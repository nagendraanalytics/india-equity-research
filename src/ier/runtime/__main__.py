"""`python -m ier.runtime`: the operator's launcher for the autonomous runtime.

    python -m ier.runtime load-classification path/to/classification.csv
    python -m ier.runtime load-cap-class path/to/cap_class.csv
    python -m ier.runtime seed "Information Technology"
    python -m ier.runtime plan "Information Technology" [--run-id ID]
    python -m ier.runtime workers [--sector N] [--industry N] [--company N] [--drain] [--timeout S]
    python -m ier.runtime watch [--interval S] [--sector N] [--industry N] [--company N]
    python -m ier.runtime purge-tier3 [--apply]

`workers` runs until Ctrl-C (SIGINT/SIGTERM), or with --drain until no runnable job is left.
It registers the company, sector and industry handlers (ier.graph.company) and, when a company
run finishes, the signal hook. Database: IER_DATABASE_URL (see ier.db.session).
Research labels only: nothing here places an order.
"""
from __future__ import annotations

import argparse
import os
import signal
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from ier.db import session as db_session
from ier.db.models import Job
from ier.runtime import queue as queue_mod
from ier.runtime.worker import run_workers

POLL_SECONDS = 0.2


def _active(session: Session) -> tuple[int, int]:
    """(running jobs, queued jobs a worker could claim right now: due, parent done).

    ONE statement, so one snapshot: two reads could straddle a claim or a completion and
    report "nothing left" while a job is in flight.
    """
    parent = aliased(Job)
    parent_done = select(parent.id).where(parent.id == Job.depends_on,
                                          parent.status.in_(queue_mod.SETTLED))
    now = datetime.now(timezone.utc)
    running = select(func.count(Job.id)).where(Job.status == queue_mod.RUNNING).scalar_subquery()
    runnable = select(func.count(Job.id)).where(
        Job.status == queue_mod.QUEUED,
        or_(Job.scheduled_at.is_(None), Job.scheduled_at <= now),
        or_(Job.depends_on.is_(None), parent_done.exists())).scalar_subquery()
    r, q = session.execute(select(running, runnable)).one()
    return int(r), int(q)


def _counts(session: Session) -> dict[str, int]:
    """Jobs by status, plus `backoff`: queued jobs not yet due (retry backoff, or a per-day
    compute cap rescheduled to the next UTC midnight); they are part of `queued`."""
    rows = dict(session.execute(select(Job.status, func.count(Job.id)).group_by(Job.status)).all())
    out = {s: int(rows.get(s, 0)) for s in (queue_mod.QUEUED, queue_mod.RUNNING,
                                            queue_mod.DONE, queue_mod.FAILED)}
    out["backoff"] = int(session.scalar(select(func.count(Job.id)).where(
        Job.status == queue_mod.QUEUED,
        Job.scheduled_at > datetime.now(timezone.utc))) or 0)
    return out


def run_until_drained(session_factory: Callable[[], Session], tiers: dict[str, int], *,
                      handlers: dict | None = None, timeout: float = 3600.0,
                      config: dict | None = None, grace: float = 10.0,
                      stop: threading.Event | None = None) -> dict:
    """Run workers until no job is running and none is runnable, then stop them.

    A job whose parent failed is runnable (the parent's output is optional). Jobs waiting on a
    retry backoff (or a per-day cap reschedule) still in the future are not runnable: they stay
    queued and are reported as `backoff`. Returns the job counts by status (plus `backoff`)
    and `timed_out` (True if `timeout` seconds passed first, or the workers halted early on a
    compute cap with runnable jobs left). Workers are stopped (they finish an in-flight job
    first, waiting at most `grace` seconds).
    """
    stop = stop or threading.Event()
    halt = threading.Event()
    thread = threading.Thread(
        target=run_workers, args=(tiers, stop), daemon=True, name="ier-run-workers",
        kwargs=dict(session_factory=session_factory, handlers=handlers, halt=halt,
                    config=config, poll_interval=POLL_SECONDS))
    thread.start()
    deadline = time.monotonic() + timeout
    timed_out = False
    try:
        while True:
            with session_factory() as s:
                running, runnable = _active(s)
            if not running and not runnable:
                break
            if halt.is_set() or stop.is_set():
                timed_out = halt.is_set()
                break
            if time.monotonic() >= deadline:
                timed_out = True
                break
            time.sleep(POLL_SECONDS)
    finally:
        stop.set()
        thread.join(grace)
    with session_factory() as s:
        counts = _counts(s)
    return {**counts, "timed_out": timed_out}


def _tiers_from_args(args) -> dict[str, int]:
    cfg = dict(queue_mod.load_config().get("workers", {}))
    for name in ("sector", "industry", "company"):
        n = getattr(args, name)
        if n is not None:
            cfg[name] = n
    return {k: int(v) for k, v in cfg.items() if int(v) > 0}


def _kite_prices(args, factory, *, client=None, now_fn=None) -> int:
    """`kite-prices`: fetch daily candles once, or every --loop minutes. Read-only; prints one
    line per company. A rejected or expired session stops the run with a clear message."""
    from ier.tools import exchange_filings, zerodha
    now_fn = now_fn or (lambda: datetime.now(timezone.utc))
    cfg = zerodha.load_config()
    local_dir = exchange_filings.load_config().get("local_dir")
    if not local_dir:
        sys.exit("error: set local_dir in src/ier/tools/config/exchange_filings.yaml first")
    symbols = [s for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    if args.loop is not None and args.loop < 5:
        sys.exit("error: --loop must be at least 5 minutes")
    stop = threading.Event()
    if client is None:
        signal.signal(signal.SIGINT, lambda *_: stop.set())
    while True:
        try:
            if client is None:
                key, token = zerodha.load_token(zerodha.token_path(cfg), now_fn())
                use = zerodha.KiteClient(key, token, min_gap=float(cfg["min_gap_seconds"]))
            else:
                use = client
            with factory() as s:
                results = zerodha.fetch_prices(s, use, cfg, local_dir, now=now_fn(), symbols=symbols,
                                               include_today=args.intraday, days=args.days)
        except zerodha.KiteError as exc:
            print(f"error: {exc}")
            return 1
        for r in results:
            tail = r["error"] or f"{r['rows']} rows, as of {r['asof']}"
            print(f"{r['symbol']:<9} {r['isin'] or '-':<13} {r['status']:<9} {tail}")
        if args.loop is None or stop.is_set():
            return 1 if any(r["status"] == "error" for r in results) else 0
        print(f"next refresh in {args.loop:g} min; Ctrl-C to stop")
        stop.wait(args.loop * 60)
        if stop.is_set():
            return 0


def _nse_prices(args, factory, *, client=None, now_fn=None) -> int:
    """`nse-prices`: bring every company's daily price file up to date from NSE's public end-of-day files,
    once or every --loop minutes. Read-only; prints one line per company."""
    from ier.tools import exchange_filings, nse_prices
    now_fn = now_fn or (lambda: datetime.now(timezone.utc))
    cfg = nse_prices.load_config()
    local_dir = exchange_filings.load_config().get("local_dir")
    if not local_dir:
        sys.exit("error: set local_dir in src/ier/tools/config/exchange_filings.yaml first")
    Path(local_dir).expanduser().mkdir(parents=True, exist_ok=True)
    symbols = [s for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    if args.loop is not None and args.loop < 5:
        sys.exit("error: --loop must be at least 5 minutes")
    stop = threading.Event()
    if client is None:
        signal.signal(signal.SIGINT, lambda *_: stop.set())
    while True:
        try:
            use = client or nse_prices.NseClient(min_gap=float(cfg["min_gap_seconds"]), user_agent=cfg["user_agent"],
                                                 timeout=float(cfg["timeout_seconds"]))
            with factory() as s:
                results = nse_prices.update_prices(s, use, cfg, local_dir, now=now_fn(), symbols=symbols, days=args.days)
        except nse_prices.NseError as exc:
            print(f"error: {exc}")
            return 1
        for r in results:
            tail = r["error"] or f"{r['rows']} rows, as of {r['asof']}"
            print(f"{r['symbol']:<12} {r['isin'] or '-':<13} {r['status']:<9} {tail}")
        if args.loop is None or stop.is_set():
            return 1 if any(r["status"] == "error" for r in results) else 0
        print(f"next refresh in {args.loop:g} min; Ctrl-C to stop")
        stop.wait(args.loop * 60)
        if stop.is_set():
            return 0


def _tapetide_financials(args, factory, *, client=None) -> int:
    """`tapetide-financials`: load quarterly results, ratios and shareholding (with filing dates) from the
    Tapetide REST API as Facts. Needs IER_TAPETIDE_TOKEN. Read-only; prints one line per company."""
    from ier.tools import tapetide
    symbols = [s for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    try:
        use = client or tapetide.TapetideClient()
    except tapetide.TapetideError as exc:
        print(f"error: {exc}")
        return 1
    with factory() as s:
        results = tapetide.update_all(s, use, symbols=symbols)
        s.commit()
    for r in results:
        tail = r["error"] or f"{r['saved']} new figures"
        print(f"{r['symbol']:<12} {r['isin'] or '-':<13} {r['status']:<8} {tail}")
    ok = sum(r["status"] == "ok" for r in results)
    print(f"{ok} of {len(results)} companies loaded")
    return 1 if any(r["status"] == "error" for r in results) else 0


def _bse_codes(args, factory, *, client=None) -> int:
    """`bse-codes`: fill each company's BSE scrip code (needed by bse-filings) from BSE's scrip list by ISIN."""
    from ier.tools import bse_filings
    try:
        with factory() as s:
            res = bse_filings.load_bse_codes(s, client or bse_filings.BseClient())
            s.commit()
    except bse_filings.BseError as exc:
        print(f"error: {exc}")
        return 1
    print(f"BSE codes set: {res['set']}; already had one: {res['already']}; not on BSE's list: {res['not_found']}")
    return 0


def _bse_filings(args, factory, *, client=None, now_fn=None) -> int:
    """`bse-filings`: download missing quarterly results PDFs from BSE into each company's folder.
    Read-only; prints one line per company."""
    from ier.tools import bse_filings, exchange_filings
    now_fn = now_fn or (lambda: datetime.now(timezone.utc))
    local_dir = exchange_filings.load_config().get("local_dir")
    if not local_dir:
        sys.exit("error: set local_dir in src/ier/tools/config/exchange_filings.yaml first")
    Path(local_dir).expanduser().mkdir(parents=True, exist_ok=True)
    symbols = [s for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    with factory() as s:
        results = bse_filings.update_filings(s, client or bse_filings.BseClient(), local_dir, now=now_fn(), symbols=symbols)
    for r in results:
        tail = f"{r['files']} new file(s); {r['error']}" if r["error"] and r["files"] else (r["error"] or f"{r['files']} new file(s)")
        print(f"{r['symbol']:<12} {r['isin'] or '-':<13} {r['status']:<9} {tail}")
    return 1 if any(r["status"] in ("blocked", "error") for r in results) else 0


def _bse_events(args, factory, *, client=None, now_fn=None) -> int:
    """`bse-events`: record corporate-action announcements from BSE as events. Never changes a listing status."""
    from ier.tools import bse_announcements, bse_filings
    now_fn = now_fn or (lambda: datetime.now(timezone.utc))
    symbols = [s for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    with factory() as s:
        res = bse_announcements.update_events(s, client or bse_filings.BseClient(), now=now_fn(), days=args.days, symbols=symbols)
        s.commit()
    print(f"{res['companies']} companies read; {res['events']} corporate-action announcements recorded")
    for e in res["errors"]:
        print(f"  {e}")
    return 1 if res["errors"] else 0


def _bse_shareholding(args, factory, *, client=None, now_fn=None) -> int:
    """`bse-shareholding`: store each company's latest promoter pledging (percent of promoter shares pledged)
    from BSE's shareholding-pattern filing as a Fact. Read-only towards BSE; safe to repeat."""
    from ier.tools import bse_filings, bse_shareholding
    now_fn = now_fn or (lambda: datetime.now(timezone.utc))
    symbols = [s for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    with factory() as s:
        res = bse_shareholding.update_pledging(s, client or bse_filings.BseClient(), now=now_fn(), symbols=symbols)
        s.commit()
    print(f"{res['companies']} companies read; {res['facts']} new promoter-pledging facts stored")
    for e in res["errors"]:
        print(f"  {e}")
    return 1 if res["errors"] else 0


def _nse_filings(args, factory, *, client=None, now_fn=None) -> int:
    """`nse-filings`: download missing quarterly results and annual reports from NSE into each company's
    folder, once or every --loop minutes. Read-only; prints one line per company and kind."""
    from ier.tools import exchange_filings, nse_filings
    now_fn = now_fn or (lambda: datetime.now(timezone.utc))
    cfg = nse_filings.load_config()
    local_dir = exchange_filings.load_config().get("local_dir")
    if not local_dir:
        sys.exit("error: set local_dir in src/ier/tools/config/exchange_filings.yaml first")
    Path(local_dir).expanduser().mkdir(parents=True, exist_ok=True)
    symbols = [s for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    kinds = ("results", "annual") if args.kind == "all" else (args.kind,)
    if args.loop is not None and args.loop < 5:
        sys.exit("error: --loop must be at least 5 minutes")
    stop = threading.Event()
    if client is None:
        signal.signal(signal.SIGINT, lambda *_: stop.set())
    while True:
        try:
            use = client or nse_filings.NseFilingsClient(cfg)
            with factory() as s:
                results = nse_filings.update_filings(s, use, cfg, local_dir, now=now_fn(), symbols=symbols, kinds=kinds)
        except nse_filings.NseError as exc:
            print(f"error: {exc}")
            return 1
        for r in results:
            tail = r["error"] or f"{r['files']} new file(s)"
            print(f"{r['symbol']:<12} {r['isin'] or '-':<13} {r['kind']:<8} {r['status']:<9} {tail}")
        bad = any(r["status"] in ("blocked", "error") for r in results)
        if args.loop is None or stop.is_set():
            return 1 if bad else 0
        print(f"next refresh in {args.loop:g} min; Ctrl-C to stop")
        stop.wait(args.loop * 60)
        if stop.is_set():
            return 0


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m ier.runtime", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    lc = sub.add_parser("load-classification", help="load the NSE/BSE classification CSV")
    lc.add_argument("csv", type=Path)
    lcc = sub.add_parser("load-cap-class", help="load Large/Mid/Small classes (isin,cap_class or AMFI CSV)")
    lcc.add_argument("csv", type=Path)
    lcc.add_argument("--default-small", action="store_true",
                     help="afterwards set Small on every instrument still without a class "
                          "(only when the CSV holds the full Large and Mid lists)")
    us = sub.add_parser("universe-stats", help="set real listing dates and average daily traded value (decides universe membership)")
    us.add_argument("--listing-file", default=None, help="NSE EQUITY_L.csv (ISIN NUMBER, DATE OF LISTING)")
    us.add_argument("--fetch-listing", action="store_true", help="download EQUITY_L.csv from NSE's archive host first")
    us.add_argument("--local-dir", default=None, help="folder holding <ISIN>/prices__nse__*.csv (default: config local_dir)")
    us.add_argument("--sessions", type=int, default=20, help="trading sessions averaged (default 20)")
    ps = sub.add_parser("price-scores", help="score every company from its price file (no LLM, no filings)")
    ps.add_argument("--sector", default=None, help="one macro sector (default: all)")
    ps.add_argument("--local-dir", default=None, help="folder holding <ISIN>/prices__nse__*.csv (default: config local_dir)")
    bk = sub.add_parser("backtest", help="Time Machine: did high price-based scores go on to beat low ones? (no LLM, read-only)")
    bk.add_argument("--local-dir", default=None, help="folder holding <ISIN>/prices__nse__*.csv (default: config local_dir)")
    bk.add_argument("--which", choices=("short", "long"), default="short", help="which composite score to test (default: short)")
    bk.add_argument("--horizons", default="21,63", help="trading days ahead to measure, comma separated (default: 21,63)")
    bk.add_argument("--step", type=int, default=21, help="trading days between scoring dates (default: 21)")
    bk.add_argument("--buckets", type=int, default=5, help="equal score groups (default: 5)")
    bk.add_argument("--min-bars", type=int, default=200, help="price history a company needs before its first scoring date (default: 200)")
    bk.add_argument("--each", action="store_true", help="test every algorithm on its own instead of the combined score")
    bk.add_argument("--min-names", type=int, default=20, help="skip dates with fewer scored companies (default: 20)")
    ml = sub.add_parser("model-lab", help="Which way of reading past prices judged later moves best? Walk-forward test of several models (no LLM, read-only)")
    ml.add_argument("--local-dir", default=None, help="folder holding <ISIN>/prices__nse__*.csv (default: config local_dir)")
    ml.add_argument("--horizon", type=int, default=21, help="trading days ahead to judge (default: 21)")
    ml.add_argument("--step", type=int, default=5, help="trading days between rows used for training (default: 5)")
    ml.add_argument("--test-step", type=int, default=10, help="trading days between test dates (default: 10)")
    ml.add_argument("--with-score", action="store_true", help="also test our existing price-based short-term score (slower)")
    sub.add_parser("send-digest", help="WhatsApp each opted-in person what changed on their watchlist (once a day)")
    se = sub.add_parser("send-email-digest", help="email each opted-in person their watchlist summary (morning or evening)")
    se.add_argument("--slot", choices=("morning", "evening"), required=True)
    sd = sub.add_parser("seed", help="create the agent tree for one macro sector")
    sd.add_argument("macro_sector")
    pl = sub.add_parser("plan", help="enqueue one run over the seeded agent tree")
    pl.add_argument("macro_sector")
    pl.add_argument("--run-id", default=None)
    pl.add_argument("--cap", choices=("Large", "Mid", "Small"), default=None, help="only companies of this market-cap class")
    pl.add_argument("--limit", type=int, default=None, metavar="N", help="queue at most N companies (a batch)")
    pl.add_argument("--skip-done", action="store_true", help="leave out companies already queued by an earlier run")
    wk = sub.add_parser("workers", help="start the workers")
    for name in ("sector", "industry", "company"):
        wk.add_argument(f"--{name}", type=int, default=None, metavar="N",
                        help=f"worker threads for the {name} tier (default: config/runtime.yaml)")
    wk.add_argument("--drain", action="store_true", help="exit when no runnable job is left")
    wk.add_argument("--timeout", type=float, default=3600.0, help="--drain: give up after S seconds")
    wa = sub.add_parser("watch", help="run workers and queue a company run when its filings folder changes")
    for name in ("sector", "industry", "company"):
        wa.add_argument(f"--{name}", type=int, default=None, metavar="N")
    wa.add_argument("--interval", type=float, default=15.0, help="seconds between folder scans")
    sub.add_parser("kite-login", help="log in to Zerodha (read-only price data); needed once a day")
    kp = sub.add_parser("kite-prices", help="download daily prices from Zerodha into each company's folder")
    kp.add_argument("--symbols", default=None, help="comma-separated NSE symbols (default: config/zerodha.yaml)")
    kp.add_argument("--days", type=int, default=None, help="calendar days of history (default: config)")
    kp.add_argument("--intraday", action="store_true",
                    help="include today's unfinished candle (every change re-runs the company: costs model tokens)")
    kp.add_argument("--loop", type=float, default=None, metavar="MINUTES",
                    help="repeat every MINUTES (at least 5) until Ctrl-C")
    npx = sub.add_parser("nse-prices", help="download daily prices from NSE's public end-of-day files into each company's folder")
    npx.add_argument("--symbols", default=None, help="comma-separated NSE symbols (default: every company with an NSE code)")
    npx.add_argument("--days", type=int, default=None, help="calendar days of history for a company with none (default: config)")
    npx.add_argument("--loop", type=float, default=None, metavar="MINUTES", help="repeat every MINUTES (at least 5) until Ctrl-C")
    nfl = sub.add_parser("nse-filings", help="download quarterly results and annual reports from NSE into each company's folder")
    nfl.add_argument("--symbols", default=None, help="comma-separated NSE symbols (default: every company with an NSE code)")
    nfl.add_argument("--kind", choices=("results", "annual", "all"), default="all", help="which filings to fetch (default: all)")
    nfl.add_argument("--loop", type=float, default=None, metavar="MINUTES", help="repeat every MINUTES (at least 5) until Ctrl-C")
    sub.add_parser("bse-codes", help="fill each company's BSE scrip code from BSE's scrip list (by ISIN)")
    bsf = sub.add_parser("bse-filings", help="download quarterly results PDFs from BSE into each company's folder")
    bsf.add_argument("--symbols", default=None, help="comma-separated NSE symbols (default: every company with an NSE code)")
    bse_ev = sub.add_parser("bse-events", help="record mergers, offers, acquisitions and delistings from BSE announcements as corporate events")
    bse_ev.add_argument("--symbols", default=None, help="comma-separated NSE symbols (default: every company with a BSE code)")
    bse_ev.add_argument("--days", type=int, default=30, help="how many days back to read (default: 30)")
    bse_sh = sub.add_parser("bse-shareholding", help="store promoter pledging from BSE shareholding-pattern filings as Facts")
    bse_sh.add_argument("--symbols", default=None, help="comma-separated NSE symbols (default: every company with a BSE code)")
    tpf = sub.add_parser("tapetide-financials", help="load quarterly results, ratios and shareholding from the Tapetide API as Facts")
    tpf.add_argument("--symbols", default=None, help="comma-separated NSE symbols (default: every company with an NSE code)")
    sub.add_parser("repair-periods", help="fix each fact's period end date from its period label (Indian fiscal year); safe to repeat")
    sub.add_parser("rescore", help="refresh scores and signals from the facts now saved, keeping the written claims (no model calls)")
    sub.add_parser("derive-facts", help="work out operating margin, revenue growth and debt/equity from facts already saved (no model calls)")
    cl = sub.add_parser("corporate-links", help="load parent/subsidiary ties from a CSV (nse_code,relation,related_name,ownership_pct,note,source_url)")
    cl.add_argument("csv", help="path to the CSV file")
    cs = sub.add_parser("corporate-status", help="mark a company merged, delisted, suspended or active, and record why")
    cs.add_argument("isin"); cs.add_argument("status", choices=("active", "merged", "delisted", "suspended"))
    cs.add_argument("--note", default=None, help="what happened, e.g. 'Merged into HDFC Bank on 2023-07-01'")
    ce = sub.add_parser("corporate-event", help="record a merger, offer or similar event for a company")
    ce.add_argument("isin"); ce.add_argument("kind"); ce.add_argument("title")
    ce.add_argument("--status", default="pending", choices=("pending", "completed", "withdrawn"))
    ce.add_argument("--date", default=None, help="YYYY-MM-DD"); ce.add_argument("--url", default=None)
    pt = sub.add_parser("purge-tier3", help="delete Facts from Tier 3 sources (dry run unless --apply)")
    pt.add_argument("--apply", action="store_true", help="really delete (default: dry run)")
    return p


def main(argv: list[str] | None = None, *, session_factory: Callable[[], Session] | None = None,
         handlers: dict | None = None) -> int:
    args = _parser().parse_args(argv)
    factory = session_factory or db_session.get_session
    if args.command == "load-classification":
        from ier.taxonomy.loader import load_classification
        with factory() as s:
            n = load_classification(args.csv, s)
            s.commit()
        print(f"loaded {n} instruments from {args.csv}")
    elif args.command == "load-cap-class":
        from ier.taxonomy.cap_class import load_cap_class, mark_unclassified_small
        with factory() as s:
            res = load_cap_class(args.csv, s)
            small = mark_unclassified_small(s) if args.default_small else None
            s.commit()
        print(f"set cap_class on {res.updated} instruments from {args.csv}")
        if small is not None:
            print(f"set Small on {small} unclassified instruments")
        if res.unknown_isins:
            print(f"not in the database ({len(res.unknown_isins)}): {', '.join(res.unknown_isins)}")
    elif args.command == "universe-stats":
        from ier.tools import exchange_filings
        from ier.universe import stats
        local_dir = args.local_dir or exchange_filings.load_config().get("local_dir")
        if not local_dir:
            sys.exit("error: pass --local-dir or set local_dir in src/ier/tools/config/exchange_filings.yaml")
        listing = args.listing_file
        if args.fetch_listing:
            import tempfile
            try:
                listing = str(stats.fetch_listing_file(Path(tempfile.mkdtemp()) / "EQUITY_L.csv"))
            except ValueError as exc:
                sys.exit(f"error: {exc}")
        with factory() as s:
            if listing:
                try:
                    res = stats.load_listing_dates(Path(listing), s)
                except (OSError, ValueError) as exc:
                    sys.exit(f"error: {exc}")
                print(f"listing date set on {res.updated} instruments ({res.unknown} ISINs not in the database)")
            n = stats.compute_avg_daily_value(s, local_dir, sessions=args.sessions)
            s.commit()
        print(f"average daily value set on {n} instruments")
    elif args.command == "price-scores":
        from ier.runtime import price_scores
        from ier.tools import exchange_filings
        local_dir = args.local_dir or exchange_filings.load_config().get("local_dir")
        if not local_dir:
            sys.exit("error: pass --local-dir or set local_dir in src/ier/tools/config/exchange_filings.yaml")
        with factory() as s:
            res = price_scores.score_all(s, local_dir, args.sector)
            s.commit()
        print(f"scored {res.scored} companies from prices; {res.no_prices} have no price file")
    elif args.command == "backtest":
        from ier.algos import backtest as bt
        from ier.algos.config import load_algo_config
        from ier.algos.series import load_index_bars, load_price_bars
        from ier.db.models import Instrument
        from ier.tools import exchange_filings
        local_dir = args.local_dir or exchange_filings.load_config().get("local_dir")
        if not local_dir:
            sys.exit("error: pass --local-dir or set local_dir in src/ier/tools/config/exchange_filings.yaml")
        try:
            horizons = tuple(int(x) for x in args.horizons.split(",") if x.strip())
        except ValueError:
            sys.exit("error: --horizons must be whole numbers like 21,63")
        cfg = load_algo_config()
        bars, index = {}, {}
        with factory() as s:
            cache: dict[str, list] = {}
            for inst in s.scalars(select(Instrument).order_by(Instrument.id)).all():
                b, _ = load_price_bars(inst.isin, local_dir)
                if not b:
                    continue
                bars[inst.isin] = b
                sid = cfg["sector_index"].get(inst.macro_sector) if inst.macro_sector else None
                if sid:
                    if sid not in cache:
                        cache[sid] = load_index_bars(s, sid)
                    index[inst.isin] = cache[sid]
        if not bars:
            sys.exit("error: no price files found")
        depth = sorted(len(v) for v in bars.values())
        print(f"{len(bars)} companies with prices; history {depth[0]} to {depth[-1]} trading days "
              f"(median {depth[len(depth) // 2]}); testing the {args.which}-term score")
        if args.each:
            from ier.algos.registry import all_algorithms
            each = bt.per_algorithm(bars, horizons=horizons, step=args.step, n_buckets=args.buckets,
                                    min_bars=args.min_bars, min_names=args.min_names, index_bars=index)
            print(bt.format_each(each, {a.id: (a.name, a.family) for a in all_algorithms()}, step=args.step))
            return 0
        res = bt.backtest(bars, horizons=horizons, step=args.step, n_buckets=args.buckets,
                          min_bars=args.min_bars, min_names=args.min_names, which=args.which, index_bars=index)
        print(bt.format_report(res, step=args.step))
    elif args.command == "model-lab":
        from ier.algos import model_lab as ml
        from ier.algos.series import load_price_bars
        from ier.db.models import Instrument
        from ier.tools import exchange_filings
        local_dir = args.local_dir or exchange_filings.load_config().get("local_dir")
        if not local_dir:
            sys.exit("error: pass --local-dir or set local_dir in src/ier/tools/config/exchange_filings.yaml")
        bars = {}
        with factory() as s:
            for inst in s.scalars(select(Instrument).order_by(Instrument.id)).all():
                b, _ = load_price_bars(inst.isin, local_dir)
                if b:
                    bars[inst.isin] = b
        if not bars:
            sys.exit("error: no price files found")
        depth = sorted(len(v) for v in bars.values())
        print(f"{len(bars)} companies with prices; history {depth[0]} to {depth[-1]} trading days (median {depth[len(depth) // 2]})")
        score_fn = None
        if args.with_score:
            from ier.algos.backtest import default_score_fn
            score_fn = default_score_fn(which="short")
        res = ml.run_lab(bars, horizon=args.horizon, step=args.step, test_step=args.test_step, score_fn=score_fn)
        print(ml.format_report(res, horizon=args.horizon, test_step=args.test_step, coverage=ml.range_coverage(bars)))
    elif args.command == "send-digest":
        from ier import digest
        send = digest.sender_from_env()
        if send is None:
            sys.exit("WhatsApp is not configured (set IER_WHATSAPP_TOKEN and IER_WHATSAPP_PHONE_ID); nothing sent")
        from ier.tools import exchange_filings
        print("digest:", digest.run(factory, send, local_dir=exchange_filings.load_config().get("local_dir") or None))
    elif args.command == "send-email-digest":
        from ier import email_digest
        send = email_digest.sender_from_env()
        if send is None:
            sys.exit("Email is not configured (set IER_SMTP_USER and IER_SMTP_PASSWORD); nothing sent")
        from ier.tools import exchange_filings
        print("email digest:", email_digest.run(factory, send, args.slot, local_dir=exchange_filings.load_config().get("local_dir") or None))
    elif args.command == "seed":
        from ier.runtime.events import seed_agents
        with factory() as s:
            created = seed_agents(s, args.macro_sector)
            from ier.sources.service import seed_source_agents
            created += seed_source_agents(s)
            s.commit()
        print(f"seeded {created} new agents for {args.macro_sector!r}")
    elif args.command == "plan":
        from ier.graph.company import plan_run
        run_id = args.run_id or f"run-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
        with factory() as s:
            try:
                jobs = plan_run(s, args.macro_sector, run_id, cap_class=args.cap,
                                limit=args.limit, skip_done=args.skip_done)
            except ValueError as exc:
                sys.exit(f"error: {exc}")
            s.commit()
        print(f"run {run_id}: {len(jobs)} jobs queued for {args.macro_sector!r}")
    elif args.command == "repair-periods":
        from ier.agents.fundamentals import repair_period_ends
        with factory() as s:
            n = repair_period_ends(s)
            s.commit()
        print(f"period end dates fixed on {n} facts")
    elif args.command == "rescore":
        from ier.rescore import rescore_all
        from ier.tools import exchange_filings
        local_dir = exchange_filings.load_config().get("local_dir") or None
        with factory() as s:
            n = rescore_all(s, local_dir=local_dir)
            s.commit()
        print(f"scores and signals refreshed for {n} companies")
    elif args.command == "derive-facts":
        from ier.agents.fundamentals import derive_all
        with factory() as s:
            r = derive_all(s)
            s.commit()
        print(f"derived {r['added']} new facts across {r['companies']} companies")
    elif args.command == "corporate-links":
        from ier import corporate
        with factory() as s:
            r = corporate.load_links_csv(s, args.csv)
            s.commit()
        print(f"links added: {r['added']}; companies not found: {r['unknown_company']}")
    elif args.command == "corporate-status":
        from ier import corporate
        with factory() as s:
            corporate.set_status(s, args.isin, args.status, args.note)
            s.commit()
        print(f"{args.isin}: status is now {args.status}")
    elif args.command == "corporate-event":
        from datetime import date as _date
        from ier import corporate
        with factory() as s:
            corporate.add_event(s, args.isin, kind=args.kind, title=args.title, status=args.status,
                                event_date=_date.fromisoformat(args.date) if args.date else None, source_url=args.url)
            s.commit()
        print(f"{args.isin}: recorded {args.kind} ({args.status})")
    elif args.command == "purge-tier3":
        from ier.agents.fundamentals import purge_tier3_facts
        with factory() as s:
            r = purge_tier3_facts(s, apply=args.apply)
            s.commit()
        if args.apply:
            print(f"deleted {r['deleted']} of {r['found']} Tier 3 facts "
                  f"({r['kept_cited']} kept: cited by evidence links)")
        else:
            print(f"dry run: {r['found']} Tier 3 facts found ({r['kept_cited']} cited by evidence "
                  "links, would be kept); re-run with --apply to delete")
    elif args.command == "kite-login":
        from ier.tools import zerodha
        return zerodha.login_flow(os.environ, zerodha.load_config())
    elif args.command == "kite-prices":
        return _kite_prices(args, factory)
    elif args.command == "bse-codes":
        return _bse_codes(args, factory)
    elif args.command == "bse-events":
        return _bse_events(args, factory)
    elif args.command == "bse-shareholding":
        return _bse_shareholding(args, factory)
    elif args.command == "bse-filings":
        return _bse_filings(args, factory)
    elif args.command == "tapetide-financials":
        return _tapetide_financials(args, factory)
    elif args.command == "nse-prices":
        return _nse_prices(args, factory)
    elif args.command == "nse-filings":
        return _nse_filings(args, factory)
    elif args.command == "watch":
        from ier.runtime.watch import watch_loop
        from ier.tools import exchange_filings
        local_dir = exchange_filings.load_config().get("local_dir")
        if not local_dir:
            sys.exit("error: set local_dir in src/ier/tools/config/exchange_filings.yaml first")
        tiers = _tiers_from_args(args)
        if handlers is None:
            from ier.graph.company import register_default_handlers
            from ier.runtime.worker import HANDLERS
            handlers = register_default_handlers(HANDLERS, overwrite=False)
        stop = threading.Event()
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())
        from ier.sources.service import schedule_due
        threading.Thread(target=watch_loop, args=(factory, local_dir, stop),
                         kwargs={"interval": args.interval, "scheduler": schedule_due}, daemon=True).start()
        print(f"watching {local_dir} every {args.interval:g}s; workers {tiers}; Ctrl-C to stop")
        run_workers(tiers, stop, session_factory=factory, handlers=handlers)
    else:
        tiers = _tiers_from_args(args)
        if handlers is None:
            from ier.graph.company import register_default_handlers
            from ier.runtime.worker import HANDLERS
            handlers = register_default_handlers(HANDLERS, overwrite=False)
        if args.drain:
            summary = run_until_drained(factory, tiers, handlers=handlers, timeout=args.timeout)
            print("drained: " + ", ".join(f"{k}={v}" for k, v in summary.items()))
            # non-zero whenever work is left or failed: timed out, failed jobs, or jobs still
            # queued (e.g. waiting in retry backoff: run --drain again later)
            return 1 if summary["timed_out"] or summary["failed"] or summary["queued"] else 0
        stop = threading.Event()
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())
        print(f"workers started: {tiers}; Ctrl-C to stop")
        run_workers(tiers, stop, session_factory=factory, handlers=handlers)
    return 0


if __name__ == "__main__":
    sys.exit(main())

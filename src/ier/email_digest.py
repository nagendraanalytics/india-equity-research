"""Morning and evening watchlist summary by email.

Goes to the account email of each person who opted in on the Account page. It leads with what
changed on their list, then shows each company with price, moves, scores and the main reason. A person
who follows nothing yet gets the research universe instead of no email. Research labels only; nothing here
places an order. Configure with IER_SMTP_USER and IER_SMTP_PASSWORD (a Gmail app password works),
and optionally IER_SMTP_HOST (default smtp.gmail.com), IER_SMTP_PORT (587) and IER_SMTP_FROM.
Until then `sender_from_env()` is None and nothing is sent.
"""
from __future__ import annotations

import logging
import os
import smtplib
import ssl
from dataclasses import dataclass, field
from datetime import date
from email.message import EmailMessage
from html import escape
from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ier.digest import STANCE_ORDER, alerts_for, change_of, line
from ier.db.models import Instrument, Scorecard, Signal, User, WatchlistItem

log = logging.getLogger(__name__)

SLOTS = ("morning", "evening")
FOOTER = "Research signals only, not investment advice."

DEFAULT_URL = "https://ier.2.29.197.65.nip.io"
Sender = Callable[..., None]      # (to, subject, text, html)


@dataclass
class Row:
    name: str
    rating: str | None
    previous: str | None
    change: str
    isin: str = ""
    sector: str | None = None
    last_close: float | None = None
    chg_1d: float | None = None
    chg_1m: float | None = None
    long_score: float | None = None
    short_score: float | None = None
    why: str | None = None
    alerts: list[str] = field(default_factory=list)


def _row(s: Session, inst: Instrument, local_dir: str | None = None) -> Row:
    sigs = s.execute(select(Signal.rating, Signal.reasons).where(Signal.instrument_id == inst.id)
                     .order_by(Signal.run_date.desc(), Signal.id.desc())).all()
    ratings = [r for r, _ in sigs]
    prev, change = change_of(ratings)
    card = s.execute(select(Scorecard.long_term_score, Scorecard.short_term_score).where(Scorecard.instrument_id == inst.id)
                     .order_by(Scorecard.run_date.desc(), Scorecard.id.desc()).limit(1)).first()
    reasons = list(sigs[0][1] or []) if sigs else []
    why = next((r for r in reasons if isinstance(r, str) and r.strip()), None)
    return Row(inst.name, ratings[0] if ratings else None, prev, change, isin=inst.isin, sector=inst.sector,
               last_close=inst.last_close, chg_1d=inst.chg_1d_pct, chg_1m=inst.chg_1m_pct,
               long_score=card[0] if card else None, short_score=card[1] if card else None, why=why,
               alerts=alerts_for(s, inst, ratings[0] if ratings else None, local_dir) if local_dir is not None else [])


def rows_for(s: Session, user_id: int, local_dir: str | None = None) -> list[Row]:
    insts = s.scalars(select(Instrument).join(WatchlistItem, WatchlistItem.instrument_id == Instrument.id)
                      .where(WatchlistItem.user_id == user_id).order_by(Instrument.name)).all()
    return [_row(s, i, local_dir) for i in insts]


def market_rows(s: Session) -> list[Row]:
    """Every tracked company that has a view, for people who follow nothing yet."""
    insts = s.scalars(select(Instrument).join(Signal, Signal.instrument_id == Instrument.id).distinct().order_by(Instrument.name)).all()
    return [_row(s, i) for i in insts]


def _order(rows: list[Row]) -> list[Row]:
    return sorted(rows, key=lambda r: (STANCE_ORDER.get(r.rating or "", -1) * -1, r.name))


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v:+.1f}%"


def _price(v: float | None) -> str:
    return "n/a" if v is None else f"{v:,.2f}"


def _subject(slot: str, rows: list[Row], market: bool) -> str:
    n = sum(1 for r in rows if r.change != "unchanged")
    head = "Market snapshot" if market else "Your watchlist"
    tail = f"{n} change{'s' if n != 1 else ''}" if n else "no rating changes"
    return f"{head}: {slot} summary, {tail}"


def compose(slot: str, rows: list[Row], *, market: bool = False) -> tuple[str, str]:
    """Plain-text version (also the fallback for mail apps that do not show HTML)."""
    changed = [line(r.name, r.previous, r.rating, r.change) for r in rows if r.change != "unchanged"]
    shown = _order(rows)
    if market:
        shown = shown[:10]
    alerts = [a for r in rows for a in r.alerts]
    parts = ["What changed", *(changed or ["Nothing changed since the last summary."]), "",
             *(["Worth a look", *alerts, ""] if alerts else []),
             "Top 10 in the research universe" if market else "Where each stands",
             *(f"{r.name}: {r.rating or 'no view yet'}  |  {_price(r.last_close)}  |  today {_pct(r.chg_1d)}  |  month {_pct(r.chg_1m)}"
               for r in shown)]
    if market:
        parts += ["", "You are not following any company yet. Open one in the dashboard and press Add to watchlist, and this summary becomes yours."]
    parts += ["", FOOTER]
    return _subject(slot, rows, market), "\n".join(parts)


_TONE = {"accumulate": ("#0f6b3c", "#e3f4ea"), "hold": ("#7a5b00", "#fbf1d3"), "reduce": ("#a04100", "#fde8d8"), "avoid": ("#a1241b", "#fde2df")}


def _chip(rating: str | None) -> str:
    fg, bg = _TONE.get(rating or "", ("#475467", "#eef0f3"))
    return f'<span style="display:inline-block;padding:2px 9px;border-radius:10px;background:{bg};color:{fg};font-size:12px;font-weight:600">{escape(rating or "no view yet")}</span>'


def _move(v: float | None) -> str:
    if v is None:
        return '<span style="color:#667085">n/a</span>'
    return f'<span style="color:{"#0f6b3c" if v >= 0 else "#a1241b"}">{v:+.1f}%</span>'


def compose_html(slot: str, rows: list[Row], *, market: bool = False, base_url: str = DEFAULT_URL) -> str:
    """Mobile-friendly HTML: changes first, then one card per company with price, moves, scores and the main reason."""
    link = lambda r: f"{base_url.rstrip('/')}/stocks/{r.isin}" if r.isin else base_url
    changed = [r for r in rows if r.change != "unchanged"]
    shown = _order(rows)
    if market:
        shown = shown[:10]
    ch = "".join(
        f'<tr><td style="padding:6px 0;font-size:14px;color:#101828"><a href="{escape(link(r))}" style="color:#101828;text-decoration:none"><b>{escape(r.name)}</b></a> '
        f'<span style="color:{"#0f6b3c" if r.change == "improved" else "#a1241b"}">{escape(r.change)}</span>: {escape(r.previous or "")} → {_chip(r.rating)}</td></tr>'
        for r in changed) or '<tr><td style="padding:6px 0;font-size:14px;color:#667085">Nothing changed since the last summary.</td></tr>'
    alerts = [a for r in rows for a in r.alerts]
    al = ('<h2 style="margin:18px 0 4px;font-size:15px;color:#101828">Worth a look</h2>'
          + "".join(f'<p style="margin:4px 0;font-size:13px;color:#344054">{escape(a)}</p>' for a in alerts)) if alerts else ""
    cards = ""
    for r in shown:
        scores = " · ".join(x for x in (f"long-term {r.long_score:.0f}" if r.long_score is not None else "",
                                        f"short-term {r.short_score:.0f}" if r.short_score is not None else "") if x)
        cards += (
            '<tr><td style="padding:12px 0;border-top:1px solid #eaecf0">'
            f'<table width="100%" cellpadding="0" cellspacing="0" role="presentation"><tr>'
            f'<td style="font-size:15px;color:#101828"><a href="{escape(link(r))}" style="color:#101828;text-decoration:none"><b>{escape(r.name)}</b></a>'
            f'<div style="font-size:12px;color:#667085">{escape(r.sector or "")}</div></td>'
            f'<td align="right" style="font-size:15px;color:#101828"><b>{_price(r.last_close)}</b>'
            f'<div style="font-size:12px">today {_move(r.chg_1d)} · month {_move(r.chg_1m)}</div></td></tr></table>'
            f'<div style="margin-top:6px">{_chip(r.rating)} <span style="font-size:12px;color:#667085">{escape(scores)}</span></div>'
            + (f'<div style="margin-top:6px;font-size:13px;color:#344054">{escape(r.why)}</div>' if r.why else "")
            + "</td></tr>")
    intro = ('<p style="margin:0 0 14px;font-size:14px;color:#344054">You are not following any company yet, so here is the research universe. '
             f'Open a company in the <a href="{escape(base_url)}">dashboard</a> and press Add to watchlist to make this summary yours.</p>') if market else ""
    title = "Market snapshot" if market else "Your watchlist"
    return (
        '<!doctype html><html><body style="margin:0;background:#f2f4f7;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif">'
        '<table width="100%" cellpadding="0" cellspacing="0" role="presentation"><tr><td align="center" style="padding:16px">'
        '<table width="100%" cellpadding="0" cellspacing="0" role="presentation" style="max-width:600px;background:#ffffff;border-radius:10px"><tr><td style="padding:20px">'
        f'<h1 style="margin:0 0 2px;font-size:20px;color:#101828">{title}: {escape(slot)} summary</h1>'
        f'<p style="margin:0 0 16px;font-size:12px;color:#667085">{date.today():%d %b %Y}</p>{intro}'
        '<h2 style="margin:0 0 4px;font-size:15px;color:#101828">What changed</h2>'
        f'<table width="100%" cellpadding="0" cellspacing="0" role="presentation">{ch}</table>{al}'
        f'<h2 style="margin:18px 0 4px;font-size:15px;color:#101828">{"Top 10 in the research universe" if market else "Where each stands"}</h2>'
        f'<table width="100%" cellpadding="0" cellspacing="0" role="presentation">{cards}</table>'
        f'<p style="margin:18px 0 0;font-size:11px;color:#98a2b3">{escape(FOOTER)}</p>'
        '</td></tr></table></td></tr></table></body></html>')


def run(factory: sessionmaker | Callable[[], Session], send: Sender, slot: str, today: date | None = None,
        local_dir: str | None = None) -> dict:
    """Email today's `slot` summary to everyone opted in who has not had it yet. A failure for one
    person is counted and logged, and that person is retried on the next run of the same slot."""
    if slot not in SLOTS:
        raise ValueError(f"slot must be one of {SLOTS}")
    key = f"{today or date.today()}-{slot}"
    sent = failed = 0
    base = os.environ.get("IER_PUBLIC_URL", DEFAULT_URL)
    market_cache: list[Row] | None = None
    with factory() as s:
        people = s.execute(select(User.id, User.email).where(
            User.email_digest_opt_in.is_(True),
            (User.email_sent_slot.is_(None)) | (User.email_sent_slot != key))).all()
    for uid, email in people:
        with factory() as s:
            rows = rows_for(s, uid, local_dir)
            market = not rows
            if market:                       # follows nothing yet: send the research universe instead of nothing
                if market_cache is None:
                    market_cache = market_rows(s)
                rows = market_cache
            if not rows:
                continue
            try:
                subject, text = compose(slot, rows, market=market)
                send(email, subject, text, compose_html(slot, rows, market=market, base_url=base))
            except Exception:  # noqa: BLE001 - one bad address must not stop the others
                log.exception("email digest failed for user %s", uid)
                failed += 1
                continue
            s.query(User).filter(User.id == uid).update({"email_sent_slot": key})
            s.commit()
            sent += 1
    return {"sent": sent, "failed": failed}


class SmtpSender:
    def __init__(self, host: str, port: int, user: str, password: str, sender: str, smtp=smtplib.SMTP):
        self.host, self.port, self.user, self.password, self.sender, self.smtp = host, port, user, password, sender, smtp

    def __call__(self, to: str, subject: str, body: str, html: str | None = None) -> None:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.sender, to, subject
        msg.set_content(body)
        if html:
            msg.add_alternative(html, subtype="html")
        with self.smtp(self.host, self.port, timeout=30) as server:
            server.starttls(context=ssl.create_default_context())
            server.login(self.user, self.password)
            server.send_message(msg)


def sender_from_env() -> SmtpSender | None:
    user, password = os.environ.get("IER_SMTP_USER"), os.environ.get("IER_SMTP_PASSWORD")
    if not user or not password:
        return None
    return SmtpSender(os.environ.get("IER_SMTP_HOST", "smtp.gmail.com"), int(os.environ.get("IER_SMTP_PORT", "587")),
                      user, password, os.environ.get("IER_SMTP_FROM", f"India equity research <{user}>"))

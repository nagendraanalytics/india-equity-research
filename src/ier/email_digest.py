"""Morning and evening watchlist summary by email.

Goes to the account email of each person who opted in on the Account page. It leads with what
changed on their list, then shows where each company stands. Research labels only; nothing here
places an order. Configure with IER_SMTP_USER and IER_SMTP_PASSWORD (a Gmail app password works),
and optionally IER_SMTP_HOST (default smtp.gmail.com), IER_SMTP_PORT (587) and IER_SMTP_FROM.
Until then `sender_from_env()` is None and nothing is sent.
"""
from __future__ import annotations

import logging
import os
import smtplib
import ssl
from dataclasses import dataclass
from datetime import date
from email.message import EmailMessage
from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ier.digest import STANCE_ORDER, change_of, line
from ier.db.models import Instrument, Signal, User, WatchlistItem

log = logging.getLogger(__name__)

SLOTS = ("morning", "evening")
FOOTER = "Research signals only, not investment advice."

Sender = Callable[[str, str, str], None]


@dataclass
class Row:
    name: str
    rating: str | None
    previous: str | None
    change: str


def rows_for(s: Session, user_id: int) -> list[Row]:
    rows = s.execute(select(Instrument.id, Instrument.name)
                     .join(WatchlistItem, WatchlistItem.instrument_id == Instrument.id)
                     .where(WatchlistItem.user_id == user_id).order_by(Instrument.name)).all()
    out = []
    for inst_id, name in rows:
        ratings = list(s.scalars(select(Signal.rating).where(Signal.instrument_id == inst_id)
                                 .order_by(Signal.run_date.desc(), Signal.id.desc())))
        prev, change = change_of(ratings)
        out.append(Row(name, ratings[0] if ratings else None, prev, change))
    return out


def compose(slot: str, rows: list[Row]) -> tuple[str, str]:
    subject = f"Your watchlist: {slot} summary"
    changed = [line(r.name, r.previous, r.rating, r.change) for r in rows if r.change != "unchanged"]
    parts = ["What changed", *(changed or ["Nothing changed since the last summary."]), "",
             "Where each stands",
             *(f"{r.name}: {r.rating or 'no view yet'}" for r in sorted(
                 rows, key=lambda r: (STANCE_ORDER.get(r.rating or "", -1) * -1, r.name))),
             "", FOOTER]
    return subject, "\n".join(parts)


def run(factory: sessionmaker | Callable[[], Session], send: Sender, slot: str, today: date | None = None) -> dict:
    """Email today's `slot` summary to everyone opted in who has not had it yet. A failure for one
    person is counted and logged, and that person is retried on the next run of the same slot."""
    if slot not in SLOTS:
        raise ValueError(f"slot must be one of {SLOTS}")
    key = f"{today or date.today()}-{slot}"
    sent = failed = 0
    with factory() as s:
        people = s.execute(select(User.id, User.email).where(
            User.email_digest_opt_in.is_(True),
            (User.email_sent_slot.is_(None)) | (User.email_sent_slot != key))).all()
    for uid, email in people:
        with factory() as s:
            rows = rows_for(s, uid)
            if not rows:
                continue
            try:
                send(email, *compose(slot, rows))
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

    def __call__(self, to: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.sender, to, subject
        msg.set_content(body)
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

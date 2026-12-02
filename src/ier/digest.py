"""Daily watchlist summary by WhatsApp (Meta Cloud API).

Sends one short message to each person who opted in, only on days something on their list
changed its research label. Research labels only; nothing here places an order.
Configure with IER_WHATSAPP_TOKEN, IER_WHATSAPP_PHONE_ID and optionally IER_WHATSAPP_TEMPLATE
(an approved template with one text variable). Until then `sender_from_env()` is None and
nothing is sent.
"""
from __future__ import annotations

import logging
import os
from datetime import date
from typing import Callable

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ier.alerts import price_alerts
from ier.algos.series import load_price_bars
from ier.db.models import Instrument, Scorecard, Signal, User, WatchlistItem
from ier.price_read import price_read

log = logging.getLogger(__name__)

STANCE_ORDER = {"avoid": 0, "reduce": 1, "hold": 2, "accumulate": 3}
FOOTER = "Research signals only, not investment advice."
GRAPH = "https://graph.facebook.com/v21.0"

Sender = Callable[[str, list[str]], None]


def change_of(ratings: list[str]) -> tuple[str | None, str]:
    """`ratings` newest first. Compares the newest label with the latest *different* one."""
    now = ratings[0] if ratings else None
    prev = next((r for r in ratings[1:] if r != now), None)
    if now in STANCE_ORDER and prev in STANCE_ORDER:
        return prev, "improved" if STANCE_ORDER[now] > STANCE_ORDER[prev] else "worsened"
    return prev, "unchanged"


def line(name: str, prev: str, now: str, change: str) -> str:
    return f"{name} {change}: {prev} → {now}"


def alerts_for(s: Session, inst: Instrument, rating: str | None, local_dir: str | None) -> list[str]:
    bars, _ = load_price_bars(inst.isin, local_dir or None) if local_dir else ([], None)
    read = price_read(bars) if bars else {}
    flags = s.scalar(select(Scorecard.red_flags).where(Scorecard.instrument_id == inst.id)
                     .order_by(Scorecard.run_date.desc(), Scorecard.id.desc()).limit(1))
    return price_alerts(inst.name, rating, read, list(flags or []))


def lines_for(s: Session, user_id: int, local_dir: str | None = None) -> list[str]:
    rows = s.execute(select(Instrument.id, Instrument.name)
                     .join(WatchlistItem, WatchlistItem.instrument_id == Instrument.id)
                     .where(WatchlistItem.user_id == user_id).order_by(Instrument.name)).all()
    out = []
    for inst_id, name in rows:
        ratings = list(s.scalars(select(Signal.rating).where(Signal.instrument_id == inst_id)
                                 .order_by(Signal.run_date.desc(), Signal.id.desc())))
        prev, change = change_of(ratings)
        if change != "unchanged":
            out.append(line(name, prev, ratings[0], change))
        if local_dir is not None:
            out.extend(alerts_for(s, s.get(Instrument, inst_id), ratings[0] if ratings else None, local_dir))
    return out


def run(factory: sessionmaker | Callable[[], Session], send: Sender, today: date | None = None,
        local_dir: str | None = None) -> dict:
    """Send today's digest to everyone opted in who has not had one today. A failure for one
    person is counted and logged, and that person is retried on the next run."""
    today = today or date.today()
    sent = failed = 0
    with factory() as s:
        people = s.execute(select(User.id, User.whatsapp_number).where(
            User.digest_opt_in.is_(True), User.whatsapp_number.is_not(None),
            (User.digest_sent_on.is_(None)) | (User.digest_sent_on < today))).all()
    for uid, number in people:
        with factory() as s:
            lines = lines_for(s, uid, local_dir)
            if not lines:
                continue
            try:
                send(number, lines)
            except Exception:  # noqa: BLE001 - one bad number must not stop the others
                log.exception("digest failed for user %s", uid)
                failed += 1
                continue
            s.query(User).filter(User.id == uid).update({"digest_sent_on": today})
            s.commit()
            sent += 1
    return {"sent": sent, "failed": failed}


class WhatsAppSender:
    def __init__(self, token: str, phone_id: str, template: str, client: httpx.Client | None = None):
        self.token, self.phone_id, self.template = token, phone_id, template
        self.client = client or httpx.Client(timeout=20)

    def __call__(self, number: str, lines: list[str]) -> None:
        # Template variables may not contain line breaks, so the lines are joined with " | ".
        text = " | ".join([*lines, FOOTER])
        body = {"messaging_product": "whatsapp", "to": number, "type": "template",
                "template": {"name": self.template, "language": {"code": "en"},
                             "components": [{"type": "body", "parameters": [{"type": "text", "text": text}]}]}}
        r = self.client.post(f"{GRAPH}/{self.phone_id}/messages", json=body,
                             headers={"Authorization": f"Bearer {self.token}"})
        if r.status_code >= 300:
            raise RuntimeError(f"WhatsApp send failed: HTTP {r.status_code} {r.text[:200]}")


def sender_from_env() -> WhatsAppSender | None:
    token, phone = os.environ.get("IER_WHATSAPP_TOKEN"), os.environ.get("IER_WHATSAPP_PHONE_ID")
    if not token or not phone:
        return None
    return WhatsAppSender(token, phone, os.environ.get("IER_WHATSAPP_TEMPLATE", "watchlist_digest"))

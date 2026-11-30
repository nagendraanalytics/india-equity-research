import re
from datetime import timedelta

from ier import email_digest as E
from ier.db.models import User, WatchlistItem
from tests.api.conftest import TODAY
from tests.api.test_api import add_card, commit, world
from tests.api.test_auth_api import bearer, signup


def _person(factory, w, *, opt_in=True, email="a@example.com"):
    def go(s):
        u = User(email=email, password_hash="x", email_digest_opt_in=opt_in)
        s.add(u)
        s.flush()
        s.add(WatchlistItem(user_id=u.id, instrument_id=w["a"]))
        return u.id
    return commit(factory, go)


def _improved(factory, w):
    add_card(factory, w["a"], 50.0, 50.0, run_date=TODAY - timedelta(days=7), rating="hold")
    add_card(factory, w["a"], 72.0, 60.0, rating="accumulate")


def _quiet(factory, w):
    add_card(factory, w["a"], 60.0, 60.0, rating="hold")


def test_message_leads_with_changes_then_lists_where_each_stands(factory):
    w = world(factory)
    _improved(factory, w)
    uid = _person(factory, w)
    with factory() as s:
        rows = E.rows_for(s, uid)
    subject, body = E.compose("morning", rows)
    assert "morning" in subject.lower()
    assert body.index("What changed") < body.index("Where each stands")
    assert "improved" in body and "accumulate" in body and E.FOOTER in body


def test_message_for_a_quiet_list_says_nothing_changed_but_still_lists_the_view(factory):
    w = world(factory)
    _quiet(factory, w)
    uid = _person(factory, w)
    with factory() as s:
        rows = E.rows_for(s, uid)
    _, body = E.compose("evening", rows)
    assert "Nothing changed" in body and "hold" in body


def test_an_empty_watchlist_is_not_emailed(factory):
    w = world(factory)
    uid = commit(factory, lambda s: (lambda u: (s.add(u), s.flush(), u.id)[2])(
        User(email="a@example.com", password_hash="x", email_digest_opt_in=True)))
    sent = []
    assert E.run(factory, lambda *a: sent.append(a), "morning", today=TODAY) == {"sent": 0, "failed": 0}
    assert sent == []


def test_run_sends_each_slot_once_and_both_slots_in_one_day(factory):
    w = world(factory)
    _quiet(factory, w)
    _person(factory, w)
    sent = []
    send = lambda to, subject, body: sent.append((to, subject))
    assert E.run(factory, send, "morning", today=TODAY) == {"sent": 1, "failed": 0}
    assert E.run(factory, send, "morning", today=TODAY) == {"sent": 0, "failed": 0}
    assert E.run(factory, send, "evening", today=TODAY)["sent"] == 1
    assert E.run(factory, send, "morning", today=TODAY + timedelta(days=1))["sent"] == 1
    assert [t for t, _ in sent] == ["a@example.com"] * 3


def test_run_skips_people_who_did_not_opt_in(factory):
    w = world(factory)
    _quiet(factory, w)
    _person(factory, w, opt_in=False)
    sent = []
    assert E.run(factory, lambda *a: sent.append(a), "morning", today=TODAY)["sent"] == 0 and sent == []


def test_a_failed_send_is_counted_and_retried_in_the_same_slot(factory):
    w = world(factory)
    _quiet(factory, w)
    _person(factory, w)

    def boom(*a):
        raise RuntimeError("smtp down")
    assert E.run(factory, boom, "morning", today=TODAY) == {"sent": 0, "failed": 1}
    ok = []
    assert E.run(factory, lambda *a: ok.append(a), "morning", today=TODAY)["sent"] == 1


def test_unknown_slot_is_refused(factory):
    try:
        E.run(factory, lambda *a: None, "noon", today=TODAY)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_email_text_has_no_trading_words(factory):
    w = world(factory)
    _improved(factory, w)
    uid = _person(factory, w)
    with factory() as s:
        subject, body = E.compose("morning", E.rows_for(s, uid))
    assert not re.search(r"\b(buy|sell|order)s?\b", subject + body, re.I)


def test_smtp_sender_builds_a_plain_text_message_and_sends_it_with_login():
    calls = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout=None): calls["conn"] = (host, port)
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self, context=None): calls["tls"] = True
        def login(self, user, pw): calls["login"] = (user, pw)
        def send_message(self, msg): calls["msg"] = msg

    sender = E.SmtpSender("smtp.example.com", 587, "me@example.com", "secret", "Research <me@example.com>", smtp=FakeSMTP)
    sender("to@example.com", "Subject here", "Body here")
    assert calls["conn"] == ("smtp.example.com", 587) and calls["tls"] and calls["login"] == ("me@example.com", "secret")
    msg = calls["msg"]
    assert msg["To"] == "to@example.com" and msg["Subject"] == "Subject here"
    assert msg["From"] == "Research <me@example.com>" and "Body here" in msg.get_content()


def test_sender_from_env_is_none_until_configured(monkeypatch):
    for k in ("IER_SMTP_HOST", "IER_SMTP_PORT", "IER_SMTP_USER", "IER_SMTP_PASSWORD", "IER_SMTP_FROM"):
        monkeypatch.delenv(k, raising=False)
    assert E.sender_from_env() is None
    monkeypatch.setenv("IER_SMTP_USER", "me@gmail.com")
    monkeypatch.setenv("IER_SMTP_PASSWORD", "app-password")
    s = E.sender_from_env()
    assert s is not None and s.host == "smtp.gmail.com" and s.port == 587 and "me@gmail.com" in s.sender


# --- account settings endpoint --------------------------------------------------------------

def test_email_digest_choice_is_saved_and_shown_on_me(client, factory):
    h = bearer(signup(client).json()["token"])
    assert client.get("/auth/me", headers=h).json()["email_digest_opt_in"] is False
    r = client.put("/auth/email-digest", headers=h, json={"opt_in": True})
    assert r.status_code == 200 and r.json()["email_digest_opt_in"] is True
    assert client.get("/auth/me", headers=h).json()["email_digest_opt_in"] is True
    assert client.put("/auth/email-digest", headers=h, json={"opt_in": False}).json()["email_digest_opt_in"] is False


def test_email_digest_choice_needs_login(client, factory):
    assert client.put("/auth/email-digest", json={"opt_in": True}).status_code == 401

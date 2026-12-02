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


def test_an_empty_watchlist_gets_the_market_snapshot_not_silence(factory):
    w = world(factory)
    _improved(factory, w)
    commit(factory, lambda s: (lambda u: (s.add(u), s.flush(), u.id)[2])(
        User(email="a@example.com", password_hash="x", email_digest_opt_in=True)))
    sent = []
    assert E.run(factory, lambda *a: sent.append(a), "morning", today=TODAY) == {"sent": 1, "failed": 0}
    to, subject, text, html = sent[0]
    assert subject.startswith("Market snapshot") and "not following any company" in text and "Add to watchlist" in html


def test_run_sends_each_slot_once_and_both_slots_in_one_day(factory):
    w = world(factory)
    _quiet(factory, w)
    _person(factory, w)
    sent = []
    send = lambda to, subject, body, html=None: sent.append((to, subject))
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


def test_html_email_has_a_card_per_company_with_price_moves_scores_reason_and_a_link(factory):
    w = world(factory)
    _improved(factory, w)
    uid = _person(factory, w)
    with factory() as s:
        rows = E.rows_for(s, uid)
    html = E.compose_html("morning", rows, base_url="https://dash.example")
    r = rows[0]
    assert r.name in html and "accumulate" in html and "improved" in html
    assert f"https://dash.example/stocks/{r.isin}" in html
    assert "long-term 72" in html and "short-term 60" in html
    assert html.index("What changed") < html.index("Where each stands")
    assert not re.search(r"\b(buy|sell|order)s?\b", re.sub(r"<[^>]+>", " ", html), re.I)


def test_html_escapes_company_names_and_reasons():
    row = E.Row("A<b>&Co", "hold", None, "unchanged", why="<script>x</script>")
    html = E.compose_html("evening", [row])
    assert "<script>" not in html and "A&lt;b&gt;&amp;Co" in html


def test_run_hands_the_sender_both_text_and_html(factory):
    w = world(factory)
    _quiet(factory, w)
    _person(factory, w)
    got = []
    E.run(factory, lambda *a: got.append(a), "evening", today=TODAY)
    to, subject, text, html = got[0]
    assert "Where each stands" in text and html.startswith("<!doctype html>")


def test_smtp_sender_attaches_the_html_alternative():
    calls = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout=None): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self, context=None): pass
        def login(self, user, pw): pass
        def send_message(self, msg): calls["msg"] = msg

    E.SmtpSender("h", 587, "u", "p", "me <u>", smtp=FakeSMTP)("to@example.com", "S", "plain body", "<p>rich body</p>")
    msg = calls["msg"]
    assert msg.get_body(("plain",)).get_content().strip() == "plain body"
    assert "rich body" in msg.get_body(("html",)).get_content()


def test_alerts_appear_in_text_and_html_and_are_escaped():
    row = E.Row("Alpha", "accumulate", None, "unchanged", alerts=["Alpha: up 90% in a year <b>x</b>"])
    subject, text = E.compose("morning", [row])
    assert "Worth a look" in text and "up 90% in a year" in text
    html = E.compose_html("morning", [row])
    assert "Worth a look" in html and "&lt;b&gt;x&lt;/b&gt;" in html
    _, quiet = E.compose("morning", [E.Row("Beta", "hold", None, "unchanged")])
    assert "Worth a look" not in quiet

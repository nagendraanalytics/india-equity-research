from datetime import date, timedelta

import httpx

from ier import digest
from ier.db.models import User, WatchlistItem
from tests.api.conftest import TODAY
from tests.api.test_api import add_card, commit, world
from tests.api.test_auth_api import bearer, signup


def test_change_of_compares_with_the_latest_different_label():
    assert digest.change_of(["accumulate", "hold", "hold"]) == ("hold", "improved")
    assert digest.change_of(["reduce", "hold"]) == ("hold", "worsened")
    assert digest.change_of(["hold", "hold"]) == (None, "unchanged")
    assert digest.change_of([]) == (None, "unchanged")


def _person(factory, w, *, opt_in=True, number="919845012345"):
    def go(s):
        u = User(email="a@example.com", password_hash="x", whatsapp_number=number, digest_opt_in=opt_in)
        s.add(u)
        s.flush()
        s.add(WatchlistItem(user_id=u.id, instrument_id=w["a"]))
        return u.id
    return commit(factory, go)


def _improved(factory, w):
    add_card(factory, w["a"], 50.0, 50.0, run_date=TODAY - timedelta(days=7), rating="hold")
    add_card(factory, w["a"], 72.0, 60.0, rating="accumulate")


def test_lines_name_each_change_and_stay_silent_when_nothing_changed(factory):
    w = world(factory)
    uid = _person(factory, w)
    with factory() as s:
        assert digest.lines_for(s, uid) == []
    _improved(factory, w)
    with factory() as s:
        lines = digest.lines_for(s, uid)
    assert len(lines) == 1 and "improved" in lines[0] and "hold" in lines[0] and "accumulate" in lines[0]


def test_run_sends_once_a_day_to_opted_in_people_only(factory):
    w = world(factory)
    _improved(factory, w)
    uid = _person(factory, w)
    sent = []
    send = lambda number, lines: sent.append((number, lines))
    assert digest.run(factory, send, today=TODAY) == {"sent": 1, "failed": 0}
    assert sent[0][0] == "919845012345"
    assert digest.run(factory, send, today=TODAY) == {"sent": 0, "failed": 0}
    assert len(sent) == 1
    assert digest.run(factory, send, today=TODAY + timedelta(days=1))["sent"] == 1


def test_run_skips_people_who_did_not_opt_in_or_have_no_number(factory):
    w = world(factory)
    _improved(factory, w)
    _person(factory, w, opt_in=False)
    sent = []
    assert digest.run(factory, lambda n, l: sent.append(n), today=TODAY)["sent"] == 0
    commit(factory, lambda s: s.query(User).update({"digest_opt_in": True, "whatsapp_number": None}))
    assert digest.run(factory, lambda n, l: sent.append(n), today=TODAY)["sent"] == 0 and sent == []


def test_a_failed_send_is_counted_and_retried_next_run(factory):
    w = world(factory)
    _improved(factory, w)
    _person(factory, w)

    def boom(number, lines):
        raise RuntimeError("provider down")
    assert digest.run(factory, boom, today=TODAY) == {"sent": 0, "failed": 1}
    ok = []
    assert digest.run(factory, lambda n, l: ok.append(n), today=TODAY)["sent"] == 1


def test_digest_text_has_no_trading_words():
    import re
    text = " ".join(digest.line("Alpha Ltd", "hold", "accumulate", "improved") for _ in range(2)) + digest.FOOTER
    assert not re.search(r"\b(buy|sell|order)s?\b", text, re.I)


def test_whatsapp_sender_posts_a_template_message_with_one_line_of_text():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["json"] = __import__("json").loads(request.content)
        return httpx.Response(200, json={"messages": [{"id": "wamid"}]})

    sender = digest.WhatsAppSender("tok", "1234", "watchlist_digest",
                                   client=httpx.Client(transport=httpx.MockTransport(handler)))
    sender("919845012345", ["A improved: hold → accumulate", "B worsened: hold → reduce"])
    assert seen["url"].endswith("/1234/messages") and seen["auth"] == "Bearer tok"
    body = seen["json"]
    assert body["to"] == "919845012345" and body["type"] == "template"
    assert body["template"]["name"] == "watchlist_digest"
    text = body["template"]["components"][0]["parameters"][0]["text"]
    assert "\n" not in text and "A improved" in text and "B worsened" in text


def test_whatsapp_sender_raises_when_the_provider_refuses():
    sender = digest.WhatsAppSender("tok", "1234", "t", client=httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(400, json={"error": {"message": "bad"}}))))
    try:
        sender("919845012345", ["x"])
    except RuntimeError as e:
        assert "400" in str(e)
    else:
        raise AssertionError("expected RuntimeError")


def test_sender_from_env_is_none_until_configured(monkeypatch):
    for k in ("IER_WHATSAPP_TOKEN", "IER_WHATSAPP_PHONE_ID", "IER_WHATSAPP_TEMPLATE"):
        monkeypatch.delenv(k, raising=False)
    assert digest.sender_from_env() is None
    monkeypatch.setenv("IER_WHATSAPP_TOKEN", "t")
    monkeypatch.setenv("IER_WHATSAPP_PHONE_ID", "1")
    assert digest.sender_from_env() is not None


# --- account settings endpoint --------------------------------------------------------------

def test_whatsapp_settings_are_saved_and_shown_on_me(client, factory):
    h = bearer(signup(client).json()["token"])
    r = client.put("/auth/whatsapp", headers=h, json={"number": "+91 98450 12345", "opt_in": True})
    assert r.status_code == 200
    me = client.get("/auth/me", headers=h).json()
    assert me["whatsapp_number"] == "919845012345" and me["digest_opt_in"] is True


def test_whatsapp_opt_in_needs_a_valid_number(client, factory):
    h = bearer(signup(client).json()["token"])
    assert client.put("/auth/whatsapp", headers=h, json={"number": "12", "opt_in": True}).status_code == 422
    assert client.put("/auth/whatsapp", headers=h, json={"number": "", "opt_in": True}).status_code == 422
    off = client.put("/auth/whatsapp", headers=h, json={"number": "", "opt_in": False})
    assert off.status_code == 200 and client.get("/auth/me", headers=h).json()["digest_opt_in"] is False


def test_whatsapp_settings_need_login(client):
    assert client.put("/auth/whatsapp", json={"number": "", "opt_in": False}).status_code == 401


def test_lines_include_price_and_flag_alerts_even_when_no_label_changed(factory, tmp_path):
    from ier.db.models import Instrument
    w = world(factory)
    uid = _person(factory, w)
    add_card(factory, w["a"], 72.0, 60.0, rating="accumulate")
    with factory() as s:
        isin = s.get(Instrument, w["a"]).isin
    d = tmp_path / isin
    d.mkdir(parents=True)
    start = date.today() - timedelta(days=300)
    rows = ["Date,Open,High,Low,Close,Volume"] + [
        f"{(start + timedelta(days=i)).isoformat()},{c},{c},{c},{c},1000"
        for i, c in enumerate([100 + i * 0.5 for i in range(300)])]
    (d / f"prices__nse__{date.today().isoformat()}.csv").write_text("\n".join(rows), encoding="utf-8")
    with factory() as s:
        assert digest.lines_for(s, uid) == []
        out = digest.lines_for(s, uid, local_dir=str(tmp_path))
    assert any("52-week high" in x for x in out)

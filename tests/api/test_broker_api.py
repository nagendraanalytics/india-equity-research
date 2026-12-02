import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select

from ier.db.models import BrokerLink
from ier.tools import kite_account as ka
from ier.tools import zerodha
from tests.api.test_api import FORBIDDEN, add_card, commit, world
from tests.api.test_auth_api import bearer, signup


@pytest.fixture(autouse=True)
def _login(client, monkeypatch):
    monkeypatch.setenv("IER_VAULT_KEY", Fernet.generate_key().decode())
    client.headers.update(bearer(signup(client).json()["token"]))


class FakeAccount:
    def __init__(self, api_key, access_token, **kw):
        FakeAccount.seen = (api_key, access_token)

    expired = False

    def holdings(self):
        if FakeAccount.expired:
            raise zerodha.KiteSessionExpired("x")
        return [{"symbol": "INFY", "exchange": "NSE", "isin": FakeAccount.isin, "units": 10, "average_price": 1500.0,
                 "last_price": 1650.0, "value": 16500.0, "profit_loss": 1500.0, "day_change_pct": 1.0},
                {"symbol": "ZZZ", "exchange": "NSE", "isin": "INE999999999", "units": 3, "average_price": 10.0,
                 "last_price": 12.0, "value": 36.0, "profit_loss": 6.0, "day_change_pct": 0.0}]

    def positions(self):
        return [{"symbol": "TCS", "exchange": "NSE", "product": "CNC", "units": 5, "average_price": 3000.0,
                 "last_price": 3100.0, "profit_loss": 500.0}]

    def activity(self):
        return [{"id": "1", "symbol": "INFY", "exchange": "NSE", "side": "bought", "units": 10, "filled_units": 10,
                 "price": 1500.0, "average_price": 1499.5, "status": "COMPLETE", "kind": "LIMIT", "product": "CNC",
                 "time": "2026-12-02 10:15:00"}]


@pytest.fixture(autouse=True)
def _fake_kite(monkeypatch):
    FakeAccount.expired = False
    monkeypatch.setattr(ka, "KiteAccount", FakeAccount)
    monkeypatch.setattr(zerodha, "exchange_request_token", lambda key, secret, req, **kw: f"tok-{req}")


def link(client, key="abcd1234", secret="s3cr3tvalue"):
    return client.put("/account/broker", json={"api_key": key, "api_secret": secret})


def connect(client):
    link(client)
    return client.post("/account/broker/session", json={"redirect": "https://x.test/?request_token=Abcdef12345&action=login"})


def test_every_broker_route_needs_login(client):
    client.headers.pop("Authorization")
    assert client.get("/account/broker").status_code == 401
    assert client.put("/account/broker", json={"api_key": "a", "api_secret": "b"}).status_code == 401
    assert client.get("/account/broker/portfolio").status_code == 401


def test_without_a_vault_key_the_feature_says_it_is_not_set_up(client, monkeypatch):
    monkeypatch.delenv("IER_VAULT_KEY")
    assert client.get("/account/broker").json()["vault_ready"] is False
    assert link(client).status_code == 503


def test_saving_keys_shows_only_a_hint_and_stores_the_secret_encrypted(client, factory):
    r = link(client)
    assert r.status_code == 200
    body = r.json()
    assert body["linked"] is True and body["api_key_hint"] == "1234" and body["session_active"] is False
    assert "s3cr3tvalue" not in r.text and r.text.count("abcd1234") == 1       # the key only inside the login link
    assert "api_key=abcd1234" in body["login_url"]
    with factory() as s:
        row = s.scalar(select(BrokerLink))
        assert "s3cr3tvalue" not in row.api_secret_sealed and "abcd1234" not in row.api_key_sealed


def test_pasting_the_redirect_address_opens_the_day_session(client):
    r = connect(client)
    assert r.status_code == 200 and r.json()["session_active"] is True and r.json()["session_expires"]
    assert client.get("/account/broker").json()["session_active"] is True


def test_a_bad_redirect_is_refused_in_plain_words(client):
    link(client)
    r = client.post("/account/broker/session", json={"redirect": "not a token!"})
    assert r.status_code == 422 and "request token" in r.json()["detail"]


def test_portfolio_needs_a_session(client):
    link(client)
    r = client.get("/account/broker/portfolio")
    assert r.status_code == 409 and "log in to Zerodha" in r.json()["detail"]


def test_portfolio_shows_holdings_with_our_label_where_we_cover_the_company(client, factory):
    w = world(factory)
    add_card(factory, w["a"], 71.0, 55.0, rating="hold")
    FakeAccount.isin = w["isin_a"]
    connect(client)
    body = client.get("/account/broker/portfolio").json()
    assert FakeAccount.seen == ("abcd1234", "tok-Abcdef12345")
    infy, zzz = body["holdings"]
    assert infy["rating"] == "hold" and infy["long_term_score"] == 71.0 and infy["covered"] is True
    assert zzz["covered"] is False and zzz["rating"] is None
    assert body["totals"]["value"] == 16536.0 and body["totals"]["profit_loss"] == 1506.0
    assert body["positions"][0]["symbol"] == "TCS" and body["activity"][0]["side"] == "bought"


def test_the_output_never_uses_order_wording(client, factory):
    w = world(factory)
    FakeAccount.isin = w["isin_a"]
    connect(client)
    body = client.get("/account/broker/portfolio").json()

    def words(o):
        if isinstance(o, dict):
            for k, v in o.items():
                yield str(k)
                yield from words(v)
        elif isinstance(o, list):
            for v in o:
                yield from words(v)
        elif isinstance(o, str):
            yield from o.lower().split()
    ws = set(words(body))
    assert ws.isdisjoint(FORBIDDEN) and not ws & {"buy", "sell"}


def test_a_rejected_session_is_cleared_and_asks_for_a_new_login(client):
    FakeAccount.isin = "x"
    connect(client)
    FakeAccount.expired = True
    r = client.get("/account/broker/portfolio")
    assert r.status_code == 409
    assert client.get("/account/broker").json()["session_active"] is False


def test_an_old_session_counts_as_ended(client, factory):
    connect(client)
    from datetime import datetime, timedelta, timezone
    def go(s):
        s.scalar(select(BrokerLink)).token_expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
    commit(factory, go)
    assert client.get("/account/broker").json()["session_active"] is False
    assert client.get("/account/broker/portfolio").status_code == 409


def test_each_person_has_their_own_link(client):
    link(client)
    other = signup(client, "b@example.com").json()["token"]
    assert client.get("/account/broker", headers=bearer(other)).json()["linked"] is False
    assert client.get("/account/broker/portfolio", headers=bearer(other)).status_code == 409


def test_removing_the_link_deletes_the_keys(client, factory):
    connect(client)
    assert client.delete("/account/broker").status_code == 200
    assert client.get("/account/broker").json()["linked"] is False
    with factory() as s:
        assert s.scalar(select(BrokerLink)) is None

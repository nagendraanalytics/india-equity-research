from datetime import datetime, timedelta, timezone

from sqlalchemy import update

from ier.db.models import AuthToken
from tests.api.test_api import commit

PW = "correct horse"


def signup(client, email="a@example.com", pw=PW):
    return client.post("/auth/signup", json={"email": email, "password": pw, "accepted_terms": True})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_signup_returns_a_token_that_opens_me(client, factory):
    r = signup(client, "Ann@Example.com")
    assert r.status_code == 200
    body = r.json()
    assert body["user"]["email"] == "ann@example.com"
    me = client.get("/auth/me", headers=bearer(body["token"]))
    assert me.status_code == 200 and me.json()["email"] == "ann@example.com"
    assert "password" not in me.text and "hash" not in me.text


def test_signup_rejects_bad_email_short_password_and_duplicates(client, factory):
    assert signup(client, "not-an-email").status_code == 422
    assert signup(client, pw="short").status_code == 422
    assert signup(client).status_code == 200
    assert signup(client, "A@example.com").status_code == 409


def test_login_checks_the_password_without_saying_which_part_was_wrong(client, factory):
    signup(client)
    ok = client.post("/auth/login", json={"email": "a@example.com", "password": PW})
    assert ok.status_code == 200 and ok.json()["token"]
    for email, pw in (("a@example.com", "wrong password"), ("nobody@example.com", PW)):
        bad = client.post("/auth/login", json={"email": email, "password": pw})
        assert bad.status_code == 401 and bad.json()["detail"] == "wrong email or password"


def test_me_needs_a_valid_token(client, factory):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers=bearer("nope")).status_code == 401


def test_logout_ends_only_that_token(client, factory):
    t1 = signup(client).json()["token"]
    t2 = client.post("/auth/login", json={"email": "a@example.com", "password": PW}).json()["token"]
    assert client.post("/auth/logout", headers=bearer(t1)).status_code == 200
    assert client.get("/auth/me", headers=bearer(t1)).status_code == 401
    assert client.get("/auth/me", headers=bearer(t2)).status_code == 200


def test_expired_token_is_refused(client, factory):
    t = signup(client).json()["token"]
    commit(factory, lambda s: s.execute(update(AuthToken).values(
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=1))))
    assert client.get("/auth/me", headers=bearer(t)).status_code == 401


def test_passwords_are_stored_hashed(client, factory):
    from ier.db.models import User
    signup(client)
    stored = commit(factory, lambda s: s.query(User).one().password_hash)
    assert PW not in stored and stored.startswith("scrypt$")


def test_token_also_works_in_its_own_header_so_the_proxy_login_keeps_authorization(client, factory):
    t = signup(client).json()["token"]
    r = client.get("/auth/me", headers={"X-IER-Token": t, "Authorization": "Basic dXNlcjpwYXNz"})
    assert r.status_code == 200 and r.json()["email"] == "a@example.com"
    assert client.post("/auth/logout", headers={"X-IER-Token": t}).status_code == 200
    assert client.get("/auth/me", headers={"X-IER-Token": t}).status_code == 401

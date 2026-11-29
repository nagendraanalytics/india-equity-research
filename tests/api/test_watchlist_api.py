from datetime import timedelta

from tests.api.conftest import TODAY
from tests.api.test_api import add_card, world
from tests.api.test_auth_api import bearer, signup


import pytest


@pytest.fixture(autouse=True)
def _login(client):
    token = signup(client).json()["token"]
    client.headers.update(bearer(token))


def test_watchlist_needs_login(client):
    client.headers.pop("Authorization")
    assert client.get("/watchlist").status_code == 401
    assert client.put("/watchlist/INE000000000").status_code == 401


def test_each_person_has_their_own_list(client, factory):
    w = world(factory)
    client.put(f"/watchlist/{w['isin_a']}")
    other = signup(client, "b@example.com").json()["token"]
    assert client.get("/watchlist", headers=bearer(other)).json()["items"] == []
    client.put(f"/watchlist/{w['isin_b']}", headers=bearer(other))
    assert [i["isin"] for i in client.get("/watchlist").json()["items"]] == [w["isin_a"]]


def test_watchlist_starts_empty(client, factory):
    r = client.get("/watchlist")
    assert r.status_code == 200
    assert r.json()["items"] == []


def test_add_is_idempotent_and_listed_with_scores(client, factory):
    w = world(factory)
    add_card(factory, w["a"], 71.0, 55.0, rating="hold")
    assert client.put(f"/watchlist/{w['isin_a']}").status_code == 200
    assert client.put(f"/watchlist/{w['isin_a']}").status_code == 200
    items = client.get("/watchlist").json()["items"]
    assert [i["isin"] for i in items] == [w["isin_a"]]
    assert items[0]["long_term_score"] == 71.0 and items[0]["rating"] == "hold"
    assert items[0]["added_at"]


def test_add_unknown_isin_is_404(client, factory):
    assert client.put("/watchlist/INE000000000").status_code == 404


def test_remove_is_idempotent(client, factory):
    w = world(factory)
    client.put(f"/watchlist/{w['isin_a']}")
    assert client.delete(f"/watchlist/{w['isin_a']}").status_code == 200
    assert client.delete(f"/watchlist/{w['isin_a']}").status_code == 200
    assert client.get("/watchlist").json()["items"] == []


def test_what_changed_compares_last_two_labels(client, factory):
    w = world(factory)
    add_card(factory, w["a"], 50.0, 50.0, run_date=TODAY - timedelta(days=7), rating="hold")
    add_card(factory, w["a"], 72.0, 60.0, rating="accumulate")
    add_card(factory, w["b"], 60.0, 60.0, rating="hold")
    for k in ("isin_a", "isin_b"):
        client.put(f"/watchlist/{w[k]}")
    by = {i["isin"]: i for i in client.get("/watchlist").json()["items"]}
    assert by[w["isin_a"]]["previous_rating"] == "hold"
    assert by[w["isin_a"]]["change"] == "improved"
    assert by[w["isin_b"]]["previous_rating"] is None
    assert by[w["isin_b"]]["change"] == "unchanged"


def test_cors_preflight_allows_put_and_delete_for_the_dashboard(client):
    for method in ("PUT", "DELETE"):
        pre = client.options("/watchlist/INE000000000", headers={
            "Origin": "http://localhost:3000", "Access-Control-Request-Method": method})
        assert pre.status_code == 200, method

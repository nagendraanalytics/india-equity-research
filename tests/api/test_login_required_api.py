"""Every research route needs a signed-in user; only sign-up and log-in are open."""
import pytest
from sqlalchemy import select
from starlette.testclient import TestClient

from ier.db.models import User
from tests.api.test_api import world
from tests.api.test_auth_api import PW, bearer, signup

OPEN_TO_CUSTOMERS = ["/stocks", "/sectors", "/signals", "/algos", "/market/index", "/watchlist"]


@pytest.fixture
def locked(make_app):
    with TestClient(make_app(login_required=True)) as c:
        yield c


@pytest.mark.parametrize("path", OPEN_TO_CUSTOMERS)
def test_research_routes_need_a_login(locked, factory, path):
    r = locked.get(path)
    assert r.status_code == 401 and r.json()["detail"] == "log in to continue"
    token = signup(locked).json()["token"]
    assert locked.get(path, headers=bearer(token)).status_code == 200


def test_stock_detail_history_and_algos_need_a_login(locked, factory):
    ids = world(factory)
    token = signup(locked).json()["token"]
    isin = locked.get("/stocks", headers=bearer(token)).json()["items"][0]["isin"]
    for path in (f"/stocks/{isin}", f"/stocks/{isin}/history", f"/stocks/{isin}/algos", "/sectors/Software/algos",
                 "/algos/mom_3m/universe"):
        assert locked.get(path).status_code == 401, path
        assert locked.get(path, headers=bearer(token)).status_code != 401, path


def test_signup_and_login_stay_open(locked, factory):
    assert signup(locked).status_code == 200
    assert locked.post("/auth/login", json={"email": "a@example.com", "password": PW}).status_code == 200


def test_browsers_can_still_ask_permission_before_a_request(locked, factory):
    r = locked.options("/stocks", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET",
                                           "Access-Control-Request-Headers": "x-ier-token"})
    assert r.status_code == 200


def test_signup_needs_consent_and_records_when_it_was_given(locked, factory):
    no = locked.post("/auth/signup", json={"email": "a@example.com", "password": PW})
    assert no.status_code == 422 and "accept" in no.json()["detail"].lower()
    refused = locked.post("/auth/signup", json={"email": "a@example.com", "password": PW, "accepted_terms": False})
    assert refused.status_code == 422
    assert signup(locked).status_code == 200
    with factory() as s:
        assert s.scalar(select(User.terms_accepted_at).where(User.email == "a@example.com")) is not None

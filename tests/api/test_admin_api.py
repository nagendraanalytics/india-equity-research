"""Operations routes (agents, sources, analysts, stream) are for the admin role only."""
import pytest
from sqlalchemy import update

from ier.db.models import User
from tests.api.test_api import commit, world
from tests.api.test_auth_api import bearer, signup

ADMIN_GETS = ["/agents/tree", "/agents/summary", "/agents/metrics", "/agents/activity",
              "/agents/1", "/agents/1/events", "/sources", "/analysts/1"]
ADMIN_POSTS = ["/agents/1/rerun", "/sources/nse/check"]
CUSTOMER_GETS = ["/stocks", "/sectors", "/signals", "/algos", "/market/index"]


@pytest.fixture
def guarded(make_app):
    from starlette.testclient import TestClient
    with TestClient(make_app(admin_guard=True)) as c:
        yield c


def make_admin(factory, email):
    commit(factory, lambda s: s.execute(update(User).where(User.email == email).values(role="admin")))


def test_new_accounts_are_customers(guarded, factory):
    body = signup(guarded).json()
    assert body["user"]["role"] == "customer"
    assert guarded.get("/auth/me", headers=bearer(body["token"])).json()["role"] == "customer"


@pytest.mark.parametrize("path", ADMIN_GETS)
def test_admin_reads_refuse_anonymous_and_customers(guarded, factory, path):
    assert guarded.get(path).status_code == 401
    token = signup(guarded).json()["token"]
    assert guarded.get(path, headers=bearer(token)).status_code == 403


@pytest.mark.parametrize("path", ADMIN_POSTS)
def test_admin_writes_refuse_anonymous_and_customers(guarded, factory, path):
    assert guarded.post(path).status_code == 401
    token = signup(guarded).json()["token"]
    assert guarded.post(path, headers=bearer(token)).status_code == 403


def test_admin_can_open_admin_routes(guarded, factory):
    world(factory)
    token = signup(guarded, "boss@example.com").json()["token"]
    make_admin(factory, "boss@example.com")
    assert guarded.get("/auth/me", headers=bearer(token)).json()["role"] == "admin"
    for path in ("/agents/tree", "/agents/summary", "/sources"):
        assert guarded.get(path, headers=bearer(token)).status_code == 200


def test_the_admin_token_header_works_too(guarded, factory):
    world(factory)
    token = signup(guarded, "boss@example.com").json()["token"]
    make_admin(factory, "boss@example.com")
    assert guarded.get("/agents/tree", headers={"X-IER-Token": token}).status_code == 200


@pytest.mark.parametrize("path", CUSTOMER_GETS)
def test_customer_pages_stay_open_without_login(guarded, factory, path):
    assert guarded.get(path).status_code == 200


def test_stream_needs_an_admin_token_in_the_query(make_app, factory):
    from starlette.testclient import TestClient
    app = make_app(admin_guard=True)
    with TestClient(app) as c:
        assert c.get("/stream").status_code == 401
        token = signup(c).json()["token"]
        assert c.get("/stream", params={"token": token}).status_code == 403

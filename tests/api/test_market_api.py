from datetime import date, timedelta

from ier.db.models import SeriesPoint
from tests.api.conftest import TODAY
from tests.api.test_api import commit


def _series(factory, sid, values):
    def go(s):
        for i, v in enumerate(values):
            s.add(SeriesPoint(series_id=sid, day=TODAY - timedelta(days=len(values) - i), value=v, source_id="ier-equal-weight"))
    commit(factory, go)


def test_market_index_returns_points_oldest_first_for_a_cap_class(client, factory):
    _series(factory, "ier_market_all", [100, 101, 99])
    _series(factory, "ier_market_mid", [100, 110])
    r = client.get("/market/index")
    assert r.status_code == 200
    body = r.json()
    assert [p["value"] for p in body["points"]] == [100, 101, 99]
    assert body["points"][0]["day"] < body["points"][-1]["day"] and body["cap"] == "all"
    assert "equal-weighted" in body["note"]
    assert [p["value"] for p in client.get("/market/index?cap=Mid").json()["points"]] == [100, 110]


def test_market_index_unknown_cap_is_422_and_missing_series_is_empty(client, factory):
    assert client.get("/market/index?cap=Giant").status_code == 422
    body = client.get("/market/index?cap=Small").json()
    assert body["points"] == []

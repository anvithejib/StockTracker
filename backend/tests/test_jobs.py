from decimal import Decimal

import pytest
from test_api import Client
from test_trade import S, tick

from backend.app.jobs import cached, enqueue, notify, refresh, run_job
from models import one, pool


def test_crossings(app, fixture):
    a, b = Client(app), Client(app)
    for _ in range(2):
        a.call("/watchlist", "POST", dict(symbol=S), 201)
    assert len(a.call("/watchlist")) == 1
    data = fixture["alert"]
    with pool().connection() as db:
        tick(db, 99)
    alert = a.call(
        "/alerts",
        "POST",
        dict(symbol=S, direction=data["direction"], threshold=data["threshold"]),
        201,
    )
    with pool().connection() as db:
        for n, value in enumerate(data["quotes"][1:], 1):
            tick(db, value)
            notify(db)
            notify(db)
            assert one(db, "select count(*) n from notices")["n"] == len(
                [v for v in data["triggerIndexesZeroBased"] if v <= n]
            )
    notice = a.call("/notifications")[0]
    b.call("/notifications/" + notice["id"] + "/read", "POST", status=404)
    a.call("/notifications/" + notice["id"] + "/read", "POST")
    a.call("/alerts/" + alert["id"], "DELETE")
    a.call("/watchlist/" + S, "DELETE")
    with pool().connection() as db:
        jid = enqueue(db, int(a.call("/auth/me")["id"]), "REFRESH", {})["id"]
    run_job(jid)
    run_job(jid)
    assert a.call("/jobs/" + jid)["status"] == "SUCCEEDED"
    b.call("/jobs/" + jid, status=404)


def test_cache(app):
    class Bad:
        def batch(self, stocks, t):
            return [(S, None), ("BSE:DEMOB", Decimal(500))]

    class Timeout:
        def batch(self, *args):
            raise TimeoutError()

    with pytest.raises(TimeoutError):
        refresh(Timeout(), advance=1)
    refresh(Bad(), advance=1)
    refresh()
    with pool().connection() as db:
        assert (
            one(db, "select count(*) n from quotes where ticker='BSE:DEMOB'")["n"] == 2
        )
    for result in ["MISS", "HIT"]:
        assert cached("demo", lambda: 42) == (42, result)
    app.config["REDIS_URL"] = "redis://127.0.0.1:1/15"
    assert cached("demo", lambda: 43) == (43, "BYPASS")
    assert Client(app).call("/portfolio")["cash"] == "1000000.00"


def test_retry_bound(app, monkeypatch):
    from backend.app import jobs

    def fail():
        raise TimeoutError

    monkeypatch.setattr(jobs, "refresh", fail)
    with pool().connection() as db:
        jid = enqueue(db, None, "REFRESH", {})["id"]
    for i in range(4):
        run_job(jid)
        with pool().connection() as db:
            task = one(db, "select status,attempts from jobs where id=%s", jid)
            assert task["status"] == ("QUEUED" if i < 2 else "FAILED")
            assert task["attempts"] == min(i + 1, 3)

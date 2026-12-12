from test_api import Client

from backend.app.jobs import refresh, run_job
from models import one, pool, rows


def test_session_close(app):
    a = Client(app)
    a.call(
        "/orders",
        "POST",
        dict(symbol="NSE:DEMOA", side="BUY", kind="LIMIT", quantity=2, limitPrice="5"),
        201,
    )
    refresh(advance=6 * 3600)
    refresh()
    assert a.call("/orders")[0]["status"] == "EXPIRED"
    with pool().connection() as db:
        jobs = rows(db, "select id from jobs where kind='VALUATION'")
        assert len(jobs) == 1
    run_job(jobs[0]["id"])
    with pool().connection() as db:
        assert one(db, "select equity from valuations")["equity"] == 1000000
    refresh(advance=18 * 3600)
    a.call("/portfolio/funds", "POST", dict(amount="500"), 201, "deposit")
    refresh(advance=6 * 3600)
    assert a.call("/portfolio/history")["stats"]["total"] == 0


def test_live_action(app):
    from portfolio import reconcile

    a = Client(app)
    uid = int(a.call("/auth/me")["id"])
    a.call(
        "/orders",
        "POST",
        dict(symbol="NSE:DEMOA", side="BUY", kind="MARKET", quantity=2),
        201,
    )
    with pool().connection() as db:
        db.execute("insert into actions values('NSE:DEMOA','2025-01-07',2,5)")
    refresh(advance=6 * 3600)
    refresh(advance=18 * 3600)
    refresh()
    with pool().connection() as db:
        p = reconcile(db, uid)
        assert p["holdings"][0]["quantity"] == 4 and p["holdings"][0]["average"] == 50
        assert p["cash"] == 999810
    refresh(advance=6 * 3600)
    last = a.call("/portfolio/history")["points"][-1]
    assert last["cash"] == "999810.00"

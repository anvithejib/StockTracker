from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from threading import Barrier

import pytest

from backend.app.accounts import register
from backend.app.http import Fault
from models import one, pool
from portfolio import reconcile
from transactions import fund, place, settle

S = "NSE:DEMOA"


def new(db, balance=1000):
    return register(db, "trader", "trader-for-tests", 1, balance)["user_id"]


def payload(q=1, side="BUY", limit=None):
    data = dict(symbol=S, quantity=q, side=side, kind="MARKET")
    if limit:
        data.update(kind="LIMIT", limitPrice=str(limit))
    return data


def tick(db, price):
    db.execute("update clock set now_at=now_at+interval '1 second'")
    db.execute(
        "update stock set price=%s,asof=clock.now_at from clock where ticker=%s",
        (price, S),
    )
    db.execute(
        "insert into quotes(ticker,price,asof) select ticker,price,asof from stock where ticker=%s",
        (S,),
    )


def check(db, uid, expected):
    p = reconcile(db, uid)
    x = next(iter(p["holdings"]), {})
    p.update(
        nextQuote=x.get("price"),
        shares=x.get("quantity", 0),
        cost=x.get("cost", 0),
        fillCount=one(db, "select count(*) n from transactions where user_id=%s", uid)[
            "n"
        ],
    )
    for key, v in expected.items():
        assert p[key] == D(v), key


def test_ledger(app, fixture):
    with pool().connection() as db:
        u = new(db, 1000000)
        for step in fixture["ledger"]["steps"]:
            tick(db, step["price"])
            args = db, u, step["key"], payload(step["quantity"], step["side"])
            assert place(*args) == place(*args)
            check(db, u, step["expected"])
        assert place(db, u, "missing", payload(1, "SELL"))["status"] == "REJECTED"
        with pytest.raises(Fault):
            place(db, u, step["key"], payload())


def test_fees(app, fixture):
    with pool().connection() as db:
        u = new(db)
        for side in ["buy", "sell"]:
            f = fixture["fees"][side]
            tick(db, f["price"])
            place(db, u, side, payload(f["quantity"], side.upper()), test_fee=f["fee"])
        check(db, u, fixture["fees"]["expected"])


def test_limits(app, fixture):
    f = fixture["limit"]
    with pool().connection() as db:
        u = new(db)
        tick(db, 110)
        oid = place(db, u, "open", payload(4, limit=100))["id"]
        check(db, u, f["open"])
        for _ in range(2):
            assert settle(db, u, oid, cancel=True)["status"] == "CANCELLED"
        check(db, u, f["cancelOrExpire"])
        oid = place(db, u, "again", payload(4, limit=100))["id"]
        tick(db, 98)
        settle(db, u, oid)
        check(db, u, f["alternativeFill"])
        oid = place(db, u, "reserve", payload(4, "SELL", 110))["id"]
        assert place(db, u, "excess", payload(1, "SELL"))["status"] == "REJECTED"
        db.execute("update clock set now_at=now_at+interval '6 hours'")
        assert settle(db, u, oid)["status"] == "EXPIRED"
        assert place(db, u, "closed", payload())["status"] == "REJECTED"
        db.execute("update clock set now_at=now_at-interval '5 hours'")
        assert place(db, u, "stale", payload())["status"] == "REJECTED"
        db.execute("update clock set now_at=now_at-interval '61 minutes'")
        assert place(db, u, "future", payload())["status"] == "REJECTED"
        for q in [False, 1.5, 0, -1, 1000001]:
            with pytest.raises(Fault):
                place(db, u, "bad", payload(q))


def test_rollback(app, fixture):
    with pool().connection() as db:
        u = new(db)
        for table, operation in [
            ("portfolio", lambda: place(db, u, "order", payload())),
            ("cash", lambda: fund(db, u, "credit", dict(amount="500"))),
        ]:
            db.execute(
                f"alter table {table} add constraint fail check(false) not valid"
            )
            import psycopg

            with pytest.raises(psycopg.errors.CheckViolation), db.transaction():
                operation()
            db.execute(f"alter table {table} drop constraint fail")
            check(db, u, dict(cash=1000, fillCount=0))
        f = fixture["virtualFunding"]
        for _ in range(2):
            fund(db, u, f["key"], dict(amount=f["amount"]))
        check(db, u, dict(cash=1500))
        assert one(db, "select count(*) n from cash where kind='DEPOSIT'")["n"] == 1
        with pytest.raises(Fault):
            fund(db, u, f["key"], dict(amount="600"))
        for n in ("0", "1000001", "NaN", "1.001", -1, True):
            with pytest.raises(Fault):
                fund(db, u, "bad", dict(amount=n))
        place(db, u, "order", payload())
        check(db, u, dict(cash=1400, fillCount=1))


def test_races(app):
    def race(fn):
        barrier = Barrier(2)

        def run(i):
            with app.app_context(), pool().connection() as db:
                barrier.wait(timeout=10)
                return fn(db, i)["status"]

        with ThreadPoolExecutor(2) as workers:
            return list(workers.map(run, range(2)))

    with pool().connection() as db:
        u = new(db)
    for side in ["BUY", "SELL"]:
        assert (
            race(lambda db, i: place(db, u, side + str(i), payload(8, side))).count(
                "FILLED"
            )
            == 1
        )
        with pool().connection() as db:
            check(db, u, dict(cash=200 if side == "BUY" else 1000))
    assert race(lambda db, i: place(db, u, "same", payload())) == ["FILLED"] * 2
    with pool().connection() as db:
        check(db, u, dict(fillCount=3))
        oid = place(db, u, "limit", payload(1, limit=90))["id"]
        tick(db, 88)
    states = race(lambda db, i: settle(db, u, oid, cancel=bool(i)))
    assert len(set(states)) == 1
    with pool().connection() as db:
        check(db, u, dict(reserved=0, fillCount=3 + int(states[0] == "FILLED")))


def test_round_trip(app, fixture):
    with pool().connection() as db:
        u = new(db, 1000000)
        f = fixture["localRoundTrip"]
        place(db, u, "one", payload(10))
        check(db, u, dict(cash=f["expectedAfterBuy"]))
        tick(db, 120)
        place(db, u, "two", payload(10, "SELL"))
        check(db, u, dict(cash=f["expectedAfterSell"], reserved=0, shares=0))


def test_weights(app, fixture):
    with pool().connection() as db:
        uid = new(db, 10000)
        for idx, spec in enumerate(fixture["allocation"]["positions"]):
            symbol = spec["symbol"]
            db.execute(
                "update stock set price=%s where symbol=%s", (spec["mark"], symbol)
            )
            db.execute(
                "update quotes set price=%s where ticker=%s", (spec["mark"], symbol)
            )
            for side, key in [("BUY", "bought"), ("SELL", "sold")]:
                if spec[key]:
                    place(
                        db,
                        uid,
                        str(idx) + side,
                        dict(payload(spec[key], side), symbol=symbol),
                    )
        result = reconcile(db, uid)
        assert {h["symbol"]: h["weight"] for h in result["holdings"]} == {
            s["symbol"]: s["weight"] for s in fixture["allocation"]["positions"]
        }

from pathlib import Path

import pytest

from backend.migrations import migrate


@pytest.mark.parametrize("variant", ["empty", "base", "partial", "full"])
def test_upgrade(cfg, schema, variant):
    c, name = schema

    def snap():
        return [
            c.execute("select " + fields + " from " + table + " order by 1").fetchall()
            for table, fields in [
                ("users", "user_id,balance,brokerage_id"),
                ("portfolio", "user_id,stock_ticker,quantity,avg_price"),
                ("transactions", "transaction_id,quantity,price"),
                ("brokers", "brokerage_id,user_count"),
            ]
        ]

    if variant != "empty":
        c.execute(Path("backend/migrations/base.sql").read_text())
        c.execute(Path("backend/tests/functions.sql").read_text(encoding="utf8"))
        c.execute("""insert into brokers(name,user_count) values('Example',2);
        insert into users(name,password_hash,brokerage_id,balance) values ('A','disabled',1,920),('B','disabled',1,800);
        insert into stock(ticker,name,price) values('M&M.NS','Test',100);
        insert into transactions(user_id,stock_ticker,type,quantity,price) values(1,'M&M.NS','BUY',2,100),(1,'M&M.NS','SELL',1,120),(2,'M&M.NS','BUY',2,100);
        insert into portfolio values(1,'M&M.NS',1,100),(2,'M&M.NS',2,100)""")
        if variant in ("partial", "full"):
            c.execute(Path("backend/tests/triggers.sql").read_text())
            if variant == "partial":
                c.execute("drop trigger trigger_before_sell on transactions")
            c.execute("update stock set price=120")
        before = snap()
    migrate(cfg["DATABASE_URL"], name, True)
    assert not c.execute("select to_regclass('orders')").fetchone()[0]
    if variant != "empty":
        assert snap() == before
    for _ in range(2):
        migrate(cfg["DATABASE_URL"], name)
    if variant != "empty":
        assert snap() == before
        assert c.execute("select count(*) from stock_price_audit").fetchone()[0] == int(
            variant in ("partial", "full")
        )
        c.execute(
            "update stock set price=0;update stock set price=2;update stock set price=null;update stock set price=1"
        )
        assert c.execute(
            "select change_percentage from stock_price_audit order by audit_id desc limit 1"
        ).fetchone() == (None,)
        assert c.execute("select sum(amount) from cash").fetchone() == (1720,)
        # Sign in with the old hash format after each variant, then trade through the legacy adapters.
        import bcrypt

        from backend.app import create_app
        from backend.app.services.market import seed
        from models import pool

        app = create_app(dict(cfg, SCHEMA=name))
        c.execute(
            "update users set password_hash=%s where name='A'",
            (bcrypt.hashpw(b"legacy-fixture", bcrypt.gensalt(rounds=4)).decode(),),
        )
        with app.app_context():
            with pool().connection() as db:
                seed(db, 1)
            client = app.test_client()
            with client.session_transaction() as s:
                s["csrf"] = "one"
            assert (
                client.post(
                    "/login", data=dict(name="A", password="legacy-fixture", csrf="one")
                ).status_code
                == 302
            )
            for path in ["/portfolio/", "/portfolio/buy-stocks", "/stock/stock/M&M.NS"]:
                assert client.get(path).status_code == 200
            token = client.get("/api/v1/auth/csrf").json["data"]["csrfToken"]
            for path in ["/transactions/buy", "/portfolio/sell-stock"]:
                response = client.post(
                    path,
                    json={"ticker": "NSE:DEMOA", "quantity": 1, "price": "1.00"},
                    headers={
                        "X-CSRF-Token": token,
                        "Idempotency-Key": path.split("/")[-1],
                    },
                )
                assert response.json["order"]["fillPrice"] == "100.00"
            assert snap()[0] == before[0]
            assert snap()[1] == before[1]
            pool().close()
    assert c.execute(
        "select count(*) from pg_trigger where not tgisinternal and tgrelid='transactions'::regclass"
    ).fetchone() == (0,)


def test_drift(cfg, schema):
    c, name = schema
    c.execute("create table users(a text)")
    with pytest.raises(RuntimeError):
        migrate(cfg["DATABASE_URL"], name)


def test_custom_function_untouched(cfg, schema):
    c, name = schema
    c.execute(Path("backend/migrations/base.sql").read_text())
    c.execute("create function buy_stock() returns int language sql as $$ select 42 $$")
    with pytest.raises(RuntimeError, match="changed legacy"):
        migrate(cfg["DATABASE_URL"], name)
    assert c.execute("select buy_stock()").fetchone() == (42,)

from backend.app.accounts import register
from backend.app.services.market import bounds, clock
from models import one, pool


def test_pages(app):
    client = app.test_client()
    assert client.get("/login").status_code == client.get("/signup").status_code == 200
    with pool().connection() as db:
        register(db, "legacy", "temporary-pass", 1)
        assert one(db, "select user_count from brokers")["user_count"] == 1
        db.execute("update users set role='ADMIN'")
        db.execute("update bars set h=99999 where day=(select min(day) from bars)")
        bounds(db, clock(db).date())
        assert one(db, "select max(high_52) h from stock")["h"] < 99999
    with client.session_transaction() as s:
        s["csrf"] = "token"
    assert (
        client.post(
            "/login", data=dict(name="legacy", password="temporary-pass", csrf="token")
        ).status_code
        == 302
    )
    for path in [
        "/",
        "/portfolio/",
        "/portfolio/buy-stocks",
        "/buy-stocks/buy-stocks",
        "/stock/stock/M%26M",
        "/stock-details/NSE%3AM%26M",
        "/admin/dashboard",
    ]:
        assert client.get(path, follow_redirects=True).status_code == 200, path

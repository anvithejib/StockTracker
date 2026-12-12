from models import one, pool

BASE = "/api/v1"


class Client:
    def __init__(self, app, enter=True):
        self.c = app.test_client()
        self.token = self.c.get(BASE + "/auth/csrf").json["data"]["csrfToken"]
        if enter:
            self.call("/auth/demo", "POST", status=201)

    def call(self, path, method="GET", data=None, status=200, key="one"):
        r = self.c.open(
            BASE + path,
            method=method,
            json=data,
            headers={"X-CSRF-Token": self.token, "Idempotency-Key": key},
        )
        assert r.status_code == status, (path, r.status_code, r.data[:250])
        if status >= 400:
            assert r.json["error"]["requestId"]
            return
        result = r.json["data"]
        if isinstance(result, dict):
            self.token = result.get("csrfToken", self.token)
        return result


def test_security(app):
    a = Client(app, False)
    assert a.c.post(BASE + "/auth/demo").status_code == 403
    a.call("/portfolio", status=401)
    a.call("/auth/demo", "POST", status=201)
    b = Client(app)
    assert a.call("/auth/me")["id"] != b.call("/auth/me")["id"]
    a.call("/admin", status=403)
    assert a.c.get("/admin/delete_user/1").status_code == 405
    assert a.c.post("/admin/delete_user/1").status_code == 403
    a.call("/settings", "PATCH", dict(theme="DARK"))
    assert b.call("/settings")["theme"] == "SYSTEM"
    stock = a.call("/stocks/NSE%3ADEMOA")
    assert stock["price"] == "100.00"
    assert len(a.call("/stocks?limit=2")) == 2
    a.call("/stocks?limit=101", status=400)
    a.call("/stocks/NSE:DEMOA/bars?start=2024-10-01")
    data = dict(symbol="NSE:DEMOA", side="BUY", kind="MARKET", quantity=10)
    oid = a.call("/orders", "POST", data, 201)["id"]
    b.call("/orders/" + oid, status=404)
    b.call("/orders/" + oid, "DELETE", status=404)
    assert b.call("/orders") == []
    assert a.call("/transactions")[0]["quantity"] == 10
    assert a.call("/portfolio")["cash"] == "999000.00"
    for _ in range(2):
        a.call("/portfolio/funds", "POST", dict(amount="500"), 201, "funds")
    a.call("/portfolio/funds", "POST", dict(amount="400"), 409, "funds")
    assert a.call("/portfolio")["cash"] == "999500.00"
    assert (
        a.c.post(
            "/portfolio/add_funds",
            json=dict(amount="500"),
            headers={"X-CSRF-Token": a.token, "Idempotency-Key": "funds"},
        ).json["new_balance"]
        == "999500.00"
    )
    old = a.c.get_cookie("session").value
    a.call("/auth/logout", "POST")
    a.c.set_cookie("session", old)
    a.call("/auth/me", status=401)
    with pool().connection() as db:
        db.execute("update users set expires=now()")
    b.call("/auth/me", status=401)


def test_admin(app):
    a = Client(app, False)
    creds = dict(username="test", password="only-for-this-test")
    a.call("/auth/register", "POST", creds, 201)
    a.call("/auth/login", "POST", creds)
    a.call("/auth/demo/reset", "POST", status=403)
    a.call("/admin", status=403)
    with pool().connection() as db:
        db.execute("update users set role='ADMIN'")
    b = Client(app)
    b.call(
        "/orders",
        "POST",
        dict(symbol="NSE:DEMOA", side="BUY", quantity=3, kind="MARKET"),
        201,
    )
    a.call("/admin")
    for action, target in [
        ("delete_user", b.call("/auth/me")["id"]),
        ("delete_stock", "NSE:DEMOA"),
    ]:
        a.call("/admin/actions", "POST", dict(action=action, target=target))
    b.call("/portfolio", status=401)
    with pool().connection() as db:
        assert one(db, "select quantity from portfolio")["quantity"] == 3
        assert one(db, "select count(*) n from admin_events")["n"] == 2
        assert one(db, "select count(*) n from transactions")["n"] == 1

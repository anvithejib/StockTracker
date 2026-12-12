import re

from jsonschema import Draft202012Validator
from openapi_spec_validator import validate
from test_api import BASE
from test_trade import tick

from backend.app.jobs import notify
from backend.app.validation import spec
from models import pool


def test_contract(app):
    validate(spec)
    live = {
        (re.sub(r"<(?:int:)?(\w+)>", r"{\1}", r.rule[len(BASE) :]), method.lower())
        for r in app.url_map.iter_rules()
        if r.rule.startswith(BASE)
        for method in r.methods - {"OPTIONS", "HEAD"}
    }
    declared = {(p, m) for p, methods in spec["paths"].items() for m in methods}
    assert declared == live
    client = app.test_client()
    csrf = ""
    checked = set()

    def visit(path, method="get", data=None, id=None):
        nonlocal csrf
        route = BASE + path.replace("{id}", str(id)).replace("{symbol}", "NSE:DEMOA")
        op = spec["paths"][path][method]
        r = client.open(
            route,
            method=method,
            json=data,
            headers={"X-CSRF-Token": csrf, "Idempotency-Key": op["operationId"]},
        )
        assert str(r.status_code) in op["responses"], (route, r.data[:200])
        content = op["responses"][str(r.status_code)]["content"]
        assert r.mimetype in content
        if r.is_json:
            name = content[r.mimetype]["schema"]["$ref"].split("/")[-1]
            Draft202012Validator(spec["components"]["schemas"][name]).validate(r.json)
            result = r.json["data"]
            if isinstance(result, dict):
                csrf = result.get("csrfToken", csrf)
        # Bad query for public GETs, absent CSRF for writes, anonymous for private reads.
        other = app.test_client()
        error = other.open(
            route
            + ("?unknown=1" if method == "get" and op.get("security") == [] else ""),
            method=method,
        )
        assert error.status_code in [400, 401, 403, 422], (route, error.status_code)
        Draft202012Validator(spec["components"]["schemas"]["Failure"]).validate(
            error.json
        )
        checked.add((path, method))
        if r.is_json:
            return result

    visit("/auth/csrf")
    visit("/health")
    visit("/ready")
    visit("/brokers")
    visit("/auth/demo", "post")
    visit("/auth/demo/reset", "post")
    visit("/auth/logout", "post")
    creds = dict(username="Example", password="contract-test-pass")
    visit("/auth/register", "post", creds)
    visit("/auth/login", "post", creds)
    visit("/settings", "patch", dict(theme="DARK"))
    for route in [
        "/settings",
        "/auth/me",
        "/stocks",
        "/stocks/{symbol}",
        "/stocks/{symbol}/bars",
        "/market",
    ]:
        visit(route)
    visit("/portfolio/funds", "post", dict(amount="500"))
    s = dict(symbol="NSE:DEMOA")
    oid = visit("/orders", "post", dict(**s, kind="MARKET", side="BUY", quantity=1))[
        "id"
    ]
    visit("/orders")
    visit("/orders/{id}", id=oid)
    visit("/orders/{id}", "delete", id=oid)
    for route in [
        "/portfolio",
        "/transactions",
        "/portfolio/analytics",
        "/portfolio/history",
        "/risk/{symbol}",
        "/reports/portfolio.pdf",
        "/reports/transactions.csv",
    ]:
        visit(route)
    visit("/watchlist", "post", s)
    visit("/watchlist")
    visit("/watchlist/{symbol}", "delete")
    aid = visit("/alerts", "post", dict(**s, direction="ABOVE", threshold="105"))["id"]
    visit("/alerts")
    with pool().connection() as db:
        tick(db, 110)
        notify(db)
    nid = visit("/notifications")[0]["id"]
    visit("/notifications/{id}/read", "post", id=nid)
    visit("/alerts/{id}", "delete", id=aid)
    jid = visit(
        "/backtest",
        "post",
        dict(
            **s, strategy="RSI", capital="100000", start="2024-01-01", end="2024-12-31"
        ),
    )["id"]
    visit("/backtest/{id}", id=jid)
    visit("/jobs/{id}", id=jid)
    with pool().connection() as db:
        db.execute("update users set role='ADMIN' where expires is null")
    visit("/admin")
    visit(
        "/admin/actions",
        "post",
        dict(
            action="add_stock",
            target="NSE:EXAMPLE",
            stock_name="Example",
            stock_price="110",
        ),
    )
    visit("/admin/refresh", "post")
    assert checked == declared

"""Live marks, with reserved funds and shares counted exactly once."""

from flask import current_app

from backend.app.services.market import clock, stale
from models import one, rows
from transactions import money, reserved


def summary(db, uid):
    cash = one(db, "select balance from users where user_id=%s", uid)["balance"]
    held = reserved(db, uid)
    pnl = one(
        db,
        "select coalesce(sum(realised),0) pnl from transactions where user_id=%s",
        uid,
    )["pnl"]
    items = rows(
        db,
        """select s.symbol,s.name,s.sector,s.price,s.asof,p.quantity,p.cost,
    (select coalesce(sum(shares),0) from orders o where o.ticker=s.ticker and o.user_id=p.user_id and status='OPEN') reserved
    from portfolio p join stock s on p.stock_ticker=s.ticker where user_id=%s and quantity>0 order by s.symbol""",
        uid,
    )
    total = sum(x["quantity"] * (x["price"] or 0) for x in items)
    complete = all(x["price"] for x in items)
    t = clock(db)
    for x in items:
        value = x["quantity"] * x["price"] if x["price"] else None
        x.update(
            available=x["quantity"] - x["reserved"],
            average=money(x["cost"] / x["quantity"]),
            value=value,
            unrealised=money(value - x["cost"]) if value else None,
            weight=float(value / total) if complete else None,
            stale=stale(t, x.pop("asof"), current_app.config["QUOTE_MAX_AGE"]),
        )
    return dict(
        cash=cash,
        reserved=money(held),
        available=money(cash - held),
        holdings=items,
        realised=money(pnl),
        unrealised=money(total - sum(x["cost"] for x in items)) if complete else None,
        equity=money(cash + total) if complete else None,
    )


def reconcile(db, uid):
    p = summary(db, uid)
    assert (
        p["cash"]
        == one(db, "select sum(amount) total from cash where user_id=%s", uid)["total"]
    )
    assert p["available"] >= 0 and all(x["available"] >= 0 for x in p["holdings"])
    assert not rows(
        db,
        """select ticker from (
    select stock_ticker ticker,quantity q from opening_positions where user_id=%s
    union all select stock_ticker,case when type='BUY' then quantity else -quantity end from transactions where user_id=%s and order_id is not null
    union all select ticker,extra_shares from position_actions where user_id=%s
    union all select stock_ticker,-quantity from portfolio where user_id=%s
    ) moves group by ticker having sum(q)<>0""",
        uid,
        uid,
        uid,
        uid,
    )
    return p

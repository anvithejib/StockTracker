"""The sole paper execution writer. Caller owns the transaction boundary."""

import hashlib
import json
import re
from datetime import timedelta
from decimal import ROUND_HALF_UP
from decimal import Decimal as D

from flask import current_app
from psycopg.types.json import Jsonb

from backend.app.http import encode, found, require
from backend.app.services.market import IST, clock, is_open, stale
from backend.app.validation import validate
from models import one


def money(amount):
    return D(amount).quantize(D(".01"), rounding=ROUND_HALF_UP)


def fee(gross, bps):
    return money(gross * bps / 10000)


def account(db, uid):
    return found(
        one(
            db,
            "select balance from users where user_id=%s and active and (expires is null or expires>now()) for update",
            uid,
        )
    )["balance"]


def once(db, uid, key, kind, data, perform):
    require(
        re.fullmatch("[A-Za-z0-9._:-]{1,128}", key or ""),
        "Supply an Idempotency-Key",
        400,
    )
    balance = account(db, uid)
    digest = hashlib.sha256(
        json.dumps([kind, data], sort_keys=True).encode()
    ).hexdigest()
    rec = one(db, "select * from requests where user_id=%s and key=%s", uid, key)
    if rec:
        require(
            rec["digest"] == digest,
            "Key already used for another request",
            409,
            "KEY_CONFLICT",
        )
        return rec["result"]
    result = json.loads(json.dumps(perform(balance), default=encode))
    db.execute(
        "insert into requests values(%s,%s,%s,%s)", (uid, key, digest, Jsonb(result))
    )
    return result


def fund(db, uid, key, data):
    amount = D(validate("Funding", data)["amount"])
    require(
        0 < amount <= current_app.config["FUND_MAX"],
        "Amount exceeds virtual funding limit",
    )

    def credit(balance):
        t = clock(db)
        marks = one(
            db,
            """select count(*) n,sum(quantity*price) held,bool_and(price is not null and asof is not null and asof between %s and %s) valid from portfolio p join stock s on s.ticker=p.stock_ticker where p.user_id=%s""",
            t - timedelta(seconds=current_app.config["QUOTE_MAX_AGE"]),
            t,
            uid,
        )
        interim = (
            balance + (marks["held"] or 0) if marks["valid"] or not marks["n"] else None
        )
        db.execute(
            "update users set balance=balance+%s where user_id=%s", (amount, uid)
        )
        row = one(
            db,
            "insert into cash(user_id,amount,kind,source,at_time,interim) values(%s,%s,'DEPOSIT',%s,%s,%s) returning id",
            uid,
            amount,
            key,
            t,
            interim,
        )
        return dict(
            id=str(row["id"]),
            amount=money(amount),
            currency="INR",
            newBalance=money(balance + amount),
            timestamp=t,
        )

    return once(db, uid, key, "fund", data, credit)


ORDER = """select o.id::text,s.symbol,o.side,o.kind,o.quantity,o.lim "limitPrice",o.status,o.reason,o.created,o.updated,o.reserve "reservedCash",o.shares "reservedShares",t.price "fillPrice",t.fees,o.bps "feesBps" from orders o join stock s using(ticker) left join transactions t on t.order_id=o.id """


def get_order(db, uid, oid):
    return found(one(db, ORDER + " where o.user_id=%s and o.id=%s", uid, oid))


def reserved(db, uid):
    return one(
        db,
        "select coalesce(sum(reserve),0) r from orders where user_id=%s and status='OPEN'",
        uid,
    )["r"]


def close(db, oid, state, t, reason=None):
    db.execute(
        """update orders set status=%s,updated=%s,reason=%s,reserve=0,shares=0 where id=%s and status='OPEN'""",
        (state, t, reason, oid),
    )


def place(db, uid, key, data, *, test_fee=None, replay_time=None):
    validate("Order", data)

    def submit(balance):
        t = replay_time or clock(db)
        s = found(
            one(
                db,
                "select ticker from stock where symbol=%s and active",
                data["symbol"],
            )
        )
        oid = one(
            db,
            """insert into orders(user_id,ticker,side,kind,quantity,lim,status,created,updated,bps)
        values(%s,%s,%s,%s,%s,%s,'OPEN',%s,%s,%s) returning id""",
            uid,
            s["ticker"],
            data["side"],
            data["kind"],
            data["quantity"],
            data.get("limitPrice"),
            t,
            t,
            current_app.config["FEES_BPS"],
        )["id"]
        return settle(
            db, uid, oid, initial=True, test_fee=test_fee, replay_time=replay_time
        )

    return once(db, uid, key, "order", data, submit)


def settle(db, uid, oid, initial=False, cancel=False, test_fee=None, replay_time=None):
    balance = account(db, uid)
    order = found(
        one(db, "select * from orders where user_id=%s and id=%s for update", uid, oid)
    )
    t = replay_time or clock(db)

    def finish(state=None, reason=None):
        if state:
            close(db, oid, state, t, reason)
        return get_order(db, uid, oid)

    if order["status"] != "OPEN":
        return finish()
    if not is_open(db, t) or order["created"].astimezone(IST).date() != t.date():
        return finish("REJECTED" if initial else "EXPIRED", "SESSION_CLOSED")
    if cancel:
        return finish("CANCELLED", "USER_CANCELLED")
    ticker = order["ticker"]
    pos = one(
        db,
        "select quantity,cost from portfolio where user_id=%s and stock_ticker=%s for update",
        uid,
        ticker,
    ) or dict(quantity=0, cost=D(0))
    stock = one(db, "select * from stock where ticker=%s for share", ticker)
    if not stock["active"]:
        return finish("REJECTED", "INACTIVE")
    quote = one(
        db,
        "select * from quotes where ticker=%s and asof<=coalesce(%s,'infinity'::timestamptz) order by asof desc limit 1",
        ticker,
        replay_time,
    )
    limit = order["lim"]
    if not quote or stale(t, quote["asof"], current_app.config["QUOTE_MAX_AGE"]):
        return finish("REJECTED", "STALE_QUOTE") if initial else finish()
    q = order["quantity"]
    buy = order["side"] == "BUY"
    price = quote["price"]
    gross = price * q
    fees = fee(gross, order["bps"])
    if test_fee is not None:
        require(current_app.testing)
        fees = D(test_fee)
    hold = limit * q + fee(limit * q, order["bps"]) if limit else gross + fees
    if buy and balance - reserved(db, uid) + order["reserve"] < hold:
        return finish("REJECTED", "INSUFFICIENT_CASH")
    locked = one(
        db,
        "select coalesce(sum(shares),0) r from orders where user_id=%s and ticker=%s and status='OPEN'",
        uid,
        ticker,
    )["r"]
    if not buy and pos["quantity"] - locked + order["shares"] < q:
        return finish("REJECTED", "INSUFFICIENT_SHARES")
    if limit and (
        quote["asof"] < order["created"] or (price > limit if buy else price < limit)
    ):
        db.execute(
            "update orders set reserve=%s,shares=%s where id=%s",
            (hold if buy else 0, 0 if buy else q, oid),
        )
        return finish()
    flow = (-gross if buy else gross) - fees
    n = pos["quantity"] + (q if buy else -q)
    removed = (
        0
        if buy
        else (pos["cost"] * q / pos["quantity"]).quantize(
            D("0.00000001"), rounding=ROUND_HALF_UP
        )
    )
    cost = pos["cost"] - flow if buy else pos["cost"] - removed
    db.execute("update users set balance=balance+%s where user_id=%s", (flow, uid))
    db.execute(
        "insert into cash(user_id,amount,kind,source,at_time) values(%s,%s,'TRADE',%s,%s)",
        (uid, flow, str(oid), t),
    )
    db.execute(
        """insert into transactions(user_id,stock_ticker,type,quantity,price,order_id,quote_id,fees,realised,at_time,fee_version,timestamp)
      values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'SIM-1',%s)""",
        (
            uid,
            ticker,
            order["side"],
            q,
            price,
            oid,
            quote["id"],
            fees,
            0 if buy else flow - removed,
            t,
            t,
        ),
    )
    if n:
        db.execute(
            """insert into portfolio(user_id,stock_ticker,quantity,avg_price,cost) values(%s,%s,%s,%s,%s)
        on conflict(user_id,stock_ticker) do update set quantity=excluded.quantity,avg_price=excluded.avg_price,cost=excluded.cost""",
            (uid, ticker, n, money(cost / n), cost),
        )
    else:
        db.execute(
            "delete from portfolio where user_id=%s and stock_ticker=%s", (uid, ticker)
        )
    return finish("FILLED")

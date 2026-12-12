from decimal import Decimal

from flask import g, redirect, request

from models import one, rows
from stock_details import instrument

from .api import api, body, page
from .http import endpoint, found, require, response
from .jobs import enqueue
from .legacy import bp


@api.route("/watchlist", methods=["GET", "POST"])
@endpoint()
def watch():
    if request.method == "POST":
        s = instrument(g.db, body("Watch")["symbol"])
        g.db.execute(
            "insert into watched values(%s,%s) on conflict do nothing",
            (g.uid, s["ticker"]),
        )
        return response(dict(symbol=s["symbol"]), 201)
    return page(
        rows(
            g.db,
            'select s.symbol,s.name,s.price,s.asof "asOf" from watched join stock s using(ticker) where user_id=%s order by symbol',
            g.uid,
        )
    )


@api.delete("/watchlist/<symbol>")
@endpoint()
def remove(symbol):
    found(
        one(
            g.db,
            "delete from watched using stock s where watched.ticker=s.ticker and user_id=%s and s.symbol=%s returning s.symbol",
            g.uid,
            symbol,
        )
    )
    return response(dict(removed=True))


@api.route("/alerts", methods=["GET", "POST"])
@endpoint()
def alerts():
    if request.method == "POST":
        data = body("Alert")
        s = instrument(g.db, data["symbol"])
        require(s["price"] and s["asof"], "Unavailable price")
        armed = (
            s["price"] < Decimal(data["threshold"])
            if data["direction"] == "ABOVE"
            else s["price"] > Decimal(data["threshold"])
        )
        result = one(
            g.db,
            """insert into alerts(user_id,ticker,direction,threshold,armed,seen) values(%s,%s,%s,%s,%s,%s) returning id::text""",
            g.uid,
            s["ticker"],
            data["direction"],
            data["threshold"],
            armed,
            s["asof"],
        )
        return response(dict(**result, **data), 201)
    return page(
        rows(
            g.db,
            "select a.id::text,s.symbol,a.direction,a.threshold,a.armed from alerts a join stock s using(ticker) where user_id=%s and a.active order by a.id desc",
            g.uid,
        )
    )


@api.delete("/alerts/<int:id>")
@endpoint()
def delete_alert(id):
    return response(
        found(
            one(
                g.db,
                "update alerts set active=false where user_id=%s and id=%s returning id::text",
                g.uid,
                id,
            )
        )
    )


@api.get("/notifications")
@endpoint()
def notices():
    return page(
        rows(
            g.db,
            """select n.id::text,s.symbol,n.observed,n.price,n.read_at "readAt",a.direction,a.threshold from notices n join alerts a on n.alert_id=a.id join stock s using(ticker) where n.user_id=%s order by n.id desc""",
            g.uid,
        )
    )


@api.post("/notifications/<int:id>/read")
@endpoint()
def mark(id):
    return response(
        found(
            one(
                g.db,
                'update notices set read_at=coalesce(read_at,now()) where user_id=%s and id=%s returning id::text,read_at "readAt"',
                g.uid,
                id,
            )
        )
    )


@api.post("/admin/refresh")
@endpoint(admin=True)
def refresh():
    g.db.execute(
        "insert into admin_events(user_id,action,target) values(%s,'REFRESH','synthetic')",
        (g.uid,),
    )
    return response(enqueue(g.db, g.uid, "REFRESH", {}), 202)


@bp.post("/portfolio/update-prices")
@endpoint()
def update():
    enqueue(g.db, g.uid, "REFRESH", {})
    return redirect("/portfolio/")


@api.get("/jobs/<int:id>")
@endpoint()
def job(id):
    return response(
        found(
            one(
                g.db,
                "select id::text,status,kind,params,result from jobs where user_id=%s and id=%s",
                g.uid,
                id,
            )
        )
    )

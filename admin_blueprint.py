import re
from decimal import Decimal as D

from flask import Blueprint, g, redirect, request

from auth import hash_password
from backend.app.http import endpoint, found, require, response
from backend.app.services.market import clock
from models import one, rows

admin = Blueprint("admin", __name__)


@admin.get("/admin/check_session")
@endpoint(admin=True)
def check():
    return {"admin": True}


@admin.get("/api/v1/admin")
@endpoint(admin=True)
def overview():
    return response(
        dict(
            users=rows(
                g.db,
                "select user_id::text id,name,role,active from users where expires is null order by user_id desc limit 100",
            ),
            stocks=rows(
                g.db, "select symbol,name,active from stock order by symbol limit 100"
            ),
        )
    )


@admin.post("/admin/delete_user/<int:target>")
@admin.post("/admin/reset_password/<int:target>")
@admin.post("/admin/delete_stock/<target>")
@admin.post("/admin/add_stock")
@admin.post("/api/v1/admin/actions")
@endpoint(admin=True)
def manage(target=None):
    api = request.is_json
    if request.path.startswith("/api/"):
        require(api, "JSON required", 400)
    body = request.get_json() if api else request.form
    require(isinstance(body, dict))
    action = body.get("action") if api else request.path.split("/")[2]
    target = target or body.get("target") or body.get("ticker")
    require(isinstance(target, (str, int)) and len(str(target)) <= 64)
    db = g.db
    if action in ("delete_user", "reset_password"):
        require(
            str(target).isdigit() and len(str(target)) < 10 and int(target) != g.uid
        )
        found(
            one(
                db,
                "select * from users where user_id=%s and role='USER' for update",
                target,
            )
        )
        if action == "delete_user":
            db.execute(
                "update users set active=false,sid=null where user_id=%s", (target,)
            )
            db.execute(
                "update orders set status='CANCELLED',reason='DEACTIVATED',reserve=0,shares=0,updated=%s where user_id=%s and status='OPEN'",
                (clock(db), target),
            )
        else:
            password = body.get("new_password")
            require(isinstance(password, str) and 10 <= len(password) <= 128)
            db.execute(
                "update users set password_hash=%s,sid=null where user_id=%s",
                (hash_password(password), target),
            )
    elif action == "delete_stock":
        found(
            one(
                db,
                "update stock set active=false where ticker=%s or symbol=%s returning ticker",
                target,
                target,
            )
        )
    elif action == "add_stock":
        name, price = body.get("stock_name"), body.get("stock_price")
        require(
            isinstance(target, str)
            and re.fullmatch(r"(NSE|BSE):[A-Z0-9&._-]{1,16}", target)
            and isinstance(name, str)
            and 0 < len(name) <= 120
            and isinstance(price, str)
            and re.fullmatch(r"[0-9]{1,8}(?:[.][0-9]{1,2})?", price)
            and D(price) > 0,
            "Enter NSE:SYMBOL or BSE:SYMBOL, name and positive price",
        )
        db.execute(
            "insert into stock(ticker,symbol,name,price,asof,source) values(%s,%s,%s,%s,%s,'synthetic')",
            (target, target, name, price, clock(db)),
        )
        db.execute(
            "insert into quotes(ticker,price,asof) values(%s,%s,%s)",
            (target, price, clock(db)),
        )
    else:
        require(False)
    db.execute(
        "insert into admin_events(user_id,action,target) values(%s,%s,%s)",
        (g.uid, action, str(target)),
    )
    return response(dict(updated=True)) if api else redirect("/admin/dashboard")

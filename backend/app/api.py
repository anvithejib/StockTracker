import math
import re
import secrets

from flask import Blueprint, current_app, g, request
from jsonschema import Draft202012Validator, FormatChecker

from buy_stocks import screen
from models import one, rows
from portfolio import summary
from stock_details import prices
from transactions import ORDER, fund, get_order, place, settle

from .accounts import authenticate, enter, leave, register
from .config import ROOT
from .http import endpoint, found, require, response, token
from .services.market import clock, is_open
from .validation import spec, validate

api = Blueprint("api", __name__, url_prefix="/api/v1")


def body(schema):
    return validate(schema, request.get_json())


def key():
    return request.headers.get("Idempotency-Key")


def identity(user):
    return dict(
        id=str(user["user_id"]),
        username=user["name"],
        demo=bool(user["expires"]),
        role=user["role"],
        theme=user["theme"],
        benchmark=user["benchmark"],
        csrfToken=token(),
    )


def meta():
    return dict(
        mode="SYNTHETIC",
        currency="INR",
        asOf=clock(g.db),
        source="Offline simulator",
        stale=bool(
            one(
                g.db,
                "select 1 from stock cross join clock where active and (asof is null or asof>now_at or asof<now_at-%s*interval '1 second') limit 1",
                current_app.config["QUOTE_MAX_AGE"],
            )
        ),
    )


def page(data, **kwargs):
    n = int(request.args.get("limit", 25))
    i = int(request.args.get("cursor", 0))
    require(0 <= i <= 10000000 and 1 <= n <= 100)
    return response(
        data[i : i + n], nextCursor=str(i + n) if len(data) > i + n else None, **kwargs
    )


def dates():
    a, b = (
        request.args.get("start", "1900-01-01"),
        request.args.get("end", "2100-01-01"),
    )
    require(a <= b, "Invalid date range")
    return a, b


@api.before_request
def parameters():
    path = re.sub("<(?:int:)?(\\w+)>", r"{\1}", request.url_rule.rule[7:])
    op = spec["paths"].get(path, {}).get(request.method.lower(), {})
    params = {
        p["name"]: p["schema"] for p in op.get("parameters", []) if p["in"] == "query"
    }
    for name, x in request.args.items():
        require(
            len(x) <= 100 and name in params and len(request.args.getlist(name)) == 1,
            "Unknown or invalid parameter",
            400,
        )
        schema = params[name]
        if name in ("cursor", "limit"):
            require(
                x.isascii() and x.isdigit() and len(x) < 11 and int(x) <= 2147483647,
                "Invalid pagination",
                400,
            )
        try:
            if schema["type"] == "integer":
                x = int(x)
            if schema["type"] == "number":
                x = float(x)
                require(math.isfinite(x))
        except ValueError:
            require(False, "Invalid number", 400)
        require(
            Draft202012Validator(schema, format_checker=FormatChecker()).is_valid(x),
            "Invalid query parameter",
            400,
        )
    if "id" in request.view_args:
        require(0 < request.view_args["id"] < 2**63, "Invalid ID", 400)


@api.get("/health")
def health():
    return response(dict(status="ok"))


@api.get("/ready")
@endpoint(public=True)
def ready():
    import redis

    require(one(g.db, "select 1 from clock") is not None, "Run migration", 503)
    try:
        redis.Redis.from_url(
            current_app.config["REDIS_URL"], socket_connect_timeout=0.5
        ).ping()
    except redis.RedisError:
        require(False, "Queue unavailable", 503)
    return response(dict(status="ready"))


@api.get("/auth/csrf")
def csrf():
    return response(dict(csrfToken=token()))


@api.get("/brokers")
@endpoint(public=True)
def brokers():
    return page(
        rows(g.db, "select brokerage_id::text id,name from brokers order by name")
    )


@api.post("/auth/register")
@endpoint(public=True)
def signup():
    b = body("Register")
    user = register(
        g.db,
        b["username"],
        b["password"],
        b.get("brokerId"),
        b.get("openingCash", 1000000),
    )
    return response(dict(id=str(user["user_id"])), 201)


@api.post("/auth/login")
@endpoint(public=True)
def login():
    b = body("Login")
    user = authenticate(g.db, b["username"], b["password"])
    enter(g.db, user)
    return response(identity(user))


def demo_account(status):
    require(current_app.config["DEMO_MODE"], "Demo disabled", 403)
    user = register(
        g.db, "Demo " + secrets.token_hex(6), secrets.token_urlsafe(32), demo=True
    )
    if request.get_json(silent=True) == {"sample": True}:
        from datetime import datetime, time

        from .services.market import IST, SYMBOLS

        db = g.db
        uid = user["user_id"]
        days = rows(
            db,
            "select day from sessions where day<%s and is_open order by day desc limit 255",
            clock(db).date(),
        )
        if len(days) == 255:
            db.execute(
                "update cash set at_time=%s where user_id=%s",
                (datetime.combine(days[-1]["day"], time(9, 15), IST), uid),
            )
            for n, (symbol, q) in enumerate(
                zip(SYMBOLS, [1250, 540, 410, 300, 225, 100])
            ):
                d = days[245 - n * 29]["day"]
                t = datetime.combine(d, time(9, 16), IST)
                if not one(
                    db, "select 1 from bars where ticker=%s and day=%s", symbol, d
                ):
                    continue
                db.execute(
                    "insert into quotes(ticker,price,asof) select ticker,o,%s from bars where day=%s and ticker=%s on conflict do nothing",
                    (t, d, symbol),
                )
                place(
                    db,
                    uid,
                    "sample-" + str(n),
                    dict(symbol=symbol, side="BUY", kind="MARKET", quantity=q),
                    replay_time=t,
                )
    enter(g.db, user)
    return response(identity(user), status)


@api.post("/auth/demo")
@endpoint(public=True)
def demo():
    if request.data:
        data = request.get_json()
        require(
            isinstance(data, dict)
            and set(data) <= {"sample"}
            and type(data.get("sample", True)) is bool
        )
    return demo_account(201)


@api.post("/auth/demo/reset")
@endpoint()
def reset():
    require(g.user["expires"], "Only demo accounts can reset", 403)
    return demo_account(200)


@api.post("/auth/logout")
@endpoint()
def logout():
    leave(g.db)
    return response(dict(csrfToken=token()))


@api.get("/auth/me")
@api.route("/settings", methods=["GET", "PATCH"])
@endpoint()
def me():
    if request.method == "PATCH":
        g.user.update(body("Settings"))
        g.db.execute(
            "update users set theme=%s,benchmark=%s where user_id=%s",
            (g.user["theme"], g.user["benchmark"], g.uid),
        )
    return response(identity(g.user))


@api.get("/market")
@endpoint()
def market():
    t = clock(g.db)
    return response(
        dict(
            open=is_open(g.db, t),
            nextSession=one(
                g.db,
                "select min(day) d from sessions where is_open and day>%s",
                t.date(),
            )["d"],
            feesBps=current_app.config["FEES_BPS"],
            indices=rows(
                g.db,
                "select distinct on(benchmark) * from indices where day<%s order by benchmark,day desc",
                t.date(),
            ),
        ),
        **meta(),
    )


@api.get("/stocks")
@endpoint()
def stocks():
    from .jobs import cached

    data, hit = cached(
        "screen:" + str(clock(g.db)) + request.query_string.hex(),
        lambda: screen(g.db, request.args),
    )
    return page(data, cache=hit, **meta())


@api.get("/stocks/<symbol>")
@endpoint()
def detail(symbol):
    from .jobs import cached

    data, hit = cached(
        "stock:" + symbol + str(clock(g.db)),
        lambda: found(
            next(
                (s for s in screen(g.db, {}) if symbol in (s["symbol"], s["ticker"])),
                None,
            )
        ),
    )
    return response(data, cache=hit, **meta())


@api.get("/stocks/<symbol>/bars")
@endpoint()
def bars(symbol):
    return page(prices(g.db, symbol, *dates()), **meta())


@api.get("/portfolio")
@endpoint()
def portfolio():
    return response(summary(g.db, g.uid), **meta())


@api.post("/portfolio/funds")
@endpoint()
def deposit():
    return response(fund(g.db, g.uid, key(), body("Funding")), 201)


@api.route("/orders", methods=["GET", "POST"])
@endpoint()
def orders():
    if request.method == "POST":
        order = place(g.db, g.uid, key(), body("Order"))
        if order["status"] == "REJECTED":
            reason = order["reason"]
            return dict(
                error=dict(
                    code=reason,
                    message=reason.replace("_", " ").capitalize(),
                    requestId=g.rid,
                )
            ), 422
        return response(order, 201, **meta())
    return page(
        rows(
            g.db,
            ORDER
            + " where o.user_id=%s and o.status=coalesce(%s,o.status) and s.symbol=coalesce(%s,s.symbol) order by o.id desc",
            g.uid,
            request.args.get("status"),
            request.args.get("symbol"),
        )
    )


@api.route("/orders/<int:id>", methods=["GET", "DELETE"])
@endpoint()
def order(id):
    return response(
        settle(g.db, g.uid, id, cancel=True)
        if request.method == "DELETE"
        else get_order(g.db, g.uid, id)
    )


def history(paginated=False):
    a, b = dates()
    cursor = request.args.get("cursor")
    n = int(request.args.get("limit", 25))
    before = "infinity"
    if cursor:
        row = found(
            one(
                g.db,
                "select coalesce(at_time,timestamp at time zone 'UTC') moment from transactions where user_id=%s and transaction_id=%s",
                g.uid,
                int(cursor),
            )
        )
        before = row["moment"]
    # Keyset pagination remains stable while newer orders arrive.
    return rows(
        g.db,
        """select transaction_id::text id,order_id::text "orderId",s.symbol,type side,quantity,t.price,fees,realised,at_time "timestamp",t.timestamp "legacyTime",
    (case when type='BUY' then -1 else 1 end)*quantity*t.price-fees net
    from transactions t join stock s on s.ticker=t.stock_ticker where user_id=%s
    and coalesce((at_time at time zone 'Asia/Kolkata')::date,t.timestamp::date) between %s and %s
    and s.symbol=coalesce(%s,s.symbol) and type=coalesce(%s,type) and (coalesce(at_time,t.timestamp at time zone 'UTC'),transaction_id)<(%s::timestamptz,%s)
    order by coalesce(at_time,t.timestamp at time zone 'UTC') desc,transaction_id desc limit %s""",
        g.uid,
        a,
        b,
        request.args.get("symbol"),
        request.args.get("side"),
        before,
        int(cursor) if cursor else 2**63 - 1,
        n + 1 if paginated else 100001,
    )


@api.get("/transactions")
@endpoint()
def fills():
    data = history(True)
    n = int(request.args.get("limit", 25))
    return response(data[:n], nextCursor=data[n - 1]["id"] if len(data) > n else None)


@api.get("/risk/<symbol>")
@endpoint()
def risk(symbol):
    from datetime import time

    from ml.registry import manifest_for, score
    from stock_details import instrument

    s = instrument(g.db, symbol)
    current = clock(g.db)
    cutoff = one(
        g.db,
        "select max(day) d from sessions where is_open and (day<%s or (day=%s and %s))",
        current.date(),
        current.date(),
        current.time() >= time(15, 30),
    )["d"]
    selected = request.args.get("asOf", str(cutoff))
    prediction = (
        score(symbol, selected, current_app.config.get("ARTIFACTS", ROOT / "artifacts"))
        if selected <= str(cutoff)
        else None
    )
    if not prediction and selected <= str(cutoff):
        manifest = manifest_for(current_app.config.get("ARTIFACTS", ROOT / "artifacts"))
        if manifest:
            rec = one(
                g.db,
                "select prediction from model_scores where ticker=%s and day=%s and version=%s",
                s["ticker"],
                selected,
                manifest["data"][:12],
            )
            if rec:
                prediction = rec["prediction"]
    return response(
        dict(
            available=bool(prediction),
            prediction=prediction,
            reason=None
            if prediction
            else "No verified model for this listing and session",
        ),
        **meta(),
    )

from flask import (
    Blueprint,
    g,
    redirect,
    render_template,
    request,
    send_from_directory,
)

from models import one, rows

from .accounts import authenticate, enter, leave, register
from .config import ROOT
from .http import endpoint, found, require

bp = Blueprint("legacy", __name__)


def client(page, **data):
    if (ROOT / "frontend/dist/index.html").exists():
        return send_from_directory(ROOT / "frontend/dist", "index.html")
    return render_template("compat.html", page=page, **data)


@bp.get("/assets/<path:name>")
def asset(name):
    return send_from_directory(ROOT / "frontend/dist/assets", name)


@bp.post("/login")
@endpoint(public=True)
def sign_in():
    user = authenticate(g.db, request.form["name"], request.form["password"])
    enter(g.db, user)
    return redirect("/admin/dashboard" if user["role"] == "ADMIN" else "/portfolio/")


@bp.route("/signup", methods=["GET", "POST"])
@endpoint(public=True)
def signup():
    if request.method == "GET":
        return client("Signup", brokers=rows(g.db, "select * from brokers"))
    require(
        request.form["balance"].isascii()
        and request.form["balance"].isdigit()
        and len(request.form["balance"]) <= 7
    )
    register(
        g.db,
        request.form["name"],
        request.form["password"],
        request.form["brokerage"],
        int(request.form["balance"]),
    )
    return redirect("/login")


@bp.post("/logout")
@endpoint()
def logout():
    leave(g.db)
    return redirect("/login")


@bp.get("/admin")
@bp.get("/admin/dashboard")
@endpoint(admin=True)
def admin():
    return client(
        "Administration",
        items=rows(g.db, "select name from users order by name limit 100"),
    )


@bp.get("/portfolio/buy-stocks")
@bp.get("/buy-stocks/buy-stocks")
@bp.get("/markets")
@endpoint()
def markets():
    return client(
        "Markets",
        items=rows(g.db, "select name,symbol,price from stock where active limit 100"),
    )


@bp.get("/stock/stock/<ticker>")
@bp.get("/stocks/<ticker>")
@bp.get("/stock-details/<ticker>")
@endpoint()
def detail(ticker):
    stock = found(
        one(
            g.db,
            "select name,symbol,price from stock where symbol=%s or ticker=%s or symbol=%s order by (symbol=%s) desc limit 1",
            ticker,
            ticker,
            "NSE:" + ticker,
            ticker,
        )
    )
    return client("Stock details", items=[stock])


@bp.get("/portfolio/")
@bp.get("/portfolio")
@bp.get("/dashboard")
@endpoint()
def portfolio():
    return client(
        "Portfolio", items=rows(g.db, "select * from portfolio where user_id=%s", g.uid)
    )


@bp.post("/transactions/buy")
@bp.post("/portfolio/sell-stock")
@bp.post("/portfolio/add_funds")
@endpoint()
def execute():
    from transactions import fund, place

    data = request.get_json()
    key = request.headers.get("Idempotency-Key")
    require(isinstance(data, dict))
    if request.path.endswith("add_funds"):
        result = fund(g.db, g.uid, key, data)
        return dict(new_balance=result["newBalance"])
    ticker = data.get("ticker")
    require(isinstance(ticker, str))
    stock = found(
        one(
            g.db,
            "select symbol from stock where ticker=%s or symbol=%s",
            ticker,
            ticker,
        )
    )
    order = place(
        g.db,
        g.uid,
        key,
        dict(
            symbol=stock["symbol"],
            kind="MARKET",
            side="BUY" if request.path.endswith("/buy") else "SELL",
            quantity=data.get("quantity"),
        ),
    )
    success = order["status"] == "FILLED"
    return dict(
        success=success, message=order["reason"] or "Filled", order=order
    ), 200 if success else 422


@bp.get("/portfolio/allocation")
@bp.get("/portfolio/transactions_history")
@endpoint()
def records():
    from portfolio import summary

    from .api import history

    return (
        summary(g.db, g.uid)["holdings"]
        if request.path.endswith("allocation")
        else history()[:100]
    )


@bp.route("/buy-stocks/<name>", methods=["GET", "POST"])
@endpoint()
def screens(name):
    from buy_stocks import screen

    modes = {
        "high-stocks": "NEAR_HIGH",
        "low-stocks": "NEAR_LOW",
        "highest-eps-growth": "EPS_GROWTH",
        "most-traded-stocks": "VOLUME",
        "undervalued-stocks": "PE",
        "top-movers": "MOVERS",
        "filter-stocks": "",
    }
    found(name in modes)
    opts = dict(screen=modes[name])
    if name == "filter-stocks":
        b = request.get_json()
        require(
            isinstance(b, dict) and all(type(v) in (int, float) for v in b.values())
        )
        opts.update(minEpsGrowth=b.get("min_eps", 0), maxPe=b.get("max_pe", 100))
    data = screen(g.db, opts)
    for x in data:
        x.update(
            eps=x["eps_growth"],
            pe=x["pe_ratio"],
            total_volume=x["volume"],
            percentage_change=float(x["change"] or 0) * 100,
        )
    if name == "top-movers":
        return dict(
            gainers=[x for x in data if x["percentage_change"] > 0][:5],
            losers=[x for x in reversed(data) if x["percentage_change"] < 0][:5],
        )
    return data[:100]


@bp.get("/trade")
@bp.get("/orders")
@bp.get("/transactions")
@bp.get("/settings")
@bp.get("/watchlist")
@bp.get("/risk")
@bp.get("/backtest")
@endpoint()
def workspace():
    return client("StockTracker")


@bp.get("/docs")
def docs():
    return send_from_directory(ROOT / "frontend/dist", "api.html")


@bp.get("/openapi.json")
def contract():
    return send_from_directory(ROOT / "docs", "openapi.json")

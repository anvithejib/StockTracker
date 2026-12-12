"""Screen current listings with point-in-time fundamentals and five-session changes."""

from flask import current_app

from backend.app.services.market import clock, stale
from models import rows


def screen(db, filters):
    now = clock(db)
    stocks = rows(
        db,
        """select s.ticker,s.symbol,s.name,s.sector,s.price,s.source,s.asof "asOf",s.high_52,s.low_52,
    a.pe_ratio,a.dividend_yield,a.volume,case when s.source='synthetic' then a.market_cap end market_cap, q.quarter,q.profit "quarterProfit",q.eps_growth "quarterEps",y.year,y.eps_growth,y.revenue_growth,y.profit,y.earnings,
    round(b.prices[1]/b.prices[6]-1,6) as change
    from stock s left join market_analysis a on a.stock_ticker=s.ticker
    left join lateral(select * from yearly_financials f where f.stock_ticker=s.ticker and f.released<=%s order by f.year desc limit 1)y on true
    left join lateral(select * from quarterly_financials q where q.stock_ticker=s.ticker and q.released<=%s order by q.released desc limit 1)q on true
    left join lateral(select array(select c from bars where ticker=s.ticker and day<%s order by day desc limit 6) prices)b on true
    where s.active order by s.symbol""",
        now.date(),
        now.date(),
        now.date(),
    )
    mode = filters.get("screen")

    def matches(s):
        if filters.get("q", "").lower() not in (s["symbol"] + " " + s["name"]).lower():
            return False
        if not s["symbol"].startswith(filters.get("exchange", "")):
            return False
        if filters.get("sector") and s["sector"] != filters["sector"]:
            return False
        if "minEpsGrowth" in filters and (
            s["eps_growth"] is None or s["eps_growth"] < float(filters["minEpsGrowth"])
        ):
            return False
        if "maxPe" in filters and (
            s["pe_ratio"] is None or s["pe_ratio"] > float(filters["maxPe"])
        ):
            return False
        if mode in ("NEAR_HIGH", "NEAR_LOW"):
            bound = s["high_52" if mode == "NEAR_HIGH" else "low_52"]
            return bound and s["price"] and abs(s["price"] / bound - 1) <= 0.05
        return True

    result = []
    for s in stocks:
        if matches(s):
            s.update(
                stale=stale(now, s["asOf"], current_app.config["QUOTE_MAX_AGE"]),
                exchange=s["symbol"].split(":")[0],
            )
            result.append(s)
    sort = {
        "MOVERS": "change",
        "VOLUME": "volume",
        "EPS_GROWTH": "eps_growth",
        "PE": "pe_ratio",
    }.get(mode)
    if sort:
        result.sort(
            key=lambda x: (
                x[sort] is None,
                (x[sort] or 0) * (1 if mode == "PE" else -1),
            )
        )
    return result

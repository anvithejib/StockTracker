"""Daily close accounting. Use only unadjusted bars; apply dated actions once."""

from bisect import bisect_left
from collections import defaultdict
from datetime import time
from decimal import Decimal as D
from math import sqrt
from statistics import correlation, covariance, mean, stdev

from models import rows
from portfolio import summary

from .market import IST, clock


def metrics(points, rf=0):
    pairs = [(a, b) for a, b in zip(points, points[1:])]
    returns = [b["return"] for a, b in pairs if b["return"] is not None]
    wealth = peak = 1
    dd = 0
    complete = bool(pairs) and len(returns) == len(pairs)
    for r in returns:
        wealth *= 1 + r
        peak = max(peak, wealth)
        dd = min(dd, wealth / peak - 1)
    span = (points[-1]["day"] - points[0]["day"]).days if points else 0
    sd = stdev(returns) if len(returns) >= 20 else None
    aligned = [
        (b["return"], float(b["index"] / a["index"] - 1))
        for a, b in pairs
        if a.get("index") and b.get("index") and b["return"] is not None
    ]
    beta = None
    if len(aligned) >= 20:
        x, y = zip(*aligned)
        if stdev(y) > 0:
            beta = covariance(x, y) / stdev(y) ** 2
    return dict(
        total=wealth - 1 if complete else None,
        cagr=wealth ** (365.25 / span) - 1 if complete and span >= 365 else None,
        volatility=sd * sqrt(252) if sd is not None else None,
        sharpe=(mean(returns) - ((1 + rf) ** (1 / 252) - 1)) / sd * sqrt(252)
        if sd
        else None,
        beta=beta,
        drawdown=dd if complete else None,
        count=len(returns),
        complete=complete,
        annualRiskFree=rf,
        reasons=dict(
            total="Two or more complete closes required",
            cagr="One full year required",
            volatility="20 valid returns required",
            sharpe="20 valid returns and nonzero dispersion required",
            beta="20 aligned returns and varying benchmark required",
        ),
    )


def rebuild(days, cashflows, fills, bars, actions, indices, opening=None):
    held = defaultdict(int, opening or {})
    cash = D(0)
    prev = None
    out = []
    wealth = D(100)
    base = indices.get(days[0]) if days else None
    for d in days:
        for a in actions[d]:
            ticker = a["ticker"]
            cash += held[ticker] * a["dividend"]
            held[ticker] *= a["split"]
        for ticker, q in fills[d]:
            held[ticker] += q
        external = D(0)
        start = prev
        factor = D(1)
        for event in cashflows[d]:
            amount = event["amount"]
            cash += amount
            if event["kind"] == "DEPOSIT":
                external += amount
                if event.get("end"):
                    continue
                interim = event.get("interim")
                if start and interim is not None:
                    factor *= interim / start
                    start = interim + amount
                else:
                    start = None
        missing = [s for s, n in held.items() if n and (d, s) not in bars]
        equity = (
            None
            if missing
            else cash + sum(bars[d, s] * n for s, n in held.items() if n)
        )
        endflow = sum(
            e["amount"] for e in cashflows[d] if e.get("end") and e["kind"] == "DEPOSIT"
        )
        rate = (
            factor * (equity - endflow) / start - 1
            if start and equity is not None
            else None
        )
        if out:
            wealth = (
                wealth * (1 + rate) if rate is not None and wealth is not None else None
            )
        idx = indices.get(d)
        out.append(
            {
                "day": d,
                "cash": cash,
                "external": external,
                "equity": equity,
                "missing": missing,
                "return": float(rate) if rate is not None else None,
                "wealth": float(wealth)
                if wealth is not None and equity is not None
                else None,
                "index": idx,
                "benchmark": float(idx / base * 100) if idx and base else None,
            }
        )
        prev = equity
    return out


def analyze(db, uid, benchmark, start, end):
    t = clock(db)
    ledger = rows(db, "select * from cash where user_id=%s order by at_time,id", uid)
    first = ledger[0]["at_time"].astimezone(IST).date()
    cutoff = t.date()
    closed = t.time() >= time(15, 30)
    days = [
        r["day"]
        for r in rows(
            db,
            "select day from sessions where is_open and day>=%s and (day<%s or (day=%s and %s)) order by day",
            first,
            cutoff,
            cutoff,
            closed,
        )
    ]
    flows, fills, actions = defaultdict(list), defaultdict(list), defaultdict(list)
    for e in ledger:
        if e["kind"] == "DIVIDEND":
            continue  # replayed from actions, not credited twice
        stamp = e["at_time"].astimezone(IST)
        e["end"] = stamp.time() >= time(15, 30)

        n = bisect_left(days, stamp.date())
        if n < len(days):
            flows[days[n]].append(e)
    opening = {
        r["stock_ticker"]: r["quantity"]
        for r in rows(db, "select * from opening_positions where user_id=%s", uid)
    }
    tickers = set(opening)
    for f in rows(
        db,
        "select * from transactions where user_id=%s and order_id is not null order by at_time",
        uid,
    ):
        tickers.add(f["stock_ticker"])
        fills[f["at_time"].astimezone(IST).date()].append(
            (f["stock_ticker"], f["quantity"] * (1 if f["type"] == "BUY" else -1))
        )
    bars = {
        (r["day"], r["ticker"]): r["c"]
        for r in rows(
            db,
            "select day,ticker,c from bars where ticker=any(%s) and day between %s and %s",
            list(tickers),
            first,
            cutoff,
        )
    }
    indices = {
        r["day"]: r["price"]
        for r in rows(
            db,
            "select * from indices where benchmark=%s and day between %s and %s",
            benchmark,
            first,
            cutoff,
        )
    }
    for a in rows(db, "select * from actions where ticker=any(%s)", list(tickers)):
        actions[a["day"]].append(a)
    points = [
        p
        for p in rebuild(days, flows, fills, bars, actions, indices, opening)
        if start <= p["day"].isoformat() <= end
    ]
    if points:
        base = points[0]["index"]
        wealth = 100 if points[0]["equity"] is not None else None
        for n, p in enumerate(points):
            if n:
                wealth = (
                    wealth * (1 + p["return"])
                    if p["return"] is not None and wealth is not None
                    else None
                )
            p["wealth"] = wealth
            p["benchmark"] = (
                float(p["index"] / base * 100) if p["index"] and base else None
            )
    stats = metrics(points)
    p = summary(db, uid)
    sectors = defaultdict(float)
    weights = []
    for h in p["holdings"]:
        if h["weight"] is not None:
            sectors[h["sector"]] += h["weight"]
            weights.append(h["weight"])
    corr = []
    names = {
        s["symbol"]: s["ticker"]
        for s in rows(
            db, "select symbol,ticker from stock where ticker=any(%s)", list(tickers)
        )
    }
    names = {
        h["symbol"]: names[h["symbol"]] for h in p["holdings"] if h["symbol"] in names
    }
    dates = [p["day"] for p in points]
    for i, x in enumerate(names):
        for y in list(names)[i + 1 :]:
            sample = [
                tuple(float(bars[b, names[k]] / bars[a, names[k]] - 1) for k in (x, y))
                for a, b in zip(dates, dates[1:])
                if all((d, names[k]) in bars for k in (x, y) for d in (a, b))
            ]
            value = None
            if len(sample) >= 20:
                u, v = zip(*sample)
                if stdev(u) and stdev(v):
                    value = correlation(u, v)
            corr.append(dict(x=x, y=y, count=len(sample), value=value))
    last = points[-1] if points else {}
    diff = (
        last["wealth"] - last["benchmark"]
        if last.get("wealth") and last.get("benchmark")
        else None
    )
    return dict(
        points=points,
        stats=stats,
        benchmark=benchmark,
        excessPoints=diff,
        sectors=dict(sectors),
        largest=max(weights, default=None),
        concentration=sum(x * x for x in weights) if weights else None,
        correlations=corr,
    )

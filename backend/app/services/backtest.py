"""Long-only close signals, applied to the next session's unadjusted open."""

import json
from datetime import date
from decimal import Decimal as D
from hashlib import sha256
from statistics import mean

from models import rows
from stock_details import instrument
from transactions import fee, money

from ..http import encode, require
from .analytics import metrics
from .market import clock


def signals(closes, strategy, params):
    fast, slow = params.get("fast", 20), params.get("slow", 50)
    period = params.get("period", 20 if strategy == "MOMENTUM" else 14)
    gain = loss = D(0)
    target = False
    result = []
    for i, c in enumerate(closes):
        if strategy == "BUY_HOLD":
            target = True
        elif strategy == "SMA" and i + 1 >= slow:
            target = mean(closes[i + 1 - fast : i + 1]) > mean(
                closes[i + 1 - slow : i + 1]
            )
        elif strategy == "MOMENTUM" and i >= period:
            target = c > closes[i - period]
        elif strategy == "RSI" and i:
            delta = c - closes[i - 1]
            u, v = max(delta, 0), max(-delta, 0)
            if i <= period:
                gain += D(u) / period
                loss += D(v) / period
            else:
                gain, loss = (
                    (gain * (period - 1) + u) / period,
                    (loss * (period - 1) + v) / period,
                )
            if i >= period:
                rsi = 100 * gain / (gain + loss) if gain + loss else 50
                if rsi < 30:
                    target = True
                if rsi > 70:
                    target = False
        result.append(target)
    return result


def execute(bars, targets, first, capital, bps, slippage):
    cash = D(capital)
    qty = 0
    fees = turnover = D(0)
    log = []
    curve = []
    prior = cash
    for i in range(first, len(bars)):
        b = bars[i]
        cash += qty * D(b.get("dividend", 0))
        qty *= b.get("split", 1)
        buy = targets[i - 1]
        if buy != bool(qty):
            price = money(
                D(b["open"]) * (10000 + (slippage if buy else -slippage)) / 10000
            )
            n = int(cash * 10000 / (price * (10000 + bps))) if buy else qty
            if buy and price * (n + 1) + fee(price * (n + 1), bps) <= cash:
                n += 1
            gross = n * price
            charge = fee(gross, bps)
            if n:
                qty = n if buy else 0
                cash += (-gross if buy else gross) - charge
                fees += charge
                turnover += gross
                log.append(
                    dict(
                        day=b["session"],
                        signal=bars[i - 1]["session"],
                        side="BUY" if buy else "SELL",
                        quantity=n,
                        fillPrice=price,
                        fee=charge,
                    )
                )
        equity = cash + qty * D(b["close"])
        curve.append(
            {
                "day": date.fromisoformat(str(b["session"])),
                "equity": equity,
                "return": float(equity / prior - 1),
                "wealth": float(equity / D(capital) * 100),
            }
        )
        prior = equity
    stats = metrics([dict(day=curve[0]["day"]), *curve])
    return dict(
        capital=capital,
        cash=cash,
        quantity=qty,
        equity=prior,
        fees=fees,
        turnover=float(turnover / D(capital)),
        trades=log,
        points=curve,
        stats=stats,
    )


def dataset(db, p):
    args = p.get("parameters", {})
    require(
        set(args)
        <= dict(
            SMA={"fast", "slow"}, RSI={"period"}, MOMENTUM={"period"}, BUY_HOLD=set()
        )[p["strategy"]]
        and all(type(v) is int and 2 <= v <= 200 for v in args.values())
        and args.get("fast", 20) < args.get("slow", 50),
        "Invalid strategy periods",
    )
    require(
        p["start"] < p["end"] < clock(db).date().isoformat()
        and D(p["capital"]) <= 100000000,
        "Choose completed sessions and capital up to INR 100 million",
    )
    ticker = instrument(db, p["symbol"])["ticker"]
    data = rows(
        db,
        """select day as session,o as open,c as close,coalesce(a.split,1) split,coalesce(a.dividend,0) dividend
    from bars b left join actions a using(ticker,day) join sessions using(day) where ticker=%s and day<=%s and is_open order by day""",
        ticker,
        p["end"],
    )
    first = next(
        (i for i, b in enumerate(data) if str(b["session"]) >= p["start"]), len(data)
    )
    require(
        first >= max(50, args.get("slow", 0), args.get("period", 0) + 1)
        and 2 <= len(data) - first <= 1250,
        "Need 50 prior closes and 2–1,250 evaluation sessions",
    )
    return data, first


def simulate(db, p):
    data, first = dataset(db, p)
    last = data[0]["close"]
    adjusted = []
    for b in data:
        if adjusted:
            adjusted.append(
                adjusted[-1] * (b["close"] * b["split"] + b["dividend"]) / last
            )
        else:
            adjusted.append(b["close"])
        last = b["close"]
    args = (first, p["capital"], p.get("feesBps", 0), p.get("slippageBps", 0))
    result = execute(
        data, signals(adjusted, p["strategy"], p.get("parameters", {})), *args
    )
    baseline = execute(data, [True] * len(data), *args)
    for x, y in zip(result["points"], baseline.pop("points")):
        x["benchmark"] = y["wealth"]
    result.update(
        baseline=baseline,
        settings=p,
        seed=42,
        fingerprint=sha256(json.dumps(data, default=encode).encode()).hexdigest(),
    )
    return json.loads(json.dumps(result, default=encode))

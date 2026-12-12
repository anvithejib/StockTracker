"""Offline exchange. Exchange time advances only on an explicit simulation tick."""

from datetime import date, time, timedelta
from math import exp
from random import Random
from zoneinfo import ZoneInfo

from models import one

IST = ZoneInfo("Asia/Kolkata")
START = date(2025, 1, 6)
SYMBOLS = [
    "NSE:DEMOA",
    "BSE:DEMOB",
    "NSE:M&M",
    "NSE:AKASH",
    "BSE:KAVERI",
    "NSE:LOTUS",
    "NSE:VEDA",
    "BSE:ASTRA",
    "NSE:TARA",
    "BSE:ARUN",
    "NSE:SURYA",
    "BSE:NEEL",
]
NAMES = [
    "Deccan Energy",
    "Bharat Finance",
    "M&M Industries",
    "Akash Digital",
    "Kaveri Bank",
    "Lotus Health",
    "Veda Labs",
    "Astra Motors",
    "Tara Power",
    "Arun Foods",
    "Surya Systems",
    "Neel Capital",
]
SECTORS = [
    "Energy",
    "Finance",
    "Industrials",
    "Technology",
    "Finance",
    "Healthcare",
    "Healthcare",
    "Industrials",
    "Energy",
    "Consumer",
    "Technology",
    "Finance",
]


def clock(db):
    return one(db, "select now_at from clock")["now_at"].astimezone(IST)


def is_open(db, t):
    return time(9, 15) <= t.time() < time(15, 30) and bool(
        one(db, "select day from sessions where day=%s and is_open", t.date())
    )


def stale(t, asof, age):
    return not asof or not 0 <= (t - asof).total_seconds() <= age


def calendar():
    for i in range(-1900, 370):
        d = START + timedelta(days=i)
        if d.weekday() < 5 and d.strftime("%m-%d") not in ("01-26", "08-15", "10-02"):
            yield d


def series(index, seed=42):
    """Seeded lognormal walk with alternating low/high volatility. Anchor demo prices."""
    rng = Random(seed + index)
    days = [d for d in calendar() if d < START]
    values = []
    prev = 100
    for j, d in enumerate(days):
        sigma = (0.009, 0.032)[((j + index * 27) // 85) % 2] if index >= 0 else 0.008
        o = prev * exp(rng.gauss(0, sigma / 3))
        prev = o * exp(rng.gauss(0.00025, sigma))
        values.append(
            (
                d,
                o,
                max(o, prev) * 1.004,
                min(o, prev) * 0.996,
                prev,
                rng.randrange(50000, 2000000),
            )
        )
    factor = (100 + index * 53 if index >= 0 else -index * 20000) / prev
    return [(d, *(round(x * factor, 2) for x in prices), v) for d, *prices, v in values]


def bounds(db, day):
    db.execute(
        """update stock s set high_52=q.h,low_52=q.l from (select ticker,max(h) h,min(l) l from bars where day>%s::date-364 and day<=%s group by ticker) q where s.ticker=q.ticker""",
        (day, day),
    )


def seed(db, count=len(SYMBOLS)):
    t = clock(db)
    db.execute(
        "insert into brokers(name) values ('Paper Exchange') on conflict do nothing"
    )
    db.cursor().executemany(
        "insert into sessions(day) values(%s) on conflict do nothing",
        [(d,) for d in calendar()],
    )
    for i, s in enumerate(SYMBOLS[:count]):
        if not one(
            db,
            "insert into stock(ticker,symbol,name,sector,price,asof,source) values(%s,%s,%s,%s,%s,%s,'synthetic') on conflict do nothing returning ticker",
            s,
            s,
            NAMES[i],
            SECTORS[i],
            100 + 53 * i,
            t,
        ):
            continue
        data = series(i)
        with db.cursor().copy(
            "copy bars(ticker,day,o,h,l,c,volume) from stdin"
        ) as copy:
            for bar in data:
                copy.write_row((s, *bar))
        db.execute(
            "insert into quotes(ticker,price,asof) select ticker,price,asof from stock where ticker=%s",
            (s,),
        )
        db.execute(
            "insert into market_analysis values (%s,%s,%s,%s,%s)",
            (s, 8 + i * 2, 1 + i / 10, (100 + i * 53) * 20, data[-1][-1]),
        )
        db.execute(
            "insert into yearly_financials values(%s,2024,%s,%s,%s,%s,'2024-12-31','synthetic')",
            (s, 21 - i, 15 - i, 400 + i * 10, 2000 + i * 100),
        )
    for i, s in enumerate(SYMBOLS[:count]):
        db.execute(
            """insert into quarterly_financials(stock_ticker,quarter,eps_growth,revenue_growth,profit,earnings,released,source)
        select ticker,'2024 Q3',%s,%s,%s,%s,'2024-11-01','synthetic' from stock where ticker=%s and source='synthetic' on conflict do nothing""",
            (18 - i, 12 - i, 100 + i, 500 + 25 * i, s),
        )
    for i, key in enumerate(["NIFTY50", "SENSEX"], 1):
        if not one(db, "select 1 from indices where benchmark=%s limit 1", key):
            with db.cursor().copy("copy indices from stdin") as copy:
                for d, _, _, _, price, _ in series(-i):
                    copy.write_row((d, key, price))
    bounds(db, t.date())

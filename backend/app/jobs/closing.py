"""Close raw intraday observations once per session, then queue derived values."""

from datetime import time

from models import one, pool, rows

from ..services.analytics import analyze
from ..services.market import bounds


def close_market(db, t):
    # Derive only observed closes. Suspended or absent symbols stay missing.
    if t.time() < time(15, 30):
        return
    d = t.date()
    if not one(db, "select day from sessions where day=%s and is_open", d):
        return
    added = rows(
        db,
        """insert into bars(ticker,day,o,h,l,c,volume)
        select q.ticker,%s,(array_agg(q.price order by q.asof))[1],max(q.price),min(q.price),
        (array_agg(q.price order by q.asof desc))[1],sum(1000+abs(hashtext(q.ticker||q.asof::text)::bigint) %% 20000)
        from quotes q join stock s using(ticker)
        where (q.asof at time zone 'Asia/Kolkata')::date=%s and s.source='synthetic'
        group by q.ticker on conflict do nothing returning ticker""",
        d,
        d,
    )
    if not added:
        return
    db.execute(
        """insert into indices(day,benchmark,price)
        select %s,benchmark,round((price*(1+0.002*sin(%s+length(benchmark))))::numeric,2)
        from (select distinct on(benchmark) benchmark,price from indices where day<%s order by benchmark,day desc) prior
        on conflict do nothing""",
        (d, d.toordinal(), d),
    )
    db.execute(
        """update market_analysis m set volume=b.volume from bars b
        where b.ticker=m.stock_ticker and b.day=%s""",
        (d,),
    )
    bounds(db, d)
    db.execute(
        "insert into jobs(kind,params) values('SCORE',jsonb_build_object('day',%s::date))",
        (d,),
    )
    db.execute(
        """insert into jobs(user_id,kind,params)
        select user_id,'VALUATION',jsonb_build_object('day',%s::date) from users where active and (expires is null or expires>now())""",
        (d,),
    )


def valuation(job):
    day = job["params"]["day"]
    with pool().connection() as db:
        data = analyze(db, job["user_id"], "NIFTY50", day, day)
        for p in data["points"]:
            db.execute(
                """insert into valuations values(%s,%s,%s) on conflict(user_id,day)
             do update set equity=excluded.equity""",
                (job["user_id"], day, p["equity"]),
            )
    return dict(
        day=day,
        complete=bool(data["points"] and data["points"][0]["equity"] is not None),
    )

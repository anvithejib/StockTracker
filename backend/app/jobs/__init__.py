import hashlib
import json
import time
from decimal import Decimal

from flask import current_app
from psycopg.types.json import Jsonb
from redis import Redis, RedisError
from rq import Queue

from models import one, pool, rows
from transactions import money, settle

from ..http import encode
from ..services.market import bounds, clock, is_open


def cache():
    return Redis.from_url(
        current_app.config["REDIS_URL"], socket_connect_timeout=0.4, socket_timeout=2
    )


def namespace():
    return "stock:v2:" + current_app.config.get("SCHEMA", "public")


def cached(name, loader):
    key = namespace() + ":synthetic:" + name
    r = cache()
    try:
        value = r.get(key)
        if value:
            return json.loads(value), "HIT"
    except RedisError:
        return loader(), "BYPASS"
    result = loader()
    try:
        r.setex(key, 30, json.dumps(result, default=encode))
    except RedisError:
        return result, "BYPASS"
    return result, "MISS"


def notify(db):
    for a in rows(db, "select * from alerts where active order by id for update"):
        for q in rows(
            db,
            "select * from quotes where ticker=%s and asof>%s and asof<=(select now_at from clock) order by asof",
            a["ticker"],
            a["seen"],
        ):
            crossing = (
                q["price"] >= a["threshold"]
                if a["direction"] == "ABOVE"
                else q["price"] <= a["threshold"]
            )
            if crossing and a["armed"]:
                db.execute(
                    "insert into notices(user_id,alert_id,price,observed) values(%s,%s,%s,%s) on conflict do nothing",
                    (a["user_id"], a["id"], q["price"], q["asof"]),
                )
            a["armed"] = not crossing
            db.execute(
                "update alerts set armed=%s,seen=%s where id=%s",
                (a["armed"], q["asof"], a["id"]),
            )


class SyntheticProvider:
    def batch(self, stocks, t):
        for s in stocks:
            digest = hashlib.sha256((s["ticker"] + t.isoformat()).encode()).digest()
            yield (
                s["ticker"],
                max(
                    Decimal(".01"),
                    money(s["price"] * (10000 + digest[0] - 127) / 10000),
                ),
            )


def refresh(provider=None, advance=0):
    with pool().connection() as db:
        if not one(db, "select pg_try_advisory_xact_lock(740321) ok")["ok"]:
            return
        if not 0 <= advance <= 86400:
            raise ValueError("Clock advances by at most a day")
        before = clock(db)
        if advance:
            db.execute(
                "update clock set now_at=now_at+%s*interval '1 second'", (advance,)
            )
        t = clock(db)
        if t.date() != before.date():
            from .actions import apply_actions

            apply_actions(db, t.date())
        stocks = rows(
            db,
            "select ticker,price from stock where source='synthetic' and active and asof<%s order by ticker",
            t,
        )
        skipped = []
        if is_open(db, t):
            for ticker, price in (provider or SyntheticProvider()).batch(stocks, t):
                if (
                    not isinstance(price, Decimal)
                    or not price.is_finite()
                    or not 0 < price < 100000000
                ):
                    skipped.append(ticker)
                    continue
                if one(
                    db,
                    "insert into quotes(ticker,price,asof) values(%s,%s,%s) on conflict do nothing returning id",
                    ticker,
                    price,
                    t,
                ):
                    db.execute(
                        "update stock set price=%s,asof=%s where ticker=%s",
                        (price, t, ticker),
                    )
        if advance:
            bounds(db, t.date())
        from .closing import close_market

        close_market(db, t)
        notify(db)
    with pool().connection() as db:
        pending = rows(
            db, "select id,user_id from orders where status='OPEN' order by user_id,id"
        )
    for order in pending:
        with pool().connection() as db:
            uid = order["user_id"]
            if one(
                db,
                "select 1 from users where user_id=%s and active and (expires is null or expires>now()) for update",
                uid,
            ):
                settle(db, uid, order["id"])
            else:
                db.execute(
                    "update orders set status='EXPIRED',reason='ACCOUNT_EXPIRED',reserve=0,shares=0 where id=%s and status='OPEN'",
                    (order["id"],),
                )
    return dict(asOf=t.isoformat(), skipped=skipped)


def enqueue(db, uid, kind, params):
    return one(
        db,
        """insert into jobs(user_id,kind,params) values(%s,%s,%s) returning id::text,status,kind,params""",
        uid,
        kind,
        Jsonb(params),
    )


def run_job(jid):
    with pool().connection() as db:
        job = one(
            db,
            """update jobs set status='RUNNING',attempts=attempts+1,lease=now()+interval '5 minutes'
        where id=%s and status='QUEUED' returning *""",
            jid,
        )
    if not job:
        return
    try:
        if job["kind"] == "REFRESH":
            result = refresh()
        elif job["kind"] == "VALUATION":
            from .closing import valuation

            result = valuation(job)
        elif job["kind"] == "SCORE":
            from ml.score import closing_scores

            from ..config import ROOT

            result = closing_scores(
                job["params"]["day"],
                current_app.config.get("ARTIFACTS", ROOT / "artifacts"),
            )
        elif job["kind"] == "BACKTEST":
            from ..services.backtest import simulate

            with pool().connection() as db:
                result = simulate(db, job["params"])
        else:
            raise ValueError("Unrecognized job")
        with pool().connection() as db:
            db.execute(
                "update jobs set status='SUCCEEDED',result=%s where id=%s",
                (Jsonb(result), jid),
            )
    except Exception as exc:
        current_app.logger.error(
            "job=%s attempt=%s error=%s", jid, job["attempts"], type(exc).__name__
        )
        with pool().connection() as db:
            db.execute(
                """update jobs set status=case when attempts>=3 then 'FAILED' else 'QUEUED' end,
            lease=now()+interval '5 seconds'*attempts,result='{"error":"Job failed. Check data and parameters."}' where id=%s""",
                (jid,),
            )


def dispatch():
    conn = cache()
    with pool().connection() as db:
        db.execute(
            "update jobs set status=case when attempts>=3 then 'FAILED' else 'QUEUED' end where status='RUNNING' and lease<now()"
        )
        pending = rows(
            db,
            """update jobs set lease=now()+interval '30 seconds' where id in
        (select id from jobs where status='QUEUED' and (lease is null or lease<now()) order by id limit 50 for update skip locked) returning id""",
        )
    queue = Queue("synthetic", connection=conn, default_timeout=240, serializer="json")
    for task in pending:
        queue.enqueue("backend.app.jobs.worker.execute", task["id"], result_ttl=60)


def schedule():
    while True:
        try:
            with cache().lock(
                namespace() + ":scheduler", timeout=60, blocking_timeout=1
            ):
                with pool().connection() as db:
                    if not one(
                        db,
                        "select 1 from jobs where kind='REFRESH' and (status in ('QUEUED','RUNNING') or created>now()-interval '1 minute')",
                    ):
                        enqueue(db, None, "REFRESH", {})
                dispatch()
        except Exception as e:
            current_app.logger.warning("Scheduler retry %s", type(e).__name__)
        time.sleep(2)

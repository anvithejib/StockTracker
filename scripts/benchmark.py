"""Flask client requests with a real isolated PostgreSQL schema and Redis keys."""

import json
import os
import platform
import secrets
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import psycopg

from backend.app import create_app
from backend.app.jobs import cache, namespace
from backend.app.services.market import clock, seed
from backend.migrations import migrate
from local import configure
from models import one, pool


def main():
    configure(True)
    schema = "bench_" + secrets.token_hex(6)
    app = create_app(dict(os.environ, TESTING=True, SCHEMA=schema))
    with (
        app.app_context(),
        psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as con,
    ):
        con.execute("create schema " + schema)
        try:
            migrate(os.environ["DATABASE_URL"], schema)
            with pool().connection() as db:
                seed(db)
                t = str(clock(db))
                count = one(db, "select count(*) n from bars")["n"]
            client = app.test_client()
            csrf = client.get("/api/v1/auth/csrf").json["data"]["csrfToken"]
            assert (
                client.post(
                    "/api/v1/auth/demo", headers={"X-CSRF-Token": csrf}
                ).status_code
                == 201
            )
            report = dict(
                host=platform.system(),
                cpu=platform.processor(),
                python=platform.python_version(),
                logicalCpus=os.cpu_count(),
                bars=count,
                instruments=12,
                concurrency=1,
                results={},
            )
            redis = cache()
            for path, suffix in [
                ("stocks/NSE:DEMOA", "stock:NSE:DEMOA" + t),
                ("stocks?screen=MOVERS", "screen:" + t + b"screen=MOVERS".hex()),
            ]:
                key = namespace() + ":synthetic:" + suffix
                url = "/api/v1/" + path
                for mode in ["cold", "warm"]:
                    client.get(url)
                    timings = []
                    hits = errors = 0
                    for _ in range(100):
                        if mode == "cold":
                            redis.delete(key)
                        start = perf_counter_ns()
                        r = client.get(url)
                        timings.append(round((perf_counter_ns() - start) / 1e6, 3))
                        errors += int(r.status_code != 200)
                        hits += int(r.json["meta"]["cache"] == "HIT")
                    row = dict(
                        median_ms=median(timings),
                        p95_ms=sorted(timings)[94],
                        errors=errors,
                        hits=hits,
                        provider_calls=0,
                    )
                    print(path, mode, row)
                    assert hits == (100 if mode == "warm" else 0) and errors == 0
                    report["results"][path + " " + mode] = dict(row, raw_ms=timings)
                redis.delete(key)
            Path("docs/benchmark.json").write_text(json.dumps(report, indent=2))
        finally:
            pool().close()
            con.execute("drop schema " + schema + " cascade")


if __name__ == "__main__":
    main()

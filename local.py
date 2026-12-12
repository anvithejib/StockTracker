"""Native Windows launcher. Reads only development secrets created by scripts/setup.py."""

import os
import subprocess
import sys
import time
from pathlib import Path

from dotenv import dotenv_values


def configure(test=False):
    local = dotenv_values(".env.synthetic", interpolate=False)
    for k in list(os.environ):
        if k.startswith("PG") or k in (
            "DATABASE_URL",
            "REDIS_URL",
            "FLASK_DEBUG",
            "FLASK_APP",
            "FLASK_ENV",
            "SECRET_KEY",
        ):
            del os.environ[k]
    os.environ.update(local, FLASK_SKIP_DOTENV="1")
    db = "stock_test" if test else "stock_demo"
    os.environ.update(
        DATABASE_URL=f"postgresql://stock:{local['POSTGRES_PASSWORD']}@127.0.0.1:55439/{db}",
        REDIS_URL=f"redis://:{local['REDIS_PASSWORD']}@127.0.0.1:56389/{15 if test else 0}",
        APP_ENV="test" if test else "development",
    )
    return local


def services(action):
    import psycopg
    import redis

    local = configure()
    root = Path(".local").resolve()
    pg = next(root.glob("node_modules/**/postgres.exe")).parent
    data = root / "pg"
    r = redis.Redis.from_url(os.environ["REDIS_URL"])
    if action == "stop":
        r.shutdown(nosave=True)
        subprocess.run([pg / "pg_ctl", "stop", "-D", data], check=True)
        return
    if not (data / "PG_VERSION").exists():
        pw = root / "init.pw"
        pw.write_text(local["POSTGRES_PASSWORD"])
        try:
            subprocess.run(
                [
                    pg / "initdb",
                    "-U",
                    "stock",
                    "-A",
                    "scram-sha-256",
                    "--pwfile",
                    pw,
                    "-D",
                    data,
                    "--locale=C",
                    "-E",
                    "UTF8",
                ],
                check=True,
            )
        finally:
            pw.unlink()
    if subprocess.run(
        [pg / "pg_ctl", "status", "-D", data], stdout=subprocess.DEVNULL
    ).returncode:
        subprocess.run(
            [
                pg / "pg_ctl",
                "start",
                "-D",
                data,
                "-l",
                root / "pg.log",
                "-o",
                "-h 127.0.0.1 -p 55439",
            ],
            check=True,
        )
    try:
        r.ping()
    except redis.ConnectionError:
        (root / "local.conf").write_text(
            "bind 127.0.0.1\nport 56389\nrequirepass "
            + local["REDIS_PASSWORD"]
            + '\nsave ""\n'
        )
        with (root / "redis.log").open("a") as out:
            subprocess.Popen(
                [next(root.glob("redis/**/redis-server.exe")), "local.conf"],
                cwd=root,
                stdout=out,
                stderr=out,
                stdin=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW
                | subprocess.CREATE_NEW_PROCESS_GROUP,
            )
        time.sleep(1)
        r.ping()
    with psycopg.connect(
        os.environ["DATABASE_URL"].rsplit("/", 1)[0] + "/postgres", autocommit=True
    ) as c:
        for name in ("stock_test", "stock_demo"):
            if not c.execute(
                "select 1 from pg_database where datname=%s", (name,)
            ).fetchone():
                c.execute("create database " + name)
    print("Isolated services ready")


if __name__ == "__main__":
    action = sys.argv[1]
    if action in ("start", "stop"):
        services(action)
    else:
        configure(action == "pytest")
        sys.exit(subprocess.call([sys.executable, "-m", *sys.argv[1:]]))

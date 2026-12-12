"""Non-destructive recovery rehearsal confined to a private native test cluster."""

import os
from pathlib import Path
from secrets import token_hex
from urllib.parse import urlsplit

import psycopg
from psycopg import sql

from backend.migrations import migrate
from local import configure


def rehearsal():
    configure(True)
    url = os.environ["DATABASE_URL"]
    parsed = urlsplit(url)
    if (parsed.hostname, parsed.port, parsed.path) != (
        "127.0.0.1",
        55439,
        "/stock_test",
    ):
        raise ValueError("Require dedicated test instance")
    prefix = url.rsplit("/", 1)[0] + "/"
    source = "fixture_" + token_hex(6)
    backup = "backup_" + token_hex(6)
    restore = "recovery_" + token_hex(6)
    with psycopg.connect(url, autocommit=True) as db:
        if (
            Path(db.execute("show data_directory").fetchone()[0]).resolve()
            != Path(".local/pg").resolve()
        ):
            raise RuntimeError("Wrong cluster")
        made = []

        def clone(new, old):
            db.execute(
                sql.SQL("create database {} template {}").format(
                    sql.Identifier(new), sql.Identifier(old)
                )
            )
            made.append(new)

        try:
            clone(source, "template0")
            with psycopg.connect(prefix + source) as q:
                for path in [
                    "backend/migrations/base.sql",
                    "backend/tests/functions.sql",
                    "backend/tests/triggers.sql",
                ]:
                    q.execute(Path(path).read_text(encoding="utf8"))
                q.execute("""insert into brokers(name) values('Demo');
                    insert into users(name,password_hash,brokerage_id,balance) values('rehearsal','disabled',1,1000);
                    insert into stock(ticker,name,price) values('TEST.NS','Fixture',100);
                    insert into transactions(user_id,stock_ticker,type,quantity,price) values(1,'TEST.NS','BUY',2,100);
                    update stock set price=125;""")
            clone(backup, source)
            migrate(prefix + source)
            migrate(prefix + source)
            clone(restore, backup)
            for name in [source, restore]:
                with psycopg.connect(prefix + name) as q:
                    assert q.execute(
                        "select balance,quantity,avg_price,user_count from users join portfolio using(user_id) join brokers using(brokerage_id)"
                    ).fetchone() == (800, 2, 100, 1)
                    assert q.execute(
                        "select count(*) from stock_price_audit"
                    ).fetchone() == (1,)
                    assert q.execute(
                        "select transaction_id from transactions"
                    ).fetchall() == [(1,)]
                    assert q.execute("select to_regclass('orders') is null").fetchone()[
                        0
                    ] == (name == restore)
            print(
                "Physical template backup, upgrade, repeat and recovery checks passed"
            )
        finally:
            for name in reversed(made):
                db.execute(sql.SQL("drop database {}").format(sql.Identifier(name)))


if __name__ == "__main__":
    rehearsal()

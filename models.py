"""Database access shared by HTTP requests and workers."""

from threading import Lock

from flask import current_app
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

_lock = Lock()


def pool():
    app = current_app
    with _lock:
        if "db" not in app.extensions:
            app.extensions["db"] = ConnectionPool(
                app.config["DATABASE_URL"],
                min_size=0,
                max_size=8,
                timeout=4,
                kwargs={
                    "row_factory": dict_row,
                    "options": "-c search_path="
                    + app.config.get("SCHEMA", "public")
                    + " -c timezone=UTC -c statement_timeout=15000",
                },
                open=True,
            )
        return app.extensions["db"]


def one(db, sql, *args):
    return db.execute(sql, args).fetchone()


def rows(db, sql, *args):
    return db.execute(sql, args).fetchall()

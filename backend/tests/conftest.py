import json
import os
import secrets
from pathlib import Path

import psycopg
import pytest

from backend.app import create_app
from backend.app.config import settings
from backend.migrations import migrate


@pytest.fixture(scope="session")
def cfg():
    if not os.environ.get("STOCK_CI"):
        from local import configure

        configure(True)
    return settings(
        dict(
            APP_ENV="test",
            TESTING=True,
            SECRET_KEY=secrets.token_hex(32),
            DATABASE_URL=os.environ["DATABASE_URL"],
            REDIS_URL=os.environ["REDIS_URL"],
            ALLOWED_ORIGINS="http://localhost",
            FEES_BPS=0,
        )
    )


@pytest.fixture
def schema(cfg):
    name = "test_" + secrets.token_hex(6)
    with psycopg.connect(cfg["DATABASE_URL"], autocommit=True) as c:
        c.execute("create schema " + name)
        c.execute("set search_path to " + name)
        try:
            yield c, name
        finally:
            c.execute("drop schema " + name + " cascade")


@pytest.fixture
def fixture():
    return json.loads(Path(__file__).with_name("acceptance.json").read_text())


@pytest.fixture
def app(cfg, schema):
    c, name = schema
    migrate(cfg["DATABASE_URL"], name)
    app = create_app(dict(cfg, SCHEMA=name))
    with app.app_context():
        from backend.app.services.market import seed
        from models import pool

        with pool().connection() as db:
            seed(db, 3)
        yield app
        pool().close()

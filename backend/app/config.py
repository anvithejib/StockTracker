import os
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]


def settings(config):
    keys = [
        "APP_ENV",
        "DATABASE_URL",
        "REDIS_URL",
        "SECRET_KEY",
        "ALLOWED_ORIGINS",
        "MARKET_DATA_MODE",
        "DEMO_MODE",
        "LOG_LEVEL",
        "QUOTE_MAX_AGE",
        "FUND_MAX",
        "FEES_BPS",
    ]
    c = (
        {k: os.environ[k] for k in keys if k in os.environ}
        if config is None
        else dict(config)
    )
    if any(not c.get(k) for k in keys[:5]) or len(c["SECRET_KEY"]) < 32:
        raise ValueError(
            "Missing environment, origins, database, Redis or strong secret"
        )
    db, redis = map(urlsplit, (c["DATABASE_URL"], c["REDIS_URL"]))
    env = c["APP_ENV"]
    if (
        env not in ("production", "development", "test")
        or db.scheme != "postgresql"
        or redis.scheme not in ("redis", "rediss")
        or not db.hostname
        or not redis.hostname
        or c.get("MARKET_DATA_MODE", "synthetic") != "synthetic"
    ):
        raise ValueError("Unsupported settings")
    if c.get("TESTING") or env == "test":
        if (
            env != "test"
            or db.hostname not in ("127.0.0.1", "test-db")
            or db.path != "/stock_test"
            or redis.hostname not in ("127.0.0.1", "test-redis")
            or redis.path != "/15"
            or db.query
            or redis.query
            or db.hostname == "127.0.0.1"
            and db.port != 55439
            or redis.hostname == "127.0.0.1"
            and redis.port != 56389
        ):
            raise ValueError("Disposable services required")
    if c.get("LOG_LEVEL", "INFO") not in ("INFO", "WARNING", "ERROR"):
        raise ValueError("Unsupported log level")
    prod = env == "production"
    if prod and not all(
        x.startswith("https://") for x in c["ALLOWED_ORIGINS"].split(",")
    ):
        raise ValueError("HTTPS origins required")
    for k, v in dict(QUOTE_MAX_AGE=60, FUND_MAX=1000000, FEES_BPS=5).items():
        c[k] = int(c.get(k, v))
    if not 0 <= c["FEES_BPS"] <= 1000 or min(c["QUOTE_MAX_AGE"], c["FUND_MAX"]) <= 0:
        raise ValueError("Invalid trading configuration")
    c.update(
        DEBUG=False,
        DEMO_MODE=str(c.get("DEMO_MODE", True)).lower() == "true",
        SESSION_COOKIE_SECURE=prod,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        MAX_CONTENT_LENGTH=32768,
        PERMANENT_SESSION_LIFETIME=28800,
    )
    return c

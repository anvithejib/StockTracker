import secrets
import socket
from pathlib import Path

import pytest


def config():
    return dict(
        APP_ENV="test",
        TESTING=True,
        ALLOWED_ORIGINS="http://localhost",
        SECRET_KEY=secrets.token_hex(32),
        DATABASE_URL="postgresql://127.0.0.1:55439/stock_test",
        REDIS_URL="redis://127.0.0.1:56389/15",
    )


def test_import(monkeypatch, capsys):
    monkeypatch.setattr(
        socket.socket, "connect", lambda *a: pytest.fail("network at import")
    )
    import app

    with pytest.raises(ValueError):
        app.create_app({})
    with pytest.raises(ValueError):
        app.create_app(dict(config(), DATABASE_URL="postgresql://remote/stock_test"))
    client = app.create_app(config()).test_client()
    assert client.get("/").location == "/login"
    assert not capsys.readouterr().out


def test_links():
    src = Path("static/js/buy_stocks.js").read_text(encoding="utf8")
    assert (
        src.count("${stockUrl(") == 4
        and "encodeURIComponent" in src
        and "{{" not in src
    )
    for asset in ("logo", "signup-logo"):
        assert Path("static/images/" + asset + ".png").exists()


def test_throttle_and_hosted_cookies(cfg):
    from backend.app import create_app
    from backend.app.config import settings

    c = settings(
        dict(
            config(),
            APP_ENV="production",
            TESTING=False,
            ALLOWED_ORIGINS="https://example.invalid",
        )
    )
    assert (
        c["SESSION_COOKIE_SECURE"]
        and c["SESSION_COOKIE_HTTPONLY"]
        and c["SESSION_COOKIE_SAMESITE"] == "Lax"
        and not c["DEBUG"]
    )
    # Invalid JSON is rejected before the handler executes, after the rate limit check.
    a = create_app(dict(cfg, TESTING=False, APP_ENV="development"))
    client = a.test_client()
    token = client.get("/api/v1/auth/csrf").json["data"]["csrfToken"]
    results = [
        client.post(
            "/api/v1/auth/login", json={}, headers={"X-CSRF-Token": token}
        ).status_code
        for _ in range(21)
    ]
    assert results[-1] == 429
    from models import pool

    with a.app_context():
        pool().close()

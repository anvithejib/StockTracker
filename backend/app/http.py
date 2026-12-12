import json
import secrets
import time
from datetime import date, datetime
from decimal import Decimal
from functools import wraps

from flask import Response, g, redirect, request, session
from psycopg import Error, errors
from psycopg_pool import PoolTimeout
from werkzeug.exceptions import HTTPException

from models import one, pool


class Fault(Exception):
    def __init__(self, message, status=422, code="INVALID_INPUT"):
        self.message, self.status, self.code = message, status, code


def require(ok, message="Invalid input", status=422, code="INVALID_INPUT"):
    if not ok:
        raise Fault(message, status, code)


def found(x):
    require(x, "Resource not found", 404, "NOT_FOUND")
    return x


def encode(x):
    if isinstance(x, Decimal):
        return format(x, "f")
    if isinstance(x, (datetime, date)):
        return x.isoformat()
    raise TypeError


def response(data, status=200, **meta):
    return Response(
        json.dumps(
            dict(data=data, meta=dict(requestId=g.rid, **meta)),
            default=encode,
            allow_nan=False,
        ),
        status,
        mimetype="application/json",
    )


def token():
    return session.setdefault("csrf", secrets.token_urlsafe(32))


def endpoint(public=False, admin=False):
    def decorator(fn):
        @wraps(fn)
        def call(**kw):
            with pool().connection() as db:
                g.db = db
                if not public:
                    g.uid = session.get("uid")
                    g.user = (
                        one(
                            db,
                            """select user_id,name,role,expires,theme,benchmark from users where user_id=%s and active and sid=%s and (expires is null or expires>now())""",
                            g.uid,
                            session.get("sid"),
                        )
                        if g.uid
                        else None
                    )
                    if not g.user:
                        if g.uid:
                            session.clear()
                        if request.method == "GET" and not request.path.startswith(
                            "/api/"
                        ):
                            return redirect("/login")
                        raise Fault("Please sign in again", 401, "UNAUTHENTICATED")
                    if admin:
                        require(
                            g.user["role"] == "ADMIN" and not g.user["expires"],
                            "Administrator required",
                            403,
                            "FORBIDDEN",
                        )
                return fn(**kw)

        return call

    return decorator


def install(app):
    from flask_limiter import Limiter
    from flask_limiter.util import get_remote_address

    @app.before_request
    def security():
        g.rid = secrets.token_hex(10)
        g.started = time.monotonic()
        if app.config["SESSION_COOKIE_SECURE"]:
            require(request.is_secure, "HTTPS required", 403)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("Origin")
            require(
                not origin or origin in app.config["ALLOWED_ORIGINS"].split(","),
                "Origin denied",
                403,
            )
            sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf", "")
            require(
                sent
                and sent.isascii()
                and secrets.compare_digest(sent, session.get("csrf", "")),
                "Refresh the session and retry",
                403,
                "CSRF",
            )

    limiter = Limiter(
        get_remote_address,
        app=app,
        default_limits=["300/minute"],
        storage_uri=app.config["REDIS_URL"]
        if app.config["SESSION_COOKIE_SECURE"]
        else "memory://",
        enabled=not app.testing,
        in_memory_fallback_enabled=True,
    )

    @app.after_request
    def headers(r):
        r.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Request-ID": g.rid,
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "same-origin",
                "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
            }
        )
        if app.config["SESSION_COOKIE_SECURE"]:
            r.headers["Strict-Transport-Security"] = "max-age=31536000"
        app.logger.info(
            json.dumps(
                dict(
                    id=g.rid,
                    route=request.endpoint,
                    status=r.status_code,
                    ms=round((time.monotonic() - g.started) * 1000, 1),
                )
            )
        )
        return r

    @app.errorhandler(Exception)
    def failure(e):
        if isinstance(e, HTTPException):
            e = Fault(e.name, e.code, "HTTP_ERROR")
        elif isinstance(e, errors.UniqueViolation):
            e = Fault("Already exists", 409, "CONFLICT")
        elif isinstance(e, (Error, PoolTimeout)):
            e = Fault("Database unavailable", 503, "UNAVAILABLE")
        elif not isinstance(e, Fault):
            if app.testing:
                raise e
            app.logger.error("request %s failed %s", g.rid, type(e).__name__)
            e = Fault("Request failed", 500, "INTERNAL")
        return {
            "error": dict(message=e.message, code=e.code, requestId=g.rid)
        }, e.status

    app.jinja_env.globals["csrf"] = token
    return limiter

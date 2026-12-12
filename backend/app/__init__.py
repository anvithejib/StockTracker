from flask import Flask, redirect, render_template, session, url_for

from .config import ROOT, settings


def create_app(config=None):
    app = Flask(
        __name__,
        template_folder=str(ROOT / "templates"),
        static_folder=str(ROOT / "static"),
    )
    app.config.update(settings(config))

    app.logger.setLevel(app.config.get("LOG_LEVEL", "INFO"))

    @app.get("/")
    def index():
        return redirect("/dashboard" if session.get("uid") else url_for("login"))

    @app.get("/login")
    def login():
        from .legacy import client

        if (ROOT / "frontend/dist/index.html").exists():
            return client("Login")
        return render_template("login.html")

    from backend.migrations import migrate
    from models import pool

    from .http import install
    from .legacy import bp
    from .services.market import seed

    limiter = install(app)
    from admin_blueprint import admin

    from . import reports, simulations, watch  # noqa: F401 - registers route decorators
    from .api import api

    for blueprint in (api, admin, bp):
        app.register_blueprint(blueprint)
    for name, fn in app.view_functions.items():
        if not limiter.enabled:
            continue
        if name in (
            "api.login",
            "api.signup",
            "api.demo",
            "api.reset",
            "legacy.sign_in",
            "legacy.signup",
            "admin.manage",
        ) or any(
            x in name
            for x in (
                "orders",
                "deposit",
                "report",
                "backtest",
                "execute",
                "refresh",
                "legacy.update",
            )
        ):
            app.view_functions[name] = limiter.limit(
                "20/minute", methods=["POST", "DELETE", "PATCH", "GET"]
            )(fn)

    @app.cli.command("upgrade")
    def upgrade():
        migrate(app.config["DATABASE_URL"])

    @app.cli.command("seed-demo")
    def seed_demo():
        with pool().connection() as db:
            seed(db)
        pool().close()

    @app.cli.command("create-admin")
    def create_admin():
        """Explicit local provisioning only. No automatic privilege elevation."""
        import click

        from .accounts import register

        if app.config["APP_ENV"] != "development":
            raise click.ClickException("Local development only")
        name = click.prompt("New local administrator")
        password = click.prompt("Password", hide_input=True, confirmation_prompt=True)
        with pool().connection() as db:
            user = register(db, name, password)
            db.execute(
                "update users set role='ADMIN' where user_id=%s", (user["user_id"],)
            )
            db.execute(
                "insert into admin_events(user_id,action,target) values(%s,'CREATE_ADMIN',%s)",
                (user["user_id"], str(user["user_id"])),
            )
        pool().close()

    return app

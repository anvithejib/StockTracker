"""Run against a local synthetic Flask app with compiled assets."""

import logging
import os
import subprocess
import sys
import threading

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from backend.app import create_app
from models import pool


def run():
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    app = create_app()
    assert app.config["APP_ENV"] in ("development", "test")
    port = int(os.environ.get("STOCK_E2E_PORT", "5050"))
    base = f"http://127.0.0.1:{port}"
    app.config["ALLOWED_ORIGINS"] = base
    server = make_server("127.0.0.1", port, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome" if sys.platform == "win32" else None
        )
        for width in [360, 768, 1440]:
            page = browser.new_page(viewport=dict(width=width, height=940))
            page.set_default_timeout(9000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on(
                "response",
                lambda r: (
                    print(r.status, r.url.split("/")[-1]) if r.status >= 400 else None
                ),
            )

            def go(path):
                page.goto(base + path)
                page.wait_for_load_state("networkidle")
                assert page.evaluate(
                    "document.documentElement.scrollWidth<=innerWidth"
                ), path

            def click(name):
                page.get_by_role("button", name=name, exact=True).click()

            if width == 1440:
                go("/docs")
                page.get_by_text(
                    "StockTracker paper trading", exact=False
                ).first.wait_for()
                go("/signup")
                import secrets

                username = "example-" + secrets.token_hex(5)
                password = secrets.token_hex(16)
                page.get_by_label("Username").fill(username)
                page.get_by_label("Password", exact=True).fill(password)
                click("Register")
                page.wait_for_url("**/dashboard")
                page.get_by_text("Two completed sessions", exact=False).wait_for()
                click("Sign out")
                page.wait_for_url("**/login")
                page.get_by_label("Username").fill(username)
                page.get_by_label("Password", exact=True).fill(password)
                click("Sign in")
                page.wait_for_url("**/dashboard")
                click("Sign out")
                page.wait_for_url("**/login")
            go("/")
            click("Try demo")
            page.wait_for_url("**/dashboard")
            page.get_by_text("Total equity").wait_for()
            page.wait_for_load_state("networkidle")
            if width in (360, 1440):
                page.screenshot(
                    path="docs/dashboard-" + str(width) + ".png", full_page=True
                )
            go("/markets")
            for name in ["All stocks", "Highest growth", "Lowest P/E", "Most traded"]:
                page.get_by_label("Screen", exact=False).select_option(name)
                page.get_by_text("NSE:M&M", exact=True).click()
                page.get_by_text("OHLC", exact=False).wait_for()
                go("/markets")
            go("/trade?symbol=NSE:DEMOA")
            page.get_by_label("Quantity").fill("10")
            click("Review order")
            click("Confirm BUY")
            page.wait_for_url("**/orders")
            page.get_by_text("BUY 10 · MARKET").wait_for()
            go("/trade?symbol=NSE:DEMOA")
            page.get_by_label("Order type").select_option("LIMIT")
            page.get_by_label("Limit price", exact=False).fill("5")
            click("Review order")
            click("Confirm BUY")
            click("Cancel")
            page.get_by_text("USER_CANCELLED").wait_for()
            go("/portfolio")
            page.on("dialog", lambda dialog: dialog.accept())
            with page.expect_navigation():
                click("Add virtual funds")
            page.wait_for_load_state("networkidle")
            with page.expect_download() as download:
                page.get_by_text("Download PDF").click()
            assert download.value.failure() is None
            go("/transactions")
            with page.expect_download() as csv:
                page.get_by_text("Export CSV").click()
            assert csv.value.failure() is None
            go("/watchlist")
            page.get_by_label("Stock", exact=False).first.select_option("NSE:DEMOA")
            click("Watch")
            page.get_by_role("button", name="Remove", exact=True).wait_for()
            page.get_by_label("Threshold", exact=False).fill("101")
            click("Create alert")
            page.get_by_text("Armed").wait_for()
            go("/risk")
            page.get_by_text("Risk methodology").wait_for()
            page.get_by_text("Contributions describe", exact=False).wait_for()
            if width == 1440:
                page.screenshot(path="docs/risk.png", full_page=True)
            go("/backtest")
            click("Run backtest")
            page.get_by_text("Final equity").wait_for(timeout=45000)
            if width == 1440:
                page.screenshot(path="docs/backtest.png", full_page=True)
            go("/settings")
            page.get_by_label("Appearance").select_option("DARK")
            click("Save changes")
            page.wait_for_selector("html[data-theme=DARK]")
            page.keyboard.press("Tab")
            assert page.evaluate("document.activeElement.tagName!='BODY'")
            go("/dashboard")
            if width == 1440:
                page.screenshot(path="docs/dark.png", full_page=True)
            page.route("**/api/v1/portfolio", lambda route: route.abort())
            page.reload()
            page.get_by_role("button", name="Retry").wait_for()
            page.unroute("**/api/v1/portfolio")
            click("Retry")
            page.get_by_text("Total equity").wait_for()
            # Simulate a slow response, then show the actual response after retry.
            pending = []
            page.route("**/api/v1/portfolio", lambda route: pending.append(route))
            page.reload(wait_until="domcontentloaded")
            page.get_by_role("status").first.wait_for()
            page.wait_for_timeout(350)
            assert pending
            pending[0].continue_()
            page.unroute("**/api/v1/portfolio")
            page.get_by_text("Total equity").wait_for()

            def stale(route):
                upstream = route.fetch()
                body = upstream.json()
                for listing in body["data"]:
                    listing["stale"] = True
                route.fulfill(response=upstream, json=body)

            page.route("**/api/v1/stocks?*", stale)
            go("/trade?symbol=NSE:DEMOA")
            page.get_by_text("Stale quote", exact=False).wait_for()
            assert page.get_by_role("button", name="Review order").is_disabled()
            page.unroute("**/api/v1/stocks?*")
            page.context.clear_cookies()
            go("/portfolio")
            page.wait_for_url("**/login")
            assert page.get_by_text("Total equity").count() == 0
            assert not errors, errors
            print("Passed", width)
            page.close()
        browser.close()
    server.shutdown()
    with app.app_context():
        pool().close()


if __name__ == "__main__":
    workers = []
    try:
        if os.environ.get("STOCK_EXTERNAL_WORKER") != "1":
            for args in [[], ["schedule"]]:
                workers.append(
                    subprocess.Popen(
                        [sys.executable, "-m", "backend.app.jobs.worker", *args],
                        stdout=sys.stderr,
                    )
                )
        run()
    finally:
        for worker in workers:
            worker.terminate()
        for worker in workers:
            worker.wait(timeout=10)

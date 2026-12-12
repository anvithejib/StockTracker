"""Start the single-origin Windows demo, worker and scheduler. Ctrl+C stops all three."""

import socket
import subprocess
import sys

from waitress import serve

from backend.app import create_app
from models import pool


def main():
    app = create_app()
    if app.config["APP_ENV"] != "development":
        raise SystemExit("Run with python local.py scripts.demo")
    with socket.socket() as check:
        check.bind(("127.0.0.1", 5050))
    children = []
    try:
        for args in [[], ["schedule"]]:
            children.append(
                subprocess.Popen(
                    [sys.executable, "-m", "backend.app.jobs.worker", *args]
                )
            )
        print("StockTracker synthetic demo at http://127.0.0.1:5050", flush=True)
        serve(app, host="127.0.0.1", port=5050, threads=6)
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            child.wait(timeout=10)
        with app.app_context():
            pool().close()


if __name__ == "__main__":
    main()

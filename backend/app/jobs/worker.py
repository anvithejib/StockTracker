import os
import sys

from rq import SimpleWorker, Worker

from backend.app import create_app

from . import cache, refresh, run_job, schedule


def execute(jid):
    from flask import has_app_context

    if has_app_context():
        run_job(jid)
    else:
        with create_app().app_context():
            run_job(jid)


if __name__ == "__main__":
    with create_app().app_context():
        if "schedule" in sys.argv:
            schedule()
        elif "tick" in sys.argv:
            refresh(advance=int(sys.argv[-1]))
        else:
            worker = SimpleWorker if os.name == "nt" else Worker
            worker(["synthetic"], connection=cache(), serializer="json").work(
                burst="burst" in sys.argv
            )

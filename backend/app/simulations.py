from flask import g

from models import one
from transactions import once

from .api import api, body, key
from .http import endpoint, found, response
from .jobs import enqueue
from .services.backtest import dataset


@api.post("/backtest")
@endpoint()
def backtest():
    data = body("Backtest")

    def submit(_):
        dataset(g.db, data)
        return enqueue(g.db, g.uid, "BACKTEST", data)

    return response(once(g.db, g.uid, key(), "backtest", data, submit), 202)


@api.get("/backtest/<int:id>")
@endpoint()
def result(id):
    return response(
        found(
            one(
                g.db,
                "select id::text,status,params,kind,result from jobs where user_id=%s and id=%s and kind='BACKTEST'",
                g.uid,
                id,
            )
        )
    )

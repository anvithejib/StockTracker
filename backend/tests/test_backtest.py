from decimal import Decimal as D

from test_api import Client

from backend.app.jobs import run_job
from backend.app.services.backtest import execute, signals, simulate
from models import pool


def test_next(fixture):
    case = fixture["nextOpen"]
    data = execute(case["bars"], [True, False], 1, "1000", 0, 0)
    for k, v in case["expected"].items():
        assert (data["trades"][0][k] if k == "fillPrice" else data[k]) == D(v)
    for strategy in ["BUY_HOLD", "SMA", "RSI", "MOMENTUM"]:
        closes = list(range(100, 200))
        assert signals(closes, strategy, {}) == signals(closes + [1], strategy, {})[:-1]


def test_strategies(app):
    a, b = Client(app), Client(app)
    p = dict(
        strategy="SMA",
        symbol="NSE:DEMOA",
        capital="100000",
        start="2024-01-01",
        end="2024-12-31",
    )
    with pool().connection() as db:
        for strategy in ["BUY_HOLD", "SMA", "RSI", "MOMENTUM"]:
            inputs = dict(p, strategy=strategy)
            first = simulate(db, inputs)
            assert first == simulate(db, inputs)
            assert (
                simulate(db, dict(inputs, feesBps=10))["baseline"]["equity"]
                != first["baseline"]["equity"]
            )
    jid = a.call("/backtest", "POST", p, 202)["id"]
    assert a.call("/backtest", "POST", p, 202)["id"] == jid
    run_job(jid)
    assert a.call("/backtest/" + jid)["status"] == "SUCCEEDED"
    b.call("/backtest/" + jid, status=404)
    a.call("/backtest", "POST", dict(p, start="2019-01-01"), 422, "short")

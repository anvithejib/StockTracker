from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from test_api import BASE, Client

from backend.app.services.analytics import metrics, rebuild


def test_daily(fixture):
    history = fixture["history"]
    days = []
    flows, fills, actions = defaultdict(list), defaultdict(list), defaultdict(list)
    bars = {}
    for d, changes, price, *_ in history["rows"]:
        day = date.fromisoformat(d)
        days.append(day)
        bars[day, "s"] = D(price)
        for q in changes:
            fills[day].append(("s", q))
            flows[day].append(dict(amount=-D(price) * q, kind="TRADE"))
    flows[days[0]].insert(0, dict(amount=D(1000), kind="OPENING"))
    args = (days, flows, fills, bars, actions, {})
    series = rebuild(*args)
    for p, r in zip(series, history["rows"]):
        assert (p["cash"], p["equity"]) == (D(r[-2]), D(r[-1]))
    assert metrics(series)["drawdown"] == pytest.approx(history["expectedMaxDrawdown"])
    bars[days[-1], "s"] = D(10000)
    assert rebuild(*args)[:-1] == series[:-1]
    del bars[days[1], "s"]
    assert rebuild(*args)[1]["equity"] is None
    assert metrics(rebuild(*args))["total"] is None


def test_actions():
    days = [date(2025, 1, 1) + timedelta(i) for i in range(25)]
    flows, fills, actions = defaultdict(list), defaultdict(list), defaultdict(list)
    actions[days[1]].append(dict(ticker="s", split=2, dividend=D(5)))
    flows[days[0]].append(dict(amount=D(900), kind="OPENING"))
    flows[days[2]].append(dict(amount=D(500), kind="DEPOSIT", end=True))
    flows[days[3]].append(dict(amount=D(500), kind="DEPOSIT", interim=D(1505)))
    series = rebuild(
        days,
        flows,
        fills,
        {(d, "s"): D(50 if i else 100) for i, d in enumerate(days)},
        actions,
        dict.fromkeys(days, D(100)),
        {"s": 1},
    )
    assert series[1]["equity"] == 1005
    assert series[2]["return"] == series[3]["return"] == 0
    assert metrics(series)["beta"] is None and metrics(series)["cagr"] is None
    assert metrics(series)["total"] == pytest.approx(0.005)


def test_download(app):
    a = Client(app, False)
    a.call("/auth/demo", "POST", {"sample": True}, 201)
    data = a.call("/portfolio/analytics")
    assert data["stats"]["count"] == 254
    for path, magic in [
        ("portfolio.pdf", b"%PDF"),
        ("transactions.csv", b"\xef\xbb\xbf"),
    ]:
        r = a.c.get(BASE + "/reports/" + path)
        assert r.data.startswith(magic)
        assert app.test_client().get(BASE + "/reports/" + path).status_code == 401

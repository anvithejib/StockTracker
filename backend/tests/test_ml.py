import numpy as np
import pandas as pd
import pytest
from test_api import Client

from ml.features import FEATURES, build, dataset, folds, frame
from ml.registry import save, score
from ml.train import metrics, train


def test_causality():
    df = frame(0)
    b = frame(-1)
    original = build(df, b)
    df.iloc[-50:, df.columns.get_loc("close")] *= 2
    pd.testing.assert_frame_equal(
        original[FEATURES].iloc[:-50], build(df, b)[FEATURES].iloc[:-50]
    )
    assert original.target.tail(20).isna().all()
    flat = build(df.assign(close=100.0), b)
    assert flat.target.dropna().sum() == 0 and original.target.sum() > 0
    d = dataset(count=2).dropna()
    for a, v in folds(d):
        assert d.loc[a].label_end.max() < v[0]
        assert not set(a) & set(v)
    assert metrics(np.zeros(30), np.zeros(30))["pr_auc"] is None


def test_score(app, tmp_path):
    a = Client(app)
    app.config["ARTIFACTS"] = tmp_path
    path = "/risk/NSE:DEMOA"
    assert not a.call(path)["available"]
    report, scores = train(export=tmp_path)
    save(report, scores, tmp_path)
    assert len(report["folds"][0]["models"]) == 5
    r = a.call(path)
    assert r["prediction"] == score("NSE:DEMOA", root=tmp_path)
    p = r["prediction"]
    assert p["base"] + sum(p["contributions"].values()) == pytest.approx(
        p["output"], abs=2e-5
    )
    assert not a.call(path + "?asOf=2020-01-01")["available"]
    from backend.app.jobs import refresh, run_job
    from ml.score import closing_scores
    from models import one, pool

    assert closing_scores(p["asOf"], tmp_path)["count"] == 3
    with pool().connection() as db:
        saved = one(db, "select prediction from model_scores where ticker='NSE:DEMOA'")[
            "prediction"
        ]
        assert abs(saved["probability"] - p["probability"]) < 1e-6
    refresh(advance=21600)
    assert not a.call(path)["available"]
    with pool().connection() as db:
        jid = one(db, "select id from jobs where kind='SCORE'")["id"]
    run_job(jid)
    assert a.call(path)["prediction"]["asOf"] == "2025-01-06"
    (tmp_path / "manifest.json").write_text("{}")
    assert not a.call(path)["available"]

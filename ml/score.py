"""Offline batch scoring. Use only the native XGBoost model from the reviewed training run."""

from datetime import date
from pathlib import Path

from psycopg.types.json import Jsonb

from backend.app.services.market import SYMBOLS
from models import pool, rows

from .registry import checked_blob, manifest_for


def closing_scores(day, root: Path):
    import json

    import pandas as pd
    from xgboost import XGBClassifier

    from .features import FEATURES, build
    from .train import explain

    manifest = manifest_for(root)
    if not manifest or not manifest.get("model"):
        raise ValueError("No verified XGBoost artifact")
    # Both artifacts are verified before calling the native library.
    raw = checked_blob(root, manifest["model"], ".ubj")
    background = pd.DataFrame(
        json.loads(checked_blob(root, manifest["reference"])), columns=FEATURES
    )
    model = XGBClassifier(n_jobs=1)
    model.load_model(bytearray(raw))
    with pool().connection() as db:
        bars = rows(
            db,
            """select b.day,b.ticker,b.c::float8 as close,b.volume,
            coalesce(a.split,1) split, coalesce(a.dividend,0)::float8 dividend
            from bars b join stock s using(ticker) left join actions a using(ticker,day)
            where b.day<=%s and s.source='synthetic' and s.active and b.ticker=any(%s)
            order by day""",
            day,
            SYMBOLS,
        )
        bench = rows(
            db,
            """select day,price::float8 as close from indices
            where benchmark='NIFTY50' and day<=%s order by day""",
            day,
        )
    if not bars or not bench:
        raise ValueError("No completed sessions")
    end = date.fromisoformat(day)
    benchmark = pd.DataFrame(bench).set_index("day")
    matrix = {}
    for symbol, frame in pd.DataFrame(bars).groupby("ticker"):
        frame = frame.set_index("day")
        if not frame.index.equals(benchmark.index) or frame.index[-1] != end:
            continue
        if (frame.split != 1).any() or (frame.dividend != 0).any():
            ratios = (frame.close * frame.split + frame.dividend) / frame.close.shift()
            frame["close"] = frame.close.iloc[0] * ratios.fillna(1).cumprod()
        features = build(frame, benchmark)
        if end in features.index:
            matrix[symbol] = features.loc[end, FEATURES]
    if not matrix:
        raise ValueError("No complete feature rows")
    x = pd.DataFrame.from_dict(matrix, orient="index")[FEATURES]
    p = model.predict_proba(x)[:, 1]
    contributions = explain("xgboost", model, background, x, p, 0)
    version = manifest["data"][:12]
    with pool().connection() as db:
        for symbol, prob, explanation in zip(x.index, p, contributions):
            result = dict(
                symbol=symbol,
                asOf=day,
                probability=float(prob),
                band="HIGH" if prob >= 0.5 else "NORMAL",
                decisionThreshold=0.5,
                horizon=20,
                volatilityThreshold=0.3,
                model="xgboost",
                version=version,
                dataset="SYNTHETIC",
                **explanation,
            )
            db.execute(
                "insert into model_scores(ticker,day,version,prediction) values(%s,%s,%s,%s) on conflict do nothing",
                (symbol, day, version, Jsonb(result)),
            )
    return dict(count=len(x), version=version, asOf=day)

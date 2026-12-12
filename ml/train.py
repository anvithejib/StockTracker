import argparse
import hashlib
import json
from importlib.metadata import version

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from .features import FEATURES, dataset, folds
from .registry import save


def metrics(y, p):
    label = p >= 0.5
    ok = len(np.unique(y)) == 2
    return dict(
        classes=np.bincount(y.astype(int), minlength=2).tolist(),
        confusion=confusion_matrix(y, label, labels=[0, 1]).tolist(),
        precision=float(precision_score(y, label, zero_division=0)) if ok else None,
        recall=float(recall_score(y, label)) if ok else None,
        f1=float(f1_score(y, label)) if ok else None,
        roc_auc=float(roc_auc_score(y, p)) if ok else None,
        pr_auc=float(average_precision_score(y, p)) if ok else None,
        brier=float(brier_score_loss(y, p)),
    )


def candidates(seed):
    return dict(
        prior=None,
        trailing=None,
        logistic=make_pipeline(StandardScaler(), LogisticRegression(max_iter=500)),
        forest=RandomForestClassifier(
            n_estimators=60,
            max_depth=6,
            min_samples_leaf=15,
            random_state=seed,
            n_jobs=2,
        ),
        xgboost=XGBClassifier(
            n_estimators=65,
            max_depth=3,
            learning_rate=0.08,
            n_jobs=2,
            random_state=seed,
        ),
    )


def predict(name, model, x, prior):
    if name == "prior":
        return np.full(len(x), prior)
    if name == "trailing":
        return (x.vol20 > 0.30).astype(float).to_numpy()
    return model.predict_proba(x)[:, 1]


def explain(name, model, train, x, p, prior):
    import shap

    ref = train.sample(min(64, len(train)), random_state=42)
    scale = "probability"
    if name == "logistic":
        bg = model[0].transform(ref)
        explainer = shap.LinearExplainer(model[1], bg)
        values = explainer(model[0].transform(x))
        scale = "log-odds"
    elif name in ("prior", "trailing"):
        explainer = shap.Explainer(
            lambda a: (
                np.full(len(a), prior)
                if name == "prior"
                else (a[:, 3] > 0.3).astype(float)
            ),
            ref.to_numpy(),
            algorithm="permutation",
            seed=42,
        )
        values = explainer(x.to_numpy())
    else:
        explainer = shap.TreeExplainer(model, data=ref, model_output="probability")
        values = explainer(x, check_additivity=False)
        if values.values.ndim == 3:
            values = values[:, :, 1]
    outputs = np.log(p / (1 - p)) if scale == "log-odds" else p
    base = np.array(values.base_values).reshape(-1)
    np.testing.assert_allclose(base + values.values.sum(axis=1), outputs, atol=2e-5)
    result = [
        dict(
            base=float(b),
            scale=scale,
            output=float(o),
            contributions={k: float(v) for k, v in zip(FEATURES, row)},
        )
        for b, o, row in zip(base, outputs, values.values)
    ]
    return result


def train(seed=42, count=12, export=None):
    data = dataset(seed, count)
    eligible = data.dropna(subset=["target"])
    report = dict(
        seed=seed,
        threshold=0.30,
        horizon=20,
        features=FEATURES,
        rows=len(eligible),
        symbols=count,
        folds=[],
        versions={
            k: version(k)
            for k in ["numpy", "pandas", "shap", "scikit-learn", "xgboost"]
        },
        digest=hashlib.sha256(data.to_csv().encode()).hexdigest(),
    )
    for i, (a, b) in enumerate(folds(eligible)):
        training = eligible.loc[a]
        valid = eligible.loc[b]
        assert training.label_end.max() < b[0]
        x, y = training[FEATURES], training.target
        if y.nunique() != 2:
            raise ValueError("Training requires both classes")
        prior = float(y.mean())
        score = {}
        models = candidates(seed)
        if i == 3:
            means = {
                name: float(
                    np.mean(
                        [
                            f["models"][name]["pr_auc"]
                            for f in report["folds"]
                            if f["models"][name]["pr_auc"] is not None
                        ]
                    )
                )
                for name in models
            }
            winner = max(means, key=means.get)
            report.update(winner=winner, validation_pr_auc=means)
            models = {winner: models[winner]}
        for name, model in models.items():
            if model is not None:
                model.fit(x, y)
            score[name] = metrics(
                valid.target, predict(name, model, valid[FEATURES], prior)
            )
        report["folds"].append(
            dict(
                train=[str(a[0]), str(a[-1])],
                lastLabel=str(training.label_end.max()),
                validation=[str(b[0]), str(b[-1])],
                models=score,
            )
        )
    latest = data.loc[[data.index.max()]]
    sample = valid.sample(min(128, len(valid)), random_state=seed)[FEATURES]
    global_values = explain(
        winner, model, x, sample, predict(winner, model, sample, prior), prior
    )
    report["mean_absolute_shap"] = {
        f: float(np.mean([abs(v["contributions"][f]) for v in global_values]))
        for f in FEATURES
    }
    p = predict(winner, model, latest[FEATURES], prior)
    shap_values = explain(winner, model, x, latest[FEATURES], p, prior)
    scores = {}
    for symbol, v, sh in zip(latest.symbol, p, shap_values):
        scores[symbol] = dict(
            symbol=symbol,
            asOf=str(latest.index[-1]),
            probability=float(v),
            band="HIGH" if v >= 0.5 else "NORMAL",
            decisionThreshold=0.5,
            horizon=20,
            volatilityThreshold=0.30,
            model=winner,
            version=report["digest"][:12],
            dataset="SYNTHETIC",
            **sh,
        )
    if export is not None and winner == "xgboost":
        from .registry import put_blob

        export.mkdir(exist_ok=True, parents=True)
        ref = x.sample(min(64, len(x)), random_state=42).values.tolist()
        report["native"] = dict(
            model=put_blob(
                export, model.get_booster().save_raw(raw_format="ubj"), ".ubj"
            ),
            reference=put_blob(export, json.dumps(ref).encode()),
        )
    return report, scores


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--seed", type=int, default=42)
    args.add_argument("--dataset", choices=["synthetic"], default="synthetic")
    params = args.parse_args()
    from .registry import ROOT

    report, scores = train(params.seed, export=ROOT)
    save(report, scores)
    print(report["winner"], report["folds"][-1])

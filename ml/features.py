"""End-of-session features. Target columns never enter the feature matrix."""

import numpy as np
import pandas as pd

from backend.app.services.market import SYMBOLS, series

FEATURES = [
    "return1",
    "return5",
    "return20",
    "vol20",
    "vol60",
    "rsi",
    "sma20",
    "sma50",
    "relative_volume",
    "momentum",
    "drawdown",
    "benchmark_vol",
]


def frame(i, seed=42):
    return pd.DataFrame(
        series(i, seed), columns=["day", "open", "high", "low", "close", "volume"]
    ).set_index("day")


def build(df, benchmark):
    c = df.close
    r = np.log(c).diff()
    v = df.volume
    changes = c.diff()
    u = changes.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    d = (-changes).clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    x = pd.DataFrame(index=df.index)
    for n in (1, 5, 20):
        x["return" + str(n)] = np.log(c).diff(n)
    for n in (20, 60):
        x["vol" + str(n)] = r.rolling(n).std() * np.sqrt(252)
    x["rsi"] = (100 * u / (u + d)).fillna(50)
    for n in (20, 50):
        x["sma" + str(n)] = c / c.rolling(n).mean()
    x["relative_volume"] = v / v.rolling(20).mean()
    x["momentum"] = c.pct_change(10)
    x["drawdown"] = c / c.rolling(60).max() - 1
    x["benchmark_vol"] = np.log(benchmark.close).diff().rolling(20).std() * np.sqrt(252)
    future = r.rolling(20).std().shift(-20) * np.sqrt(252)
    x["target"] = (future > 0.30).astype(float).where(future.notna())
    x["label_end"] = x.index.to_series().shift(-20)
    return x.dropna(subset=FEATURES)


def dataset(seed=42, count=len(SYMBOLS)):
    benchmark = frame(-1, seed)
    return pd.concat(
        [
            build(frame(i, seed), benchmark).assign(symbol=s)
            for i, s in enumerate(SYMBOLS[:count])
        ]
    ).sort_index()


def folds(data):
    days = data.index.unique().sort_values()
    split = int(0.8 * len(days))
    # The development set itself ends before the final holdout purge.
    dev = days[: split - 20]
    boundaries = np.linspace(len(dev) // 2, len(dev), 4, dtype=int)
    for a, b in zip(boundaries, boundaries[1:]):
        yield dev[: a - 20], dev[a:b]
    yield dev, days[split:]

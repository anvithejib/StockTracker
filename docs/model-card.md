# Synthetic volatility classifier

Run `python -m ml.train --dataset synthetic --seed 42`, then `python -m ml.registry NSE:DEMOA`. Training evaluates 15,192 labelled examples across 12 simulated listings. Each has 1,346 sessions, with an additional independent benchmark. All values are fictional. The simulator alternates 85-session volatility regimes and generates seeded overnight gaps, intraday moves and volumes. It scales each series to a fixed final demo price. This makes price levels unsuitable for real performance claims. There are no splits or dividends in this training fixture.

The positive class means the sample SD of the following 20 daily log returns multiplied by √252 exceeds 30%. Tail rows lacking 20 future returns are excluded from evaluation. After each close the features include 1, 5 and 20-day log returns, trailing 20 and 60-day volatility, exponentially smoothed RSI, close relative to SMA20 and SMA50, volume relative to 20 sessions, ten-day momentum, 60-session drawdown and trailing benchmark volatility.

Three expanding validation windows share dates across instruments. Twenty complete dates are purged at each boundary. The last training label ends on 13 December 2023, before the final holdout from 14 December 2023 through 6 December 2024. Standardisation is fitted inside each logistic training fold. Selection uses mean validation average precision (PR-AUC). The classification threshold stays at 0.50.

|Candidate|Mean validation AP|
|---|---:|
|Class prior|0.545|
|Trailing volatility rule|0.728|
|Logistic|0.919|
|Random forest|0.914|
|XGBoost|0.936|

XGBoost on the held-out synthetic window had 1,686 positives and 1,362 negatives. Precision was 0.804, recall 0.892, F1 0.846, ROC-AUC 0.921, AP 0.933 and Brier score 0.111. See [the complete run](metrics.json) for confusion matrices, fold boundaries, dependencies, seed and data hash. No external calibration was performed. Fixed regimes, overlapping labels and dependent examples can make the task artificially easy. No real-market validity, direction forecast or investment recommendation follows.

Tree SHAP uses 64 training examples as background. For this winner the base plus signed contributions reproduces the model probability to within 0.00002. Global importance is the mean absolute contribution on a deterministic sample of 128 holdout rows. Trailing 20 and 60-session volatility contributed the most on average. Feature association does not imply causation.

Training writes a versioned, digest-checked JSON score snapshot for the last simulated close. The selected XGBoost run also exports a native UBJ model and the 64-row training reference, each identified by a SHA-256 digest. After the simulated close, a queued worker uses the same feature code and training background to explain new scores. It stores results by listing, date and model version. The web application returns only verified snapshot or matching stored predictions. Missing, mismatched and future scores are unavailable.

The manifest must come from a trusted training job on a restricted volume. Digests detect changed files and do not establish authorship. Other candidate families support offline experiments and the original snapshot. They require their own export adapter before enabling scheduled scoring. The batch parity test compares a saved model's probability against the original training output on the same close.

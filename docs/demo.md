# Two-minute demo

Prepare the local app with the [setup instructions](../README.md). Use the synthetic account only. Have the [verification results](verification.md) and [model card](model-card.md) open.

|Time|Action and narration|
|---|---|
|0–15 s|Open Try demo. Point out the paper-trading badge, simulated IST clock, available cash and six historical positions. Explain that a reset creates an isolated empty account.|
|15–35 s|Search DEMOA in Markets. Open the candles, select Watch, then open New order. Choose NSE:DEMOA, BUY, MARKET and ten shares. Review the displayed fee. Submit, reload and locate the same fill in Transactions.|
|35–55 s|Place a DAY buy limit at ₹5 while the demo quote is above ₹5. Show reserved cash and cancel. Explain how locking the same account prevents two orders from spending the same funds.|
|55–75 s|Open Portfolio and show a past closing valuation. A later tick cannot change that close. Explain why an external virtual deposit is excluded from gain. Download the PDF.|
|75–95 s|Open Risk. Show the model version, classification horizon, base value and signed contributions. Explain why overlapping 20-session labels require a purge across every symbol. The model predicts volatility on a synthetic dataset.|
|95–115 s|Run the default SMA backtest. Compare the indexed curve and trade dates with buy and hold. A close signal can first execute at the next eligible open.|
|115–120 s|Show the recorded local tests. Mention that container and hosted CI results still need verification.|

## Points to defend in an interview

- A transaction holds the user lock until the ledger, fill and position update commit. The rollback test injects a database constraint failure after the simulated debit and verifies that the account is unchanged.
- A DAY limit reserves cash at the limit price plus fees. A better execution price releases the unused reservation. A cancellation that loses the lock race returns the actual terminal order state.
- Beta uses aligned daily returns. Missing prices create missing returns instead of stretching a multi-session change into a single day.
- The simulation retains idle cash and marks the final position to the final close. Next-open sizing never uses that day's close.
- The strongest validation candidate in this synthetic experiment used XGBoost. A high score on alternating artificial regimes provides no evidence of reliable results on real securities.

## Résumé wording

This is an extension of the existing MDhruv03/Stock-Tracker project. The upgrade was AI-assisted. Use only statements you have personally reviewed, can reproduce and can explain. Credit the inherited work and describe your actual contribution. The local verification date was 12 December 2026.

- Extended a Flask and PostgreSQL paper-trading application with atomic fills, DAY limit reservations and duplicate-request protection tested under concurrent orders.
- Integrated a React and TypeScript dashboard with historical portfolio valuation, synthetic benchmark comparisons and four reproducible next-open backtests.
- Evaluated five volatility classifiers and baselines on synthetic data with purged walk-forward validation and verified additive SHAP explanations for the selected XGBoost model.

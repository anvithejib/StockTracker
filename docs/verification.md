# Verification log · 12 December 2026

The local runs used a Windows working tree based on 1efcf31, Python 3.13.5, PostgreSQL 17.12, Redis 8.12.2, Node 22.22.3 and Chrome. No external quotes, passwords, payment services or real user data were used.

|Area|Reproduction and evidence|
|---|---|
|Configuration and permissions|test_safe.py, test_api.py and test_contract.py check isolated config, boot, throttling, CSRF, missing/expired/revoked sessions, private resources and role enforcement. scripts/check_tree.py checks selected credential patterns without reading dotenv files.|
|Upgrade and recovery|test_migrate.py builds the eight tables, with none, some or all of the old triggers. The suite checks actual legacy functions, hashes, broker links, balances, holdings, transaction IDs, price audits and repeat upgrades. scripts/rehearse.py copies a database using PostgreSQL templates, upgrades twice and checks a separate recovery copy.|
|Execution|test_trade.py runs acceptance.json with Decimal amounts, injected SQL constraint failures, barrier-synchronised connections, sell reservations, cancellation races and fees. The zero-fee full round trip ends at ₹10,00,200. A separate partial sale ends with 15 shares at ₹110 average, ₹100 realised and ₹9,98,450 cash.|
|Market and jobs|test_jobs.py and test_close.py cover invalid observations, provider timeout, Redis outage, retries, alert rearming, session close, order expiry and daily valuation. A separate scheduler and RQ worker run in the browser suite.|
|Analytics and strategies|test_analytics.py and test_backtest.py cover daily closes, partial and complete sales, missing prices, splits, dividends, external flows, timing, fees and four repeatable strategies. The forced next-open case holds nine shares, ₹10 cash and ₹1,090 final equity.|
|Model|test_ml.py checks purges, causal features, constant and variable prices, five candidates, offline/API parity, unavailable artifacts and SHAP additivity. [Model card](model-card.md) and [raw metrics](metrics.json).|
|Contract|The suite compares all 42 operations to the Flask map and exercises success, failure and media types. JSON Schema validation covers real responses. Interactive documentation is served locally at /docs.|
|Browser|e2e/smoke.py runs Chrome at 360, 768 and 1440 px. It covers demo, four ampersand link contexts, orders, cancellation, funding, reports, alerts, risk, queued backtesting, dark appearance, keyboard focus, loading during a delayed response, stale quote rejection in the ticket, session loss and offline retry. Desktop also covers registration, subsequent login and interactive docs.|

The clean locked environment passed **32 Python tests** with zero failures and zero skips. The clean run took 74.46 seconds. A repeat run passed all 32 tests in 74.37 seconds. Vitest passed **2 frontend tests**. Chrome passed **3 viewport flows**. The local Waitress launcher returned ready, created a six-holding account and completed a queued SMA simulation. The suite also verifies closing-price ingestion, live split and dividend adjustments, a versioned XGBoost batch score and stale-session handling.

## Redis experiment

Run `.venv/Scripts/python -m scripts.benchmark` from the project root with native services running. The script creates a random test schema with 12 listings × 1,346 sessions (16,152 daily bars). The [raw timing file](benchmark.json) records milliseconds, processor, runtime and ordered samples. The Flask test client includes session validation, database operations, serialisation and Redis. Browser rendering and HTTP transport are excluded.

Each condition has one warm-up, then 100 serial requests. Cold measurements delete only the experiment key before timing. Warm measurements reuse its cached value. Queries are identical within each pair. Percentile 95 is the 95th sorted observation. The experiment observed no request errors, 100 misses per cold run and 100 hits per warm run. Neither endpoint invokes a provider on reads.

|Endpoint|Cold median|Warm median|Cold p95|Warm p95|
|---|---:|---:|---:|---:|
|NSE:DEMOA detail|12.473 ms|9.715 ms|34.885 ms|32.425 ms|
|Five-session movers|12.276 ms|8.567 ms|33.936 ms|32.209 ms|

These are local, single-client results on a small synthetic dataset. They do not predict hosted latency or throughput.

## Release boundary

Docker Compose 2.39.4 validated the configuration including the checks profile. No container engine or WSL distribution was installed on the Windows host. The [hosted workflow](https://github.com/anvithejib/StockTracker/actions/workflows/verify.yml) checks the Linux images separately. It starts fresh PostgreSQL and Redis services, migrates and seeds the demo, trains a model, probes the API and verifies a queued refresh after a worker restart. Check the result for the exact commit before any release.

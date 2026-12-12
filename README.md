# StockTracker

A paper-trading workbench for Indian equities. Try a virtual order, follow its cash and shares through the ledger, compare the portfolio with a synthetic index, then test a strategy against buy and hold.

**Simulation only.** All example prices, companies, benchmark series, charges and training observations are synthetic. There is no live broker, payment, external messaging or real market feed.

![Dashboard showing an isolated sample portfolio and synthetic benchmark](docs/dashboard-1440.png)

## Run locally on Windows

Open PowerShell in the Git root containing `app.py`. The tested setup used x64 Windows, Python 3.13.5, uv 0.11.17, Node 22.22.3 and npm. Chrome is needed for the browser tests. The initial install downloads packages. The running demo is offline.

```powershell
.\scripts\windows.ps1
.\.venv\Scripts\python.exe local.py scripts.demo
```

Open [StockTracker on localhost](http://127.0.0.1:5050/) and select **Try demo**. Each visit through that button creates a separate account with six simulated historical purchases. Register to choose your own starting balance or use **Settings → Reset demo** to start with ₹10,00,000 cash and no positions.

The setup script generates development credentials once in the ignored `.env.synthetic`, installs the locked dependencies, starts PostgreSQL and Redis, applies migrations, seeds 16,152 daily bars, builds the React app and trains the synthetic model. The launcher starts Waitress, an RQ worker and a single scheduler. It binds the website to loopback only. Keep the terminal open.

For later starts, use the two commands below. Stop the launcher with Ctrl+C. Stop the isolated data services separately with `.\.venv\Scripts\python.exe local.py stop`.

```powershell
.\.venv\Scripts\python.exe local.py start
.\.venv\Scripts\python.exe local.py scripts.demo
```

See [operations and recovery](docs/runbook.md) for the individual commands, Docker setup, secrets, migrations and staging prerequisites. The original private dotenv file is never needed.

## What to explore

|Workflow|How it works|
|---|---|
|Markets and stock details|Search NSE and BSE listings, compare five-session movers, inspect candles, volume, a 20-session average and dated fundamentals.|
|Paper orders|Review market and DAY limit orders, simulated fees and available funds. Non-crossing limits reserve cash or shares. Idempotency keys protect retries.|
|Portfolio|Credit virtual funds, track realised and unrealised P&L, inspect closing valuations and download a PDF. Filter transaction history and export matching CSV records.|
|Watchlist|Save listings, create threshold alerts and mark in-app notifications read. A new crossing requires the price to rearm first.|
|Risk|Inspect volatility, beta, drawdown, Sharpe, allocation and correlations. Select a listing for its 20-session volatility classification and signed SHAP contributions.|
|Backtest|Run buy and hold, moving-average crossover, Wilder RSI or momentum. Compare next-open executions, costs, drawdown and the trade log on common dates.|
|Admin|A stored role gates account and listing management. Referenced users and instruments are deactivated without deleting the ledger.|

The demonstration clock begins at **6 January 2025, 10:00 IST**. To advance all listings by one synthetic second, run `.\.venv\Scripts\python.exe local.py backend.app.jobs.worker tick 1` in another terminal, then refresh the page. The scheduler does not advance the demonstration clock automatically.

[Mobile view](docs/dashboard-360.png) · [Dark appearance](docs/dark.png) · [Risk dashboard](docs/risk.png) · [Strategy report](docs/backtest.png)

## Engineering evidence

- [Architecture, data model and formulas](docs/architecture.md) and [the original workflow inventory](docs/baseline.md)
- [OpenAPI 3.1 with 42 operations](docs/openapi.json) and [local interactive API](http://127.0.0.1:5050/docs)
- [Verification results and benchmark method](docs/verification.md) with [400 raw timings](docs/benchmark.json)
- [Model card](docs/model-card.md) with [fold results and the untouched synthetic holdout](docs/metrics.json)
- [Two-minute demonstration and interview notes](docs/demo.md)

The native suite passed 32 Python tests, 2 frontend tests and browser flows at 360, 768 and 1440 pixels. The migration suite covers empty, base-only, partially triggered and fully triggered databases. Docker Compose configuration validated locally. [GitHub Actions](https://github.com/anvithejib/StockTracker/actions/workflows/verify.yml) reports the Docker build, worker recovery, test suite and Chromium results for each push.

## Project history

This work extends the existing [MDhruv03/Stock-Tracker](https://github.com/MDhruv03/Stock-Tracker) Flask and PostgreSQL application. The original repository, contributors, primary keys, logos and compatibility URLs are retained. The upgrade adds the shared ledger service, migrations, React workspace, offline data, risk experiment and verification tooling. This checkout includes AI-assisted changes. Review and attribute personal contributions accurately when presenting it. No public deployment is claimed.

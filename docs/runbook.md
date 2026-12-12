# Local operations and release runbook

## Isolation

Run from the Stock-Tracker Git root. Never source the original dotenv file. Use `local.py` for native services or pass `--env-file .env.synthetic` on every Compose command. Do not run bare Flask CLI commands in a checkout containing private credentials. Keep the synthetic file, database directory, Redis configuration and artifacts out of Git and shared storage. Choose a private local directory outside sync folders for a new installation.

The native installer downloads PostgreSQL 17.12 through the pinned Windows binary package and a checksum-checked third-party Redis 8.12.2 Windows build. They run without a Windows service on 127.0.0.1 ports 55439 and 56389. Use this arrangement only for development. Native tests use stock_test, random schemas and Redis database 15. The demo uses stock_demo and Redis database 0. The launcher removes inherited PostgreSQL settings and supplies explicit local connection details.

|Variable|Purpose|
|---|---|
|APP_ENV|development, test or production|
|SECRET_KEY|Fresh random session signing material, 32 characters minimum|
|DATABASE_URL, REDIS_URL|Server-only connection strings. Use separate isolated services and least privilege in hosted environments.|
|ALLOWED_ORIGINS|Comma-separated exact same-origin URLs. HTTPS required in production.|
|DEMO_MODE, MARKET_DATA_MODE|Demo access flag and synthetic data mode. There is no licensed live adapter.|
|QUOTE_MAX_AGE, FEES_BPS, FUND_MAX|Default 60 simulated seconds, 5 simulated basis points and ₹10,00,000 per virtual deposit|
|LOG_LEVEL|INFO, WARNING or ERROR|

## Native Windows

`scripts/windows.ps1` checks prerequisites as it executes. It reuses existing synthetic configuration. If you choose the individual steps, run the installer first to obtain the local binaries. The script below repeats the app steps without regenerating secrets.

```powershell
uv sync --frozen --system-certs
.\.venv\Scripts\python.exe local.py start
.\.venv\Scripts\python.exe local.py flask --app app upgrade
.\.venv\Scripts\python.exe local.py flask --app app seed-demo
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m ml.train --dataset synthetic --seed 42
.\.venv\Scripts\python.exe -m ml.registry NSE:DEMOA
.\.venv\Scripts\python.exe local.py scripts.demo
```

To isolate processes for debugging, run `local.py app`, `local.py backend.app.jobs.worker` and `local.py backend.app.jobs.worker schedule` in separate terminals using the same virtual-environment interpreter. Run only one scheduler. The installed Windows worker uses RQ SimpleWorker. Linux uses RQ Worker. For a local administrator, use `.\.venv\Scripts\python.exe local.py flask --app app create-admin` and enter a fresh name and password at the prompt. No administrator is provisioned automatically.

Stop the combined demo before running the browser suite because it owns port 5050. Keep PostgreSQL and Redis running.

```powershell
.\.venv\Scripts\python.exe local.py pytest -q
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\python.exe -m openapi_spec_validator docs/openapi.json
.\.venv\Scripts\python.exe scripts/check_tree.py
npm.cmd --prefix frontend test
.\.venv\Scripts\python.exe local.py e2e.smoke
.\.venv\Scripts\python.exe -m scripts.benchmark
.\.venv\Scripts\python.exe -m scripts.rehearse
```

The last command verifies the dedicated local cluster path, creates randomly named disposable databases and removes only the databases it created. The browser suite refreshes screenshots in docs and creates separate demo users. The benchmark rewrites docs/benchmark.json. Keep the published table consistent with that file.

## Docker Compose

These commands target Docker Desktop or a Linux Docker engine with Compose v2. The configuration was validated using Compose 2.39.4 on Windows. The [verification workflow](https://github.com/anvithejib/StockTracker/actions/workflows/verify.yml) builds all images, stops the worker, waits for a queued refresh, restarts the worker and checks that the refresh succeeds. Do not share a project name, networks or volumes with other installations.

```powershell
if (-not (Test-Path .env.synthetic)) { python scripts/setup.py }
docker compose --env-file .env.synthetic --profile checks config --quiet
docker compose --env-file .env.synthetic --profile checks build
docker compose --env-file .env.synthetic up -d db redis
docker compose --env-file .env.synthetic run --rm api flask upgrade
docker compose --env-file .env.synthetic run --rm api flask seed-demo
docker compose --env-file .env.synthetic run --rm worker python -m ml.train --dataset synthetic --seed 42
docker compose --env-file .env.synthetic up -d
docker compose --env-file .env.synthetic ps
docker compose --env-file .env.synthetic run --rm test
docker compose --env-file .env.synthetic run --rm web-test
docker compose --env-file .env.synthetic run --rm e2e
docker compose --env-file .env.synthetic --profile checks stop
```

Only the API port is published. Data, Redis and model volumes persist across restarts. The checks profile uses separate test services with temporary storage. It intentionally trains its own model. Keep volumes intact during a stop or upgrade.

## Migration and recovery

1. Stop writers and scheduled jobs. Preserve an encrypted consistent backup with schema, sequences, rows, functions, triggers and permissions. Restore it into a separate disposable instance and compare row counts before migration. Use a dedicated migration role with schema-creation permission.
2. Review the actual tables, role assignments, timestamps, login collisions, broker counts, holdings, cost basis, audit rows and per-owner balance. Resolve ambiguous tickers explicitly. Recognised listing forms are exchange-prefixed symbols and reviewed .NS or .BO suffixes. Do not guess mappings or stamp an unknown schema.
3. Alembic v2 creates an empty base or checks legacy columns and constraints using a transaction-local reference schema. It verifies known routine bodies against reviewed fingerprints, retires overlapping triggers and installs one guarded price audit writer. The legacy transaction IDs remain untouched. Opening positions and opening cash are snapshots. Prior fees, realised profits and session valuations remain unknown when evidence is unavailable. Original naive timestamps remain separately labelled. UTC is used only as a sorting convention for undated legacy timezone provenance.
4. v3 adds corporate action adjustments and dated quarterly disclosures. v4 adds model-versioned closing scores. Run the upgrade twice against the restored copy and compare balances, signed fills, position costs, broker links and audit counts. Use [migration tests](../backend/tests/test_migrate.py) and [the recovery rehearsal](../scripts/rehearse.py) as examples. Synthetic seeding belongs only in an isolated demo database.
5. A failed upgrade rolls back its database transaction. Preserve the failing copy for inspection. For rollback after a committed release, stop traffic, preserve any new ledger entries, restore the verified backup to a separate instance, validate all account totals, and pair it with the previous application version. Reconcile post-cutover events before reopening access. Never replay trades into old triggers or silently discard intervening writes.

## Operational failures

- **Quote outage** — Preserve the original price, source and observation time. Reject stale and future quotes at execution. An explicit tick moves the shared demo clock. Keep tick increments within 24 hours and visit the close before moving to a new session.
- **Worker failure** — Check the scheduler, Redis and worker logs. Job IDs are durable in PostgreSQL. Queued dispatch leases expire after 30 seconds and running leases after five minutes. After three failed attempts, inspect the safe job state and fix the cause before submitting a new request. No manual balance changes are required.
- **Redis outage** — Market reads fall back to PostgreSQL. Jobs remain pending until dispatch resumes. Readiness returns 503. Session throttling falls back to process memory, which is weaker across replicas.
- **Model unavailable** — Check the trusted shared volume and manifest, retrain with the documented command, and confirm the data cutoff. An unavailable explanation must never block orders. Only the selected XGBoost model has native scheduled rescoring support.
- **Data integrity** — Never edit cash or shares to disguise a mismatched ledger. Stop mutations for the affected account and reconcile cash, fills, opening positions, corporate actions and open reservations.

## Staging checklist

No hosting changes are authorised. Before any release, the owner must resolve historical credential exposure and password reuse, revoke old access, invalidate affected sessions and review provider logs. Confirm rights to names and data, consent for public demonstrations, budget, attribution and repository licensing. Keep all feeds synthetic unless distribution rights are established.

For a single-origin staging installation, build a reviewed image with CI and use a separate isolated PostgreSQL instance, Redis and private model volume. Inject fresh secrets through a secret manager. Keep data services on private networks. Use separate migration and runtime roles. Set APP_ENV to production and exact HTTPS origins. Terminate TLS at a trusted ingress and configure Waitress to trust the scheme header only from that ingress, or use a fixed HTTPS URL scheme behind an HTTPS-only network boundary. Never expose the development launcher or trust arbitrary forwarded headers. Verify Secure, HttpOnly, SameSite cookies and CSRF from the final browser origin.

Restore and rehearse first. Migrate before starting writers. Provision approved synthetic data, publish verified artifacts internally, then start API, worker and one scheduler. Check /api/v1/health, /api/v1/ready, login, order replay, cross-owner denial, a real queued job, CSV and PDF from a staging account. Verify monitoring, retention, resource limits, backup schedule and rollback with the owner before public traffic. The GitHub Actions workflow runs verification only. There is no automatic external deployment.

# StockTracker architecture

The desktop and mobile workspaces use the same origin. One Flask application owns the account, market and reporting services. PostgreSQL is authoritative for money, positions, immutable observations and pending work. Mutations do not depend on the quote cache.

```mermaid
flowchart LR
  Browser["React + TypeScript + Tailwind"] -->|Cookie and CSRF| HTTP["Waitress + Flask"]
  HTTP -->|/api/v1 and legacy adapters| Services["Accounts, trading, analytics, reports"]
  Services -->|One transaction per write| DB[(PostgreSQL)]
  HTTP -->|Public screens and quotes only| Cache[(Redis)]
  Scheduler["Single scheduler"] -->|Scan leased jobs| DB
  Scheduler -->|Enqueue job IDs| Cache
  Cache --> Worker["RQ worker"]
  Worker -->|Match limits, close bars, alert, value, simulate| DB
  Training["Synthetic training and SHAP"] --> Files["Verified local artifacts"]
  Files --> Worker
  Files --> HTTP
```

## Code map

|Entry point|Purpose|
|---|---|
|`app.py`, `backend/app/__init__.py`|Explicit configuration, factory, CLI, production WSGI entry point|
|`backend/app/http.py`, `accounts.py`, `auth.py`|Safe error mapping, roles, CSRF, sessions, password checks|
|`models.py`, `backend/migrations/`|Lazy per-process bounded pool, parameterised queries and Alembic migrations|
|`transactions.py`, `portfolio.py`|Execution, funding, reservations, live marks and reconciliation|
|`backend/app/services/`|Exchange clock, synthetic prices, analytics and strategy simulation|
|`backend/app/jobs/`|Durable job dispatch, tick processing, closing valuations and corporate actions|
|`ml/`|Trailing features, purged experiment, score registry, batch prediction|
|`frontend/src/`|Typed fetch client, navigation, tables, charts and order review|
|`backend/tests/`, `e2e/`|Acceptance fixtures, disposable integration tests and browser walkthrough|

## Relational model

See the [generated PostgreSQL dictionary and foreign-key diagram](schema.md) for the 27 application tables, primary keys, data types and nullability.

This diagram follows the original [base tables](../backend/migrations/base.sql), [v2 SQL](../backend/migrations/upgrade.sql), [v3](../backend/migrations/versions/v3.py) and [v4](../backend/migrations/versions/v4.py). Users retain their original primary keys. Each user has one INR account. The stock primary key remains the legacy ticker and the unique symbol identifies the exchange listing.

```mermaid
erDiagram
  BROKERS ||--o{ USERS : registers
  USERS ||--o{ CASH : records
  USERS ||--o{ REQUESTS : deduplicates
  USERS ||--o{ PORTFOLIO : holds
  USERS ||--o{ ORDERS : places
  USERS ||--o{ TRANSACTIONS : owns
  USERS ||--o{ JOBS : submits
  USERS ||--o{ ADMIN_EVENTS : performs
  USERS ||--o{ WATCHED : watches
  USERS ||--o{ ALERTS : configures
  USERS ||--o{ VALUATIONS : values
  STOCK ||--o{ ORDERS : identifies
  STOCK ||--o{ PORTFOLIO : marks
  STOCK ||--o{ QUOTES : observes
  STOCK ||--o{ STOCK_PRICE_AUDIT : audits
  STOCK ||--o{ BARS : prices
  STOCK ||--o{ MODEL_SCORES : classifies
  STOCK ||--o| MARKET_ANALYSIS : describes
  STOCK ||--o{ QUARTERLY_FINANCIALS : reports
  STOCK ||--o{ YEARLY_FINANCIALS : reports
  ORDERS o|--o| TRANSACTIONS : fills
  QUOTES o|--o{ TRANSACTIONS : prices
  ALERTS ||--o{ NOTICES : triggers
  SESSIONS ||--o{ INDICES : benchmarks
  SESSIONS ||--o{ BARS : groups
  SESSIONS ||--o{ ACTIONS : dates
  STOCK ||--o{ ACTIONS : announces
  ACTIONS ||--o{ POSITION_ACTIONS : applies
  USERS ||--o{ POSITION_ACTIONS : receives
```

The single-row clock controls market time. Opening positions preserve legacy cost and quantity snapshots. An order contains its own reserved cash or shares. A unique order reference permits at most one new transaction per order. Imported transactions have no fabricated order reference.

## Execution and recovery

1. Authenticate the session and validate the JSON body. Resolve the owner from the session only.
2. Lock the user row. Compare the request fingerprint against the owner and idempotency key, then lock the order and position. The user lock also covers a missing position.
3. Check tradable state and quote time under lock. A market fill uses the stored quote. A DAY limit may reserve resources until a later eligible quote crosses it. A terminal transition releases the reservation in that same write.
4. Book paise using Decimal half-up rounding. Acquisition cost includes fees. A sale removes cost proportionally and books net proceeds. Cash, ledger, fill, remaining cost and retry result commit together. A failed SQL statement rolls back the full transaction.
5. The worker checks open orders again before settlement. PostgreSQL job leases and conditional state transitions allow reconciliation after an RQ restart. A failed task retries up to three attempts. The scheduler checks queued work every two seconds. It schedules a refresh every minute and does not advance the clock on its own.

## Interpretation

The calendar uses weekdays, illustrative fixed closures and a 09:15–15:30 IST paper session. It is not an official exchange calendar. The default fee is 5 simulated basis points of gross value, independently configurable. The chart uses unadjusted closes and dated actions. Whole-number forward splits preserve cost, and dividends accrue on pre-split shares. Live dividend cash is excluded from replay when the action itself is replayed.

Daily returns compound around known intraday cash flows. End-of-session deposits are subtracted before measuring gain. The cash and position series starts at the opening snapshot. Missing closes suppress dependent returns. Risk statistics require at least 20 valid observations, annualise with 252 sessions and use zero risk-free rate by default. A synthetic NIFTY 50 or SENSEX price index is rebased to 100 alongside the portfolio. Allocation weights exclude cash.

All strategies use completed observations, next-open execution, retained idle cash and final mark-to-close valuation. The default rules are buy and hold, SMA 20/50 crossover, Wilder RSI 14 with 30/70 bands and positive 20-session momentum. Comparisons use identical fees, slippage and dates. The fixed fictional universe cannot support claims about real returns or survivorship bias in historical listings.

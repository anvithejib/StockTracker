# PostgreSQL schema

Generated with `python local.py scripts.schema` from the isolated schema after Alembic v4. Only metadata is read.

## Foreign keys

```mermaid
flowchart LR
    actions["actions"]
    actions -->|"day"| sessions
    actions -->|"ticker"| stock
    admin_events["admin_events"]
    admin_events -->|"user_id"| users
    alerts["alerts"]
    alerts -->|"ticker"| stock
    alerts -->|"user_id"| users
    bars["bars"]
    bars -->|"day"| sessions
    bars -->|"ticker"| stock
    brokers["brokers"]
    cash["cash"]
    cash -->|"user_id"| users
    clock["clock"]
    indices["indices"]
    indices -->|"day"| sessions
    jobs["jobs"]
    jobs -->|"user_id"| users
    market_analysis["market_analysis"]
    market_analysis -->|"stock_ticker"| stock
    model_scores["model_scores"]
    model_scores -->|"day"| sessions
    model_scores -->|"ticker"| stock
    notices["notices"]
    notices -->|"alert_id"| alerts
    notices -->|"user_id"| users
    opening_positions["opening_positions"]
    orders["orders"]
    orders -->|"ticker"| stock
    orders -->|"user_id"| users
    portfolio["portfolio"]
    portfolio -->|"stock_ticker"| stock
    portfolio -->|"user_id"| users
    position_actions["position_actions"]
    position_actions -->|"ticker, day"| actions
    position_actions -->|"user_id"| users
    quarterly_financials["quarterly_financials"]
    quarterly_financials -->|"stock_ticker"| stock
    quotes["quotes"]
    quotes -->|"ticker"| stock
    requests["requests"]
    requests -->|"user_id"| users
    sessions["sessions"]
    stock["stock"]
    stock_price_audit["stock_price_audit"]
    stock_price_audit -->|"ticker"| stock
    transactions["transactions"]
    transactions -->|"order_id"| orders
    transactions -->|"quote_id"| quotes
    transactions -->|"stock_ticker"| stock
    transactions -->|"user_id"| users
    users["users"]
    users -->|"brokerage_id"| brokers
    valuations["valuations"]
    valuations -->|"day"| sessions
    valuations -->|"user_id"| users
    watched["watched"]
    watched -->|"ticker"| stock
    watched -->|"user_id"| users
    yearly_financials["yearly_financials"]
    yearly_financials -->|"stock_ticker"| stock
```

## Columns

### actions

|Column|Type|Nullable|Key|
|---|---|---|---|
|ticker|TEXT|no|PK|
|day|DATE|no|PK|
|split|INTEGER|no||
|dividend|NUMERIC|no||

### admin_events

|Column|Type|Nullable|Key|
|---|---|---|---|
|id|BIGINT|no|PK|
|user_id|INTEGER|yes||
|action|TEXT|yes||
|target|TEXT|yes||
|at_time|TIMESTAMP|yes||

### alerts

|Column|Type|Nullable|Key|
|---|---|---|---|
|id|BIGINT|no|PK|
|user_id|INTEGER|yes||
|ticker|TEXT|yes||
|direction|TEXT|no||
|threshold|NUMERIC|no||
|armed|BOOLEAN|no||
|seen|TIMESTAMP|yes||
|active|BOOLEAN|yes||

### bars

|Column|Type|Nullable|Key|
|---|---|---|---|
|ticker|TEXT|no|PK|
|day|DATE|no|PK|
|o|NUMERIC|no||
|h|NUMERIC|no||
|l|NUMERIC|no||
|c|NUMERIC|no||
|volume|BIGINT|no||

### brokers

|Column|Type|Nullable|Key|
|---|---|---|---|
|brokerage_id|INTEGER|no|PK|
|name|VARCHAR(255)|no||
|user_count|INTEGER|yes||

### cash

|Column|Type|Nullable|Key|
|---|---|---|---|
|id|BIGINT|no|PK|
|user_id|INTEGER|no||
|amount|NUMERIC(20, 2)|no||
|kind|TEXT|no||
|source|TEXT|no||
|at_time|TIMESTAMP|no||
|interim|NUMERIC|yes||

### clock

|Column|Type|Nullable|Key|
|---|---|---|---|
|id|BOOLEAN|no|PK|
|now_at|TIMESTAMP|no||

### indices

|Column|Type|Nullable|Key|
|---|---|---|---|
|day|DATE|no|PK|
|benchmark|TEXT|no|PK|
|price|NUMERIC|no||

### jobs

|Column|Type|Nullable|Key|
|---|---|---|---|
|id|BIGINT|no|PK|
|user_id|INTEGER|yes||
|kind|TEXT|no||
|params|JSONB|yes||
|status|TEXT|no||
|result|JSONB|yes||
|created|TIMESTAMP|yes||
|attempts|INTEGER|yes||
|lease|TIMESTAMP|yes||

### market_analysis

|Column|Type|Nullable|Key|
|---|---|---|---|
|stock_ticker|VARCHAR(20)|no|PK|
|pe_ratio|NUMERIC(10, 2)|yes||
|dividend_yield|NUMERIC(5, 2)|yes||
|market_cap|NUMERIC(15, 2)|yes||
|volume|BIGINT|yes||

### model_scores

|Column|Type|Nullable|Key|
|---|---|---|---|
|ticker|TEXT|no|PK|
|day|DATE|no|PK|
|version|TEXT|no|PK|
|prediction|JSONB|no||
|created|TIMESTAMP|no||

### notices

|Column|Type|Nullable|Key|
|---|---|---|---|
|id|BIGINT|no|PK|
|user_id|INTEGER|yes||
|alert_id|BIGINT|yes||
|price|NUMERIC|yes||
|observed|TIMESTAMP|yes||
|read_at|TIMESTAMP|yes||

### opening_positions

|Column|Type|Nullable|Key|
|---|---|---|---|
|user_id|INTEGER|no|PK|
|stock_ticker|VARCHAR(20)|no|PK|
|quantity|INTEGER|yes||
|avg_price|NUMERIC(10, 2)|yes||
|cost|NUMERIC(24, 8)|yes||

### orders

|Column|Type|Nullable|Key|
|---|---|---|---|
|id|BIGINT|no|PK|
|user_id|INTEGER|no||
|ticker|TEXT|no||
|side|TEXT|no||
|kind|TEXT|no||
|quantity|INTEGER|no||
|lim|NUMERIC(20, 2)|yes||
|status|TEXT|no||
|reason|TEXT|yes||
|created|TIMESTAMP|no||
|updated|TIMESTAMP|no||
|bps|INTEGER|no||
|reserve|NUMERIC(20, 2)|no||
|shares|INTEGER|no||

### portfolio

|Column|Type|Nullable|Key|
|---|---|---|---|
|user_id|INTEGER|no|PK|
|stock_ticker|VARCHAR(20)|no|PK|
|quantity|INTEGER|no||
|avg_price|NUMERIC(10, 2)|yes||
|cost|NUMERIC(24, 8)|no||

### position_actions

|Column|Type|Nullable|Key|
|---|---|---|---|
|user_id|INTEGER|no|PK|
|ticker|TEXT|no|PK|
|day|DATE|no|PK|
|extra_shares|INTEGER|no||
|dividend|NUMERIC(20, 2)|no||

### quarterly_financials

|Column|Type|Nullable|Key|
|---|---|---|---|
|stock_ticker|VARCHAR(20)|no|PK|
|quarter|VARCHAR(10)|no|PK|
|eps_growth|NUMERIC(5, 2)|yes||
|revenue_growth|NUMERIC(5, 2)|yes||
|profit|NUMERIC(15, 2)|yes||
|earnings|NUMERIC(15, 2)|yes||
|released|DATE|yes||
|source|TEXT|yes||

### quotes

|Column|Type|Nullable|Key|
|---|---|---|---|
|id|BIGINT|no|PK|
|ticker|TEXT|yes||
|price|NUMERIC|no||
|asof|TIMESTAMP|no||
|source|TEXT|no||
|ingested|TIMESTAMP|yes||

### requests

|Column|Type|Nullable|Key|
|---|---|---|---|
|user_id|INTEGER|no|PK|
|key|TEXT|no|PK|
|digest|TEXT|no||
|result|JSONB|no||

### sessions

|Column|Type|Nullable|Key|
|---|---|---|---|
|day|DATE|no|PK|
|is_open|BOOLEAN|no||

### stock

|Column|Type|Nullable|Key|
|---|---|---|---|
|ticker|VARCHAR(20)|no|PK|
|name|VARCHAR(255)|no||
|price|NUMERIC(10, 2)|yes||
|high_52|NUMERIC(10, 2)|yes||
|low_52|NUMERIC(10, 2)|yes||
|symbol|TEXT|no||
|sector|TEXT|no||
|active|BOOLEAN|no||
|asof|TIMESTAMP|yes||
|source|TEXT|no||

### stock_price_audit

|Column|Type|Nullable|Key|
|---|---|---|---|
|audit_id|INTEGER|no|PK|
|ticker|VARCHAR(20)|yes||
|old_price|NUMERIC(10, 2)|yes||
|new_price|NUMERIC(10, 2)|yes||
|change_date|TIMESTAMP|yes||
|change_percentage|NUMERIC|yes||

### transactions

|Column|Type|Nullable|Key|
|---|---|---|---|
|transaction_id|INTEGER|no|PK|
|user_id|INTEGER|yes||
|stock_ticker|VARCHAR(20)|yes||
|type|VARCHAR(10)|yes||
|quantity|INTEGER|yes||
|price|NUMERIC(10, 2)|yes||
|timestamp|TIMESTAMP|yes||
|order_id|BIGINT|yes||
|quote_id|BIGINT|yes||
|fees|NUMERIC(20, 2)|yes||
|realised|NUMERIC(24, 8)|yes||
|at_time|TIMESTAMP|yes||
|fee_version|TEXT|yes||

### users

|Column|Type|Nullable|Key|
|---|---|---|---|
|user_id|INTEGER|no|PK|
|name|VARCHAR(255)|no||
|password_hash|TEXT|no||
|brokerage_id|INTEGER|yes||
|balance|NUMERIC(20, 2)|no||
|role|TEXT|no||
|active|BOOLEAN|no||
|expires|TIMESTAMP|yes||
|sid|TEXT|yes||
|theme|TEXT|no||
|benchmark|TEXT|no||

### valuations

|Column|Type|Nullable|Key|
|---|---|---|---|
|user_id|INTEGER|no|PK|
|day|DATE|no|PK|
|equity|NUMERIC|yes||

### watched

|Column|Type|Nullable|Key|
|---|---|---|---|
|user_id|INTEGER|no|PK|
|ticker|TEXT|no|PK|

### yearly_financials

|Column|Type|Nullable|Key|
|---|---|---|---|
|stock_ticker|VARCHAR(20)|no|PK|
|year|INTEGER|no|PK|
|eps_growth|NUMERIC(5, 2)|yes||
|revenue_growth|NUMERIC(5, 2)|yes||
|profit|NUMERIC(15, 2)|yes||
|earnings|NUMERIC(15, 2)|yes||
|released|DATE|yes||
|source|TEXT|yes||

# Compatibility inventory at 1efcf31 plus two local edits

Static inspection only. The old startup used dotenv, opened a pool, printed connection information and ran DDL. Embedded administrator access and fallback accounts were removed. The owner must rotate any exposed or reused credentials, revoke sessions and review provider logs before publication. History is unchanged.

Each template had matching static/js and static/css assets. Both PNG logos are retained. The effective mounted routes below follow from blueprint prefixes. Expected old results come from source, without executing the old server.

|Screen|Original request and response|Replacement|
|---|---|---|
|login|Anonymous GET / redirects /login. GET form, POST name and password redirects portfolio or admin. POST /logout redirects login.|Session API and login|
|signup|GET brokers, POST name, password, brokerage and starting balance redirects login|Registration and broker check|
|portfolio|Authenticated GET /portfolio/, allocation array, history object, transactions_history collection. POST sell-stock JSON success, add_funds new_balance and update-prices redirect|Holdings, history, reports, shared execution and jobs|
|buy_stocks|GET /portfolio/buy-stocks and /buy-stocks/buy-stocks HTML with sortable table. GET high-stocks, low-stocks, highest-eps-growth, undervalued-stocks, most-traded-stocks arrays and top-movers gainers/losers under /buy-stocks. POST filter-stocks array and /transactions/buy JSON success.|Markets, screens, ticket and orders|
|stock_details|GET /stock/stock/<ticker> HTML. Four local filter, growth, valuation and volume links used /stock-details/<ticker>.|Encoded canonical /stock-details links and both bookmarks|
|admin_dashboard|GET /admin/dashboard HTML and check_session. GET delete_user, POST reset_password, add_stock and delete_stock redirects.|Audited admin writes with CSRF and deactivation only|

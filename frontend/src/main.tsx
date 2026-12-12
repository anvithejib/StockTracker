import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  ChartNoAxesCombined,
  LayoutGrid,
  ChartCandlestick,
  Wallet,
  ClipboardList,
  ArrowLeftRight,
  Settings,
  Shield,
  Menu,
  Plus,
  LogOut,
  ArrowUpRight,
  Star,
  Activity,
  FlaskConical,
} from "lucide-react";
import {
  api,
  useData,
  collect,
  User,
  Stock,
  Market,
  Order,
  Portfolio,
  Fill,
  fmt,
  ist,
  pct,
  params,
} from "./api";
import { Performance, ActivityList } from "./analytics";
import { Backtest } from "./backtest";
import { Explain } from "./risk";
import { Watch } from "./watch";
import { Markets, Detail, Ticket } from "./market";
import { Load, Stats, Action, Field, Table, Gain, SymbolLink } from "./ui";
import "./style.css";

const path = location.pathname.replace(/\/$/, "");
const Brand = () => (
  <div className="brand">
    <ChartNoAxesCombined size={33} />
    StockTracker
  </div>
);
function Login() {
  const signup = path === "/signup";
  const [name, set] = useState(""),
    [pw, password] = useState(""),
    [broker, choose] = useState(""),
    [opening, initial] = useState("1000000"),
    [error, msg] = useState(""),
    [busy, wait] = useState(false);
  const brokers = useData(async () =>
    signup ? (await api<{ id: string; name: string }[]>("/brokers")).data : [],
  );
  return (
    <main className="login">
      <div className="intro">
        <Brand />
        <h1>
          Explore the market.
          <br />
          Practise with virtual cash.
        </h1>
        <p>
          Paper trading for Indian equities with synthetic NSE and BSE prices.
        </p>
        <Action
          primary
          run={async () => {
            await api("/auth/demo", "POST", { sample: true });
            location.assign("/dashboard");
          }}
        >
          Try demo <ArrowUpRight size={18} />
        </Action>
        <p>Explore a sample portfolio with simulated trades.</p>
      </div>
      <form
        className="card"
        onSubmit={async (e) => {
          e.preventDefault();
          wait(true);
          try {
            const data = { username: name, password: pw };
            if (signup)
              await api("/auth/register", "POST", {
                ...data,
                ...(broker ? { brokerId: broker } : {}),
                openingCash: Number(opening),
              });
            await api("/auth/login", "POST", data);
            location.assign("/dashboard");
          } catch (e) {
            msg((e as Error).message);
          } finally {
            wait(false);
          }
        }}
      >
        <h2>{signup ? "Create account" : "Sign in"}</h2>
        {params.has("expired") && <p>Your session ended. Sign in again.</p>}
        <Field label="Username" value={name} onChange={set} />
        <Field
          type="password"
          label="Password"
          value={pw}
          onChange={password}
        />
        {signup && (
          <>
            <p>Use 10–128 characters for your password.</p>
            <Field
              type="number"
              label="Starting virtual cash (₹1,000–10,00,000)"
              value={opening}
              onChange={initial}
            />
            {brokers.error && <p role="alert">{brokers.error}</p>}
            <label>
              Broker
              <select onChange={(e) => choose(e.target.value)}>
                {brokers.data?.map((x) => (
                  <option value={x.id} key={x.id}>
                    {x.name}
                  </option>
                ))}
              </select>
            </label>
          </>
        )}
        <button className="primary" disabled={busy || !name || !pw}>
          {signup ? "Register" : "Sign in"}
        </button>
        <p role="alert" className="loss">
          {error}
        </p>
        <a href={signup ? "/login" : "/signup"}>
          {signup ? "Already registered? Sign in" : "Create an account"}
        </a>
      </form>
    </main>
  );
}
function Holdings({ p, home }: { p: Portfolio; home: boolean }) {
  const [amount, set] = useState("500");
  return (
    <>
      <Stats
        values={[
          ["Total equity", fmt(p.equity)],
          ["Available cash", fmt(p.available)],
          ["Unrealised P&L", <Gain v={p.unrealised} />],
          ["Realised P&L", <Gain v={p.realised} />],
        ]}
      />
      <Performance />
      {!home && (
        <section className="card">
          <div className="bar">
            <h2>Virtual funds only</h2>
            <a href="/api/v1/reports/portfolio.pdf">Download PDF</a>
          </div>
          <p>
            {fmt(p.cash)} total cash · {fmt(p.reserved)} reserved
          </p>
          <div className="fields">
            <Field label="Add amount (INR)" value={amount} onChange={set} />
            <Action
              primary
              run={async () => {
                if (confirm("Credit " + fmt(amount) + " in virtual funds?")) {
                  await api("/portfolio/funds", "POST", { amount });
                  location.reload();
                }
              }}
            >
              Add virtual funds
            </Action>
          </div>
        </section>
      )}
      <section className="card">
        <div className="bar">
          <h2>
            Holdings <small>{p.holdings.length}</small>
          </h2>
          <a href="/markets">Browse markets →</a>
        </div>
        <Table
          heads={[
            "Symbol",
            "Shares",
            "Avg. cost",
            "Price",
            "Value",
            "Weight",
            "P&L",
            "Trade",
          ]}
          rows={[...p.holdings]
            .sort((a, b) => +b.value - +a.value)
            .map((h) => [
              <SymbolLink s={h.symbol} />,
              h.quantity,
              fmt(h.average),
              (h.stale ? "Stale " : "") + fmt(h.price),
              fmt(h.value),
              pct(h.weight),
              <Gain v={h.unrealised} />,
              <a
                href={"/trade?side=SELL&symbol=" + encodeURIComponent(h.symbol)}
              >
                Sell
              </a>,
            ])}
        />
      </section>
      {home && <ActivityList />}
    </>
  );
}
function Ledger({ orders }: { orders: boolean }) {
  const [symbol, filter] = useState(""),
    [side, select] = useState("All"),
    [start, from] = useState(""),
    [end, to] = useState(""),
    [cursor, set] = useState("");
  const q = new URLSearchParams();
  if (symbol) q.set("symbol", symbol.toUpperCase());
  if (side !== "All") q.set("side", side);
  if (start) q.set("start", start);
  if (end) q.set("end", end);
  const url =
    (orders ? "/orders?" : "/transactions?") +
    q +
    (cursor ? "&cursor=" + cursor : "");
  const state = useData(() => api<Fill[]>(url), url);
  return (
    <section className="card">
      {!orders && (
        <div className="fields">
          <Field
            label="Symbol"
            value={symbol}
            onChange={(v) => {
              filter(v);
              set("");
            }}
          />
          <Field
            label="Side"
            value={side}
            options={["All", "BUY", "SELL"]}
            onChange={(v) => {
              select(v);
              set("");
            }}
          />
          <Field
            label="From"
            value={start}
            type="date"
            onChange={(v) => {
              from(v);
              set("");
            }}
          />
          <Field
            label="To"
            value={end}
            type="date"
            onChange={(v) => {
              to(v);
              set("");
            }}
          />
          <a href={"/api/v1/reports/transactions.csv?" + q}>Export CSV</a>
        </div>
      )}
      {!state.data ? (
        <Load {...state} />
      ) : (
        <>
          <Table
            heads={
              orders
                ? [
                    "Created",
                    "Symbol",
                    "Order",
                    "Status",
                    "Limit",
                    "Fill",
                    "Reserved",
                    "Action",
                  ]
                : [
                    "Time",
                    "Symbol",
                    "Side",
                    "Quantity",
                    "Price",
                    "Fees",
                    "Net cash",
                  ]
            }
            rows={state.data.data.map((o) =>
              orders
                ? [
                    ist(o.created),
                    <SymbolLink s={o.symbol} />,
                    o.side + " " + o.quantity + " · " + o.kind,
                    o.reason || o.status,
                    fmt(o.limitPrice),
                    fmt(o.fillPrice),
                    o.reservedShares
                      ? o.reservedShares + " shares"
                      : fmt(o.reservedCash),
                    o.status === "OPEN" ? (
                      <Action
                        run={async () => {
                          await api("/orders/" + o.id, "DELETE");
                          state.retry();
                        }}
                      >
                        Cancel
                      </Action>
                    ) : (
                      "—"
                    ),
                  ]
                : [
                    ist(o.timestamp),
                    <SymbolLink s={o.symbol} />,
                    o.side,
                    o.quantity,
                    fmt(o.price),
                    fmt(o.fees),
                    <Gain v={o.net} />,
                  ],
            )}
          />
          {cursor && <button onClick={() => set("")}>First page</button>}
          {state.data.meta.nextCursor && (
            <button onClick={() => set(state.data!.meta.nextCursor!)}>
              Next page
            </button>
          )}
        </>
      )}
    </section>
  );
}
async function logout() {
  await api("/auth/logout", "POST");
  location.replace("/login");
}
function Preferences({ user }: { user: User }) {
  const [theme, choose] = useState(user.theme),
    [benchmark, select] = useState(user.benchmark);
  return (
    <section className="card">
      <h2>Profile · {user.username}</h2>
      <div className="fields">
        <Field
          label="Appearance"
          options={["SYSTEM", "LIGHT", "DARK"]}
          value={theme}
          onChange={choose}
        />
        <Field
          label="Benchmark"
          options={["NIFTY50", "SENSEX"]}
          value={benchmark}
          onChange={select}
        />
        <Action
          primary
          run={async () => {
            await api("/settings", "PATCH", { theme, benchmark });
            location.reload();
          }}
        >
          Save changes
        </Action>
      </div>
      {user.demo && (
        <Action
          run={async () => {
            if (confirm("Start a new empty demo account?")) {
              await api("/auth/demo/reset", "POST");
              location.assign("/dashboard");
            }
          }}
        >
          Reset demo
        </Action>
      )}{" "}
      <Action run={logout}>Sign out</Action>
    </section>
  );
}
function Administration() {
  const state = useData(() =>
    api<{
      users: { name: string; id: string; role: string; active: boolean }[];
      stocks: { symbol: string; active: boolean }[];
    }>("/admin"),
  );
  const [ticker, t] = useState(""),
    [name, n] = useState(""),
    [price, p] = useState("");
  async function act(action: string, target: string, extra = {}) {
    if (confirm("Apply this change to " + target + "?")) {
      await api("/admin/actions", "POST", { action, target, ...extra });
      state.retry();
    }
  }
  return !state.data ? (
    <Load {...state} />
  ) : (
    <>
      <section className="card">
        <h2>Users</h2>
        <Table
          heads={["Name", "Role", "Access"]}
          rows={state.data.data.users.map((x) => [
            x.name,
            x.role,
            x.active && x.role === "USER" ? (
              <>
                <Action run={() => act("delete_user", x.id)}>Deactivate</Action>
                <Action
                  run={() =>
                    act("reset_password", x.id, {
                      new_password: prompt("New password (10–128 characters)"),
                    })
                  }
                >
                  Reset password
                </Action>
              </>
            ) : x.active ? (
              "Active"
            ) : (
              "Inactive"
            ),
          ])}
        />
      </section>
      <section className="card">
        <div className="bar">
          <h2>Instruments</h2>
          <Action
            run={async () => {
              const r = await api<{ id: string }>("/admin/refresh", "POST");
              alert("Queued refresh " + r.data.id);
            }}
          >
            Refresh quotes
          </Action>
        </div>
        <div className="fields">
          <Field label="Exchange:Symbol" value={ticker} onChange={t} />
          <Field label="Name" value={name} onChange={n} />
          <Field label="Price" value={price} onChange={p} />
          <Action
            run={() =>
              act("add_stock", ticker, { stock_name: name, stock_price: price })
            }
          >
            Add stock
          </Action>
        </div>
        <Table
          heads={["Listing", "Access"]}
          rows={state.data.data.stocks.map((x) => [
            x.symbol,
            x.active ? (
              <Action run={() => act("delete_stock", x.symbol)}>
                Deactivate
              </Action>
            ) : (
              "Inactive"
            ),
          ])}
        />
      </section>
    </>
  );
}
const nav = [
  ["dashboard", "Dashboard", LayoutGrid],
  ["markets", "Markets", ChartCandlestick],
  ["portfolio", "Portfolio", Wallet],
  ["orders", "Orders", ClipboardList],
  ["watchlist", "Watchlist", Star],
  ["transactions", "Transactions", ArrowLeftRight],
  ["risk", "Risk", Activity],
  ["backtest", "Backtest", FlaskConical],
  ["settings", "Settings", Settings],
  ["admin", "Admin", Shield],
] as const;
function Workspace() {
  const state = useData(() =>
    Promise.all([
      api<User>("/auth/me"),
      api<Market>("/market"),
      collect<Stock>("/stocks"),
      api<Portfolio>("/portfolio"),
    ]),
  );
  const [menu, toggle] = useState(false);
  const user = state.data?.[0].data;
  useEffect(() => {
    document.documentElement.dataset.theme =
      user?.theme === "SYSTEM"
        ? matchMedia("(prefers-color-scheme: dark)").matches
          ? "DARK"
          : "LIGHT"
        : user?.theme;
  }, [user]);
  if (!state.data || !user) return <Load {...state} />;
  const [, market, stocks, account] = state.data,
    p = account.data;
  const section = path.includes("buy-stocks") ? "markets" : path.split("/")[1];
  const title =
    nav.find(([k]) => k === section)?.[1] ||
    (section === "trade" ? "Trade" : "Stock details");
  const sym = decodeURIComponent(path.split("/").at(-1)!);
  const s = stocks.find(
    (x) => x.symbol === sym || x.ticker === sym || x.symbol === "NSE:" + sym,
  );
  const shared = { stocks, p, market: market.data };
  return (
    <div className="shell">
      <aside className={menu ? "expanded" : ""}>
        <Brand />
        <nav>
          {nav
            .filter(
              ([k]) => k !== "admin" || (user.role === "ADMIN" && !user.demo),
            )
            .map(([k, v, Icon]) => (
              <a
                key={k}
                className={k === section ? "current" : ""}
                href={"/" + k}
              >
                <Icon size={19} />
                {v}
              </a>
            ))}
        </nav>
        <div className="profile">
          <p>{user.demo ? "Demo account" : user.username}</p>
          <Action run={logout}>
            <LogOut size={16} />
            Sign out
          </Action>
        </div>
      </aside>
      <main>
        <header>
          <button
            aria-label="Toggle navigation"
            className="mobile"
            onClick={() => toggle(!menu)}
          >
            <Menu />
          </button>
          <b>Paper trading</b>
          <span className="badge">Synthetic</span>
          <p>
            {market.data.open ? "Open" : "Closed"} · {ist(market.meta.asOf)}
          </p>
        </header>
        <div className="content">
          <div className="bar">
            <h1>{title}</h1>
            {section !== "trade" && (
              <a className="primary" href="/trade">
                <Plus size={18} />
                New order
              </a>
            )}
          </div>
          {market.meta.stale && (
            <p role="status">
              Some quotes are stale. Trading is disabled for those listings.
            </p>
          )}
          {section === "dashboard" || section === "portfolio" ? (
            <Holdings p={p} home={section === "dashboard"} />
          ) : section === "markets" ? (
            <Markets {...shared} />
          ) : section === "trade" ? (
            <Ticket {...shared} />
          ) : section === "orders" || section === "transactions" ? (
            <Ledger orders={section === "orders"} />
          ) : section === "backtest" ? (
            <Backtest stocks={stocks} />
          ) : section === "risk" ? (
            <>
              <Performance risk />
              <Explain stocks={stocks} />
            </>
          ) : section === "watchlist" ? (
            <Watch stocks={stocks} />
          ) : section === "settings" ? (
            <Preferences user={user} />
          ) : section === "admin" ? (
            <Administration />
          ) : s ? (
            <Detail s={s} />
          ) : (
            <p>Listing unavailable</p>
          )}
        </div>
      </main>
    </div>
  );
}
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.reload();
});
createRoot(document.getElementById("root")!).render(
  ["/login", "/signup"].includes(path) ? <Login /> : <Workspace />,
);

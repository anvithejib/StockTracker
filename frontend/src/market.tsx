import { useState } from "react";
import {
  api,
  useData,
  collect,
  Stock,
  Bar,
  fmt,
  pct,
  ist,
  params,
  Portfolio,
  Market,
} from "./api";
import { Load, Table, SymbolLink, Action, Field, Stats } from "./ui";
export function Markets({
  stocks,
  market,
}: {
  stocks: Stock[];
  market: Market;
}) {
  const [q, search] = useState(""),
    [sector, choose] = useState("All"),
    [screen, sort] = useState("All stocks"),
    [eps, min] = useState(""),
    [pe, max] = useState("");
  const sorters: Record<string, keyof Stock> = {
    "Top movers": "change",
    "Highest growth": "eps_growth",
    "Lowest P/E": "pe_ratio",
    "Most traded": "volume",
  };
  const field = sorters[screen];
  const data = stocks.filter(
    (s) =>
      (s.symbol + " " + s.name).toLowerCase().includes(q.toLowerCase()) &&
      (sector === "All" || s.sector === sector) &&
      (!eps || (s.eps_growth != null && +s.eps_growth >= +eps)) &&
      (!pe || (s.pe_ratio != null && +s.pe_ratio <= +pe)) &&
      (screen !== "Near high" || Math.abs(+s.price / +s.high_52 - 1) <= 0.05) &&
      (screen !== "Near low" || Math.abs(+s.price / +s.low_52 - 1) <= 0.05),
  );
  if (field)
    data.sort((a, b) =>
      a[field] == null
        ? 1
        : b[field] == null
          ? -1
          : (Number(b[field]) - Number(a[field])) *
            (field === "pe_ratio" ? -1 : 1),
    );
  return (
    <>
      <Stats
        values={market.indices.map((x) => [
          x.benchmark + " · last close",
          Number(x.price).toLocaleString("en-IN"),
        ])}
      />
      <section className="card">
        <div className="fields">
          <Field label="Search markets" value={q} onChange={search} />
          <Field
            label="Sector"
            value={sector}
            onChange={choose}
            options={["All", ...new Set(stocks.map((x) => x.sector))]}
          />
          <Field
            label="Screen"
            value={screen}
            options={[
              "All stocks",
              ...Object.keys(sorters),
              "Near high",
              "Near low",
            ]}
            onChange={sort}
          />
          <Field
            label="Min EPS growth (%)"
            value={eps}
            type="number"
            onChange={min}
          />
          <Field label="Max P/E" value={pe} type="number" onChange={max} />
        </div>
        <Table
          heads={[
            "Symbol",
            "Company",
            "Price",
            "5 sessions",
            "P/E",
            "EPS growth",
            "Volume",
          ]}
          rows={data.map((s) => [
            <SymbolLink s={s.symbol} />,
            s.name,
            s.stale ? "Stale · " + fmt(s.price) : fmt(s.price),
            <span className={Number(s.change) < 0 ? "loss" : "gain"}>
              {pct(s.change)}
            </span>,
            s.pe_ratio,
            s.eps_growth != null ? s.eps_growth + "%" : "—",
            s.volume?.toLocaleString("en-IN"),
          ])}
        />
      </section>
    </>
  );
}
export function Detail({ s }: { s: Stock }) {
  const [range, set] = useState("3M");
  const state = useData(() =>
    collect<Bar>(
      "/stocks/" +
        encodeURIComponent(s.symbol) +
        "/bars?start=" +
        new Date(new Date(s.asOf).valueOf() - 366 * 86400000)
          .toISOString()
          .slice(0, 10),
    ),
  );
  const data =
    state.data
      ?.slice(
        0,
        (
          { "1M": 22, "3M": 66, "6M": 132, "1Y": 260 } as Record<string, number>
        )[range],
      )
      .reverse() || [];
  const hi = Math.max(...data.map((b) => +b.high)),
    lo = Math.min(...data.map((b) => +b.low)),
    vol = Math.max(...data.map((b) => b.volume));
  const y = (p: string) => ((hi - Number(p)) / (hi - lo || 1)) * 240 + 10;
  const w = 820 / data.length;
  return (
    <>
      <section className="card">
        <div className="bar">
          <div>
            <h2>
              {s.name} · {s.symbol}
            </h2>
            <p>
              {s.sector} · {ist(s.asOf)} {s.stale ? "· Stale" : ""}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Action
              run={async () => {
                await api("/watchlist", "POST", { symbol: s.symbol });
                location.assign("/watchlist");
              }}
            >
              Watch
            </Action>
            <a
              className="primary"
              href={"/trade?symbol=" + encodeURIComponent(s.symbol)}
            >
              Trade
            </a>
          </div>
        </div>
        <strong>{fmt(s.price)}</strong>
        <div className="bar">
          <p>OHLC · 20-session average · volume</p>
          <div>
            {["1M", "3M", "6M", "1Y"].map((r) => (
              <button key={r} aria-pressed={range === r} onClick={() => set(r)}>
                {r}
              </button>
            ))}
          </div>
        </div>
        {!state.data ? (
          <Load {...state} />
        ) : !data.length ? (
          <p>Price history unavailable</p>
        ) : (
          <>
            <svg
              viewBox="0 0 820 330"
              role="img"
              aria-label={"Price range " + fmt(lo) + " to " + fmt(hi)}
            >
              {data.map((b, i) => {
                const x = (i + 0.5) * w,
                  color = +b.close >= +b.open ? "var(--gain)" : "var(--loss)";
                return (
                  <g key={b.session} stroke={color} fill={color}>
                    <title>
                      {b.session} · {fmt(b.close)}
                    </title>
                    <path d={"M" + x + " " + y(b.high) + "V" + y(b.low)} />
                    <rect
                      x={x - w * 0.3}
                      width={w * 0.6}
                      y={Math.min(y(b.open), y(b.close))}
                      height={Math.max(0.5, Math.abs(y(b.open) - y(b.close)))}
                    />
                    <rect
                      x={x - w * 0.3}
                      width={w * 0.6}
                      y={320 - (b.volume / vol) * 55}
                      height={(b.volume / vol) * 55}
                      opacity=".4"
                    />
                  </g>
                );
              })}
              <polyline
                fill="none"
                stroke="var(--accent)"
                strokeWidth="1.8"
                points={data
                  .map((b, i) =>
                    b.sma ? [(i + 0.5) * w, y(b.sma)].join(",") : "",
                  )
                  .join(" ")}
              />
            </svg>
            <div className="bar">
              <p>{data[0].session}</p>
              <p>{data.at(-1)?.session}</p>
            </div>
            <details>
              <summary>Daily prices</summary>
              <Table
                heads={["Date", "Open", "High", "Low", "Close", "Volume"]}
                rows={data.map((b) => [
                  b.session,
                  b.open,
                  b.high,
                  b.low,
                  b.close,
                  b.volume,
                ])}
              />
            </details>
          </>
        )}
      </section>
      <Stats
        values={[
          ["P/E", s.pe_ratio ?? "—"],
          ["EPS growth", s.eps_growth ? s.eps_growth + "%" : "—"],
          ["52-week high", fmt(s.high_52)],
          ["52-week low", fmt(s.low_52)],
          [
            "Dividend yield",
            s.dividend_yield == null ? "—" : s.dividend_yield + "%",
          ],
          ["Market cap (₹ million)", s.market_cap ?? "—"],
        ]}
      />
      <section className="card">
        <h2>Published financials</h2>
        <p>Profit in ₹ million. Growth rates use percentage units.</p>
        <Table
          heads={["Period", "Profit", "EPS growth"]}
          rows={[
            ...(s.year
              ? [
                  [
                    String(s.year),
                    s.profit,
                    s.eps_growth == null ? "—" : s.eps_growth + "%",
                  ],
                ]
              : []),
            ...(s.quarter
              ? [
                  [
                    s.quarter,
                    s.quarterProfit,
                    s.quarterEps == null ? "—" : s.quarterEps + "%",
                  ],
                ]
              : []),
          ]}
        />
      </section>
    </>
  );
}
export function Ticket({
  stocks,
  p,
  market,
}: {
  stocks: Stock[];
  p: Portfolio;
  market: Market;
}) {
  const [symbol, select] = useState(params.get("symbol") || stocks[0]?.symbol),
    [side, change] = useState(params.get("side") || "BUY"),
    [kind, mode] = useState("MARKET"),
    [qty, set] = useState("1"),
    [limit, price] = useState(""),
    [review, show] = useState(false);
  const s = stocks.find((s) => s.symbol === symbol);
  if (!s)
    return (
      <p>
        Select an active listing from <a href="/markets">Markets</a>.
      </p>
    );
  const gross = Number(kind === "MARKET" ? s.price : limit) * Number(qty),
    fee = Math.round((gross * market.feesBps) / 100) / 100;
  const available = p.holdings.find((h) => h.symbol === symbol)?.available || 0;
  return (
    <section className="card max-w-2xl">
      <h2>{review ? "Review order" : "New paper order"}</h2>
      <fieldset disabled={review} className="fields">
        <Field
          label="Listing"
          value={symbol}
          onChange={select}
          options={stocks.map((x) => x.symbol)}
        />
        <Field
          label="Side"
          value={side}
          onChange={change}
          options={["BUY", "SELL"]}
        />
        <Field
          label="Order type"
          value={kind}
          onChange={mode}
          options={["MARKET", "LIMIT"]}
        />
        <Field label="Quantity" type="number" value={qty} onChange={set} />
        {kind === "LIMIT" && (
          <Field label="Limit price (DAY)" value={limit} onChange={price} />
        )}
      </fieldset>
      <p>
        {s.name} · {fmt(s.price)} · {s.stale ? "Stale quote" : ist(s.asOf)}
      </p>
      <p>
        {fmt(p.available)} available · {available} shares available
      </p>
      <div className="bar">
        <p>Estimated fees · {market.feesBps} bps</p>
        {fmt(fee)}
      </div>
      <div className="bar">
        Estimated {side === "BUY" ? "debit" : "credit"}
        <b>{fmt(gross + (side === "BUY" ? fee : -fee))}</b>
      </div>
      {review ? (
        <div className="flex gap-3">
          <button onClick={() => show(false)}>Edit</button>
          <Action
            primary
            run={async () => {
              await api("/orders", "POST", {
                symbol,
                side,
                kind,
                quantity: Number(qty),
                ...(kind === "LIMIT" ? { limitPrice: limit } : {}),
              });
              location.assign("/orders");
            }}
          >
            Confirm {side}
          </Action>
        </div>
      ) : (
        <button
          className="primary"
          disabled={
            !market.open ||
            s.stale ||
            !Number.isInteger(+qty) ||
            +qty <= 0 ||
            !(gross > 0)
          }
          onClick={() => show(true)}
        >
          Review order
        </button>
      )}
    </section>
  );
}

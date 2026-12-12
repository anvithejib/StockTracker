import { useState } from "react";
import { Stock, fmt, pct, api } from "./api";
import { Action, Field, Table, Stats } from "./ui";
import { Chart } from "./analytics";
type Result = {
  points: Parameters<typeof Chart>[0]["points"];
  equity: string;
  baseline: { equity: string };
  fees: string;
  turnover: number;
  stats: {
    total: number;
    drawdown: number;
    sharpe: number;
    volatility: number;
  };
  trades: {
    day: string;
    side: string;
    quantity: number;
    fillPrice: string;
    fee: string;
  }[];
  fingerprint: string;
};
type Job = { id: string; status: string; result: Result };
export function Backtest({ stocks }: { stocks: Stock[] }) {
  const [symbol, select] = useState(stocks[0]?.symbol),
    [strategy, strat] = useState("SMA"),
    [capital, set] = useState("100000"),
    [start, from] = useState("2024-01-01"),
    [end, to] = useState("2024-12-31"),
    [fees, fee] = useState("5"),
    [slip, cost] = useState("2"),
    [fast, f] = useState("20"),
    [slow, s] = useState("50"),
    [period, l] = useState("14");
  const [job, show] = useState<Job>();
  async function poll(id: string) {
    for (let n = 0; n < 10; n++) {
      const task = (await api<Job>("/backtest/" + id)).data;
      show(task);
      if (["FAILED", "SUCCEEDED"].includes(task.status)) break;
      await new Promise((resolve) =>
        setTimeout(resolve, Math.min(4000, 500 * 2 ** n)),
      );
    }
  }
  async function run() {
    const parameters =
      strategy === "SMA"
        ? { fast: +fast, slow: +slow }
        : strategy === "BUY_HOLD"
          ? {}
          : { period: +period };
    const { data } = await api<Job>("/backtest", "POST", {
      symbol,
      strategy,
      start,
      end,
      capital,
      feesBps: +fees,
      slippageBps: +slip,
      parameters,
    });
    show(data);
    await poll(data.id);
  }
  const r = job?.status === "SUCCEEDED" ? job.result : null;
  return (
    <>
      <section className="card">
        <h2>Strategy simulation</h2>
        <p>
          Signals use completed closes. Orders fill at the next open. The final
          holding is marked to close.
        </p>
        <div className="fields">
          <Field
            label="Symbol"
            options={stocks.map((x) => x.symbol)}
            value={symbol}
            onChange={select}
          />
          <Field
            label="Strategy"
            options={["SMA", "BUY_HOLD", "RSI", "MOMENTUM"]}
            value={strategy}
            onChange={(v) => {
              strat(v);
              l(v === "RSI" ? "14" : "20");
            }}
          />
          <Field label="Start" type="date" value={start} onChange={from} />
          <Field label="End" type="date" value={end} onChange={to} />
        </div>
        <div className="fields">
          <Field label="Capital (INR)" value={capital} onChange={set} />
          <Field label="Fee (bps)" type="number" value={fees} onChange={fee} />
          <Field
            label="Slippage (bps)"
            type="number"
            value={slip}
            onChange={cost}
          />
          {strategy === "SMA" ? (
            <>
              <Field label="Fast" value={fast} onChange={f} />
              <Field label="Slow" value={slow} onChange={s} />
            </>
          ) : (
            strategy !== "BUY_HOLD" && (
              <Field label="Period" value={period} onChange={l} />
            )
          )}
        </div>
        <Action primary run={run}>
          Run backtest
        </Action>
        {job && (
          <div role="status">
            {job.status === "FAILED"
              ? "Run failed. Check the inputs and worker."
              : job.status}
            {!r && job.status !== "FAILED" && (
              <Action run={() => poll(job.id)}>Check worker status</Action>
            )}
          </div>
        )}
      </section>
      {r && (
        <>
          <Stats
            values={[
              ["Final equity", fmt(r.equity)],
              ["Buy and hold", fmt(r.baseline.equity)],
              ["Return", pct(r.stats.total)],
              ["Drawdown", pct(r.stats.drawdown)],
              ["Volatility", pct(r.stats.volatility)],
              ["Sharpe", r.stats.sharpe?.toFixed(2) ?? "—"],
              ["Fees", fmt(r.fees)],
              ["Turnover", pct(r.turnover)],
            ]}
          />
          <section className="card">
            <h2>Indexed performance</h2>
            <Chart points={r.points} compare="Buy and hold" />
            <p>
              Dataset {r.fingerprint.slice(0, 16)} · synthetic demonstration
            </p>
          </section>
          <section className="card">
            <h2>Trade log</h2>
            <Table
              heads={["Session", "Side", "Shares", "Price", "Fee"]}
              rows={r.trades.map((t) => [
                t.day,
                t.side,
                t.quantity,
                fmt(t.fillPrice),
                fmt(t.fee),
              ])}
            />
          </section>
        </>
      )}
    </>
  );
}

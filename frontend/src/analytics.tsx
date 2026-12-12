import { useState } from "react";
import { api, useData, fmt, pct, Portfolio, Fill, ist } from "./api";
import { Load, Table, Stats } from "./ui";
type Point = {
  day: string;
  wealth: number | null;
  benchmark: number | null;
  equity: string;
  cash: string;
  return: number | null;
};
type StatsData = {
  total: number;
  cagr: number;
  volatility: number;
  beta: number;
  sharpe: number;
  drawdown: number;
  count: number;
};
type Analysis = {
  points: Point[];
  benchmark: string;
  stats: StatsData;
  excessPoints: number | null;
  concentration: number;
  largest: number;
  sectors: Record<string, number>;
  correlations: { x: string; y: string; count: number; value: number | null }[];
};
export function Chart({
  points,
  compare,
}: {
  points: Point[];
  compare: string;
}) {
  const [hover, set] = useState(-1);
  if (points.length < 2)
    return <p>Two completed sessions are needed for a chart.</p>;
  const all = points
    .flatMap((x) => [x.wealth, x.benchmark])
    .filter((x): x is number => x != null);
  if (!all.length) return <p>Closing observations are missing.</p>;
  const low = Math.floor(Math.min(...all)) - 1,
    high = Math.ceil(Math.max(...all)) + 1;
  const X = (i: number) => 48 + (724 * i) / (points.length - 1),
    Y = (n: number) => 12 + (207 * (high - n)) / (high - low);
  const lines = (k: "wealth" | "benchmark") =>
    points
      .map((p, i) =>
        p[k] == null
          ? ""
          : (!i || points[i - 1][k] == null ? "M" : "L") +
            X(i) +
            " " +
            Y(p[k]!),
      )
      .join(" ");
  const i = hover < 0 || hover >= points.length ? points.length - 1 : hover,
    p = points[i];
  return (
    <>
      <div className="bar">
        <p>
          <b style={{ color: "var(--accent)" }}>● Portfolio</b>　{" "}
          <b className="gain">● {compare}</b>
        </p>
        <p>
          {p.day} · {p.wealth?.toFixed(2) ?? "—"} /{" "}
          {p.benchmark?.toFixed(2) ?? "—"}
        </p>
      </div>
      <svg
        viewBox="0 0 790 255"
        role="img"
        aria-label={"Indexed growth compared to " + compare}
        onMouseLeave={() => set(-1)}
        onMouseMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          set(
            Math.max(
              0,
              Math.round(
                ((((e.clientX - r.left) / r.width) * 790 - 48) / 724) *
                  (points.length - 1),
              ),
            ),
          );
        }}
      >
        <defs>
          <linearGradient id="wash" x2="0%" y2="100%">
            <stop stopColor="#596ced" stopOpacity=".23" />
            <stop offset="100%" stopColor="#596ced" stopOpacity=".01" />
          </linearGradient>
        </defs>
        {[0, 1, 2, 3, 4].map((j) => (
          <g key={j}>
            <line
              x1="48"
              x2="772"
              y1={12 + j * 51.75}
              y2={12 + j * 51.75}
              stroke="var(--line)"
              strokeDasharray="4 4"
            />
            <text x="0" y={17 + j * 51.75} fill="var(--muted)" fontSize={13}>
              {(high - (j * (high - low)) / 4).toFixed(0)}
            </text>
          </g>
        ))}
        {points.every((p) => p.wealth != null) && (
          <path d={lines("wealth") + "L772 219H48Z"} fill="url(#wash)" />
        )}
        <path
          d={lines("benchmark")}
          fill="none"
          stroke="var(--gain)"
          strokeWidth="2"
          strokeDasharray="6 4"
        />
        <path
          d={lines("wealth")}
          fill="none"
          stroke="var(--accent)"
          strokeWidth="2.8"
        />
        {p.wealth != null && (
          <circle cx={X(i)} cy={Y(p.wealth)} r={5} fill="var(--accent)" />
        )}
        {[0, 1, 2, 3, 4].map((j) => {
          const i = Math.round((j * (points.length - 1)) / 4);
          return (
            <text
              key={j}
              x={X(i)}
              y="248"
              textAnchor={j === 4 ? "end" : j === 0 ? "start" : "middle"}
              fontSize={13}
              fill="var(--muted)"
            >
              {points[i].day.slice(0, 7)}
            </text>
          );
        })}
      </svg>
      <details>
        <summary>View session values</summary>
        <div className="max-h-80 overflow-auto">
          <Table
            heads={["Session", "Equity", "Indexed", "Benchmark"]}
            rows={points.map((x) => [
              x.day,
              fmt(x.equity),
              x.wealth?.toFixed(2),
              x.benchmark?.toFixed(2),
            ])}
          />
        </div>
      </details>
    </>
  );
}
export function Performance({ risk = false }: { risk?: boolean }) {
  const state = useData(() => api<Analysis>("/portfolio/analytics"));
  if (!state.data) return <Load {...state} />;
  const a = state.data.data,
    s = a.stats;
  if (risk)
    return (
      <>
        <Stats
          values={[
            ["Annual volatility", pct(s.volatility)],
            ["Sharpe", s.sharpe?.toFixed(2) ?? "—"],
            ["Beta", s.beta?.toFixed(2) ?? "—"],
            ["Max drawdown", pct(s.drawdown)],
            ["Largest holding", pct(a.largest)],
            ["Concentration (HHI)", a.concentration?.toFixed(3) ?? "—"],
            ["CAGR", pct(s.cagr)],
          ]}
        />
        <section className="card">
          <h2>Risk methodology</h2>
          <p>
            {s.count} daily returns · 252 sessions per year · 0% risk-free rate.
            Volatility, Sharpe, beta and correlations require 20 aligned
            returns. Constant series may have undefined ratios. CAGR needs one
            full year.
          </p>
        </section>
        <section className="card">
          <h2>Sector exposure</h2>
          {Object.entries(a.sectors).map(([name, v]) => (
            <div className="bar" key={name}>
              {name}
              <progress max="1" value={v} />
              {pct(v)}
            </div>
          ))}
        </section>
        <section className="card">
          <h2>Return correlations</h2>
          <Table
            heads={["Listing", "Compared with", "Overlap", "Pearson r"]}
            rows={a.correlations.map((c) => [
              c.x,
              c.y,
              c.count,
              <span
                style={{
                  background:
                    c.value == null
                      ? ""
                      : c.value > 0
                        ? "#24c39244"
                        : "#eb586344",
                  padding: 6,
                  opacity:
                    c.value == null ? 1 : 0.75 + Math.abs(c.value) * 0.25,
                }}
              >
                {c.value?.toFixed(3) ?? "—"}
              </span>,
            ])}
          />
        </section>
      </>
    );
  return (
    <section className="card">
      <div className="bar">
        <div>
          <h2>Portfolio performance</h2>
          <p>Flow-adjusted · rebased to 100 · {s.count} sessions</p>
        </div>
        <div className="text-right">
          <strong className={s.total < 0 ? "loss" : "gain"}>
            {pct(s.total)}
          </strong>
          <p>Last session {pct(a.points.at(-1)?.return)}</p>
        </div>
      </div>
      <Chart points={a.points} compare={a.benchmark} />
    </section>
  );
}
export function ActivityList() {
  const state = useData(() => api<Fill[]>("/transactions?limit=4"));
  return !state.data ? (
    <Load {...state} />
  ) : (
    <section className="card">
      <h2>Recent trades</h2>
      <Table
        heads={["Time", "Listing", "Side", "Quantity", "Price"]}
        rows={state.data.data.map((x) => [
          ist(x.timestamp),
          x.symbol,
          x.side,
          x.quantity,
          fmt(x.price),
        ])}
      />
    </section>
  );
}

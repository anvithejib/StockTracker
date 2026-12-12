import { useState } from "react";
import { api, Stock, useData, pct } from "./api";
import { Field, Load } from "./ui";
type Prediction = {
  asOf: string;
  version: string;
  model: string;
  probability: number;
  band: string;
  scale: string;
  base: number;
  output: number;
  contributions: Record<string, number>;
};
export function Explain({ stocks }: { stocks: Stock[] }) {
  const [symbol, set] = useState(stocks[0]?.symbol);
  const state = useData(
    () =>
      api<{ prediction?: Prediction; reason: string }>(
        "/risk/" + encodeURIComponent(symbol),
      ),
    symbol,
  );
  const p = state.data?.data.prediction;
  return (
    <section className="card">
      <div className="bar">
        <h2>20-session volatility risk</h2>
        <Field
          label="Listing"
          options={stocks.map((s) => s.symbol)}
          value={symbol}
          onChange={set}
        />
      </div>
      {!state.data ? (
        <Load {...state} />
      ) : !p ? (
        <p>{state.data.data.reason}</p>
      ) : (
        <>
          <strong>
            {(p.probability * 100).toFixed(1)}% · {p.band}
          </strong>
          <p>
            Model score for annualised volatility above 30%. Classification
            threshold 50%. Synthetic data only. This model has no demonstrated
            real-world predictive value.
          </p>
          <p>
            {p.model} · {p.version} · {p.asOf} · SHAP in {p.scale} · base{" "}
            {p.base.toFixed(4)} · output {p.output.toFixed(4)}
          </p>
          <div>
            {Object.entries(p.contributions)
              .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
              .map(([name, v]) => (
                <div
                  key={name}
                  className="grid grid-cols-[8rem_1fr_5rem] items-center gap-2 py-1 text-sm"
                >
                  <span>{name}</span>
                  <span
                    style={{
                      width:
                        (Math.abs(v) * 90) /
                          Math.max(
                            ...Object.values(p.contributions).map(Math.abs),
                            0.001,
                          ) +
                        "%",
                      height: 9,
                      background: v < 0 ? "var(--loss)" : "var(--gain)",
                    }}
                  />
                  <span className="text-right">
                    {v > 0 ? "+" : ""}
                    {v.toFixed(4)}
                  </span>
                </div>
              ))}
          </div>
          <p>
            Contributions describe associations with the model output. They do
            not establish causation or forecast direction.
          </p>
        </>
      )}
    </section>
  );
}

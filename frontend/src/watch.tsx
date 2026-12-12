import { useState } from "react";
import { api, collect, useData, Stock, fmt, ist } from "./api";
import { Action, Field, Load, Table, SymbolLink } from "./ui";
type Event = {
  id: string;
  symbol: string;
  threshold: string;
  direction: string;
  price: string;
  observed: string;
  readAt: string;
  armed: boolean;
};
export function Watch({ stocks }: { stocks: Stock[] }) {
  const state = useData(() =>
    Promise.all([
      collect<Event>("/watchlist"),
      collect<Event>("/alerts"),
      collect<Event>("/notifications"),
    ]),
  );
  const [symbol, choose] = useState(stocks[0]?.symbol),
    [direction, set] = useState("ABOVE"),
    [threshold, price] = useState("");
  if (!state.data) return <Load {...state} />;
  const [list, alerts, events] = state.data;
  async function submit(url: string, method = "POST", data?: unknown) {
    await api(url, method, data);
    state.retry();
  }
  return (
    <>
      <section className="card">
        <div className="fields">
          <Field
            label="Stock"
            value={symbol}
            options={stocks.map((x) => x.symbol)}
            onChange={choose}
          />
          <Action run={() => submit("/watchlist", "POST", { symbol })}>
            Watch
          </Action>
          <Field
            label="Direction"
            value={direction}
            onChange={set}
            options={["ABOVE", "BELOW"]}
          />
          <Field label="Threshold (INR)" value={threshold} onChange={price} />
          <Action
            primary
            run={() =>
              submit("/alerts", "POST", { symbol, direction, threshold })
            }
          >
            Create alert
          </Action>
        </div>
        <Table
          heads={["Symbol", "Price", "Action"]}
          rows={list.map((x) => [
            <SymbolLink s={x.symbol} />,
            fmt(x.price),
            <Action
              run={() =>
                submit("/watchlist/" + encodeURIComponent(x.symbol), "DELETE")
              }
            >
              Remove
            </Action>,
          ])}
        />
      </section>
      <section className="card">
        <h2>Price alerts</h2>
        <Table
          heads={["Symbol", "Trigger", "State", "Action"]}
          rows={alerts.map((x) => [
            x.symbol,
            x.direction + " " + fmt(x.threshold),
            x.armed ? "Armed" : "Waiting to rearm",
            <Action run={() => submit("/alerts/" + x.id, "DELETE")}>
              Delete
            </Action>,
          ])}
        />
      </section>
      <section className="card">
        <h2>Notifications</h2>
        <Table
          heads={["Time", "Listing", "Observed", "Status"]}
          rows={events.map((x) => [
            ist(x.observed),
            x.symbol,
            fmt(x.price),
            x.readAt ? (
              "Read"
            ) : (
              <Action run={() => submit("/notifications/" + x.id + "/read")}>
                Mark read
              </Action>
            ),
          ])}
        />
      </section>
    </>
  );
}

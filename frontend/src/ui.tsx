import { useState, type ReactNode } from "react";
import { fmt, link } from "./api";
export function Load({ error, retry }: { error?: string; retry: () => void }) {
  return error ? (
    <div role="alert" className="card">
      {error} <button onClick={retry}>Retry</button>
    </div>
  ) : (
    <div role="status" className="card animate-pulse">
      Loading…
    </div>
  );
}
export function Table({
  heads,
  rows,
}: {
  heads: string[];
  rows: ReactNode[][];
}) {
  return rows.length ? (
    <div className="overflow-x-auto">
      <table>
        <thead>
          <tr>
            {heads.map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((v, j) => (
                <td key={j}>{v ?? "—"}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ) : (
    <p className="py-6">No records yet.</p>
  );
}
export function SymbolLink({ s }: { s: string }) {
  return (
    <a href={link(s)} className="font-semibold">
      {s}
    </a>
  );
}
export function Gain({ v }: { v: unknown }) {
  return (
    <span className={Number(v) < 0 ? "loss" : "gain"}>
      {Number(v) > 0 ? "+" : ""}
      {fmt(v)}
    </span>
  );
}
export function Action({
  run,
  children,
  primary = false,
  disabled = false,
}: {
  run: () => Promise<unknown>;
  children: ReactNode;
  primary?: boolean;
  disabled?: boolean;
}) {
  const [busy, set] = useState(false),
    [error, msg] = useState("");
  return (
    <>
      <button
        disabled={busy || disabled}
        type="button"
        className={primary ? "primary" : ""}
        onClick={async () => {
          set(true);
          msg("");
          try {
            await run();
          } catch (e) {
            msg((e as Error).message);
          } finally {
            set(false);
          }
        }}
      >
        {busy ? "Working…" : children}
      </button>
      {error && (
        <p className="loss" role="alert">
          {error}
        </p>
      )}
    </>
  );
}
export function Field({
  label,
  value,
  options,
  onChange,
  type = "text",
}: {
  label: string;
  value: string;
  options?: string[];
  onChange: (s: string) => void;
  type?: string;
}) {
  return (
    <label>
      {label}
      {options ? (
        <select value={value} onChange={(e) => onChange(e.target.value)}>
          {options.map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
      ) : (
        <input
          type={type}
          value={value}
          onChange={(e) => onChange(e.target.value)}
        />
      )}
    </label>
  );
}
export function Stats({ values }: { values: [string, ReactNode][] }) {
  return (
    <div className="stats">
      {values.map(([k, v]) => (
        <section className="card" key={k}>
          <p>{k}</p>
          <strong>{v}</strong>
        </section>
      ))}
    </div>
  );
}

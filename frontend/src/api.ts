import { useState, useEffect } from "react";
export type User = {
  username: string;
  role: string;
  demo: boolean;
  theme: string;
  benchmark: string;
  csrfToken: string;
};
export type Stock = {
  symbol: string;
  ticker: string;
  name: string;
  sector: string;
  price: string;
  change: string | null;
  volume: number;
  pe_ratio: string;
  eps_growth: string;
  high_52: string;
  low_52: string;
  year: number;
  stale: boolean;
  asOf: string;
  profit: string;
  earnings: string;
  quarter: string | null;
  quarterProfit: string | null;
  quarterEps: string | null;
  dividend_yield: string | null;
  market_cap: string | null;
  revenue_growth: string | null;
};
export type Position = Stock & {
  quantity: number;
  available: number;
  average: string;
  value: string;
  unrealised: string;
  weight: number;
};
export type Portfolio = {
  cash: string;
  available: string;
  reserved: string;
  holdings: Position[];
  realised: string;
  unrealised: string;
  equity: string;
};
export type Order = {
  id: string;
  symbol: string;
  kind: string;
  side: string;
  status: string;
  limitPrice: string;
  fillPrice: string;
  quantity: number;
  reason: string;
  fees: string;
  created: string;
  reservedCash: string;
  reservedShares: number;
};
export type Fill = Order & { price: string; timestamp: string; net: string };
export type Bar = {
  session: string;
  open: string;
  high: string;
  low: string;
  close: string;
  volume: number;
  sma: string;
};
export type Market = {
  feesBps: number;
  open: boolean;
  indices: { benchmark: string; price: string }[];
};
type Envelope<T> = {
  data: T;
  meta: { asOf: string; nextCursor?: string; stale?: boolean };
};
let csrf = "";
const keys = new Map<string, string>();
export async function api<T>(
  path: string,
  method = "GET",
  data?: unknown,
): Promise<Envelope<T>> {
  const signature = JSON.stringify([path, data]);
  const headers: Record<string, string> = {};
  if (method !== "GET") {
    if (!csrf) csrf = (await api<User>("/auth/csrf")).data.csrfToken;
    if (!keys.has(signature)) keys.set(signature, crypto.randomUUID());
    headers["X-CSRF-Token"] = csrf;
    headers["Idempotency-Key"] = keys.get(signature)!;
    if (data !== undefined) headers["Content-Type"] = "application/json";
  }
  const res = await fetch("/api/v1" + path, {
    method,
    headers,
    body: JSON.stringify(data),
    signal: AbortSignal.timeout(20000),
  });
  const json = await res.json();
  if (json.data?.csrfToken) csrf = json.data.csrfToken;
  if (
    res.status === 401 &&
    !path.startsWith("/auth/login") &&
    !["/login", "/signup"].includes(location.pathname)
  )
    location.replace("/login?expired=1");
  if (!res.ok) {
    if (res.status === 403) csrf = "";
    if (res.status < 500) keys.delete(signature);
    throw Error(json.error?.message || "Please try again");
  }
  keys.delete(signature);
  return json;
}
export async function collect<T>(path: string) {
  let next: string | undefined;
  const result: T[] = [];
  do {
    const page: Envelope<T[]> = await api<T[]>(
      path +
        (path.includes("?") ? "&" : "?") +
        "limit=100" +
        (next ? "&cursor=" + next : ""),
    );
    result.push(...page.data);
    next = page.meta.nextCursor;
  } while (next);
  return result;
}
export function useData<T>(loader: () => Promise<T>, key = "") {
  const [n, setN] = useState(0);
  const [state, set] = useState<{ data?: T; error?: string }>({});
  useEffect(() => {
    let live = true;
    set({});
    loader()
      .then((data) => live && set({ data }))
      .catch((e) => live && set({ error: e.message }));
    return () => {
      live = false;
    };
  }, [key, n]);
  return { ...state, retry: () => setN((x) => x + 1) };
}
export const fmt = (v: unknown) =>
  v == null
    ? "—"
    : Number(v).toLocaleString("en-IN", {
        style: "currency",
        currency: "INR",
        maximumFractionDigits: 2,
      });
export const pct = (v: unknown) =>
  v == null
    ? "—"
    : (Number(v) * 100).toLocaleString("en-IN", {
        maximumFractionDigits: 2,
        signDisplay: "exceptZero",
      }) + "%";
export const ist = (v: string) =>
  v
    ? new Date(v).toLocaleString("en-IN", {
        timeZone: "Asia/Kolkata",
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      }) + " IST"
    : "Unavailable";
export const link = (s: string) => "/stock-details/" + encodeURIComponent(s);
export const params = new URLSearchParams(location.search);

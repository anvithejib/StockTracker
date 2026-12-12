import { expect, it, vi } from "vitest";
vi.stubGlobal("location", { search: "" });
const { fmt, pct, link, api } = await import("./api");
it("groups INR and encodes exchange symbols", () => {
  expect(fmt(1000000)).toContain("10,00,000");
  expect(link("NSE:M&M")).toBe("/stock-details/NSE%3AM%26M");
  expect(pct(null)).toBe("—");
});
it("preserves the key across network failure", async () => {
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ data: { csrfToken: "token" } }))
    .mockRejectedValueOnce(Error("offline"))
    .mockResolvedValueOnce(Response.json({ data: {} }));
  vi.stubGlobal("fetch", fetch);
  await expect(
    api("/portfolio/funds", "POST", { amount: "500" }),
  ).rejects.toThrow();
  await api("/portfolio/funds", "POST", { amount: "500" });
  expect(fetch.mock.calls[1][1].headers["Idempotency-Key"]).toEqual(
    fetch.mock.calls[2][1].headers["Idempotency-Key"],
  );
});

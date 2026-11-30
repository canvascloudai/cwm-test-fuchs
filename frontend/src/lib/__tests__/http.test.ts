import { describe, expect, it } from "vitest";
import { forwardRequestHeaders, forwardResponseHeaders, isAllowedApiPath, isSameOrigin, safeReturnTo } from "../server/http";

describe("safeReturnTo", () => {
  it.each([
    ["/o/acme/clients?x=1", "/o/acme/clients?x=1"],
    ["https://evil.example/", "/"],
    ["//evil.example/path", "/"],
    ["/\\evil.example", "/"],
    ["javascript:alert(1)", "/"],
    [null, "/"],
  ])("%s → %s", (input, expected) => expect(safeReturnTo(input)).toBe(expected));
});

describe("BFF header filtering", () => {
  it("drops cookies and credentials, forwards contract headers, sets bearer", () => {
    const h = forwardRequestHeaders(
      new Headers({ cookie: "adp_sid=secret", authorization: "Bearer attacker", "idempotency-key": "k", "if-match": '"2"', "x-forwarded-host": "evil" }),
      "server-token",
    );
    expect(h.get("cookie")).toBeNull();
    expect(h.get("x-forwarded-host")).toBeNull();
    expect(h.get("authorization")).toBe("Bearer server-token");
    expect(h.get("idempotency-key")).toBe("k");
    expect(h.get("if-match")).toBe('"2"');
  });
  it("never passes set-cookie from the API to the browser", () => {
    const h = forwardResponseHeaders(new Headers({ "set-cookie": "x=y", etag: '"3"', "transfer-encoding": "chunked" }));
    expect(h.get("set-cookie")).toBeNull();
    expect(h.get("transfer-encoding")).toBeNull();
    expect(h.get("etag")).toBe('"3"');
  });
});

describe("api path allow-list", () => {
  it.each([
    [["v1", "me"], true],
    [["v1", "organizations", "x", "clients"], true],
    [["healthz"], false],
    [["v1", "..", "admin"], false],
    [[], false],
  ])("%j → %s", (segments, ok) => expect(isAllowedApiPath(segments)).toBe(ok));
});

describe("same-origin check", () => {
  const app = "https://app.adpilot.example";
  it("accepts matching Origin", () => expect(isSameOrigin(new Request(app, { headers: { origin: app } }), app)).toBe(true));
  it("rejects foreign Origin", () => expect(isSameOrigin(new Request(app, { headers: { origin: "https://evil.example" } }), app)).toBe(false));
  it("falls back to Sec-Fetch-Site", () => expect(isSameOrigin(new Request(app, { headers: { "sec-fetch-site": "cross-site" } }), app)).toBe(false));
});

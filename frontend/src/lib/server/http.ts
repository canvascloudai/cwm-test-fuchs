/** Pure helpers for the BFF proxy and redirects (unit-tested; no server-only imports). */

const HOP_BY_HOP = new Set([
  "connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer", "transfer-encoding",
  "upgrade", "host", "content-length",
]);

/** Request headers forwarded to the API. Everything else — cookies above all — is dropped. */
const FORWARD_REQUEST = new Set(["accept", "accept-language", "content-type", "idempotency-key", "if-match", "x-request-id"]);

export function forwardRequestHeaders(incoming: Headers, accessToken: string): Headers {
  const out = new Headers();
  incoming.forEach((value, name) => {
    const n = name.toLowerCase();
    if (FORWARD_REQUEST.has(n)) out.set(n, value);
  });
  out.set("authorization", `Bearer ${accessToken}`);
  return out;
}

export function forwardResponseHeaders(incoming: Headers): Headers {
  const out = new Headers();
  incoming.forEach((value, name) => {
    const n = name.toLowerCase();
    if (!HOP_BY_HOP.has(n) && n !== "set-cookie" && n !== "www-authenticate") out.set(n, value);
  });
  return out;
}

/** Only same-site relative paths are allowed as post-login destinations (no open redirects). */
export function safeReturnTo(value: string | null | undefined): string {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.startsWith("/\\")) return "/";
  try {
    const url = new URL(value, "http://x.invalid");
    if (url.host !== "x.invalid") return "/";
    return url.pathname + url.search;
  } catch {
    return "/";
  }
}

/** API paths reachable through the BFF: versioned API only, no traversal. */
export function isAllowedApiPath(segments: string[]): boolean {
  return segments.length > 0 && segments[0] === "v1" && segments.every((s) => s !== "" && s !== "." && s !== ".." && !s.includes("\\"));
}

export function isSameOrigin(request: Request, appUrl: string): boolean {
  const expected = new URL(appUrl).origin;
  const origin = request.headers.get("origin");
  if (origin) return origin === expected;
  const site = request.headers.get("sec-fetch-site");
  return site === "same-origin";
}

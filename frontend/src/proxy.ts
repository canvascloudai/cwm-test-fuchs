import { NextResponse, type NextRequest } from "next/server";
import { buildCsp, newNonce } from "@/lib/csp";

/**
 * Runs before page rendering:
 *  1. issues a fresh CSP nonce per request (Next.js applies it to its own scripts by
 *     reading the CSP request header) and sets the CSP response header;
 *  2. forwards the requested path so an unauthenticated visit returns to it after login.
 * No auth decisions here — sessions are checked in layouts / the BFF.
 * Client-supplied values of these headers are always overwritten.
 */
function issuerOrigin(): string | undefined {
  try {
    return process.env.OIDC_ISSUER ? new URL(process.env.OIDC_ISSUER).origin : undefined;
  } catch {
    return undefined;
  }
}

export function proxy(request: NextRequest) {
  const nonce = newNonce();
  const csp = buildCsp({
    nonce,
    dev: process.env.NODE_ENV === "development",
    issuerOrigin: issuerOrigin(),
    https: (process.env.APP_URL ?? "").startsWith("https://"),
  });
  const headers = new Headers(request.headers);
  headers.set("x-adp-path", request.nextUrl.pathname + request.nextUrl.search);
  headers.set("x-nonce", nonce);
  headers.set("content-security-policy", csp);
  const response = NextResponse.next({ request: { headers } });
  response.headers.set("content-security-policy", csp);
  return response;
}

export const config = {
  matcher: [
    {
      source: "/((?!api/|auth/|_next/static|_next/image|favicon.ico).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};

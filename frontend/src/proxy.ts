import { NextResponse, type NextRequest } from "next/server";

/**
 * Forwards the requested path to server components so an unauthenticated visit
 * (e.g. an invitation link) returns to the same page after login. No auth decisions
 * here — sessions are checked in layouts / the BFF, where Redis is available.
 * Client-supplied values of this header are always overwritten.
 */
export function proxy(request: NextRequest) {
  const headers = new Headers(request.headers);
  headers.set("x-adp-path", request.nextUrl.pathname + request.nextUrl.search);
  return NextResponse.next({ request: { headers } });
}

export const config = {
  matcher: ["/((?!api/|auth/|_next/|favicon.ico).*)"],
};

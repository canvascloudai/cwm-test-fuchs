import * as oidc from "openid-client";
import { NextResponse, type NextRequest } from "next/server";
import { config } from "@/lib/server/config";
import { callbackUrl, oidcConfig } from "@/lib/server/oidc";
import { redis } from "@/lib/server/redis";
import { createSession } from "@/lib/server/session";
import { safeEqual } from "@/lib/server/crypto";

type LoginTx = { verifier: string; nonce: string; returnTo: string };

function fail(reason: string) {
  const url = new URL("/auth/error", config().APP_URL);
  url.searchParams.set("reason", reason);
  return NextResponse.redirect(url);
}

export async function GET(request: NextRequest) {
  const state = request.nextUrl.searchParams.get("state") ?? "";
  const cookieState = request.cookies.get("adp_oidc_state")?.value ?? "";
  if (!state || !cookieState || !safeEqual(state, cookieState)) return fail("state_mismatch");
  const key = `adp:oidc:${state}`;
  const raw = await redis().getdel(key); // single use
  if (!raw) return fail("login_expired");
  const tx = JSON.parse(raw) as LoginTx;

  // Rebuild the callback URL on the configured origin (never trust the Host header).
  const current = new URL(callbackUrl());
  current.search = request.nextUrl.search;
  let tokens: Awaited<ReturnType<typeof oidc.authorizationCodeGrant>>;
  try {
    tokens = await oidc.authorizationCodeGrant(await oidcConfig(), current, {
      pkceCodeVerifier: tx.verifier,
      expectedState: state,
      expectedNonce: tx.nonce,
      idTokenExpected: true,
    });
  } catch (err) {
    // Log the OAuth error code only — never tokens, codes or verifiers.
    const e = err as { name?: string; code?: string; error?: string; error_description?: string; message?: string };
    console.error(JSON.stringify({ event: "oidc.token_exchange_failed", name: e.name, code: e.code, error: e.error, description: e.error_description ?? e.message }));
    return fail("token_exchange_failed");
  }
  const claims = tokens.claims();
  if (!claims) return fail("no_id_token");
  await createSession({
    sub: claims.sub,
    name: String(claims.name ?? claims.preferred_username ?? ""),
    email: String(claims.email ?? ""),
    accessToken: tokens.access_token,
    accessTokenExpiresAt: Math.floor(Date.now() / 1000) + (tokens.expires_in ?? 300),
    refreshToken: tokens.refresh_token,
    idToken: tokens.id_token,
  });
  const response = NextResponse.redirect(new URL(tx.returnTo, config().APP_URL));
  response.cookies.delete({ name: "adp_oidc_state", path: "/auth" });
  return response;
}

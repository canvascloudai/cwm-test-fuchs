import * as oidc from "openid-client";
import { NextResponse, type NextRequest } from "next/server";
import { config } from "@/lib/server/config";
import { callbackUrl, oidcConfig } from "@/lib/server/oidc";
import { redis } from "@/lib/server/redis";
import { safeReturnTo } from "@/lib/server/http";

export async function GET(request: NextRequest) {
  const verifier = oidc.randomPKCECodeVerifier();
  const state = oidc.randomState();
  const nonce = oidc.randomNonce();
  const returnTo = safeReturnTo(request.nextUrl.searchParams.get("returnTo"));
  await redis().set(`adp:oidc:${state}`, JSON.stringify({ verifier, nonce, returnTo }), "EX", 600);
  const url = oidc.buildAuthorizationUrl(await oidcConfig(), {
    redirect_uri: callbackUrl(),
    scope: config().OIDC_SCOPES,
    code_challenge: await oidc.calculatePKCECodeChallenge(verifier),
    code_challenge_method: "S256",
    state,
    nonce,
  });
  const response = NextResponse.redirect(url);
  // Binds the login transaction to this browser (login CSRF protection).
  response.cookies.set("adp_oidc_state", state, {
    httpOnly: true, secure: config().secureCookies, sameSite: "lax", path: "/auth", maxAge: 600,
  });
  return response;
}

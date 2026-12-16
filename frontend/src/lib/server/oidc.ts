import "server-only";
import * as oidc from "openid-client";
import { config } from "./config";
import { save, type SessionData } from "./session";

let cachedConfig: Promise<oidc.Configuration> | undefined;

export function oidcConfig(): Promise<oidc.Configuration> {
  if (!cachedConfig) {
    const c = config();
    const issuer = new URL(c.OIDC_ISSUER);
    // Plain-HTTP issuers are only tolerated on loopback (local Keycloak); never for a real IdP.
    const insecure = issuer.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(issuer.hostname);
    cachedConfig = oidc
      .discovery(issuer, c.OIDC_CLIENT_ID, c.OIDC_CLIENT_SECRET, undefined, insecure ? { execute: [oidc.allowInsecureRequests] } : undefined)
      .catch((err: unknown) => {
        cachedConfig = undefined;
        throw err;
      });
  }
  return cachedConfig;
}

export const callbackUrl = () => new URL("/auth/callback", config().APP_URL).toString();

/** Refresh the access token if it expires within `skewSeconds`. Returns false if the session is no longer usable. */
export async function ensureFreshToken(sid: string, session: SessionData, skewSeconds = 60): Promise<boolean> {
  const nowS = Math.floor(Date.now() / 1000);
  if (session.accessTokenExpiresAt - skewSeconds > nowS) return true;
  if (!session.refreshToken) return false;
  try {
    const tokens = await oidc.refreshTokenGrant(await oidcConfig(), session.refreshToken);
    session.accessToken = tokens.access_token;
    session.accessTokenExpiresAt = nowS + (tokens.expires_in ?? 300);
    if (tokens.refresh_token) session.refreshToken = tokens.refresh_token; // rotation
    if (tokens.id_token) session.idToken = tokens.id_token;
    await save(sid, session);
    return true;
  } catch {
    return false;
  }
}

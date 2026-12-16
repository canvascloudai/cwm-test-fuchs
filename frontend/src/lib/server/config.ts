import "server-only";
import { z } from "zod";

const schema = z.object({
  APP_URL: z.url().default("http://localhost:3000"),
  API_URL: z.url().default("http://localhost:8000"),
  REDIS_URL: z.string().default("redis://localhost:6379/1"),
  OIDC_ISSUER: z.url().default("http://localhost:8080/realms/adpilot"),
  OIDC_CLIENT_ID: z.string().default("adpilot-web"),
  OIDC_CLIENT_SECRET: z.string().min(1),
  // Refresh tokens are bound to the IdP session (no offline_access): they die with the SSO session.
  OIDC_SCOPES: z.string().default("openid profile email"),
  // 32 random bytes, base64. Encrypts tokens stored in the session store.
  SESSION_ENCRYPTION_KEY: z.string().refine((v) => Buffer.from(v, "base64").length === 32, "must be 32 bytes, base64"),
  SESSION_IDLE_SECONDS: z.coerce.number().int().positive().default(8 * 3600),
  SESSION_ABSOLUTE_SECONDS: z.coerce.number().int().positive().default(7 * 24 * 3600),
  NODE_ENV: z.enum(["development", "test", "production"]).default("development"),
});

export type ServerConfig = z.infer<typeof schema> & { secureCookies: boolean; sessionCookie: string };

let cached: ServerConfig | undefined;

export function config(): ServerConfig {
  if (!cached) {
    const parsed = schema.parse(process.env);
    const secureCookies = parsed.APP_URL.startsWith("https://");
    const loopback = ["localhost", "127.0.0.1", "[::1]"].includes(new URL(parsed.APP_URL).hostname);
    if (parsed.NODE_ENV === "production" && !secureCookies && !loopback) {
      throw new Error("APP_URL must be https in production (http is allowed only for loopback test builds)");
    }
    cached = { ...parsed, secureCookies, sessionCookie: secureCookies ? "__Host-adp_sid" : "adp_sid" };
  }
  return cached;
}

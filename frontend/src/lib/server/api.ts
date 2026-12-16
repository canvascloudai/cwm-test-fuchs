import "server-only";
import { redirect } from "next/navigation";
import { config } from "./config";
import { ensureFreshToken } from "./oidc";
import { getSession } from "./session";

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
  }
}

/** Server-component data access: session token attached server-side; 401 → login. */
export async function apiGet<T>(path: string, returnTo = "/"): Promise<T> {
  const current = await getSession();
  if (!current || !(await ensureFreshToken(current.sid, current.session))) {
    redirect(`/auth/login?returnTo=${encodeURIComponent(returnTo)}`);
  }
  const response = await fetch(new URL(path, config().API_URL), {
    headers: { authorization: `Bearer ${current.session.accessToken}`, accept: "application/json" },
    cache: "no-store",
  });
  if (response.status === 401) redirect(`/auth/login?returnTo=${encodeURIComponent(returnTo)}`);
  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as { code?: string; detail?: string };
    throw new ApiError(response.status, body.code ?? "error", body.detail ?? response.statusText);
  }
  return (await response.json()) as T;
}

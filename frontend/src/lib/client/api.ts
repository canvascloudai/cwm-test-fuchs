"use client";

/** Browser → BFF (/api/...) client: CSRF header, idempotency keys, problem+json errors. */
export type Problem = { status: number; code: string; detail: string; errors?: { field: string; message: string }[] };

export class ApiProblem extends Error {
  constructor(public problem: Problem) {
    super(problem.detail);
  }
}

let csrfToken = "";
export function setCsrfToken(token: string) {
  csrfToken = token;
}

export function newIdempotencyKey(): string {
  return crypto.randomUUID().replaceAll("-", "");
}

export async function api<T>(
  path: string,
  init: { method?: string; body?: unknown; idempotencyKey?: string; ifMatch?: string } = {},
): Promise<T> {
  const headers: Record<string, string> = { accept: "application/json" };
  const method = init.method ?? "GET";
  if (method !== "GET") headers["x-adp-csrf"] = csrfToken;
  if (init.body !== undefined) headers["content-type"] = "application/json";
  if (init.idempotencyKey) headers["idempotency-key"] = init.idempotencyKey;
  if (init.ifMatch) headers["if-match"] = init.ifMatch;
  const response = await fetch(`/api${path}`, {
    method,
    headers,
    body: init.body === undefined ? undefined : JSON.stringify(init.body),
    credentials: "same-origin",
  });
  if (response.status === 401) {
    // Full navigation on purpose: /auth/login is a route handler that starts the OIDC redirect.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign(`/auth/login?returnTo=${encodeURIComponent(window.location.pathname)}`);
    throw new ApiProblem({ status: 401, code: "unauthenticated", detail: "Session expired" });
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as Partial<Problem>;
    throw new ApiProblem({ status: response.status, code: body.code ?? "error", detail: body.detail ?? response.statusText, errors: body.errors });
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

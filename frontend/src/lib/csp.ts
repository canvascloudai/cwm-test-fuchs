/**
 * Nonce-based Content Security Policy (SECURITY_ARCHITECTURE.md §7).
 * Pure function so it can be unit-tested; applied per request in `src/proxy.ts`.
 */
export type CspOptions = {
  nonce: string;
  dev: boolean;
  /** Origin of the OIDC issuer: logout POSTs redirect there, and browsers apply form-action to redirects. */
  issuerOrigin?: string;
  https: boolean;
};

export function buildCsp({ nonce, dev, issuerOrigin, https }: CspOptions): string {
  const directives: Record<string, string[]> = {
    "default-src": ["'self'"],
    // 'strict-dynamic': scripts loaded by nonce'd scripts are trusted; host allow-lists are ignored.
    "script-src": ["'self'", `'nonce-${nonce}'`, "'strict-dynamic'", ...(dev ? ["'unsafe-eval'"] : [])],
    "style-src": ["'self'", `'nonce-${nonce}'`],
    "img-src": ["'self'", "blob:", "data:"],
    "font-src": ["'self'"],
    "connect-src": ["'self'", ...(dev ? ["ws:"] : [])],
    "object-src": ["'none'"],
    "base-uri": ["'none'"],
    "form-action": ["'self'", ...(issuerOrigin ? [issuerOrigin] : [])],
    "frame-ancestors": ["'none'"],
    "frame-src": ["'none'"],
    "worker-src": ["'self'"],
    "manifest-src": ["'self'"],
  };
  const parts = Object.entries(directives).map(([k, v]) => `${k} ${v.join(" ")}`);
  if (https) parts.push("upgrade-insecure-requests");
  return parts.join("; ");
}

export function newNonce(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return btoa(String.fromCharCode(...bytes));
}

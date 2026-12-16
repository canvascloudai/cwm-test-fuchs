import { describe, expect, it } from "vitest";
import { buildCsp, newNonce } from "../csp";

describe("content security policy", () => {
  it("uses a per-request nonce and no unsafe script sources in production", () => {
    const csp = buildCsp({ nonce: "abc", dev: false, issuerOrigin: "https://auth.example", https: true });
    expect(csp).toContain("script-src 'self' 'nonce-abc' 'strict-dynamic'");
    expect(csp).not.toContain("unsafe-eval");
    expect(csp).not.toMatch(/script-src[^;]*unsafe-inline/);
    expect(csp).toContain("frame-ancestors 'none'");
    expect(csp).toContain("object-src 'none'");
    expect(csp).toContain("form-action 'self' https://auth.example");
    expect(csp).toContain("upgrade-insecure-requests");
  });
  it("only relaxes for development", () => {
    const csp = buildCsp({ nonce: "n", dev: true, https: false });
    expect(csp).toContain("'unsafe-eval'");
    expect(csp).not.toContain("upgrade-insecure-requests");
  });
  it("generates unpredictable nonces", () => {
    const a = newNonce();
    expect(a).not.toBe(newNonce());
    expect(atob(a)).toHaveLength(16);
  });
});

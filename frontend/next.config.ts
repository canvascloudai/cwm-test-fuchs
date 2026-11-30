import type { NextConfig } from "next";

// Cache Components / partial prefetching are intentionally OFF: every page is
// per-user and tenant-scoped, so there is nothing safe to cache in a shared
// shell, and caching tenant data is exactly what MULTI_TENANCY.md forbids.
const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
  // Baseline for every response (incl. /api and /auth handlers). Pages additionally get the
  // full nonce-based policy from src/proxy.ts; browsers enforce the intersection.
  { key: "Content-Security-Policy", value: "frame-ancestors 'none'; object-src 'none'; base-uri 'none'" },
];

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  serverExternalPackages: ["ioredis"],
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
  turbopack: {
    rules: {
      "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" },
    },
  },
};

export default nextConfig;

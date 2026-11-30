# ADR-0014: Next.js App Router, BFF, TanStack Query, generated OpenAPI client

* **Status**: Accepted
* **Date**: 2026-11-30

## Context
Complex authenticated B2B app; needs secure sessions, SSR for fast first paint, rich client interactivity (builder, analytics), strict typing against the backend.

## Decision
Next.js (App Router) with TypeScript strict, Tailwind + shadcn/ui; Next.js server as BFF (OIDC, sessions, API proxy); TanStack Query for server state; React Hook Form + Zod; generated client/types from OpenAPI; deployed as a standalone container in the same region.

## Alternatives considered
* Vite SPA + API tokens in browser: simpler, but token exposure and no BFF.
* Remix/React Router framework: comparable; Next.js requested and has larger ecosystem.
* Vercel hosting: excellent DX, but splits hosting/data-residency boundary; possible later.

## Addendum (M0, 2026-11-30)
* Next.js 16.4: **Cache Components and partial prefetching are disabled** — every page is per-user and tenant-scoped, so there is no safe shared shell, and caching tenant data is what MULTI_TENANCY.md forbids.
* Next.js 16 renamed `middleware` to `proxy`; `src/proxy.ts` only forwards the requested path (post-login return). Session checks stay in layouts/BFF route handlers where Redis is available.
* Refresh tokens are requested without `offline_access`, so they die with the IdP session (aligns with the 8 h idle BFF session).
* A nonce-based script CSP is deferred to M1 (static security headers are set).

## Consequences
* + Secure session model; typed end-to-end.
* − Next.js major-version churn; keep business logic out of Next.js to limit blast radius.

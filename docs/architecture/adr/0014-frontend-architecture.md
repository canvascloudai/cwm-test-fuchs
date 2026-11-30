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

## Consequences
* + Secure session model; typed end-to-end.
* − Next.js major-version churn; keep business logic out of Next.js to limit blast radius.

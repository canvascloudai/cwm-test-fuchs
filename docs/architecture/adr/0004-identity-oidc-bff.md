# ADR-0004: External OIDC IdP, Next.js BFF sessions, authorization owned by ADPILOT

* **Status**: Accepted — Keycloak confirmed for M1 (Q-01, 2026-11-30); production IdP hosting decided before commercial launch
* **Date**: 2026-11-30

## Context
Need secure login, MFA, enterprise SSO later; tenant memberships and fine-grained permissions are core domain data; browser token storage is an XSS risk.

## Decision
* Authentication delegated to an OIDC provider (Authorization Code + PKCE). Keycloak runs in local/CI; production uses a managed IdP with EU residency (vendor TBD).
* Next.js acts as BFF: confidential OIDC client, server-side session in Redis, HttpOnly cookie, proxies API calls with bearer tokens.
* ADPILOT stores users (linked by issuer+subject), memberships, roles and permissions; IdP claims are used for identity only, never for org/role authorization.

## Alternatives considered
* **Self-hosted Keycloak in production**: free, powerful, EU-hostable; but HA, upgrades, security patching, DB management fall on a small team.
* **Managed IdP holding orgs/roles (e.g., IdP "organizations" features)**: faster start but couples authorization to vendor model and duplicates domain data.
* **Build own auth**: rejected (security risk, MFA/passkeys/SSO effort).
* **SPA with tokens in browser**: rejected (XSS token theft).

## Addendum — Q-01 decision for M1 (2026-11-30)
* **Keycloak and the standard OIDC integration are kept for M1.** The authentication architecture is not
  changed during M1: server-side BFF sessions in Redis, HttpOnly cookie, CSRF token + Origin checks,
  refresh tokens bound to the IdP session (no `offline_access`), JWT validation in the API.
* Staging runs Keycloak 26.8.2 on ECS Fargate with its own database on the staging RDS instance
  (`infra/docker/keycloak.Dockerfile`). The realm is imported from a template whose URLs and client
  secret come from environment variables (verified locally); **no users or secrets are baked into images**.
  The admin console and master realm are blocked at the ALB unless explicitly allow-listed.
* Production IdP hosting (self-hosted Keycloak HA vs managed OIDC provider) remains open and must be
  decided before commercial launch; the API and BFF depend only on standard OIDC, so either is a
  configuration change.

## Consequences
* + Vendor-swappable (standard OIDC); strong session security.
* − BFF adds a hop and Redis session dependency.
* − Dev/prod IdP differences → claims normalisation adapter and contract tests.

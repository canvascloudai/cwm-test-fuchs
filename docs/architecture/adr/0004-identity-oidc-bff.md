# ADR-0004: External OIDC IdP, Next.js BFF sessions, authorization owned by ADPILOT

* **Status**: Accepted (production IdP vendor pending, Q-01)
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

## Consequences
* + Vendor-swappable (standard OIDC); strong session security.
* − BFF adds a hop and Redis session dependency.
* − Dev/prod IdP differences → claims normalisation adapter and contract tests.

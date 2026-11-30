# ADR-0019: Database role model without BYPASSRLS (Amazon RDS compatible)

* **Status**: Accepted
* **Date**: 2026-11-30

## Context
ADR-0003 introduced a platform-operations role with `BYPASSRLS` to own the few `SECURITY DEFINER`
functions that must see across tenants (resolve a login to a user, list a user's organizations, look up
an invitation by token hash) and to run audited platform jobs. Amazon RDS for PostgreSQL does not give
customers a real superuser: the master user is a member of `rds_superuser` without `BYPASSRLS`
([AWS: Understanding the rds_superuser role](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Appendix.PostgreSQL.CommonDBATasks.Roles.rds_superuser.html)),
so it cannot create a role with `BYPASSRLS`, nor run `ALTER ROLE … NOSUPERUSER`. The original bootstrap
would have failed on RDS.

## Decision
* No ADPILOT role has `SUPERUSER` or `BYPASSRLS` in any environment.
* `adpilot_platform_ops` gets full access through an explicit permissive policy
  `platform_ops_all … TO adpilot_platform_ops USING (true) WITH CHECK (true)` on **every** RLS table
  (baseline migration 0001; amended before any deployment existed).
* `bootstrap.sql` only uses privileges a `CREATEROLE`/`CREATEDB` admin has; attribute checks are
  assertions instead of `ALTER ROLE`.
* Guarded by tests: the integration fixture always runs the bootstrap as a non-superuser admin
  (also verified against a brand-new cluster); schema lint asserts no role has `SUPERUSER`/`BYPASSRLS`
  and every RLS table has the `platform_ops_all` policy.

## Alternatives considered
* Keep `BYPASSRLS` locally and something else on RDS: two security models, untested path in production.
* Aurora/RDS "rds_superuser" tricks: not available for `BYPASSRLS`.
* Disable `FORCE ROW LEVEL SECURITY` for an owner role: weakens isolation for the migrator/owner.

## Consequences
* + Identical, tested security model locally, in CI and on RDS.
* + Platform access is explicit per table and visible in `pg_policies`.
* − Every new RLS table needs the policy (enforced by the lint test, so it cannot be forgotten silently).
* − The migrator is a member of the ops role (needed to transfer function ownership), so it also passes
  `platform_ops_all`; acceptable because the migrator already owns all objects and runs only migrations.

-- ADPILOT database bootstrap — run once per cluster.
--
-- Works as a TRUE superuser (local Docker) and as a non-superuser admin with only
-- CREATEROLE + CREATEDB, which is what the Amazon RDS master user is (member of
-- rds_superuser; no SUPERUSER, no BYPASSRLS). The test suite always runs it as such
-- a restricted admin, so RDS compatibility is checked on every CI run.
--
-- Usage: psql -v migrator_password=... -v app_password=... -v ops_password=... -v dbname=adpilot -f bootstrap.sql
-- Roles (DATABASE_ARCHITECTURE.md §8, MULTI_TENANCY.md §3):
--   adpilot_migrator     owns the schema; runs Alembic only
--   adpilot_app          runtime role (api, worker); always subject to RLS
--   adpilot_platform_ops cross-tenant platform work and SECURITY DEFINER owners. Has NO
--                        BYPASSRLS (unavailable on RDS); its access comes from an explicit
--                        `platform_ops_all` RLS policy on every table (migration 0001).
\set ON_ERROR_STOP on

SELECT format('CREATE ROLE adpilot_migrator LOGIN NOCREATEDB NOCREATEROLE PASSWORD %L', :'migrator_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'adpilot_migrator') \gexec
SELECT format('CREATE ROLE adpilot_app LOGIN NOCREATEDB NOCREATEROLE PASSWORD %L', :'app_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'adpilot_app') \gexec
SELECT format('CREATE ROLE adpilot_platform_ops LOGIN NOCREATEDB NOCREATEROLE PASSWORD %L', :'ops_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'adpilot_platform_ops') \gexec

-- Assert instead of ALTER: changing SUPERUSER/BYPASSRLS needs privileges an RDS admin
-- does not have, and the roles above are created without them anyway.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles
               WHERE rolname IN ('adpilot_app', 'adpilot_platform_ops', 'adpilot_migrator')
                 AND (rolsuper OR rolbypassrls OR rolcreaterole)) THEN
        RAISE EXCEPTION 'ADPILOT roles must not have SUPERUSER, BYPASSRLS or CREATEROLE';
    END IF;
END $$;

-- The admin needs to act as the migrator to create a database owned by it (PG16+ rule).
-- Superusers already can; GRANT is idempotent.
SELECT 'GRANT adpilot_migrator TO ' || quote_ident(current_user)
WHERE NOT (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) \gexec

SELECT format('CREATE DATABASE %I OWNER adpilot_migrator', :'dbname')
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'dbname') \gexec

\connect :dbname
SET ROLE adpilot_migrator;   -- the migrator owns the database, so it owns the public schema
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO adpilot_migrator;
GRANT USAGE ON SCHEMA public TO adpilot_app, adpilot_platform_ops;
CREATE EXTENSION IF NOT EXISTS citext;   -- trusted extension: database owner may create it
RESET ROLE;

-- The migrator hands SECURITY DEFINER functions over to the ops role (needs membership).
GRANT adpilot_platform_ops TO adpilot_migrator;

-- ADPILOT database bootstrap (run once per cluster by a superuser / RDS master user).
-- Usage: psql -v migrator_password=... -v app_password=... -v ops_password=... -v dbname=adpilot -f bootstrap.sql
-- Creates the three runtime roles described in DATABASE_ARCHITECTURE.md §8 and the database.
\set ON_ERROR_STOP on

SELECT format('CREATE ROLE adpilot_migrator LOGIN PASSWORD %L', :'migrator_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'adpilot_migrator') \gexec
SELECT format('CREATE ROLE adpilot_app LOGIN NOBYPASSRLS PASSWORD %L', :'app_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'adpilot_app') \gexec
SELECT format('CREATE ROLE adpilot_platform_ops LOGIN BYPASSRLS PASSWORD %L', :'ops_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'adpilot_platform_ops') \gexec

-- Defensive: runtime roles must never own objects or bypass RLS (except platform ops).
ALTER ROLE adpilot_app NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
ALTER ROLE adpilot_platform_ops NOSUPERUSER NOCREATEDB NOCREATEROLE;
ALTER ROLE adpilot_migrator NOSUPERUSER NOCREATEROLE;

SELECT format('CREATE DATABASE %I OWNER adpilot_migrator', :'dbname')
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'dbname') \gexec

\connect :dbname
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO adpilot_migrator;
GRANT USAGE ON SCHEMA public TO adpilot_app, adpilot_platform_ops;
CREATE EXTENSION IF NOT EXISTS citext;

-- SECURITY DEFINER functions that must see across tenants (e.g. resolving a login
-- to a user, listing a user's organizations) are owned by the BYPASSRLS ops role.
-- The migrator needs membership to hand ownership over.
GRANT adpilot_platform_ops TO adpilot_migrator;

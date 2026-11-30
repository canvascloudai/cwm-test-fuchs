-- Run after bootstrap.sql by the same (RDS master / restricted) admin, on every deploy that
-- rotates secrets. Idempotent:
--   * sets the ADPILOT role passwords to the current Secrets Manager values (rotation);
--   * creates the Keycloak role + database (Keycloak retained for M1, ADR-0004 addendum).
-- Usage: psql -v migrator_password=.. -v app_password=.. -v ops_password=.. -v kc_password=.. -d postgres -f this.sql
\set ON_ERROR_STOP on

SELECT format('ALTER ROLE adpilot_migrator PASSWORD %L', :'migrator_password') \gexec
SELECT format('ALTER ROLE adpilot_app PASSWORD %L', :'app_password') \gexec
SELECT format('ALTER ROLE adpilot_platform_ops PASSWORD %L', :'ops_password') \gexec

SELECT format('CREATE ROLE keycloak LOGIN NOCREATEDB NOCREATEROLE PASSWORD %L', :'kc_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'keycloak') \gexec
SELECT format('ALTER ROLE keycloak PASSWORD %L', :'kc_password') \gexec

SELECT 'GRANT keycloak TO ' || quote_ident(current_user)
WHERE NOT (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) \gexec
SELECT 'CREATE DATABASE keycloak OWNER keycloak'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'keycloak') \gexec

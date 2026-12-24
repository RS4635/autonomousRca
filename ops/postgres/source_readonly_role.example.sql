-- Apply as a source database administrator. Replace the database, schema, and
-- table names with the smallest set needed by the approved read-only queries.
CREATE ROLE rca_source_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
GRANT CONNECT ON DATABASE source_observability TO rca_source_reader;
GRANT USAGE ON SCHEMA observability TO rca_source_reader;
GRANT SELECT ON TABLE observability.service_events TO rca_source_reader;
ALTER ROLE rca_source_reader SET default_transaction_read_only = on;
ALTER ROLE rca_source_reader SET statement_timeout = '5s';
ALTER ROLE rca_source_reader SET lock_timeout = '1s';

-- Set the login secret through the database's secret-management process, not
-- in this file; for interactive psql administration use: \password rca_source_reader

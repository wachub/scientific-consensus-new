#!/bin/bash
# Invoked once by the official Postgres image, on a fresh volume.
set -euo pipefail
: "${SCP_DB_PASSWORD:?A runtime database password is required}"
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=1 \
  --file /docker-entrypoint-initdb.d/schema/001_schema.sql
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=1 \
  --set app_password="$SCP_DB_PASSWORD" <<'SQL'
CREATE ROLE scp_api LOGIN PASSWORD :'app_password'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA scp TO scp_api;
GRANT SELECT ON scp.schema_version TO scp_api;
GRANT SELECT, INSERT ON scp.agents, scp.revocations, scp.events TO scp_api;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA scp TO scp_api;
SQL

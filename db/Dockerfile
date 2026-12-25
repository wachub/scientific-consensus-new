FROM postgres:16-bookworm
COPY --chmod=755 init.sh /docker-entrypoint-initdb.d/10-init.sh
COPY 001_schema.sql /docker-entrypoint-initdb.d/schema/001_schema.sql

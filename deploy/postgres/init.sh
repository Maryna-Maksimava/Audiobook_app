#!/bin/sh
# First start of an empty data dir only. Roles + schemas (DB.md §1); tables come from migrations.
set -eu
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<SQL
create role migrator login password '${MIGRATOR_PASSWORD}';
grant create on database "$POSTGRES_DB" to migrator;
SQL
for s in auth library pipeline; do
  eval "pw=\${$(echo "$s" | tr a-z A-Z)_APP_PASSWORD}"
  psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<SQL
create role ${s}_app login password '${pw}';
create schema ${s} authorization migrator;
grant usage on schema ${s} to ${s}_app;
alter role ${s}_app set search_path to ${s};
alter default privileges for role migrator in schema ${s}
    grant select, insert, update, delete on tables to ${s}_app;
alter default privileges for role migrator in schema ${s}
    grant usage, select on sequences to ${s}_app;
SQL
done

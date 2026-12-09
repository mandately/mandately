#!/usr/bin/env bash
# Runs once, when the postgres volume is empty (the official image's /docker-entrypoint-initdb.d): one database per
# service, each owned by its own role, so Hatchet and Mandately never share a login. Then Grafana's login, which may
# connect to the mandately database and nothing more: `mand dashboards` grants it SELECT on the two tables it writes.
set -euo pipefail

for pair in "hatchet:${HATCHET_DB_PASSWORD:?}" "mandately:${MANDATELY_DB_PASSWORD:?}"; do
  name=${pair%%:*}
  password=${pair#*:}
  psql -v ON_ERROR_STOP=1 -v name="$name" -v password="$password" --username postgres --dbname postgres <<'SQL'
CREATE ROLE :"name" LOGIN PASSWORD :'password';
CREATE DATABASE :"name" OWNER :"name";
REVOKE ALL ON DATABASE :"name" FROM PUBLIC;
SQL
done

psql -v ON_ERROR_STOP=1 -v password="${GRAFANA_DB_PASSWORD:?}" --username postgres --dbname postgres <<'SQL'
CREATE ROLE grafana LOGIN PASSWORD :'password';
GRANT CONNECT ON DATABASE mandately TO grafana;
SQL

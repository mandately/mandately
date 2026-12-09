#!/usr/bin/env bash
# Rehearse a recovery on this server, on a separate copy of the stack: bring it up, seed it, back it up, delete it
# with its volumes, bring it back from the backup and compare what it holds with what it held.
#
#   rehearse.sh [--keep]     --keep leaves the rehearsal's copy and backup in place for a look; run
#                            `COMPOSE_PROJECT_NAME=mandately-rehearsal docker compose down -v` afterwards
#
# It never touches your stack: the copy is the compose project mandately-rehearsal, with its own volumes, its own
# passwords, its own port for every port the stack publishes (Postgres on 127.0.0.1:15432, its dashboard on
# 127.0.0.1:18888, Grafana on 127.0.0.1:13000), a throwaway gpg key and its own backup folder. Upload is off. The mandately, page and dashboards services join only when MANDATELY_RULES_REPO is set, since they
# need your rules; the ledger is seeded either way. Grafana is checked twice: healthy, its data source answering and its
# 6 dashboards loaded, when the copy first comes up and again after the restore. Needs Docker with compose, curl, gpg
# and openssl. Exit status 0 means the copy came back as it was.
set -euo pipefail
# shellcheck source=lib.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

keep=""
case "${1:-}" in
  --keep) keep=1 ;;
  "") ;;
  *) die "Unknown option ${1}. Run rehearse.sh, or rehearse.sh --keep." ;;
esac

export COMPOSE_PROJECT_NAME=mandately-rehearsal
if [ -n "$(docker ps -aq --filter "label=com.docker.compose.project=$COMPOSE_PROJECT_NAME")" ] \
  || [ -n "$(docker volume ls -q --filter "label=com.docker.compose.project=$COMPOSE_PROJECT_NAME")" ]; then
  die "A rehearsal copy is still there. Remove it first: COMPOSE_PROJECT_NAME=$COMPOSE_PROJECT_NAME docker compose down -v"
fi

umask 077
scratch=$(mktemp -d)
export GNUPGHOME="$scratch/gnupg"
mkdir -m 700 "$GNUPGHOME"
cleanup() {
  if [ -z "$keep" ]; then
    dc down -v --remove-orphans >/dev/null 2>&1 || true
    rm -rf "$scratch"
  else
    say "Kept: the copy $COMPOSE_PROJECT_NAME and the backup folder $scratch."
  fi
}
trap cleanup EXIT

# The copy's own settings; load_env keeps these over anything in .env.
export POSTGRES_PASSWORD HATCHET_DB_PASSWORD MANDATELY_DB_PASSWORD GRAFANA_DB_PASSWORD GRAFANA_ADMIN_PASSWORD
POSTGRES_PASSWORD=$(openssl rand -hex 24)
HATCHET_DB_PASSWORD=$(openssl rand -hex 24)
MANDATELY_DB_PASSWORD=$(openssl rand -hex 24)
GRAFANA_DB_PASSWORD=$(openssl rand -hex 24)
GRAFANA_ADMIN_PASSWORD=$(openssl rand -hex 24)
# Every port compose.yml publishes gets its own here, or the copy takes the live stack's from .env and cannot start
# beside it (tests/test_deploy.py holds the list).
export POSTGRES_PORT=15432 MANDATELY_PORT=18780
export GRAFANA_PORT=13000 GRAFANA_URL=http://localhost:13000 GRAFANA_ADMIN_USER=admin
export HATCHET_PORT=18888 HATCHET_URL=http://localhost:18888 HATCHET_ADMIN_EMAIL=rehearsal@example.com
export HATCHET_GRPC_PORT=17077
HATCHET_ADMIN_PASSWORD="Rehearsal$(openssl rand -hex 12)"
export HATCHET_ADMIN_PASSWORD
export BACKUP_DIR="$scratch/backups" BACKUP_KEEP=7 BACKUP_S3_URI=""
gpg --batch --quiet --pinentry-mode loopback --passphrase '' --quick-gen-key "Mandately rehearsal <rehearsal@localhost>" default default 1d
BACKUP_GPG_FINGERPRINT=$(gpg --batch --with-colons --list-keys | awk -F: '/^fpr/ {print $10; exit}')
BACKUP_GPG_KEY="$scratch/rehearsal.asc"
gpg --batch --armor --export "$BACKUP_GPG_FINGERPRINT" >"$BACKUP_GPG_KEY"
export BACKUP_GPG_KEY BACKUP_GPG_FINGERPRINT
load_env "$DEPLOY_DIR/.env"

services=(postgres hatchet grafana)
[ -z "${MANDATELY_RULES_REPO:-}" ] || services+=(mandately page dashboards)

# grafana_check: Grafana answers healthy, its data source reaches the mandately database, and the 6 dashboards built
# by grafana/build.py are loaded, each by its uid.
grafana_check() {
  local api="http://127.0.0.1:${GRAFANA_PORT}/api" uid
  curl -fsS "$api/health" >/dev/null || die "Grafana does not answer on 127.0.0.1:${GRAFANA_PORT}."
  curl -fsS -u "admin:${GRAFANA_ADMIN_PASSWORD}" "$api/datasources/uid/mandately/health" >/dev/null \
    || die "Grafana's data source cannot read the mandately database."
  for uid in mandately-headline mandately-flow mandately-delivery mandately-rules mandately-quality mandately-health; do
    curl -fsS -u "admin:${GRAFANA_ADMIN_PASSWORD}" "$api/dashboards/uid/$uid" >/dev/null \
      || die "Grafana has not loaded the dashboard $uid."
  done
  say "Grafana is healthy, reads the mandately database and has its 6 dashboards."
}

say "1/6 Bringing up the copy: ${services[*]}."
dc build mandately page
dc up -d --wait "${services[@]}"
grafana_check

say "2/6 Seeding the mandately database and the ledger."
psql_q mandately "SET ROLE mandately; CREATE TABLE rehearsal_seed (id int PRIMARY KEY, note text);
  INSERT INTO rehearsal_seed SELECT g, md5(g::text) FROM generate_series(1, 500) g" >/dev/null
dc run --rm --no-deps -T --entrypoint python3 mandately - <<'PY'
import os
from datetime import datetime, timedelta, timezone
from mandately.adapters.postgres import PostgresLedger
from mandately.core.ledger import Row, Transition

led = PostgresLedger(os.environ["MANDATELY_LEDGER_URL"])      # the ledger in the mandately database, as compose sets it
t0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
for i in range(40):
    rid = f"board:REH-{i % 8}"
    led.put(Row(id=rid, kind="request", state="in_progress", opened=t0, updated=t0 + timedelta(minutes=i)))
    led.record(Transition(row_id=rid, at=t0 + timedelta(minutes=i), to_state=f"step-{i}", actor="rehearsal",
                          actor_type="person", event=f"rehearsal-{i}", reason="seeded by rehearse.sh"))
PY

say "3/6 Recording what the copy holds, with its writers stopped."
dc stop dashboards grafana hatchet page mandately >/dev/null 2>&1 || true
dc up -d --wait postgres
counts() {
  local db
  for db in "${DATABASES[@]}"; do
    dc exec -T postgres psql -U postgres -d "$db" -v ON_ERROR_STOP=1 -At <<'SQL' | sed "s/^/$db./"
SELECT format('SELECT %L, count(*) FROM %I.%I', schemaname || '.' || tablename, schemaname, tablename)
FROM pg_tables WHERE schemaname NOT IN ('pg_catalog', 'information_schema') ORDER BY 1 \gexec
SQL
  done | sort
}
counts >"$scratch/before.txt"
state_tool summary /state >"$scratch/state-before.json"
[ -s "$scratch/before.txt" ] || die "The copy holds no tables to compare; the seed did not land."

say "4/6 Backing up."
"$DEPLOY_DIR/backup.sh"
backup=$(find "$BACKUP_DIR" -maxdepth 1 -name 'mandately-*.tar.gpg' | sort | tail -1)
[ -n "$backup" ] || die "backup.sh wrote no encrypted backup."

say "5/6 Deleting the copy with its volumes, then restoring it from $(basename "$backup")."
dc down -v
"$DEPLOY_DIR/restore.sh" "$backup"

say "6/6 Comparing."
counts >"$scratch/after.txt"
state_tool summary /state >"$scratch/state-after.json"
fail=""
if ! diff -u "$scratch/before.txt" "$scratch/after.txt"; then fail=1; fi
if ! diff -u "$scratch/state-before.json" "$scratch/state-after.json"; then fail=1; fi
[ -z "$fail" ] || die "The restored copy differs from the one backed up (the lines above)."
dc up -d --wait "${services[@]}"
grafana_check
say "Rehearsal passed: $(wc -l <"$scratch/before.txt") tables and the ledger came back as they were, and the copy runs again."

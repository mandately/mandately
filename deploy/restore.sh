#!/usr/bin/env bash
# Restore a backup from backup.sh onto this server's stack, then check it against the backup's manifest.
#
#   restore.sh [--replace] BACKUP     BACKUP is mandately-<time>.tar.gpg (decrypted with the private key in your
#                                     gpg keyring) or an unencrypted mandately-<time>.tar
#
# On a new server, restore before the first `docker compose up`: this script starts Postgres alone, restores both
# databases (the ledger in the mandately one), Hatchet's keys and the state folder, and checks them. It refuses a stack that already holds data, unless
# --replace, which deletes that data first. The stack stays stopped afterwards; start it with
# `docker compose up -d`. Exit status 0 means every check passed; anything else, read the lines above it.
set -euo pipefail
# shellcheck source=lib.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
load_env "$DEPLOY_DIR/.env"

replace=""
backup=""
for arg in "$@"; do
  case "$arg" in
    --replace) replace="--replace" ;;
    -h | --help) sed -n '2,11p' "$0"; exit 0 ;;
    -*) die "Unknown option ${arg}. Run restore.sh --help." ;;
    *) [ -z "$backup" ] || die "Give one backup file."; backup="$arg" ;;
  esac
done
[ -n "$backup" ] || die "Give the backup to restore: restore.sh mandately-<time>.tar.gpg"
[ -s "$backup" ] || die "No backup at ${backup}."

umask 077
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

case "$backup" in
  *.gpg)
    say "Decrypting ${backup}."
    gpg --batch --quiet --output "$work/archive.tar" --decrypt "$backup" \
      || die "gpg could not decrypt ${backup}. Import the backup's private key first (gpg --import)."
    ;;
  *) cp "$backup" "$work/archive.tar" ;;
esac
files=(mandately.dump mandately.toc hatchet.dump hatchet.toc hatchet-config.tar state.tar)
tar -xf "$work/archive.tar" -C "$work" manifest.json "${files[@]}" \
  || die "${backup} is not a complete backup from backup.sh."
rm "$work/archive.tar"

# Every file is the one the manifest names.
for f in "${files[@]}"; do
  want=$(grep -E "^ +\"$f\": \"[0-9a-f]{64}\"" "$work/manifest.json" | grep -oE '[0-9a-f]{64}' || true)
  have=$(sha256sum "$work/$f" | cut -d' ' -f1)
  [ "$want" = "$have" ] || die "${f} differs from the manifest (sha256 ${have}, manifest ${want:-none}). Nothing was restored."
done
for db in "${DATABASES[@]}"; do
  [[ "$(manifest_tables "$work/manifest.json" "$db")" =~ ^[0-9]+$ ]] \
    || die "The manifest has no table count for the ${db} database. Nothing was restored."
done
say "Every file matches the manifest."

say "Starting Postgres alone."
dc stop dashboards grafana mandately hatchet >/dev/null 2>&1 || true
dc up -d --wait postgres

holds=()
for db in "${DATABASES[@]}"; do
  [ "$(table_count "$db")" = 0 ] || holds+=("the ${db} database")
done
if dc run --rm --no-deps -T --entrypoint sh hatchet -c 'test -n "$(ls -A /config)"'; then holds+=("Hatchet's keys"); fi
if state_tool has-data /state; then holds+=("the ledger"); fi
if [ "${#holds[@]}" -gt 0 ]; then
  if [ -z "$replace" ]; then
    die "This stack already holds data (${holds[*]}). Nothing was changed. To delete it and restore the backup, run again with --replace."
  fi
  say "Deleting what the stack holds (${holds[*]}), as --replace asks."
  for db in "${DATABASES[@]}"; do
    psql_q postgres "DROP DATABASE \"$db\" WITH (FORCE)" >/dev/null
    psql_q postgres "CREATE DATABASE \"$db\" OWNER \"$db\"" >/dev/null
    psql_q postgres "REVOKE ALL ON DATABASE \"$db\" FROM PUBLIC" >/dev/null
  done
  # Grafana's login connects to the new mandately database as it did to the old one; a stack without it skips this.
  psql_q postgres "DO \$\$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'grafana') THEN
    GRANT CONNECT ON DATABASE mandately TO grafana; END IF; END \$\$" >/dev/null
  dc run --rm --no-deps -T --entrypoint sh hatchet -c 'find /config -mindepth 1 -delete'
fi

for db in "${DATABASES[@]}"; do
  say "Restoring the ${db} database."
  dc exec -T postgres sh -c "cat >/tmp/restore.dump" <"$work/$db.dump"
  # --role: the restored tables belong to the service's own role, as the ones it created did.
  dc exec -T postgres pg_restore -U postgres -d "$db" --role="$db" --no-owner --no-acl --exit-on-error \
    /tmp/restore.dump || die "pg_restore stopped on an error in the ${db} database."
  dc exec -T postgres rm -f /tmp/restore.dump
  want=$(manifest_tables "$work/manifest.json" "$db")
  have=$(table_count "$db")
  [ "$want" = "$have" ] || die "The ${db} database has ${have} tables after the restore; the backup has ${want}."
  say "The ${db} database has its ${have} tables back."
done

# A ledger kept in Postgres came back with the mandately database: the same rows per table, last entry and hash chain.
state_tool ledger-check <"$work/manifest.json" || die "The ledger in the mandately database differs from the backup."

say "Restoring Hatchet's keys."
dc run --rm --no-deps -T --entrypoint tar hatchet -C /config -xf - <"$work/hatchet-config.tar"

say "Restoring the state folder and checking any ledger file in it: counts, last entries and hash chain."
state_tool restore /state --replace <"$work/state.tar" || die "The restored ledger differs from the backup."

say "Restored from $(basename "$backup") and checked. Start the stack: docker compose up -d"

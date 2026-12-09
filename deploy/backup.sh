#!/usr/bin/env bash
# Back up the stack: both databases, Hatchet's keys and the mandately state folder (the ledger), as one archive
# with a manifest, encrypted to your public key. Run nightly by mandately-backup.timer (or the cron line).
#
#   backup.sh             take a backup into BACKUP_DIR, keep the newest BACKUP_KEEP, upload it when BACKUP_S3_URI
#                         is set
#
# The archive holds: mandately.dump and hatchet.dump (pg_dump custom format), their table lists (*.toc),
# hatchet-config.tar (Hatchet's generated keys: without them its restored data cannot be read), state.tar (the state
# folder, with a SQLite ledger copied online and its own state-manifest.json) and manifest.json (versions, each file's
# sha256, the tables in each dump, counted in the dump's own snapshot, and the ledger kept in the mandately database:
# rows per table and last entry in that snapshot, and its hash chain's check).
# Without BACKUP_GPG_KEY the archive stays on this server, unencrypted and readable by root only, and an upload is
# refused.
set -euo pipefail
# shellcheck source=lib.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
load_env "$DEPLOY_DIR/.env"

BACKUP_DIR="${BACKUP_DIR:-/var/backups/mandately}"
BACKUP_KEEP="${BACKUP_KEEP:-7}"
[[ "$BACKUP_KEEP" =~ ^[1-9][0-9]*$ ]] || die "BACKUP_KEEP is ${BACKUP_KEEP}; it takes a whole number of backups, 1 or more."
if [ -n "${BACKUP_S3_URI:-}" ] && [ -z "${BACKUP_GPG_KEY:-}" ]; then
  die "BACKUP_S3_URI is set but BACKUP_GPG_KEY is not. Only an encrypted backup leaves the server; nothing was taken."
fi

umask 077
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
work=$(mktemp -d "$BACKUP_DIR/.work-XXXXXX")
trap 'rm -rf "$work"' EXIT

dc exec -T postgres pg_isready -U postgres >/dev/null || die "Postgres is not running. Start the stack, then run this again."

for db in "${DATABASES[@]}"; do
  say "Dumping the ${db} database."
  # Into a file in the container first: a custom-format dump written to a pipe has no offsets in its table of
  # contents, and pg_restore may then refuse to restore it out of order. The mandately database's ledger is counted
  # in the same snapshot.
  extra=""
  [ "$db" != mandately ] || extra=$LEDGER_SQL
  counted=$(dump_counted "$db" "/tmp/$db.dump" "$extra") || counted=""
  tables=$(head -n 1 <<<"$counted")
  if ! [[ "$tables" =~ ^[0-9]+$ ]] || grep -qx 'pg_dump failed' <<<"$counted"; then
    die "Dumping the ${db} database failed (${counted:-no count}). Nothing was kept."
  fi
  echo "$tables" >"$work/$db.tables"
  [ "$db" != mandately ] || tail -n +2 <<<"$counted" >"$work/ledger.counted"
  # A dump pg_restore cannot list or read to the end is a broken dump: caught here, not on the day it is needed.
  dc exec -T postgres pg_restore --list "/tmp/$db.dump" >"$work/$db.toc" \
    || die "The ${db} dump failed its own check (pg_restore --list). Nothing was kept."
  dc exec -T postgres pg_restore -f /dev/null "/tmp/$db.dump" \
    || die "The ${db} dump failed its own check (a full read with pg_restore). Nothing was kept."
  dc exec -T postgres cat "/tmp/$db.dump" >"$work/$db.dump"
  dc exec -T postgres rm -f "/tmp/$db.dump"
done

say "Copying Hatchet's keys."
dc run --rm --no-deps -T --entrypoint tar hatchet -C /config -cf - . >"$work/hatchet-config.tar"

say "Copying the state folder, online, and checking the ledger's hash chain."
state_tool snapshot /state >"$work/state.tar"
tar -xOf "$work/state.tar" state-manifest.json >"$work/state-manifest.json"
state_tool ledger-describe <"$work/ledger.counted" >"$work/ledger.json" \
  || die "The ledger in the mandately database could not be read for its check. Nothing was kept."

pg_version=$(psql_q postgres "SHOW server_version")
mand_version=$(dc run --rm --no-deps -T --entrypoint python3 mandately -c "import mandately; print(mandately.__version__)")
images=$(dc config --images | sort | tr '\n' ' ')
{
  printf '{\n "format": 1,\n "taken": "%s",\n' "$stamp"
  printf ' "versions": {"mandately": "%s", "postgres": "%s", "images": "%s"},\n' \
    "$mand_version" "$pg_version" "${images% }"
  printf ' "tables": {'
  sep=""
  for db in "${DATABASES[@]}"; do
    printf '%s"%s": %s' "$sep" "$db" "$(cat "$work/$db.tables")"
    sep=", "
  done
  printf '},\n "ledger": %s,\n "files": {' "$(cat "$work/ledger.json")"
  sep=""
  for f in mandately.dump mandately.toc hatchet.dump hatchet.toc hatchet-config.tar state.tar; do
    printf '%s\n  "%s": "%s"' "$sep" "$f" "$(sha256sum "$work/$f" | cut -d' ' -f1)"
    sep=","
  done
  printf '\n },\n "state": '
  cat "$work/state-manifest.json"
  printf '}\n'
} >"$work/manifest.json"
rm "$work/state-manifest.json" "$work"/*.tables "$work/ledger.counted" "$work/ledger.json"

archive="$BACKUP_DIR/mandately-$stamp.tar"
tar -C "$work" -cf "$work/archive.tar" manifest.json mandately.dump mandately.toc hatchet.dump hatchet.toc \
  hatchet-config.tar state.tar
if [ -n "${BACKUP_GPG_KEY:-}" ]; then
  encrypt_file "$work/archive.tar" "$archive.gpg"
  archive="$archive.gpg"
else
  mv "$work/archive.tar" "$archive"
  say "BACKUP_GPG_KEY is not set, so this backup is not encrypted. It stays on this server, readable by root only."
fi
chmod 600 "$archive"
say "Backup written: $archive ($(stat -c %s "$archive") bytes)."

if [ -n "${BACKUP_S3_URI:-}" ]; then
  upload "$archive"
  say "Uploaded to ${BACKUP_S3_URI%/}/$(basename "$archive")."
fi

# Keep the newest BACKUP_KEEP on this server; the bucket's own lifecycle rule keeps the uploaded ones.
find "$BACKUP_DIR" -maxdepth 1 -type f -name 'mandately-*.tar*' -printf '%T@ %p\n' | sort -rn \
  | tail -n +"$((BACKUP_KEEP + 1))" | cut -d' ' -f2- | xargs -r rm -f --

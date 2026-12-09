# shellcheck shell=bash
# Shared by backup.sh, restore.sh and rehearse.sh (sourced, not run).

DEPLOY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

say() { echo "[mandately] $(date -u +%FT%TZ) $*"; }
die() { echo "[mandately] $(date -u +%FT%TZ) $*" >&2; exit 1; }

# load_env FILE: export each NAME=value line of FILE, without running it as a script. A name already set in the
# environment keeps its value, so a rehearsal or a one-off run can override the file.
load_env() {
  local file="$1" line name value
  [ -f "$file" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%$'\r'}"
    case "$line" in '' | '#'*) continue ;; esac
    name="${line%%=*}"
    value="${line#*=}"
    [[ "$name" =~ ^[A-Z_][A-Z0-9_]*$ ]] || continue
    [ "$name" != "$line" ] || continue
    if [[ "$value" =~ ^\"(.*)\"$ || "$value" =~ ^\'(.*)\'$ ]]; then value="${BASH_REMATCH[1]}"; fi
    [ -n "${!name+x}" ] || export "$name=$value"
  done <"$file"
}

# dc ARGS: docker compose on this folder's stack. COMPOSE_PROJECT_NAME, when set, picks another copy of it. In a stack
# that `mand up` wrote, compose.override.yml beside it says where the image is built from and which network it joins.
dc() {
  local files=(-f "$DEPLOY_DIR/compose.yml")
  if [ -f "$DEPLOY_DIR/compose.override.yml" ]; then files+=(-f "$DEPLOY_DIR/compose.override.yml"); fi
  docker compose --project-directory "$DEPLOY_DIR" "${files[@]}" "$@"
}

# shellcheck disable=SC2034  # read by the scripts that source this file
DATABASES=(mandately hatchet)
STATE_TOOL=/opt/mandately/deploy/state_backup.py

# The mandately image, with the state volume, whether the service runs or not (the watch may be down).
state_tool() { dc run --rm --no-deps -T --entrypoint python3 mandately "$STATE_TOOL" "$@"; }

# psql_q DB SQL: one query as the superuser over the container's socket; unaligned rows on stdout.
psql_q() { dc exec -T postgres psql -U postgres -d "$1" -v ON_ERROR_STOP=1 -At -c "$2"; }

# The user tables of a database, partitioned tables and each partition counted once. The backup counts with it and
# the restore checks against that count, so both sides count the same way. A dump's `pg_restore --list` counts
# differently: it lists each partition twice, as TABLE and as TABLE ATTACH, and Hatchet's schema is partitioned.
TABLES_SQL="SELECT count(*) FROM pg_tables WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"

# table_count DB: the user tables in DB now.
table_count() { psql_q "$1" "$TABLES_SQL"; }

# What the mandately database's ledger holds, as state_backup.py describes a ledger: rows per table, its schema, its
# last seq and hash. One JSON line, or nothing when the database holds no ledger (a stack whose ledger is the SQLite
# file). Run by dump_counted in the dump's own snapshot, so a transition the watch records during the backup is in
# both or in neither. The hash chain needs the ledger's own code: state_backup.py checks it.
# shellcheck disable=SC2034  # read by backup.sh
LEDGER_SQL=$(cat <<'SQL'
SELECT to_regclass('rows') IS NOT NULL AND to_regclass('transitions') IS NOT NULL
  AND to_regclass('meta') IS NOT NULL AND to_regclass('erased') IS NOT NULL AS ledger \gset
\if :ledger
SELECT json_build_object('tables', json_build_object('erased', (SELECT count(*) FROM erased),
  'meta', (SELECT count(*) FROM meta), 'rows', (SELECT count(*) FROM rows),
  'transitions', (SELECT count(*) FROM transitions)),
  'schema_version', (SELECT value FROM meta WHERE key = 'schema'),
  'last_seq', COALESCE((SELECT seq FROM transitions ORDER BY seq DESC LIMIT 1), 0),
  'last_hash', COALESCE((SELECT hash FROM transitions ORDER BY seq DESC LIMIT 1), ''));
\endif
SQL
)

# dump_counted DB OUT [SQL]: pg_dump DB in custom format to OUT, inside the postgres container, and print the user
# tables in that dump, then what SQL prints (LEDGER_SQL for the mandately database). The count, SQL and the dump read
# one exported snapshot, so a table made or dropped while the backup runs (Hatchet adds partitions as the days pass)
# is in both or in neither. A failed dump prints the line "pg_dump failed".
dump_counted() {
  dc exec -T postgres psql -U postgres -d "$1" -X -q -At -v ON_ERROR_STOP=1 <<SQL
BEGIN ISOLATION LEVEL REPEATABLE READ, READ ONLY;
SELECT pg_export_snapshot() AS snapshot \gset
\setenv SNAPSHOT :snapshot
${TABLES_SQL};
${3:-}
\! pg_dump -U postgres -d "$1" -Fc --snapshot="\$SNAPSHOT" -f "$2" || echo "pg_dump failed"
COMMIT;
SQL
}

# manifest_tables MANIFEST DB: the user tables DB had when the backup was taken, as its manifest records them.
manifest_tables() { sed -n 's/^ "tables": {\(.*\)},$/\1/p' "$1" | grep -oE "\"$2\": [0-9]+" | grep -oE '[0-9]+$'; }

# encrypt_file PLAIN OUT: encrypt to the public key in BACKUP_GPG_KEY, after checking its fingerprint is the one
# in BACKUP_GPG_FINGERPRINT, so a swapped key file fails the backup instead of encrypting to someone else.
encrypt_file() {
  local plain="$1" out="$2" home fpr want
  [ -s "${BACKUP_GPG_KEY:-}" ] || die "No public key at BACKUP_GPG_KEY (${BACKUP_GPG_KEY:-not set})."
  want="${BACKUP_GPG_FINGERPRINT:-}"
  want="${want// /}"
  [ -n "$want" ] || die "BACKUP_GPG_FINGERPRINT is not set, so the key in BACKUP_GPG_KEY cannot be checked."
  home=$(mktemp -d)
  chmod 700 "$home"
  gpg --homedir "$home" --batch --quiet --import "$BACKUP_GPG_KEY" 2>/dev/null
  fpr=$(gpg --homedir "$home" --batch --with-colons --list-keys 2>/dev/null | awk -F: '/^fpr/ {print $10; exit}')
  if [ "${fpr^^}" != "${want^^}" ]; then
    rm -rf "$home"
    die "The key in ${BACKUP_GPG_KEY} has fingerprint ${fpr:-none}, not ${want}. Nothing was encrypted."
  fi
  if ! gpg --homedir "$home" --batch --yes --quiet --trust-model always --recipient "$fpr" \
    --encrypt --output "$out" "$plain"; then
    rm -rf "$home"
    die "gpg could not encrypt ${plain}."
  fi
  rm -rf "$home"
}

# upload_guard FILE: refuse anything that is not an encrypted backup. Only an encrypted copy leaves the server.
upload_guard() {
  local f="$1"
  case "$f" in *.gpg) ;; *) die "Refusing to upload ${f}: only an encrypted backup (.gpg) leaves the server." ;; esac
  if tar -tf "$f" >/dev/null 2>&1; then
    die "Refusing to upload ${f}: it reads as a plain tar, not an encrypted file."
  fi
}

# aws_cli ARGS: the AWS CLI, from its own image, so the server needs no CLI of its own. The keys reach the container by
# name from this environment, never on the command line. Any extra -v mounts go first: aws_cli -v DIR:/backup:ro s3 ...
AWS_CLI_IMAGE=amazon/aws-cli:2.39.3
aws_cli() {
  local mounts=()
  while [ "${1:-}" = -v ]; do mounts+=(-v "$2"); shift 2; done
  docker run --rm -e AWS_ACCESS_KEY_ID -e AWS_SECRET_ACCESS_KEY -e AWS_DEFAULT_REGION "${mounts[@]}" "$AWS_CLI_IMAGE" \
    "$@" ${BACKUP_S3_ENDPOINT:+--endpoint-url "$BACKUP_S3_ENDPOINT"}
}

# upload FILE: copy FILE to BACKUP_S3_URI, then read its size back from the bucket. A copy cut short fails the
# backup here, instead of looking like a backup on the day it is needed.
upload() {
  local f="$1" dir name size stored
  upload_guard "$f"
  dir=$(cd "$(dirname "$f")" && pwd)
  name=$(basename "$f")
  size=$(stat -c %s "$f")
  aws_cli -v "$dir:/backup:ro" s3 cp "/backup/$name" "${BACKUP_S3_URI%/}/$name" --only-show-errors
  stored=$(aws_cli s3 ls "${BACKUP_S3_URI%/}/$name" | awk -v n="$name" '$4 == n {print $3}')
  [ "$stored" = "$size" ] || die "The bucket holds ${name} as ${stored:-nothing}, not the ${size} bytes written here." \
    "The backup stays on this server; run backup.sh again."
}

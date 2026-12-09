#!/usr/bin/env bash
# The central stack's scripts (deploy/), without Docker: their syntax and shellcheck, the ledger's backup and restore
# round trip with its manifest check, and the guards (no unencrypted upload, no restore over a ledger). The Postgres
# leg runs where initdb and pg_ctl are installed and skips elsewhere. Docker itself is the rehearsal's
# (deploy/rehearse.sh, on a server).
set -u
cd "$(dirname "$0")/.." || exit 1
fail=0
ok() { echo "ok: $*"; }
bad() { echo "FAIL: $*"; fail=1; }

# --- syntax --------------------------------------------------------------------------------------------------------
for f in deploy/*.sh; do bash -n "$f" || bad "bash syntax: $f"; done
for f in deploy/entrypoint.sh deploy/git-credential-env; do sh -n "$f" || bad "sh syntax: $f"; done
if command -v shellcheck >/dev/null 2>&1; then
  shellcheck -x -S warning deploy/*.sh deploy/git-credential-env && ok "shellcheck" || bad "shellcheck deploy/"
else
  echo "shellcheck not installed: skipped"
fi
for f in deploy/backup.sh deploy/restore.sh deploy/rehearse.sh deploy/postgres-init.sh deploy/entrypoint.sh \
  deploy/git-credential-env deploy/state_backup.py; do
  [ -x "$f" ] || bad "$f is not executable"
done

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
tool() { python3 deploy/state_backup.py "$@"; }

# --- the ledger round trip -----------------------------------------------------------------------------------------
state="$tmp/state"
python3 - "$state" <<'PY'
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from mandately.core.ledger import Row, SQLiteLedger, Transition

state = Path(sys.argv[1])
(state / "rules").mkdir(parents=True)
(state / "rules" / "people.yml").write_text("owner: [ann@example.com]\n")
(state / "baseline.json").write_text('{"window": 90}\n')
(state / "git" / "acme-api").mkdir(parents=True)
(state / "git" / "acme-api" / "HEAD").write_text("ref: refs/heads/main\n")
led = SQLiteLedger(state / "ledger.db")
t0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
for i in range(25):
    rid = f"board:WX-{i % 5}"
    led.put(Row(id=rid, kind="request", state="todo", opened=t0, updated=t0 + timedelta(minutes=i)))
    led.record(Transition(row_id=rid, at=t0 + timedelta(minutes=i), to_state=f"s{i}", actor="ann",
                          actor_type="person", event=f"e{i}"))
led.set_cursor("watch:board", t0)
PY
tool snapshot "$state" >"$tmp/state.tar" || bad "snapshot failed"
listing=$(tar -tf "$tmp/state.tar")
grep -qx 'state-manifest.json' <<<"$listing" || bad "the snapshot has no state-manifest.json"
grep -qx 'state/ledger.db' <<<"$listing" || bad "the snapshot has no ledger"
grep -qx 'state/rules/people.yml' <<<"$listing" || bad "the snapshot left out the state folder's files"
grep -q '^state/git' <<<"$listing" && bad "the snapshot holds the git clones the watch fetches again"
grep -qE -- '-(wal|shm)$' <<<"$listing" && bad "the snapshot holds a -wal or -shm file"
python3 - "$tmp/state.tar" <<'PY' || bad "the manifest does not name 25 transitions, seq 25, a hash and a whole chain"
import json, sys, tarfile
m = json.load(tarfile.open(sys.argv[1]).extractfile("state-manifest.json"))["ledgers"]["ledger.db"]
assert m["tables"]["transitions"] == 25 and m["tables"]["rows"] == 5, m
assert m["last_seq"] == 25 and len(m["last_hash"]) == 64 and m["chain"] == [], m
PY

fresh="$tmp/fresh"
tool restore "$fresh" <"$tmp/state.tar" 2>"$tmp/restore.err" && ok "restore into an empty folder, checked" \
  || bad "restore into an empty folder: $(cat "$tmp/restore.err")"
cmp -s "$state/rules/people.yml" "$fresh/rules/people.yml" || bad "the restored state folder lost a file"
[ "$(stat -c %a "$fresh/ledger.db")" = 600 ] || bad "the restored ledger is not 0600"
tar -xOf "$tmp/state.tar" state-manifest.json >"$tmp/state-manifest.json"
tool verify "$fresh" "$tmp/state-manifest.json" 2>/dev/null && ok "verify against the manifest" \
  || bad "verify of an untouched restore failed"

before=$(sha256sum "$fresh/ledger.db")
if tool restore "$fresh" <"$tmp/state.tar" 2>"$tmp/refuse.err"; then
  bad "restore over a folder that holds a ledger went ahead without --replace"
else
  grep -q -- '--replace' "$tmp/refuse.err" || bad "the refusal does not name --replace"
  [ "$before" = "$(sha256sum "$fresh/ledger.db")" ] && ok "restore refuses a folder that holds a ledger" \
    || bad "the refused restore changed the ledger"
fi
tool restore "$fresh" --replace <"$tmp/state.tar" 2>/dev/null && ok "restore --replace" || bad "restore --replace failed"

python3 - "$fresh/ledger.db" <<'PY'
import sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute("UPDATE transitions SET reason = 'edited afterwards' WHERE seq = 7")
db.commit()
PY
if tool verify "$fresh" "$tmp/state-manifest.json" 2>"$tmp/tamper.err"; then
  bad "verify passed a ledger edited after the backup"
else
  grep -q 'the chain breaks at seq 7' "$tmp/tamper.err" && ok "verify names the edited entry" \
    || bad "verify failed without naming the break: $(cat "$tmp/tamper.err")"
fi

python3 - "$fresh/ledger.db" <<'PY'
import sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute("DELETE FROM transitions WHERE seq = 25")
db.commit()
PY
if tool verify "$fresh" "$tmp/state-manifest.json" 2>"$tmp/short.err"; then
  bad "verify passed a ledger missing its last entry"
else
  grep -q 'table transitions has 24 rows, the backup had 25' "$tmp/short.err" && ok "verify names a missing entry" \
    || bad "verify did not name the count: $(cat "$tmp/short.err")"
fi

# A tar that reaches outside the state folder is refused before anything is written.
python3 - "$tmp/evil.tar" <<'PY'
import io, sys, tarfile
with tarfile.open(sys.argv[1], "w") as t:
    for name in ("state-manifest.json", "../escaped"):
        data = b"{}"
        info = tarfile.TarInfo(name); info.size = len(data)
        t.addfile(info, io.BytesIO(data))
PY
if tool restore "$tmp/evil" <"$tmp/evil.tar" 2>/dev/null || [ -e "$tmp/escaped" ]; then
  bad "restore accepted an entry outside the state folder"
else
  ok "restore refuses an entry outside the state folder"
fi

# A snapshot taken while a writer appends is a whole chain.
python3 - "$state/ledger.db" >"$tmp/writer.log" 2>&1 <<'PY' &
import sys
from datetime import datetime, timedelta, timezone
from mandately.core.ledger import SQLiteLedger, Transition
led = SQLiteLedger(sys.argv[1])
t0 = datetime(2026, 11, 17, tzinfo=timezone.utc)
for i in range(400):
    led.record(Transition(row_id="board:WX-1", at=t0 + timedelta(seconds=i), to_state=f"w{i}", actor="bot",
                          actor_type="bot", event=f"w{i}"))
PY
writer=$!
sleep 0.2
tool snapshot "$state" >"$tmp/live.tar" || bad "snapshot during writes failed"
wait "$writer" || bad "the writer failed: $(cat "$tmp/writer.log")"
tool restore "$tmp/live" <"$tmp/live.tar" 2>/dev/null && ok "a snapshot taken during writes restores whole" \
  || bad "a snapshot taken during writes did not restore whole"

# --- the shell guards ----------------------------------------------------------------------------------------------
(
  # shellcheck source=../deploy/lib.sh
  . deploy/lib.sh
  printf 'A=1\n# comment\nB="two words"\nC='"'"'x=y'"'"'\nlower=no\nKEPT=file\n' >"$tmp/env"
  load_env "$tmp/env"
  [ "$A" = 1 ] && [ "$B" = "two words" ] && [ "$C" = "x=y" ] && [ -z "${lower:-}" ] || exit 1
)
[ $? = 0 ] && ok "load_env reads names and values, quoted or not" || bad "load_env"
( . deploy/lib.sh; export KEPT=env; load_env "$tmp/env"; [ "$KEPT" = env ] ) && ok "load_env keeps a set name" \
  || bad "load_env overrode a name set in the environment"

tar -cf "$tmp/plain.tar.gpg" -C "$tmp" env
( . deploy/lib.sh; upload_guard "$tmp/plain.tar.gpg" ) 2>/dev/null && bad "upload_guard let a plain tar named .gpg go"
( . deploy/lib.sh; upload_guard "$tmp/state.tar" ) 2>/dev/null && bad "upload_guard let a .tar go"
head -c 4096 /dev/urandom >"$tmp/sealed.tar.gpg"
( . deploy/lib.sh; upload_guard "$tmp/sealed.tar.gpg" ) && ok "upload_guard passes only an encrypted file" \
  || bad "upload_guard refused an encrypted-looking file"

printf '{\n "format": 1,\n "tables": {"mandately": 1, "hatchet": 38},\n "files": {}\n}\n' >"$tmp/manifest.json"
[ "$( . deploy/lib.sh; manifest_tables "$tmp/manifest.json" hatchet)" = 38 ] \
  && [ "$( . deploy/lib.sh; manifest_tables "$tmp/manifest.json" mandately)" = 1 ] \
  && [ -z "$( . deploy/lib.sh; manifest_tables "$tmp/manifest.json" other)" ] \
  && ok "manifest_tables reads each database's count from the manifest" || bad "manifest_tables"

# backup.sh with an upload target and no key stops before touching the stack.
mkdir "$tmp/bin"
printf '#!/bin/sh\necho called >>"%s/docker-called"\nexit 1\n' "$tmp" >"$tmp/bin/docker"
chmod +x "$tmp/bin/docker"
if PATH="$tmp/bin:$PATH" BACKUP_DIR="$tmp/b" BACKUP_S3_URI=s3://bucket/x BACKUP_GPG_KEY='' \
  deploy/backup.sh >"$tmp/backup.out" 2>&1; then
  bad "backup.sh went ahead with an upload target and no key"
elif [ -e "$tmp/docker-called" ]; then
  bad "backup.sh reached the stack before refusing an unencrypted upload"
else
  grep -q 'Only an encrypted backup leaves the server' "$tmp/backup.out" && ok "backup.sh refuses an unencrypted upload" \
    || bad "backup.sh refused without saying why: $(cat "$tmp/backup.out")"
fi

# --- backup.sh then restore.sh, against a stand-in for docker -------------------------------------------------------
# The stand-in plays the stack from folders: each database is a file of table names, the volumes are folders. It
# runs the scripts' own steps (dump, list, manifest, sha256 check, refusal, restore, ledger check) without Docker.
fake="$tmp/fake"
mkdir -p "$fake/bin" "$fake/pg/db" "$fake/pg/tmp" "$fake/config" "$fake/state"
cat >"$fake/bin/docker" <<'SH'
#!/usr/bin/env bash
set -eu
F="$FAKE"
if [ "$1" = run ]; then                   # the AWS CLI's image, with a folder for the bucket
  shift
  while [ "${1#-}" != "$1" ]; do
    case $1 in -v) src=${2%%:*}; shift 2 ;; -e) shift 2 ;; *) shift ;; esac
  done
  shift                                   # the image
  mkdir -p "$F/s3"
  case "$1 $2" in
    "s3 cp") cp "$src/${3#/backup/}" "$F/s3/${4##*/}"
             if [ -n "${FAKE_S3_SHORT:-}" ]; then truncate -s -1 "$F/s3/${4##*/}"; fi ;;
    "s3 ls") f="$F/s3/${3##*/}"; if [ -f "$f" ]; then echo "2026-11-16 02:30:09 $(stat -c %s "$f") ${3##*/}"; fi ;;
    *) exit 1 ;;
  esac
  exit 0
fi
[ "$1" = compose ] || exit 1
shift 5                                   # compose --project-directory DIR -f FILE
sub=$1; shift
case $sub in
  config) echo "postgres:15.19-bookworm"; echo "mandately-mandately"; exit 0 ;;
  stop | up) exit 0 ;;
esac
while [ "${1#-}" != "$1" ]; do
  case $1 in --entrypoint) ep=$2; shift 2 ;; *) shift ;; esac
done
svc=$1; shift
if [ "$sub" = exec ] && [ "$svc" = postgres ]; then
  cmd=$1; shift
  case $cmd in
    pg_isready) exit 0 ;;
    pg_restore)
      if [ "$1" = --list ]; then              # as pg_dump 14 and later list it: a partition twice, TABLE and TABLE ATTACH
        n=0; tail -n +2 "$F/pg$2" | while read -r t kind; do
          n=$((n + 1)); echo "$n; 1259 1 TABLE public $t owner"
          if [ "$kind" = partition ]; then echo "$((n + 900)); 0 0 TABLE ATTACH public $t owner"; fi
        done
      elif [ "$1" = -f ]; then                # the full read
        [ -s "$F/pg$3" ]
      else
        db=$4; tail -n +2 "$F/pg${!#}" >"$F/pg/db/$db"
      fi ;;
    cat) cat "$F/pg$1" ;;
    rm) rm -f "$F/pg$2" ;;
    sh) cat >"$F/pg/tmp/restore.dump" ;;
    psql)
      db=$4; sql=${!#}
      if [ "${*: -2:1}" != -c ]; then         # dump_counted's script on stdin: the dump, then its count
        script=$(cat)
        grep -q 'pg_export_snapshot' <<<"$script" || exit 1
        # LEDGER_SQL rides along in the mandately database's snapshot, and only there
        if [ "$db" = mandately ]; then grep -q '^\\if :ledger$' <<<"$script" || exit 1
        elif grep -q ':ledger' <<<"$script"; then exit 1; fi
        out=$(sed -n 's/.* -f "\([^"]*\)".*/\1/p' <<<"$script")
        { echo "dump of $db"; cat "$F/pg/db/$db"; } >"$F/pg$out"
        wc -l <"$F/pg/db/$db"
        exit 0
      fi
      case $sql in
        "SHOW server_version") echo 15.19 ;;
        "SELECT count(*) FROM pg_tables"*) if [ -s "$F/pg/db/$db" ]; then wc -l <"$F/pg/db/$db"; else echo 0; fi ;;
        DROP*) d=${sql#*\"}; : >"$F/pg/db/${d%%\"*}" ;;
        *) : ;;
      esac ;;
  esac
  exit 0
fi
if [ "$sub" = run ]; then
  args=()
  for a in "$@"; do
    case $a in /state | /state/* | /config | /config/*) a=$F$a ;; *) a=${a//\/config/$F/config} ;; esac
    args+=("$a")
  done
  case $ep in
    tar) exec tar "${args[@]}" ;;
    sh) exec sh "${args[@]}" ;;
    python3) [ "${args[0]}" = /opt/mandately/deploy/state_backup.py ] && args[0]=$REPO/deploy/state_backup.py
             exec python3 "${args[@]}" ;;
  esac
fi
exit 1
SH
chmod +x "$fake/bin/docker"
# Hatchet's shape: plain tables and a table partitioned by day, with 2 partitions. 5 tables, 7 TABLE lines in the list.
printf 'jobs\nworkers\nv1_task partitioned\nv1_task_20261115 partition\nv1_task_20261116 partition\n' >"$fake/pg/db/hatchet"
printf 'rehearsal_seed\n' >"$fake/pg/db/mandately"
echo "keyset" >"$fake/config/keys.yaml"
cp -r "$state/." "$fake/state/"
run_fake() { PATH="$fake/bin:$PATH" FAKE="$fake" REPO="$PWD" BACKUP_DIR="$fake/backups" BACKUP_GPG_KEY='' \
  BACKUP_S3_URI='' "$@"; }
if run_fake deploy/backup.sh >"$tmp/fb.out" 2>&1; then
  archive=$(find "$fake/backups" -name 'mandately-*.tar' | head -1)
  tar -xOf "$archive" manifest.json | python3 -c '
import json, sys
m = json.load(sys.stdin)
assert m["tables"] == {"mandately": 1, "hatchet": 5}, m["tables"]
assert set(m["files"]) == {"mandately.dump", "mandately.toc", "hatchet.dump", "hatchet.toc", "hatchet-config.tar",
                           "state.tar"}, m["files"]
assert m["state"]["ledgers"]["ledger.db"]["chain"] == [], m["state"]
assert m["ledger"] is None, m["ledger"]        # the stand-in database holds no Postgres ledger
assert m["versions"]["postgres"] == "15.19", m["versions"]
' && ok "backup.sh writes the archive and a manifest that parses" || bad "backup.sh's manifest: $(cat "$tmp/fb.out")"
  [ "$(stat -c %a "$archive")" = 600 ] || bad "the unencrypted archive is not 0600"
  [ "$(tar -xOf "$archive" hatchet.toc | grep -c ' TABLE ATTACH ')" = 2 ] \
    || bad "the stand-in's table list has no TABLE ATTACH line per partition, so it tests nothing"
  if run_fake deploy/restore.sh "$archive" >"$tmp/fr.out" 2>&1; then
    bad "restore.sh restored over a stack that holds data"
  else
    grep -q 'already holds data' "$tmp/fr.out" && ok "restore.sh refuses a stack that holds data" \
      || bad "restore.sh failed for another reason: $(cat "$tmp/fr.out")"
  fi
  rm -rf "$fake/state" "$fake/config" && mkdir "$fake/state" "$fake/config"
  : >"$fake/pg/db/hatchet" && : >"$fake/pg/db/mandately"
  if run_fake deploy/restore.sh "$archive" >"$tmp/fr.out" 2>&1; then
    [ "$(wc -l <"$fake/pg/db/hatchet")" = 5 ] && cmp -s "$fake/config/keys.yaml" <(echo keyset) \
      && [ -s "$fake/state/ledger.db" ] && ok "restore.sh puts databases, keys and ledger back on an empty stack" \
      || bad "restore.sh reported success but left something out"
  else
    bad "restore.sh on an empty stack: $(cat "$tmp/fr.out")"
  fi
  run_fake deploy/restore.sh --replace "$archive" >"$tmp/fr.out" 2>&1 && ok "restore.sh --replace over data" \
    || bad "restore.sh --replace: $(cat "$tmp/fr.out")"
  mkdir "$tmp/bad" && tar -xf "$archive" -C "$tmp/bad" && echo extra >>"$tmp/bad/hatchet.dump"
  tar -cf "$tmp/bad.tar" -C "$tmp/bad" manifest.json mandately.dump mandately.toc hatchet.dump hatchet.toc \
    hatchet-config.tar state.tar
  if run_fake deploy/restore.sh --replace "$tmp/bad.tar" >"$tmp/fr.out" 2>&1; then
    bad "restore.sh restored a file that differs from its manifest"
  else
    grep -q 'hatchet.dump differs from the manifest' "$tmp/fr.out" && ok "restore.sh stops on a file the manifest disowns" \
      || bad "restore.sh stopped without naming the file: $(cat "$tmp/fr.out")"
  fi
else
  bad "backup.sh against the stand-in: $(cat "$tmp/fb.out")"
fi

# The upload reads the file's size back from the bucket; a copy cut short fails the backup.
mkdir "$tmp/up"
head -c 4096 /dev/urandom >"$tmp/up/mandately-20261116T023000Z.tar.gpg"
up() { ( . deploy/lib.sh; PATH="$fake/bin:$PATH" FAKE="$fake" BACKUP_S3_URI=s3://bucket/backups/ BACKUP_S3_ENDPOINT='' \
  upload "$tmp/up/mandately-20261116T023000Z.tar.gpg" ) >"$tmp/up.out" 2>&1; }
up && cmp -s "$tmp/up/mandately-20261116T023000Z.tar.gpg" "$fake/s3/mandately-20261116T023000Z.tar.gpg" \
  && ok "upload copies the backup and reads its size back" || bad "upload: $(cat "$tmp/up.out")"
if FAKE_S3_SHORT=1 up; then
  bad "upload passed a copy the bucket holds short"
else
  grep -q 'not the 4096 bytes written here' "$tmp/up.out" && ok "upload stops on a copy the bucket holds short" \
    || bad "upload stopped without naming the size: $(cat "$tmp/up.out")"
fi

# --- the compose file, without Docker --------------------------------------------------------------------------------
python3 - "$tmp" <<'PY' && ok "compose: every mount is in deploy/, every service the scripts stop or start exists" \
  || bad "compose: a mount or a service the scripts name is missing"
import re, sys
from pathlib import Path
import yaml
deploy = Path("deploy")
compose = yaml.safe_load((deploy / "compose.yml").read_text())
services = set(compose["services"])
for name, svc in compose["services"].items():
    for v in svc.get("volumes", []):
        src = v.split(":", 1)[0]
        if src.startswith("."):
            assert (deploy / src).exists(), f"{name} mounts {src}, which is not in deploy/"
for f in ("restore.sh", "rehearse.sh"):
    for line in re.findall(r"dc stop ([a-z ]+)", (deploy / f).read_text()):
        assert set(line.split()) <= services, f"{f} stops {line}"
    named = re.findall(r"services(?:\+)?=\(([a-z ]+)\)", (deploy / f).read_text())
    assert all(set(n.split()) <= services for n in named), f"{f} starts {named}"
PY

# The entrypoint runs `mand dashboards` with the state volume and its interval, and the read-only verbs with the state.
sed "s|^repo=/work/rules|repo=$tmp/rules|; s|/state/waiting|$tmp/state/waiting|" deploy/entrypoint.sh >"$tmp/entrypoint.sh"
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
git init -q -b main "$tmp/origin"
git -C "$tmp/origin" commit -q --allow-empty -m empty
git clone -q "$tmp/origin" "$tmp/rules"
mkdir -p "$tmp/mandbin"
printf '#!/bin/sh\necho "mand $*"\n' >"$tmp/mandbin/mand"
chmod +x "$tmp/mandbin/mand"
# Until the rules are on main the watch and the dashboards wait, with a marker the healthchecks read, and start by
# themselves when .mandately/people.yml appears: `mand up` runs once (STK-3080).
waited=$(PATH="$tmp/mandbin:$PATH" MANDATELY_RULES_WAIT_EVERY=1 timeout 3 sh "$tmp/entrypoint.sh" watch || true)
if [ -f "$tmp/state/waiting-watch" ] && printf %s "$waited" | grep -q "Waiting for your rules: .mandately/people.yml is not on main yet"; then
  mkdir -p "$tmp/origin/.mandately" && : >"$tmp/origin/.mandately/people.yml"
  git -C "$tmp/origin" add .mandately && git -C "$tmp/origin" commit -q -m rules
  started=$(PATH="$tmp/mandbin:$PATH" MANDATELY_RULES_WAIT_EVERY=1 MANDATELY_TAKE_EVERY=1 timeout 10 sh "$tmp/entrypoint.sh" watch)
  sleep 1
  printf '%s\n' "$started" | grep -qx "mand -C $tmp/rules watch --state /state" \
    && [ ! -e "$tmp/state/waiting-watch" ] \
    && ok "the entrypoint waits for the rules on main, then starts the watch" || bad "the entrypoint after the rules merged: $started"
else
  bad "the entrypoint did not wait for the rules on main: $waited"
fi

# The baseline loop beside the watch (STK-4595): each pass it runs `mand schedule --take`, which runs a person's Run now
# on the baseline job once and says the loop runs; it tries `baseline --if-none` once an hour while that fails, and it
# ends with the watch. The stub's take runs the Run now that waits (the file asked) and drops it, as core.queue does.
mkdir -p "$tmp/loopbin"
cat >"$tmp/loopbin/mand" <<EOF
#!/bin/sh
echo "\$*" >>"$tmp/loop.log"
case "\$*" in
  *" baseline --state /state --if-none") exit 1 ;;
  *" schedule --state /state --take") if [ -f "$tmp/asked" ]; then rm -f "$tmp/asked"; echo replaced >>"$tmp/loop.log"; fi ;;
  *" watch --state /state") sleep 4 ;;
esac
EOF
chmod +x "$tmp/loopbin/mand"
: >"$tmp/asked"
PATH="$tmp/loopbin:$PATH" MANDATELY_TAKE_EVERY=1 timeout 20 sh "$tmp/entrypoint.sh" watch >/dev/null
sleep 2
passes=$(grep -c -- "^-C $tmp/rules schedule --state /state --take$" "$tmp/loop.log")
ended=$(wc -l <"$tmp/loop.log")
sleep 2
[ "$passes" -ge 3 ] && [ "$(grep -c -- 'baseline --state /state --if-none$' "$tmp/loop.log")" = 1 ] \
  && [ "$(grep -c '^replaced$' "$tmp/loop.log")" = 1 ] && [ ! -e "$tmp/asked" ] \
  && [ "$(wc -l <"$tmp/loop.log")" = "$ended" ] \
  && ok "the baseline loop takes a Run now once on its passes, tries the baseline hourly and ends with the watch" \
  || bad "the baseline loop: $(tr '\n' '|' <"$tmp/loop.log")"

# A rules repository whose default branch is master waits for its rules on master, says why while it waits, and starts.
git init -q -b master "$tmp/origin-master"
git -C "$tmp/origin-master" commit -q --allow-empty -m empty
git clone -q "$tmp/origin-master" "$tmp/rules-master"
sed "s|^repo=/work/rules|repo=$tmp/rules-master|; s|/state/waiting|$tmp/state-master/waiting|" deploy/entrypoint.sh >"$tmp/entrypoint-master.sh"
waited=$(PATH="$tmp/mandbin:$PATH" MANDATELY_RULES_WAIT_EVERY=1 timeout 3 sh "$tmp/entrypoint-master.sh" watch || true)
if [ -f "$tmp/state-master/waiting-watch" ] && printf %s "$waited" | grep -q "is not on master yet"; then
  mkdir -p "$tmp/origin-master/.mandately" && : >"$tmp/origin-master/.mandately/people.yml"
  git -C "$tmp/origin-master" add .mandately && git -C "$tmp/origin-master" commit -q -m rules
  started=$(PATH="$tmp/mandbin:$PATH" MANDATELY_RULES_WAIT_EVERY=1 MANDATELY_TAKE_EVERY=1 timeout 10 sh "$tmp/entrypoint-master.sh" watch)
  sleep 1
  printf '%s\n' "$started" | grep -qx "mand -C $tmp/rules-master watch --state /state" \
    && [ ! -e "$tmp/state-master/waiting-watch" ] \
    && ok "the entrypoint waits for the rules on a master default branch, then starts the watch" \
    || bad "the entrypoint after the rules merged on master: $started"
else
  bad "the entrypoint did not wait for the rules on master: $waited"
fi

# An origin it cannot reach is named, not waited on silently.
git -C "$tmp/rules-master" remote set-url origin "$tmp/no-such-origin"
waited=$(PATH="$tmp/mandbin:$PATH" MANDATELY_RULES_WAIT_EVERY=1 timeout 3 sh "$tmp/entrypoint-master.sh" watch || true)
printf %s "$waited" | grep -q "cannot reach origin" \
  && ok "the entrypoint says why it waits when origin cannot be reached" || bad "the entrypoint hid why it waits: $waited"

[ "$(PATH="$tmp/mandbin:$PATH" sh "$tmp/entrypoint.sh" dashboards --once)" \
  = "mand -C $tmp/rules dashboards --state /state --once" ] \
  && [ "$(PATH="$tmp/mandbin:$PATH" sh "$tmp/entrypoint.sh" health --json)" = "mand -C $tmp/rules health --state /state --json" ] \
  && ok "the entrypoint runs dashboards and health with the state volume" || bad "the entrypoint's dashboards or health"

# The dashboards service is healthy while its last write is under an hour old.
health=$(python3 -c 'import yaml; print(yaml.safe_load(open("deploy/compose.yml"))["services"]["dashboards"]["healthcheck"]["test"][-1])')
stamp() { printf '{"at": "%s", "rows": 1}\n' "$(date -u -d "$1" +%Y-%m-%dT%H:%M:%S+00:00)" >"$tmp/dashboards.json"; }
check() { python3 -c "${health//\/state\//$tmp/}"; }
stamp "-10 minutes"
if check; then
  stamp "-2 hours"
  check && bad "the dashboards' healthcheck passed a write 2 hours old" || ok "the dashboards' healthcheck reads its last write"
  : >"$tmp/waiting-dashboards"
  check && ok "the dashboards' healthcheck passes while it waits for the rules" || bad "the dashboards' healthcheck failed while it waits"
  rm -f "$tmp/waiting-dashboards"
else
  bad "the dashboards' healthcheck failed a write 10 minutes old"
fi

# --- the Postgres leg ----------------------------------------------------------------------------------------------
# Server binaries from pg_config, or from DEPLOY_TEST_PGBIN (a folder holding initdb, pg_ctl and postgres); psql,
# pg_dump and pg_restore from PATH.
pgbin="${DEPLOY_TEST_PGBIN:-}"
if [ -z "$pgbin" ] && command -v pg_config >/dev/null 2>&1; then pgbin=$(pg_config --bindir); fi
if [ -n "$pgbin" ] && [ -x "$pgbin/initdb" ] && [ -x "$pgbin/pg_ctl" ]; then
  pgdata="$tmp/pg" sock="$tmp/sock"
  mkdir -p "$sock"
  "$pgbin/initdb" -D "$pgdata" -U postgres -A trust >/dev/null
  "$pgbin/pg_ctl" -D "$pgdata" -o "-k $sock -c listen_addresses=''" -w start >/dev/null
  export PGHOST="$sock" PGUSER=postgres
  export HATCHET_DB_PASSWORD=h1 MANDATELY_DB_PASSWORD=m1 GRAFANA_DB_PASSWORD=g1
  bash deploy/postgres-init.sh >/dev/null || bad "postgres-init.sh"
  [ "$(psql -At -U grafana -d mandately -c 'SELECT 1')" = 1 ] || bad "Grafana's login cannot reach the mandately database"
  psql -q -U grafana -d mandately -c 'CREATE TABLE grafana_wrote (id int)' 2>/dev/null \
    && bad "Grafana's login may create a table in the mandately database"
  psql -q -U grafana -d hatchet -c 'SELECT 1' 2>/dev/null && bad "Grafana's login reaches the hatchet database"
  # Hatchet's shape: a plain table and a table partitioned by day, with 2 partitions.
  psql -q -d hatchet -v ON_ERROR_STOP=1 <<'SQL' || bad "seeding the hatchet database"
SET ROLE hatchet;
CREATE TABLE jobs (id int PRIMARY KEY);
INSERT INTO jobs SELECT generate_series(1, 300);
CREATE TABLE v1_task (id bigint, inserted_at date NOT NULL) PARTITION BY RANGE (inserted_at);
CREATE TABLE v1_task_20261115 PARTITION OF v1_task FOR VALUES FROM ('2026-11-15') TO ('2026-11-16');
CREATE TABLE v1_task_20261116 PARTITION OF v1_task FOR VALUES FROM ('2026-11-16') TO ('2026-11-17');
INSERT INTO v1_task SELECT g, DATE '2026-11-15' + (g % 2) FROM generate_series(1, 50) g;
SQL
  # The stack's own functions, with `dc exec -T postgres` run here instead of in the container.
  printf '%s\n' 'dc() { [ "$1 $2 $3" = "exec -T postgres" ] || return 1; shift 3; "$@"; }' >"$tmp/local-dc.sh"
  # pg_dump makes a table before it starts, as Hatchet adding a partition during the backup would.
  mkdir "$tmp/shim"
  printf '#!/bin/sh\npsql -q -d hatchet -c "CREATE TABLE made_during_the_backup (id int)" && exec %s "$@"\n' \
    "$(command -v pg_dump)" >"$tmp/shim/pg_dump"
  chmod +x "$tmp/shim/pg_dump"
  counted=$(PATH="$tmp/shim:$PATH"; . deploy/lib.sh; . "$tmp/local-dc.sh"; dump_counted hatchet "$tmp/hatchet.dump")
  live=$( . deploy/lib.sh; . "$tmp/local-dc.sh"; table_count hatchet)
  [ "$counted" = 4 ] && [ "$live" = 5 ] \
    && ok "dump_counted counts the dump's own snapshot: 4 tables, the one made during the backup left out" \
    || bad "dump_counted counted ${counted:-nothing}, the live database has ${live:-nothing}; want 4 and 5"
  pg_restore --list "$tmp/hatchet.dump" >"$tmp/hatchet.toc"
  [ "$(grep -c ' TABLE ATTACH ' "$tmp/hatchet.toc")" = 2 ] \
    || bad "the dump lists no TABLE ATTACH per partition, so this leg tests nothing"
  grep -q made_during_the_backup "$tmp/hatchet.toc" && bad "the dump holds the table made after its snapshot"
  pg_restore -f /dev/null "$tmp/hatchet.dump" || bad "a full read of the dump"
  psql -q -d postgres -c "DROP DATABASE hatchet WITH (FORCE)" -c "CREATE DATABASE hatchet OWNER hatchet"
  pg_restore -d hatchet --role=hatchet --no-owner --no-acl --exit-on-error "$tmp/hatchet.dump" || bad "pg_restore"
  restored=$( . deploy/lib.sh; . "$tmp/local-dc.sh"; table_count hatchet)
  [ "$restored" = "$counted" ] && ok "the restored database has the tables the backup counted, partitions included" \
    || bad "the restored database has ${restored} tables; the backup counted ${counted}"
  [ "$(psql -At -d hatchet -c 'SELECT count(*) FROM jobs')" = 300 ] || bad "the restored table lost rows"
  [ "$(psql -At -d hatchet -c 'SELECT count(*) FROM v1_task_20261116')" = 25 ] || bad "a restored partition lost rows"
  [ "$(psql -At -d hatchet -c "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tableowner <> 'hatchet'")" = 0 ] \
    || bad "a restored table is not owned by the service's role"
  "$pgbin/pg_ctl" -D "$pgdata" -w stop >/dev/null
  ok "the Postgres leg ($("$pgbin/postgres" --version)): init, a counted dump, a restore as the service's role"
else
  echo "Postgres server binaries (initdb, pg_ctl) not installed: the Postgres leg skipped"
fi

[ "$fail" = 0 ] && echo "deploy: all checks passed"
exit "$fail"

#!/usr/bin/env python3
# SPDX-License-Identifier: BUSL-1.1
"""Backup and restore of the mandately service's state folder: the SQLite ledger and the files beside it.

Runs inside the mandately image (backup.sh and restore.sh call it with `docker compose run`), or anywhere the
`mandately` package is importable.

  snapshot STATE            a tar on stdout: an online copy of every ledger in STATE (SQLite's backup API, the same
                            one `sqlite3 .backup` uses, never a copy of a live file), the other files in STATE, and
                            state-manifest.json with each ledger's table counts, last seq and hash, and chain check
  restore STATE [--replace] read that tar on stdin into STATE, then check it against its manifest; refuses a STATE
                            that already holds a ledger unless --replace
  verify STATE MANIFEST     check STATE against a state-manifest.json; exit 1 on any difference
  summary STATE             the manifest for STATE as it is now, on stdout (what a rehearsal compares)
  has-data STATE            exit 0 when STATE holds a ledger, 1 when it does not
  ledger-describe           the Postgres ledger at $MANDATELY_LEDGER_URL for the backup's manifest: reads on stdin
                            what backup.sh counted in the dump's snapshot (lib.sh LEDGER_SQL), adds the hash chain's
                            check, and prints it as one JSON line; `null` when the snapshot held no ledger
  ledger-check              read a backup's manifest.json on stdin and check the Postgres ledger at
                            $MANDATELY_LEDGER_URL against its "ledger": rows per table, last entry and hash chain;
                            exit 1 on any difference, 0 when they match or the backup holds no Postgres ledger

The blobless git clones the watch keeps (STATE/git) are left out: the next pass fetches them again. A ledger kept in
Postgres (MANDATELY_LEDGER_URL) is in the mandately database's dump; the ledger-* commands check it.
"""
from __future__ import annotations

import io
import json
import os
import shutil
import sqlite3
import sys
import tarfile
import tempfile
from pathlib import Path

MANIFEST = "state-manifest.json"
SKIP_DIRS = {"git"}                       # caches the watch rebuilds
DB_SUFFIXES = (".db",)
DB_COMPANIONS = ("-wal", "-shm", "-journal")
EXTRACT = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}     # Python 3.12 has it; _safe_members checks too


def _ledgers(state: Path) -> list[Path]:
    return sorted(p for p in state.rglob("*") if p.is_file() and p.suffix in DB_SUFFIXES and not _skipped(state, p))


def _skipped(state: Path, p: Path) -> bool:
    rel = p.relative_to(state).parts
    return bool(rel) and rel[0] in SKIP_DIRS


def _companion(p: Path) -> bool:
    return any(p.name.endswith(s) and p.name[: -len(s)].endswith(DB_SUFFIXES) for s in DB_COMPANIONS)


def describe(db: Path) -> dict:
    """What a ledger file holds: rows per table, its schema version, its last seq and hash, and its chain check."""
    from mandately.core import migrations
    from mandately.evidence import chain

    con = sqlite3.connect(str(db))      # not mode=ro: a WAL ledger with no -shm beside it would not open
    con.execute("PRAGMA query_only = ON")
    try:
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        out: dict = {"tables": {t: con.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in tables}}
        if "meta" in tables:
            r = con.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()
            out["schema_version"] = r[0] if r else None
        if "transitions" in tables:
            last = con.execute("SELECT seq, hash FROM transitions ORDER BY seq DESC LIMIT 1").fetchone()
            out["last_seq"], out["last_hash"] = (last[0], last[1] or "") if last else (0, "")
            # read at the file's own schema (core.migrations `entries`); what retention left, the chain steps over
            out["chain"] = chain.verify(migrations.entries(con.execute, erased="erased" in tables),
                                        refill=migrations.fill)
        return out
    finally:
        con.close()


def summary(state: Path) -> dict:
    return {"ledgers": {str(p.relative_to(state)): describe(p) for p in _ledgers(state)}}


def _online_copy(src: Path, dst: Path) -> None:
    """A consistent copy of a ledger that may be written while it runs, as one file with no -wal beside it."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    s = sqlite3.connect(str(src))
    d = sqlite3.connect(str(dst))
    try:
        s.backup(d)
        d.execute("PRAGMA journal_mode=DELETE")     # the copy is one file; the ledger turns WAL on when it opens it
        d.commit()
    finally:
        d.close()
        s.close()


def snapshot(state: Path, out) -> None:
    if not state.is_dir():
        raise SystemExit(f"No state folder at {state}.")
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "state"
        copy.mkdir()
        for p in sorted(state.rglob("*")):
            if _skipped(state, p) or _companion(p) or p.is_symlink():
                continue
            rel = p.relative_to(state)
            if p.is_dir():
                (copy / rel).mkdir(parents=True, exist_ok=True)
            elif p.suffix in DB_SUFFIXES:
                _online_copy(p, copy / rel)
            elif p.is_file():
                (copy / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, copy / rel)
        manifest = json.dumps(summary(copy), indent=1, sort_keys=True).encode()
        with tarfile.open(fileobj=out, mode="w|") as tar:
            info = tarfile.TarInfo(MANIFEST)
            info.size, info.mode = len(manifest), 0o600
            tar.addfile(info, io.BytesIO(manifest))
            for p in sorted(copy.rglob("*")):
                tar.add(p, arcname=str(Path("state") / p.relative_to(copy)), recursive=False)


def differences(state: Path, manifest: dict) -> list[str]:
    """Where STATE differs from the manifest; empty when it matches and every chain holds."""
    now = summary(state)["ledgers"]
    want = manifest.get("ledgers", {})
    out = []
    for name in sorted(set(want) | set(now)):
        if name not in now:
            out.append(f"{name} is missing")
            continue
        if name not in want:
            out.append(f"{name} is not in the backup")
            continue
        out += compare(name, want[name], now[name])
    return out


def compare(name: str, a: dict, b: dict) -> list[str]:
    """Where the ledger `b` differs from `a`, the backup's description of it, and where `b`'s chain breaks."""
    out = []
    for t in sorted(set(a.get("tables", {})) | set(b.get("tables", {}))):
        x, y = a.get("tables", {}).get(t), b.get("tables", {}).get(t)
        if x != y:
            out.append(f"{name}: table {t} has {y} rows, the backup had {x}")
    for key in ("schema_version", "last_seq", "last_hash"):
        if key == "schema_version" and a.get(key) is None:
            continue        # a backup made before the schema was read recorded None
        if a.get(key) != b.get(key):
            out.append(f"{name}: {key} is {b.get(key)!r}, the backup had {a.get(key)!r}")
    return out + [f"{name}: {p}" for p in b.get("chain", [])]


# --- a ledger in Postgres ------------------------------------------------------------------------------------------
LEDGER_TABLES = ("erased", "meta", "rows", "transitions")
POSTGRES = "the Postgres ledger"


def _url() -> str:
    url = os.environ.get("MANDATELY_LEDGER_URL")
    if not url:
        raise SystemExit("MANDATELY_LEDGER_URL is not set in the mandately service, so the ledger in the mandately "
                         "database cannot be checked. Set it as deploy/compose.yml does, then run this again.")
    return url


def describe_postgres(url: str) -> dict | None:
    """What the Postgres ledger at `url` holds, in describe()'s shape: rows per table, its schema version, its last seq
    and hash, and its chain check. None when the database holds no ledger. Opening a current ledger writes nothing."""
    from mandately.adapters.postgres import PostgresLedger, schema_of
    from mandately.core import migrations
    from mandately.evidence import chain

    if schema_of(url) is None:
        return None
    led = PostgresLedger(url)

    def one(sql: str):
        return led.db.execute(sql).fetchone()
    try:
        out: dict = {"tables": {t: one(f"SELECT count(*) FROM {t}")[0] for t in LEDGER_TABLES}}
        r = one("SELECT value FROM meta WHERE key = 'schema'")
        out["schema_version"] = r[0] if r else None
        last = one("SELECT seq, hash FROM transitions ORDER BY seq DESC LIMIT 1")
        out["last_seq"], out["last_hash"] = (last[0], last[1] or "") if last else (0, "")
        out["chain"] = chain.verify(led.chain(), refill=migrations.fill)
        return out
    finally:
        led.close()


def ledger_describe(counted: str) -> dict | None:
    """The manifest's "ledger": what the dump's snapshot counted, with the chain's check read from the ledger now.
    The chain only grows while the watch runs, so a break in the snapshot's part is a break now."""
    if not counted.strip():
        return None
    out = json.loads(counted)
    now = describe_postgres(_url())
    out["chain"] = now["chain"] if now else ["the ledger is gone from the database since the dump"]
    return out


def ledger_check(manifest: dict) -> list[str]:
    """Where the Postgres ledger now differs from the backup's "ledger"; [] when it matches or there is none."""
    want = manifest.get("ledger")
    if not want:
        return []
    now = describe_postgres(_url())
    if now is None:
        return [f"{POSTGRES} is missing from the mandately database"]
    return compare(POSTGRES, want, now)


def has_data(state: Path) -> bool:
    return state.is_dir() and bool(_ledgers(state))


def _safe_members(tar: tarfile.TarFile):
    for m in tar:
        parts = Path(m.name).parts
        if m.name.startswith("/") or ".." in parts or not (m.isfile() or m.isdir()):
            raise SystemExit(f"The backup holds an entry that cannot be restored safely: {m.name}")
        yield m


def restore(state: Path, src, replace: bool) -> list[str]:
    if has_data(state) and not replace:
        raise SystemExit(f"{state} already holds a ledger. Nothing was changed. "
                         "To overwrite it with the backup, run again with --replace.")
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(fileobj=src, mode="r|") as tar:
            for m in _safe_members(tar):
                tar.extract(m, tmp, set_attrs=False, **EXTRACT)
        manifest_file = Path(tmp) / MANIFEST
        if not manifest_file.is_file():
            raise SystemExit(f"The backup has no {MANIFEST}, so it cannot be checked. Nothing was changed.")
        manifest = json.loads(manifest_file.read_text())
        state.mkdir(parents=True, exist_ok=True)
        for p in list(state.iterdir()):
            shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
        restored = Path(tmp) / "state"
        if restored.is_dir():
            for p in restored.iterdir():
                shutil.move(str(p), str(state / p.name))
    _private(state)
    return differences(state, manifest)


def _private(folder: Path) -> None:
    """The same modes `mand` keeps: folders 0700, files 0600."""
    for p in (folder, *folder.rglob("*")):
        if not p.is_symlink():
            os.chmod(p, 0o700 if p.is_dir() else 0o600)


def main(argv: list[str]) -> int:
    if argv[:1] == ["ledger-describe"]:
        print(json.dumps(ledger_describe(sys.stdin.read()), sort_keys=True))
        return 0
    if argv[:1] == ["ledger-check"]:
        manifest = json.load(sys.stdin)
        diff = ledger_check(manifest)
        for d in diff:
            print(f"Differs from the backup: {d}", file=sys.stderr)
        if not manifest.get("ledger"):
            print("The backup holds no Postgres ledger: its ledger is the state folder's.", file=sys.stderr)
        elif not diff:
            print("The Postgres ledger matches the backup: counts, last entries and hash chain.", file=sys.stderr)
        return 1 if diff else 0
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    cmd, state = argv[0], Path(argv[1])
    if cmd == "snapshot":
        snapshot(state, sys.stdout.buffer)
        return 0
    if cmd == "restore":
        diff = restore(state, sys.stdin.buffer, "--replace" in argv[2:])
    elif cmd == "verify" and len(argv) == 3:
        diff = differences(state, json.loads(Path(argv[2]).read_text()))
    elif cmd == "summary":
        print(json.dumps(summary(state), indent=1, sort_keys=True))
        return 0
    elif cmd == "has-data":
        return 0 if has_data(state) else 1
    else:
        print(__doc__, file=sys.stderr)
        return 2
    for d in diff:
        print(f"Differs from the backup: {d}", file=sys.stderr)
    if not diff:
        print("The state folder matches the backup: counts, last entries and hash chain.", file=sys.stderr)
    return 1 if diff else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

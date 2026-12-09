# SPDX-License-Identifier: BUSL-1.1
"""`mand replay`: one decision table read old against new over a signed export of your ledger, record by record
(core.replay). The old side is a commit of Mandately's own repository (`--at`), the new side this checkout. Each side
runs in a Python of its own, with its own code, over its own copy of the export. Exits 1 when a record differs.
`cli/__init__.py` only registers it."""
from __future__ import annotations

import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime
from pathlib import Path

from mandately.cli.common import _day, _out, _root
from mandately.cli.local import CliError

SHA = re.compile(r"^[0-9a-f]{7,40}$")


def options(verb, rules_opts) -> None:
    p = verb("replay")
    p.add_argument("export", help="the export's folder, as mand export writes it")
    p.add_argument("--table", required=True, metavar="NAME", help="the table to read, such as loop")
    p.add_argument("--at", required=True, metavar="SHA", help="the old commit of Mandately, such as main's")
    p.add_argument("--code", metavar="DIR",
                   help="the Mandately checkout that holds the old commit (default: the one this mand runs from)")
    p.add_argument("--rules", metavar="DIR",
                   help="your rules folder (default: .mandately/ in this repository)")
    p.add_argument("--old-rules", metavar="DIR", help="the rules the old side reads (default: --rules)")
    p.add_argument("--allowed-signers", metavar="FILE",
                   help="check the export's signature against your team's published key first")
    p.add_argument("--json", action="store_true", help="print every difference as JSON")


def _n(count: int, one: str, many: str) -> str:
    return f"{count:,} {one if count == 1 else many}"


def _git(code: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(code), *args], capture_output=True, stdin=subprocess.DEVNULL)


def old_source(code: Path, sha: str, into: Path) -> Path:
    """`src/` of Mandately at `sha` in the checkout `code`, written under `into`: its `src` folder."""
    from mandately.cli.local import CliError
    got = _git(code, "rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}")
    if got.returncode:
        raise CliError(f"{code} holds no commit {sha}. Fetch it there, or name another checkout with --code.")
    arc = _git(code, "archive", "--format=tar", sha, "src/mandately")
    if arc.returncode:
        raise CliError(f"git could not read src/mandately at {sha}: "
                       f"{arc.stderr.decode(errors='replace').strip()[-300:]}")
    with tarfile.open(fileobj=io.BytesIO(arc.stdout)) as tar:
        tar.extractall(into, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
    return into / "src"


def run_side(src: Path, own: Path | None, newer: Path, folder: Path, rules: Path, table: str, work: Path) -> dict:
    """One side's decisions (core.replay `side`), read in a Python of its own with `mandately` from `src`."""
    from mandately.cli.local import CliError
    from mandately.core import replay
    work.mkdir(parents=True)
    out = work / "decisions.json"
    r = subprocess.run([sys.executable, "-c", replay.BOOT, str(src), str(own or ""), str(newer), str(folder),
                        str(rules), table, str(out), str(work)], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, cwd=work)
    if r.returncode or not out.is_file():
        lines = (r.stderr or r.stdout).strip().splitlines()
        raise CliError(f"The side at {src} could not read the {table} table: {lines[-1] if lines else r.returncode}")
    doc = json.loads(out.read_text())
    doc["reader"] = json.loads(r.stdout.strip().splitlines()[-1])["reader"]
    return doc


def _holds(d: dict | None) -> str:
    if d is None:
        return "no decision"
    facts = ", ".join(f"{k} {'yes' if v is True else 'no' if v is False else v}" for k, v in sorted(d["holds"].items()))
    return f"{d['verdict']} ({facts}): {d['row']}"


def cmd_replay(args) -> int:
    from mandately.cli import local
    from mandately.core import replay
    from mandately.evidence import export
    sha = args.at.strip().lower()
    if not SHA.match(sha):
        raise CliError(f"{args.at} is not a commit. Give 7 to 40 characters of its sha, such as 3a58d8da.", 2)
    if args.table not in replay.TABLES:
        raise CliError(f"No reader for the {args.table} table. Tables: {', '.join(sorted(replay.TABLES))}.", 2)
    folder = Path(args.export).expanduser().resolve()
    if not (folder / export.MANIFEST).is_file():
        raise CliError(f"{folder} holds no export. Name the folder mand export wrote.")
    if args.allowed_signers:
        problems = export.verify(folder, Path(args.allowed_signers).expanduser())
        if problems:
            raise CliError(f"The export does not verify: {problems[0]}.")
    newer = Path(replay.__file__).resolve()
    new_src = newer.parents[2]
    code = Path(args.code).expanduser().resolve() if args.code else local.repo_root(new_src)
    if code is None:
        raise CliError("This mand runs from no checkout. Name a Mandately checkout with --code.")
    rules = Path(args.rules).expanduser().resolve() if args.rules else _root(args) / ".mandately"
    old_rules = Path(args.old_rules).expanduser().resolve() if args.old_rules else rules
    for d in {rules, old_rules}:
        if not d.is_dir():
            raise CliError(f"No rules folder at {d}. Name yours with --rules.")
    with tempfile.TemporaryDirectory(prefix="mand-replay-") as t:
        t = Path(t)
        old_src = old_source(code, sha, t / "old")
        own = old_src / "mandately" / "core" / replay.FILE
        old = run_side(old_src, own if own.is_file() else None, newer, folder, old_rules, args.table, t / "old-side")
        new = run_side(new_src, newer, newer, folder, rules, args.table, t / "new-side")
    try:
        got = replay.compare(old, new)
    except replay.ReplayError as e:
        raise CliError(str(e)) from e
    if args.json:
        _out(json.dumps({"table": args.table, "old": sha, "new": str(new_src), "counts": new["counts"], **got},
                        indent=1, sort_keys=True))
        return 1 if got["differences"] else 0
    c = new["counts"]
    when = c.get("exported_at")
    when = f" of {_day(datetime.fromisoformat(when))} at {datetime.fromisoformat(when):%H:%M} UTC" if when else ""
    _out(f"Replayed the {args.table} table on the export{when}: {_n(c['rows'], 'row', 'rows')} and "
         f"{_n(c['transitions'], 'transition', 'transitions')}, {_n(c['erased'], 'entry', 'entries')} removed by "
         "retention and stepped over.")
    _out(f"Old: {sha} in {code}. New: {new_src}.")
    if old["reader"] != "own":
        _out(f"The old commit has no reader for the {args.table} table, so it read it with this checkout's "
             "reader and its own engine.")
    for d in got["differences"]:
        at = (d["old"] or d["new"])["at"]
        _out(f"  {d['record']}, {at}")
        _out(f"    old: {_holds(d['old'])}")
        _out(f"    new: {_holds(d['new'])}")
    _out(f"{_n(got['records'], 'record', 'records')}: {got['same']:,} the same, "
         f"{len(got['differences']):,} different.")
    return 1 if got["differences"] else 0


COMMANDS = {"replay": cmd_replay}

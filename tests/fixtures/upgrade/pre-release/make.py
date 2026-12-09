"""Write the pre-release fixture beside this file: a team's rules (`rules/`), its SQLite ledger (`ledger.db`), and what
the pre-release itself reads from them (`expected.json`), which tests/test_upgrade.py holds every later version to.

The pre-release is main at 1249ec9 (STK-2695, 4 November 2026, never published): ledger schema 3, rules format 1. Run
this with that code importable, never the head code, so the fixture is what it wrote:

    git worktree add /tmp/mpre 1249ec9 && python -m venv /tmp/mpre-venv && /tmp/mpre-venv/bin/pip install /tmp/mpre
    /tmp/mpre-venv/bin/python tests/fixtures/upgrade/pre-release/make.py

It uses only what the pre-release has: the default pack, `policy.load`, `engine.apply`, `retention.apply`, cursors and marks. Everything
is dated, so a run writes the same ledger again. The repository ignores `*.db`: a new version's fixture adds its
ledger with `git add -f`.
"""
from __future__ import annotations

import dataclasses
import json
import shutil
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from mandately.core import engine, policy, retention
from mandately.core.events import Actor, Event
from mandately.core.ledger import SCHEMA_VERSION, SQLiteLedger

HERE = Path(__file__).resolve().parent
T0 = datetime(2026, 11, 16, 9, tzinfo=timezone.utc)
ANN, BO = Actor("ann@wexby.test", "Ann"), Actor("bo@wexby.test", "Bo")
CLAUDE = Actor("claude", "Claude", "agent")


def rules(into: Path) -> None:
    """The default pack, as `mand init` leaves it for a small team, with a retention period and the pack's prices."""
    pack = Path(policy.__file__).resolve().parent.parent / "packs" / "default"
    into.mkdir()
    for name in (*policy.FILES, "prices.yml"):
        shutil.copy(pack / name, into / name)
    people = (into / "people.yml").read_text()
    for a, b in (("owner: [owner]", "owner: [ann@wexby.test]"), ("  go: []", "  go: [bo@wexby.test]"),
                 ("agents: []", "agents: [claude]")):
        assert a in people, a
        people = people.replace(a, b, 1)
    (into / "people.yml").write_text(people)
    with (into / "lifecycle.yml").open("a") as f:
        f.write("retention:\n  request: 30      # a closed issue, 30 days after it closed\n")


def history(led: SQLiteLedger, pol: policy.PolicySet) -> None:
    def at(minutes: int) -> datetime:
        return T0 + timedelta(minutes=minutes)

    events = [
        Event("board", "issue.created", at(0), "WX-1", ANN, {"title": "Export the weekly report", "impact": "D"}),
        Event("board", "issue.status", at(5), "WX-1", ANN, {"from": "todo", "to": "in_progress"}),
        Event("board", "issue.status", at(60), "WX-1", CLAUDE, {"from": "in_progress", "to": "done"}),
        Event("board", "issue.created", at(10), "WX-2", ANN, {"title": "New pricing page", "impact": "C"}),
        Event("board", "issue.comment", at(20), "WX-2", ANN, {"text": "release"}),
        Event("board", "issue.status", at(21), "WX-2", CLAUDE, {"from": "todo", "to": "in_progress"}),
        Event("git", "pr.opened", at(90), "wexby-labs/web#7", CLAUDE,
              {"repo": "wexby-labs/web", "number": 7, "title": "New pricing page", "paths": ["site/pricing.html"],
               "issue": "WX-2"}),
        Event("git", "pr.comment", at(100), "wexby-labs/web#7", BO, {"text": "go", "edited": False}),
        Event("git", "pr.merged", at(110), "wexby-labs/web#7", BO,
              {"repo": "wexby-labs/web", "number": 7, "paths": ["site/pricing.html"], "merged_by": "bo",
               "issue": "WX-2"}),
        Event("board", "issue.created", at(120), "WX-3", BO, {"title": "Rotate the deploy key", "impact": "A"}),
    ]
    for e in sorted(events, key=lambda e: e.at):
        engine.apply(e, pol, led)
    led.set_cursor("watch:board", at(120))
    led.set_cursor("watch:git", at(110))
    led.set_mark("check:wexby-labs/web#7", "go@" + "a" * 40)
    removed = retention.apply(pol, led, now=at(60) + timedelta(days=31))    # WX-1 closed 31 days before
    assert [r.row_id for r in removed] == ["board:WX-1"], removed


def _plain(v):
    if isinstance(v, datetime):
        return v.isoformat()
    if hasattr(v, "pattern"):
        return v.pattern
    if dataclasses.is_dataclass(v):
        return {f.name: _plain(getattr(v, f.name)) for f in dataclasses.fields(v)}
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v


def read(led: SQLiteLedger, pol: policy.PolicySet) -> dict:
    """What a version reads from the fixture; the test compares the head code's reading with this one."""
    from mandately.evidence import chain
    links = list(led.chain())
    meta = dict(led.db.execute("SELECT key, value FROM meta WHERE key <> 'schema' ORDER BY key").fetchall())
    return {
        "schema": led.db.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()[0],
        "counts": {t: led.db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                   for t in ("rows", "transitions", "erased")},
        "meta": meta,
        "last": [links[-1][0], links[-1][1].hash],
        "chain": chain.verify(links),
        "rows": [_plain(r) for r in led.rows()],
        "transitions": [_plain(t) for t in led.transitions()],
        "policy": {k: v for k, v in _plain(pol).items() if k != "source"},
    }


def main() -> None:
    for name in ("rules", "ledger.db", "ledger.db-wal", "ledger.db-shm", "expected.json"):
        p = HERE / name
        shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)
    rules(HERE / "rules")
    pol = policy.load(HERE / "rules")
    led = SQLiteLedger(HERE / "ledger.db")
    history(led, pol)
    out = read(led, pol)
    assert out["schema"] == SCHEMA_VERSION and out["chain"] == [] and out["counts"]["erased"] > 0, out
    led.db.close()
    con = sqlite3.connect(HERE / "ledger.db")      # fold the -wal into the file, so the fixture is one file
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.close()
    (HERE / "expected.json").write_text(json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    print(f"Wrote {HERE}: schema {out['schema']}, {out['counts']}")


if __name__ == "__main__":
    main()

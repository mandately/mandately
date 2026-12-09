# SPDX-License-Identifier: BUSL-1.1
"""`mand adopt`: where a running team stands in adopting Mandately (core.adoption, STK-3285), and with --preview what
the first writing pass would do, before writes go on. `cli/__init__.py` only registers it.

The preview is the watch's own pass on the ledger (core.adoption `preview`), with every board and git write kept, not
sent, and nothing written to the ledger: once as the pass would run now, and once as it would run after the owner's
`adopt`. It reads the rules and connections the watch reads (merged on main, or with --unmerged the working tree's),
with the board's writes as connections.yml turns them on, or every write when the file turns none on. It reads no
cloud, team chat, bill or zone clone, so test boxes, notices, the day's spend reading and the Lander's pull requests are
not in it. The preview also reads the numbers the rules need from the ledger, as `mand defaults` does over its last
90 days (core.defaults, STK-3228): a team with history sees what its own work took before writes go on, not the pack's
placeholders (STK-3215: an appetite of 12 against items of 16 to 71 runs). It opens no pull request; `mand defaults
--propose` does. --json prints what the stack's page reads: `data`, the one read of both, which the page's Overview
calls through `/api/adoption` with the watch's own connections (cli/overview.py, STK-3397).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from mandately.cli.common import _ledger, _out, _root, _rules, _state
from mandately.cli.local import CliError

SHOWN = 5                       # issue keys shown per rule
NOT_SHOWN = "Not shown: test boxes, team chat notices, the day's spend reading and the Lander's pull requests."


def options(verb, rules_opts) -> None:
    p = verb("adopt")
    p.add_argument("--preview", action="store_true",
                   help="run the watch's pass with every write kept, not sent: as it would run now, and once adopted")
    p.add_argument("--json", action="store_true", help="the preview as JSON, as the stack's page reads it")
    rules_opts(p)


def _keys(keys: list[str]) -> str:
    shown = list(dict.fromkeys(keys))
    more = len(shown) - SHOWN
    return ", ".join(shown[:SHOWN]) + (f" and {more} more" if more > 0 else "")


def _n(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def lines(d: dict) -> list[str]:
    """A pass's preview (core.adoption `Pass.data`) as a person reads it: the counts, the asks by rule, the writes by
    kind and Mandately's own records by rule."""
    out = [", ".join([_n(d["asks"]["total"], "ask", "asks"), _n(d["holds"], "hold", "holds"),
                      _n(d["lifts"], "hold lifted", "holds lifted"), _n(d["closes"], "close", "closes"),
                      _n(d["runs_ended"], "run ended", "runs ended"),
                      _n(d["dispatches"], "item given", "items given"), _n(d["merges"], "merge", "merges"),
                      _n(d["ships"], "deploy", "deploys")]) + "."]
    for rule, a in d["asks"]["by_rule"].items():
        out.append(f"  ask {rule or 'without a rule'}: {a['count']} ({_keys(a['issues'])})")
    for write, w in sorted(d["writes"].items()):
        out.append(f"  write {write}: {w['count']} ({_keys(w['refs'])})")
    for rule, a in d["acts"].items():
        out.append(f"  record {rule}: {a['count']} ({_keys(a['rows'])})")
    return out


def reading(policy, rules: Path, ledger, register, now: datetime) -> dict:
    """The defaults reading (core.defaults) over its default window up to `now`, as `mand defaults` reads it: `lines`
    what that command prints, `numbers` each number that differs from the rules and would be proposed, with its file,
    what the rules say now, what is proposed and its evidence, and `left_out` those whose key could not be edited."""
    from mandately.cli import defaults as cli_defaults
    from mandately.core import defaults as core
    from mandately.core import roles as core_roles
    text = cli_defaults.texts(rules)
    got = core.read(policy, ledger, core_roles.pack() if register is None else register, core.since_default(now), now,
                    text("schedule.yml"))
    files = cli_defaults.edits(got, text)

    def number(x) -> dict:
        return {"kind": x.kind, "name": x.name, "file": x.path, "now": x.now, "proposed": x.proposed,
                "evidence": {"n": x.n, "unit": x.unit, "p50": x.p50, "p90": x.p90, "max": x.max, "top": list(x.top),
                             "note": x.note},
                "line": core.line(x)}
    return {"lines": cli_defaults._say(got),         # its window in words; `at` is its end
            "numbers": [number(x) for x in got.changes if x.file in files],
            "left_out": [number(x) | {"says": cli_defaults.left_line(x)} for x in cli_defaults.left_out(got, files)]}


def reading_lines(d: dict) -> list[str]:
    """The defaults reading (`reading`) as `mand defaults` prints it, then what to run when a number differs."""
    from mandately.cli import defaults as cli_defaults
    return [*d["lines"], *(x["says"] for x in d["left_out"]), f"\n{cli_defaults.closing(len(d['numbers']))}"]


def data(policy, rules: Path, ledger, board=None, forge=None, now: datetime | None = None, roles=None,
         preview: bool = True) -> dict:
    """Where the team stands in adopting, and with `preview` the first writing pass and the defaults reading (module
    docstring): what `mand adopt --preview --json` prints and the stack's page reads (`/api/adoption`), one read for
    both. `rules` is the rules folder the policy came from, `board` and `forge` the connections the pass reads (their
    writes are kept, never sent), `roles` the role register the watch gives its pass. `now` the pass as it runs now,
    `adopted` once adopted, only before an adoption, and `defaults` the reading (`reading`)."""
    from mandately.cli import local
    from mandately.core import adoption, control, watch
    from mandately.core.policy import Writes
    now = now or datetime.now(timezone.utc)
    conns = local.load_connections(rules)
    adopted, wanted = adoption.at(ledger), local.board_adopt(conns)
    issue = control.resolve((conns.get("board") or {}).get("control"), ledger, board)
    out = {"at": now.isoformat(), "adopted_at": adopted.isoformat() if adopted else None,
           "waits": wanted and adopted is None, "control_issue": issue, "shown": SHOWN, "not_shown": NOT_SHOWN}
    if not preview:
        return out
    writes = local.board_writes(conns)
    common = dict(start=now, roles=roles, control_issue=issue, keys=local.load_keys(rules, policy),
                  writes=writes if writes.any else Writes.every(True))
    out["now"] = watch.preview(policy, ledger, board, forge, now, **common).data()
    if adopted is None:
        out["adopted"] = watch.preview(policy, ledger, board, forge, now, adopted=True, **common).data()
    out["defaults"] = reading(policy, rules, ledger, roles, now)
    return out


def cmd_adopt(args) -> int:
    from mandately.cli import local
    root = _root(args)
    policy, rules = _rules(args, root)
    if not local.has_ledger(_state(args, root)):
        raise CliError("No ledger yet. Run mand baseline or mand watch first.")
    ledger, state = _ledger(args, root)
    if not args.preview:
        d = data(policy, rules, ledger, preview=False)
        issue = d["control_issue"]
        word = f"`adopt` on {issue}" if issue else "`adopt` on your control issue"
        if d["adopted_at"] is not None:
            _out(f"Adopted on {datetime.fromisoformat(d['adopted_at']):%d %B %Y, %H:%M} UTC: counts and time "
                 "limits start there.")
        elif d["waits"]:
            _out(f"Not adopted yet. Your connections.yml sets `board.adopt`, so the board's writes stay off until "
                 f"a person who holds `release` says {word}. Run mand adopt --preview first to see what that pass "
                 "would do.")
        else:
            _out(f"Not adopted. Your writes go on as connections.yml says. To adopt a ledger with history, set "
                 f"`board.adopt: true` there, run mand adopt --preview, then say {word}.")
        return 0
    board, forge = local.connect(local.load_connections(rules), local.git_access(root, state), watch=True)
    d = data(policy, rules, ledger, board, forge, roles=local.roles(root, args.unmerged))
    if args.json:
        _out(json.dumps(d, indent=2))
        return 0
    issue = d["control_issue"]
    word = f"`adopt` on {issue}" if issue else "`adopt` on your control issue"
    _out("The first pass with writes on, as it would run now. Nothing was sent or recorded:")
    for line in lines(d["now"]):
        _out(f"  {line}")
    if "adopted" in d:
        _out(f"Once adopted, with {word}, counts and time limits start then, and the same pass does:")
        for line in lines(d["adopted"]):
            _out(f"  {line}")
    else:
        _out(f"Adopted on {datetime.fromisoformat(d['adopted_at']):%d %B %Y, %H:%M} UTC already.")
    _out(NOT_SHOWN)
    _out("")
    for line in reading_lines(d["defaults"]):
        _out(line)
    return 0


COMMANDS = {"adopt": cmd_adopt}

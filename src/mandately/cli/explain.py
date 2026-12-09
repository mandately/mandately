# SPDX-License-Identifier: BUSL-1.1
"""`mand explain`: record why a difference the watch judged on an issue is no fault of your rows (core.proposals
`explain`, STK-3053). The widening on evidence counts a difference as explained by that record only, never by a comment.
`cli/__init__.py` only registers it."""
from __future__ import annotations

from datetime import datetime, timezone

from mandately.cli.common import _ledger, _out, _root, _rules, _state
from mandately.cli.local import CliError


def options(verb, rules_opts) -> None:
    p = verb("explain")
    p.add_argument("issue", help="the issue the watch judged, like WX-12")
    p.add_argument("reason", help="why they differed, in quotes")
    p.add_argument("--event", metavar="ID",
                   help="the comparison you explain, when the issue holds more than one without an explanation")
    p.add_argument("--by", metavar="NAME", help="who explains it, as your people.yml names them (default: git's "
                                                "user.email)")
    rules_opts(p)


def cmd_explain(args) -> int:
    from mandately.cli import local
    from mandately.core import proposals
    root = _root(args)
    policy, _ = _rules(args, root)
    by = (args.by or local.git(root, "config", "user.email", check=False) or "").strip()
    if not by:
        raise CliError("Name who explains it with --by, as your people.yml names them.", 2)
    if not local.has_ledger(_state(args, root)):
        raise CliError("No ledger yet. Run mand baseline or mand watch first.")
    ledger, _ = _ledger(args, root)
    by = policy.person(by)
    try:
        done = proposals.explain(ledger, args.issue.strip(), args.event, by, "agent" if policy.is_agent(by) else
                                 "person", args.reason, datetime.now(timezone.utc))
    except ValueError as e:
        raise CliError(str(e), 2) from e
    d = done.difference
    if done.recorded:
        _out(f"Recorded {d.by}'s explanation of the difference on {d.issue} ({d.event}, {d.table}). The widening "
             "on evidence counts it as explained.")
    else:
        _out(f"The difference on {d.issue} ({d.event}, {d.table}) is explained already, by {d.by}: "
             f"{(d.why or '').rstrip('.')}. Nothing was recorded.")
    if done.waiting:
        _out(f"{done.waiting} more on {d.issue} {'waits' if done.waiting == 1 else 'wait'} for an explanation.")
    return 0


COMMANDS = {"explain": cmd_explain}

# SPDX-License-Identifier: BUSL-1.1
"""`mand notice "<summary>" ["<detail>"]`: what a script of the team's own says through the notice rules (STK-3484).
`cli/__init__.py` only registers it.

Carried over from the control plane's tools/alert.sh, which each of its tools called the same way, a one-line summary
and a few lines of detail. The script says it; core.said keeps it on the ledger; the watch's next pass, or `mand
health --push`, makes it a notice (`job.said`, or `job.empty` with `--kind job.empty`), and the rules in
connections.yml `notify` decide push or hold by its text. So no script carries a webhook or a rule of its own.

With `--found <kind>`, a check of the team's own says what it found now of one kind of finding, each `--subject` one
it found (a box's name, a pull request, a checkout), the summary its words: the whole list in place of the job's last
of that kind, none when it found nothing (core.said `found`, STK-4665). The watch keeps each as a finding row, so a heal
may act on it, and the next list that leaves it out resolves it.

Like alert.sh, it never fails its caller: when the notice cannot be kept (no ledger, the store does not answer) it says
why on stderr and exits 0, so a script that tells a failure still ends with its own exit code, which the schedule
keeps. Run by a scheduled job, it knows the job from MANDATELY_JOB (cli/schedule.py `job_runner`); `--job` names
another.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

from mandately.cli.common import _err, _ledger, _out, _root, _state
from mandately.cli.local import CliError


def options(verb, rules_opts) -> None:
    from mandately.core import said
    p = verb("notice")
    p.add_argument("summary", help="one line: what a person must know")
    p.add_argument("detail", nargs="?", default="", help="a few lines more, cut at 1,500 characters")
    p.add_argument("--kind", choices=said.KINDS, default="job.said",
                   help="job.said (default), or job.empty: it ran and had nothing to do though it should have")
    p.add_argument("--job", help="the job that says it (default: the scheduled job that runs this, if one does)")
    p.add_argument("--found", choices=said.REPORTED, metavar="KIND",
                   help="what a check found now of this kind of finding, in place of its last list: "
                        + ", ".join(said.REPORTED))
    p.add_argument("--subject", action="append", default=[], metavar="NAME",
                   help="with --found: one thing it found, such as a box's name; give it once for each")
    rules_opts(p)


def cmd_notice(args) -> int:
    from mandately.cli import local
    from mandately.core import said
    try:
        root = _root(args)
        if not local.has_ledger(_state(args, root)):
            raise CliError("there is no ledger yet: run mand watch first")
        ledger, _ = _ledger(args, root)
        job = args.job if args.job is not None else os.environ.get("MANDATELY_JOB", "")
        if args.found:
            said.found(ledger, args.found, args.subject, args.summary, job, datetime.now(timezone.utc))
        else:
            said.say(ledger, args.summary, args.detail, args.kind, job, datetime.now(timezone.utc))
    except Exception as e:  # noqa: BLE001 - it never fails its caller: the script's own exit code tells the rest
        _err(f"The notice was not kept ({e}). It said: {args.summary}")
        return 0
    if args.found:
        _out(f"Kept: {len(set(args.subject))} found as {args.found}. The next pass of the watch keeps each as a finding.")
    else:
        _out("Kept. The next pass of the watch, or mand health --push, tells it as your notice rules say.")
    return 0


COMMANDS = {"notice": cmd_notice}

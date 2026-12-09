# SPDX-License-Identifier: BUSL-1.1
"""The command line: `mandately`, alias `mand`. The verbs are the board's own words.

Day one (STK-2618): `start` sets a team's server up from nothing, stopping only for the person, and runs init, up and
the agents' push itself (`cli/start.py`, STK-3079); `ready` checks each piece of the setup in order and names the first
one missing (`cli/ready.py`, STK-2804); `up` starts Mandately's central stack beside the team's own Multica, from the installed package
(`cli/up.py`, STK-2681); `init` asks 3 questions and opens a pull request with the team's rules; `baseline` measures the
team's history from git and the board; `watch` records each new event with what the rules say, and changes nothing;
`page` serves the team's page apart from the watch (`cli/watch.py`, STK-4709);
`report` shows a week's numbers from the ledger, beside last week's and the baseline (STK-2699), with the changes that
came back, learning and the scripts' value formatted by `cli/dashboards.py` (STK-2979); `ledger` says where
the ledger is and how much it holds (every verb opens it through `local.open_ledger`: the SQLite file in the state
folder, or the Postgres ledger at MANDATELY_LEDGER_URL, STK-2958), and with `--kind` one kind's rows, read-only, their
layout a kept contract (STK-3663). The numbers a team
reads first (STK-2700, `cli/dashboards.py`): `headline` shows release to done, cost and oversight hours per merged
change beside the baseline, `health` what needs a person, and `dashboards` writes both into the database the stack's
Grafana reads. Rules on (STK-2617):
`brief`, run by Claude Code's one hook, puts a session's issue and rules back after a compaction (STK-2673); `wake`,
the hook of the user that runs the agents, tells a run that a person's word woke to end (`cli/wake.py`, STK-2833). Agents
(STK-2675): `mcp` is Mandately's MCP server, the twelve tools an agent calls (`cli/mcp.py`), and `agents` checks and
pushes the agents' definitions in `.mandately/agents/` to the board (`cli/agents.py`); `skills` pushes the team's
skills in `skills/` to the board and gives each to the agents whose definition names it (`cli/skills.py`, STK-2732). The
record (STK-2698, `cli/evidence.py`): `retention` removes the closed rows past the rules' retention period, `export`
signs a copy of the ledger and `verify` checks one; `replay` reads one decision table at an old commit and in this
checkout over such a copy, and names each record where they differ (`cli/replay.py`, STK-3625). `explain` records why the rows and a control plane differed on an
issue, the record the widening on evidence counts (`cli/explain.py`, STK-3053). The schedule (STK-2679,
`cli/schedule.py`): `schedule` runs the schedule's jobs on this machine, or hands them to Hatchet; `departure`, its
daily job, asks once for a `ship` on the merged work that waits for one (`cli/departure.py`, STK-3227); `preflight`, a
job of the team's own machine, runs the commands the Shipper asks for before a deploy (`cli/preflight.py`, STK-3458);
`defaults`, its monthly job, reads the numbers the rules need from the ledger and proposes them as one pull request
(`cli/defaults.py`, STK-3228). `adopt` shows where a running team stands in adopting Mandately, and with --preview what the first pass with
writes on would do, sent nowhere, and the numbers the rules need from the ledger (`cli/adopt.py`, STK-3285, STK-3666). Later: release, go, ship, ask.

Each verb's module is imported only when that verb runs, and a command module never imports this one: what the
commands share is `cli/common.py` (STK-3765).
"""
from __future__ import annotations

import argparse
import importlib

from mandately import __version__

VERBS = {
    "init": "ask 3 questions and open a pull request with your team's rules",
    "ready": "check each piece of your setup in order, and name the first one missing with its fix; changes nothing",
    "start": "set up your team's server from nothing: the installs, your board, the daemon, the Claude and GitHub "
             "sign-ins, your repository, your rules and Mandately's stack, stopping only for you",
    "up": "start Mandately's stack on this server, beside your own Multica: Postgres, Hatchet, the watch, the "
          "dashboards and Grafana; never starts Multica",
    "baseline": "measure your team's history from git and the board, once, before watching",
    "watch": "record each new event with what your rules say about it; changes nothing",
    "page": "serve your team's page, behind a sign-in with Multica, apart from the watch (the stack runs it)",
    "report": "a week's numbers from the ledger, beside last week's and your baseline",
    "ledger": "where your ledger is and how much it holds, or with --kind one kind's rows; exits 1 when there is "
              "none to read",
    "headline": "release to done, cost and oversight hours per merged change, beside your baseline, then the outcome "
                "layer's lines the report shows",
    "health": "what needs a person now, from the ledger: late work, failed runs, runs a person's word woke, refusals, "
              "asks, work assigned to you that is neither an ask nor a step, incidents, spend, test boxes, seats at "
              "their usage limit, the watch, the runner",
    "dashboards": "write the numbers and the health lines into the database your Grafana dashboards read",
    "brief": "the issue this branch names and your rules for it, as a Claude Code session hears them after a "
             "compaction (Claude Code's hook runs it)",
    "runner": "check where your agents run (check), do the steps that wait for you (steps), start agents on the jobs "
              "that wait, refusing any out of bounds (start), queue a job (queue), or land a passed commit your git "
              "connection may not push (land)",
    "wake": "end an agent's run that a person's word woke (Claude Code's hook runs it); `install` adds the hook for "
            "this user, `check` says whether it is there",
    "mcp": "Mandately's tools for your agents, as an MCP server on stdin and stdout (your agents' runtime starts it)",
    "agents": "check your agents on the board against their files in .mandately/agents/ (check), or update them from "
              "the files (push)",
    "skills": "check your team's skills on the board against skills/ (check), or push them to the board and give each "
              "to the agents whose definition names it (push)",
    "retention": "list the closed rows past your rules' retention period; remove them with --apply",
    "export": "write the ledger to a folder, signed with your team's key, for an auditor to check",
    "verify": "check a signed export against your team's published key",
    "leaks": "look for credentials in your agents' transcripts and run output, naming each one's kind and place",
    "training": "record one person's training on a topic, with its evidence and the day it is valid until",
    "replay": "read one decision table at an old commit and in this checkout over an export of your ledger, and name "
              "each record where they differ",
    "explain": "record why your rows and your control plane differed on an issue's admission or class, so the widening "
               "on evidence counts that difference as explained",
    "departure": "ask the people who hold ship, once, about the merged work that waits for their ship",
    "preflight": "run, on this machine, the commands the Shipper asks for before a deploy starts, and write each "
                 "answer on the ledger",
    "notice": "say something through your notice rules: what a script of your own must tell a person",
    "defaults": "read the numbers your rules need from your ledger, each with its evidence, and with --propose open "
                "them as one rules pull request",
    "look": "a look's kit: its frames beside the frames before, what the box measured on each, the consent's visual "
            "reference and, where nothing should change, a comparison pixel by pixel",
    "inbox": "write each person's Inbox as text on the issue people.yml `waiting` names (--write), for a standup to "
             "read",
    "upgrade": "show what this version of Mandately changes in your ledger and rules; make the change with --apply",
    "adopt": "where your team stands in adopting Mandately; with --preview, what the first pass with writes on would "
             "do, sent nowhere, and the numbers your rules need, read from your ledger",
    "schedule": "run your schedule's jobs on this machine until stopped, or list them and their last runs (--list)",
    "admin": "a page on this machine that shows every rules file in .mandately/ and edits it on disk; commits nothing",
}

# Each verb's module in this package, in `mand --help`'s order: `main` imports it only when the verb runs, and the
# parser only once the verb is chosen, for its options (`_Verbs`), so a change to one command reaches only the tests
# that run it (STK-3765). `check` is not listed: the hooks of earlier versions still run `mand check <event>`.
HOMES = {"init": "init_command", "ready": "ready", "start": "start", "up": "up", "baseline": "report", "watch": "watch",
         "page": "watch", "report": "report", "ledger": "report", "headline": "dashboards", "health": "dashboards",
         "dashboards": "dashboards", "runner": "runner", "brief": "check", "check": "check", "wake": "wake",
         "mcp": "mcp", "agents": "agents", "skills": "skills", "retention": "evidence", "export": "evidence",
         "verify": "evidence", "leaks": "evidence", "training": "evidence", "replay": "replay", "look": "look",
         "explain": "explain", "departure": "departure", "preflight": "preflight", "notice": "notice",
         "defaults": "defaults", "inbox": "waiting", "upgrade": "upgrade", "adopt": "adopt", "schedule": "schedule",
         "admin": "admin"}


def _home(verb: str):
    return importlib.import_module(f"{__name__}.{HOMES[verb]}")


class _Commands(dict):
    """{verb: its command}, each taken from its module the first time it is asked for."""

    def __missing__(self, verb: str):
        return self.setdefault(verb, _home(verb).COMMANDS[verb])


COMMANDS = _Commands()


class _Verbs(argparse._SubParsersAction):
    """The verbs' parsers, each given its options by its module's `options` once it is chosen, or named to `fill`."""

    def __call__(self, parser, namespace, values, option_string=None):
        self.fill(values[0])
        super().__call__(parser, namespace, values, option_string)

    def fill(self, *verbs: str) -> None:
        from mandately.cli.common import rules_opts
        for verb in verbs:
            if verb in HOMES and HOMES[verb] not in self.filled:
                self.filled.add(HOMES[verb])
                _home(verb).options(self.verb, rules_opts)

    def verb(self, name: str, **kw) -> argparse.ArgumentParser:
        """A verb's parser as `parser` made it, with what its module adds (an epilog, a formatter)."""
        p = self.choices[name]
        for key, value in kw.items():
            setattr(p, key, value)
        return p


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="mand", description="Mandately: your team's rules as code, and a ledger of "
                                                          "every decision made against them.")
    ap.add_argument("--version", action="version", version=f"mandately {__version__}")
    ap.add_argument("-C", "--repo", metavar="DIR", help="run as if started in DIR (default: here)")
    sub = ap.add_subparsers(dest="verb", metavar="<verb>", action=_Verbs)
    sub.filled = set()
    for name in HOMES:
        said = VERBS.get(name)
        sub.add_parser(name, **({"help": said, "description": said[0].upper() + said[1:] + "."} if said else {}))
    return ap


def ending(args) -> None:
    """A setup command's ending (cli/common.py `Ending`), said once the command returned: after `mand init` what a stack
    on this machine does next (cli/up.py `after_init`), then `mand ready`'s first missing piece (cli/ready.py `ending`).
    Each module is loaded by its verb, as a command is, so this module imports neither."""
    end = getattr(args, "ending", None)
    if end is None:
        return
    if end.stack:
        _home("up").after_init(end.root, end.out)
    _home("ready").ending(end.root, end.state, end.out)


# The verbs that read every source before they record anything, so a failed read leaves nothing half-written.
READ_FIRST = ("baseline", "watch")


def main(argv: list[str] | None = None) -> int:
    from mandately.adapters import http as http_mod
    from mandately.adapters.http import BudgetSpent, ForeignHost, HttpError, NotConnected, TransportError
    from mandately.cli import local
    from mandately.cli.common import _err
    from mandately.cli.local import CliError
    http_mod.notify = _err          # a read waiting for a rate limit says so, on stderr
    local.load_env_file()           # the tokens the schedule reads, for every mand on this machine
    ap = parser()
    args = ap.parse_args(argv)
    if not args.verb:
        ap.print_help()
        return 0
    try:
        code = COMMANDS[args.verb](args)
        ending(args)
        return code
    except CliError as e:
        _err(f"mand {args.verb}: {e}")
        return e.code
    except NotConnected as e:
        _err(f"mand {args.verb}: {e}.")
        return 1
    except BudgetSpent as e:
        _err(f"mand {args.verb}: {e}. The estimate was short; run it again with a larger --budget.")
        return 1
    except (HttpError, TransportError, ForeignHost) as e:
        # a source that failed after its retries: one line naming the host and the call, never a traceback
        again = (" Nothing from this run was recorded; running it again is safe." if args.verb in READ_FIRST else "")
        _err(f"mand {args.verb}: {e}. It still failed after retrying.{again}")
        return 1
    except KeyboardInterrupt:
        _err("\nStopped.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())

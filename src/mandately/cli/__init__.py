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
import functools
import importlib
from typing import NamedTuple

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
# parser never (its options are its rows of `OPTIONS`), so a change to one command reaches only the tests that run it
# (STK-3765). `check` is not listed: the hooks of earlier versions still run `mand check <event>`.
HOMES = {"init": "init_command", "ready": "ready", "start": "start", "up": "up", "baseline": "report", "watch": "watch",
         "page": "watch", "report": "report", "ledger": "report", "headline": "dashboards", "health": "dashboards",
         "dashboards": "dashboards", "runner": "runner", "brief": "check", "check": "check", "wake": "wake",
         "mcp": "mcp", "agents": "agents", "skills": "skills", "retention": "evidence", "export": "evidence",
         "verify": "evidence", "leaks": "evidence", "training": "evidence", "replay": "replay", "look": "look",
         "explain": "explain", "departure": "departure", "preflight": "preflight", "notice": "notice",
         "defaults": "defaults", "inbox": "waiting", "upgrade": "upgrade", "adopt": "adopt", "schedule": "schedule",
         "admin": "admin"}


def _arg(*names: str, **kw) -> tuple:
    """A row of `OPTIONS`: an argument as `add_argument` takes it, or with no name the verb's parser's own settings
    (an epilog, a formatter, its `defaults`)."""
    return (*names, kw)


class _Of(NamedTuple):
    """A value of a row that lives in its verb's module (`name`, dotted), read only once the verb's options are made,
    so this module imports no command: the value itself, or `said` with it in place of {}."""
    name: str
    said: str = "{}"

    def read(self, verb: str):
        value = functools.reduce(getattr, self.name.split("."), _home(verb))
        return value if self.said == "{}" else self.said.format(value)


# The options many verbs take: where the rules and the state are, and the week a report reads.
RULES = (
    _arg("--unmerged", action="store_true",
         help="read the files in .mandately/ instead of the rules merged on main (for a rehearsal)"),
    _arg("--state", metavar="DIR", help="where the ledger and the baseline live (default: "
                                        "~/.local/share/mandately/<repo>)"),
)
WINDOW = (
    _arg("--week", metavar="YYYY-Www", help="the week to report, like 2026-W47 (default: this week)"),
    _arg("--last", action="store_true", help="last week, beside the week before it"),
    _arg("--since", metavar="DATE",
         help="report from DATE instead of a week, beside the same length of time before it"),
    _arg("--until", metavar="DATE", help="report up to DATE (default: now)"),
    _arg("--json", action="store_true", help="the numbers as JSON"),
)

# Each verb's arguments, as rows (`_arg`), made by `options` once the verb is chosen (`_Verbs`). An argument built at
# run time from the rules is not a row: it is its command's own.
OPTIONS = {
    "init": (
        _arg(epilog=_Of("ANSWERS_EXAMPLE"), formatter_class=argparse.RawDescriptionHelpFormatter),
        _arg("--pack", help="the pack your rules start from: default, solo, team or regulated (without it, "
                            "the first question asks)"),
        _arg("--answers", metavar="FILE", help="take the answers from FILE instead of asking"),
        _arg("--workspace", metavar="SLUG", help="the Multica workspace to read (default: the one the multica "
                                                 "CLI is signed in to); none reads git only"),
        _arg("--branch", default="mandately/init", help="the branch for the pull request"),
        _arg("--no-push", action="store_true", help="make the branch here; push it yourself"),
        _arg("--yes", action="store_true", help="open the pull request without asking first"),
        _arg("--owner", metavar="EMAIL", help="who is accountable, suggested at the question (default: you, "
                                              "as the board or GitHub knows you)"),
    ),
    "ready": (
        _arg(epilog="To prove Claude Code's sign-in, mand ready makes one short Claude Code turn in the daemon's "
                    "environment, on your team's model account."),
        _arg("--json", action="store_true", help="each piece as JSON"),
        _arg("--rerun", action="store_true",
             help="check Claude Code's sign-in only, and only while a rerun asked on the Inbox waits or a run "
                  "failed on it since the last check; once it is proven, start each asked run again through "
                  "your board (the schedule's job `rerun`)"),
        _arg("--signin", action="store_true",
             help="check Claude Code's sign-in only, with one short Claude Code turn, and keep it for your "
                  "stack's page (the schedule's job `signin`, every hour)"),
        _arg("--workspace", metavar="SLUG", help="the Multica workspace to check before your rules name one "
                                                 "(default: the multica sign-in's)"),
        *RULES,
    ),
    "start": (
        _arg("repository", nargs="?", metavar="OWNER/NAME",
             help="the GitHub repository that holds your rules (default: this checkout's, else asked)"),
        _arg("--board", choices=["here", "cloud"],
             help="Multica on this server (here) or Multica Cloud (cloud), instead of the question"),
        _arg("--workspace", metavar="SLUG", help="your workspace's slug (default: the repository's name)"),
        _arg("--account-email", metavar="EMAIL",
             help="the Mandately account's email, an address your team reads (default: mandately@ and the "
                  "owner's domain when it is a company's; asked for when it is a public one, such as gmail.com)"),
    ),
    "up": (
        _arg("--dir", metavar="DIR", help="the stack's folder (default: ~/.local/share/mandately/stack)"),
        _arg("--rules-repo", metavar="URL",
             help="the https URL of the repository that holds your rules (default: this checkout's origin)"),
        _arg("--admin-email", metavar="EMAIL",
             help="your sign-in to Hatchet's dashboard (default: git's user.email)"),
        _arg("--follow", metavar="CHECKOUT",
             help="the schedule's job: when the stack runs older code than this Mandately checkout's main, "
                  "install main and recreate the stack; a change that needs a person is said once"),
        _arg("--no-prompt", action="store_true",
             help="never ask at a prompt: a setting it would ask for stops it, named; and leave this machine's "
                  "schedule and wake hook as they are, since the schedule's own job runs it"),
        _arg("--users", action="store_true",
             help="only make a Grafana account for each person people.yml names, the owner an Admin and the "
                  "rest Viewers, each one-time password on your terminal; starts nothing"),
        _arg("--stop", action="store_true",
             help="stop the stack's services on this server, their data kept; mand up starts them again"),
    ),
    "baseline": (
        _arg("--days", type=int, default=90, help="how far back to measure (default: 90)"),
        _arg("--since", metavar="DATE", help="measure from DATE instead"),
        _arg("--until", metavar="DATE", help="measure up to DATE (default: now)"),
        _arg("--replace", action="store_true", help="measure again and replace the recorded baseline"),
        _arg("--if-none", action="store_true", dest="if_none",
             help="measure only when none is recorded, and say so and stop when one is (the schedule's job)"),
        _arg("--budget", type=int, metavar="CALLS",
             help="the most calls to GitHub it may make (default: its estimate and a quarter more)"),
        *RULES,
    ),
    "watch": (
        _arg("--once", action="store_true", help="one pass, then stop"),
        _arg("--since", metavar="DATE", help="where the first pass starts when there is no baseline"),
        _arg("--page-reads", action="store_true",
             help="after each pass that moved the ledger, tell mand page apart from the watch, which then reads "
                  "again the screens open on it (the stack sets it)"),
        *RULES,
    ),
    "page": (
        _arg("address", metavar="HOST:PORT", help="where to serve the page, like 127.0.0.1:8780"),
        _arg("--state", metavar="DIR", help="the watch's state folder (default: ~/.local/share/mandately/<repo>)"),
    ),
    "report": WINDOW + RULES,
    "ledger": (
        _arg("--watched", action="store_true",
             help="exit 1 also when the watch's last pass, or its start before one, is older than three of its "
                  "passes at schedule.yml's watch cadence, and at least 15 minutes (the stack's healthcheck)"),
        _arg("--kind", metavar="KIND", help="list that kind's rows instead, like incident: read-only"),
        _arg("--json", action="store_true", help="with --kind: the rows as JSON, each with id, kind, state, "
                                                 "opened, updated, closed, owner, refs and data; with "
                                                 "--passes: the numbers as JSON"),
        _arg("--open", action="store_true", help="with --kind: only the rows not closed"),
        _arg("--since", metavar="DATE", help="with --kind: only the rows updated at or after DATE; with --passes: "
                                              "the passes from DATE on (default: the last day)"),
        _arg("--passes", action="store_true",
             help="how near real time the watch was: its passes' median and 95th percentile, and the seconds "
                  "from a change on the board or in git to its record; read-only, with --json as JSON"),
        *RULES,
    ),
    "headline": WINDOW + RULES,
    "health": (
        _arg("--hours", type=int, default=24,
             help="how far back failed runs, refusals and asks are read (default: 24)"),
        _arg("--json", action="store_true", help="the findings as JSON"),
        _arg("--push", action="store_true",
             help="push what needs a person now to your team chat instead, a stopped watch included: the pass "
                  "outside the watch, which the schedule's `notices` job runs"),
        *RULES,
    ),
    "dashboards": (
        _arg("--days", type=int, default=35, help="the days and weeks to write again, back from now (default: 35)"),
        _arg("--since", metavar="DATE", help="write every day and week from DATE instead, to fill earlier weeks"),
        _arg("--hours", type=int, default=24, help="the health lines' window, as for mand health (default: 24)"),
        _arg("--once", action="store_true", help="one write, then stop"),
        *RULES,
    ),
    "runner": (
        _arg("action", choices=["check", "steps", "start", "queue", "land"],
             help="check: what each zone's containers hold, by name only; steps: the steps that wait for you, "
                  "one at a time, each run on your yes; start: start an agent on each job that waits, after "
                  "refusing any out of bounds; queue: queue a job for start; land: land a passed commit your "
                  "git connection may not push, with this machine's GitHub key"),
        _arg("--once", action="store_true", help="start: the jobs that wait now, then stop"),
        _arg("--watch", action="store_true",
             help="steps: keep looking, and run each step you Run on the stack's page, as your yes"),
        _arg("--auto", action="store_true",
             help="steps: run each step your standing consent runs (people.yml `consent`), unasked"),
        _arg("--for", dest="for_person", metavar="PERSON",
             help="steps: a person's steps, as their deputy, with its own board token"),
        _arg("--every", default="30s", help="start, steps --watch: time between looks (default: 30s)"),
        _arg("--model-key", action="append", default=[], metavar="NAME",
             help="start: a key from this runner's environment that every agent gets, like ANTHROPIC_API_KEY"),
        _arg("--timeout", metavar="INTERVAL", help="start: stop an agent that runs longer, like 2h"),
        _arg("--name", help="start, steps --watch: this runner's name on the ledger (default: the machine's)"),
        _arg("--outbox", metavar="FOLDER",
             help="start: the folder where the work of agents that may not push waits for the Reviewer; "
                  "then your git connection opens its pull request"),
        _arg("--issue", help="queue: the issue the job works on; land: the issue of the commit"),
        _arg("--sha", help="land: the passed commit, by its full sha"),
        _arg("--repository", dest="land_repo", metavar="OWNER/NAME",
             help="land: the commit's repository, like wexby/api"),
        _arg("--agent", help="queue: the agent it starts, as your board names it"),
        _arg("--scope", action="append", default=[], metavar="REPO:PATH",
             help="queue: a path the job will change, as consent writes it"),
        _arg("--key", action="append", default=[], metavar="NAME",
             help="queue: a credential the job is handed for the work, by name"),
        _arg("--zone", help="queue: the zone of zones.yml it runs in"),
        _arg("--run", metavar="COMMAND",
             help="start: the command that starts an agent, in quotes; the agent reads its issue from "
                  "MANDATELY_ISSUE and its brief from MANDATELY_BRIEF"),
        *RULES,
    ),
    # The hooks of earlier versions still run `mand check <event>` until a repository's settings are updated: it stays
    # a command, unlisted, that answers nothing.
    "check": (_arg("event", nargs="*"),),
    "wake": (
        _arg("action", nargs="?", choices=["install", "check"],
             help="install: add the hook to this user's Claude Code settings; check: say whether it is there"),
        _arg("--print", action="store_true", dest="print_only",
             help="with install: print the entry for a managed settings file instead of writing it"),
    ),
    "mcp": RULES,
    "agents": (
        _arg("action", choices=["check", "push"],
             help="check: what differs, changing nothing; push: update the agents from the files"),
        _arg("names", nargs="*", metavar="NAME", help="only these agents (default: every file)"),
        _arg("--runtime", metavar="NAME", help="the runtime a new agent runs on, by name or id, when the "
                                               "workspace has more than one for Claude Code online"),
        *RULES,
    ),
    "skills": (
        _arg("action", choices=["check", "push"],
             help="check: what differs, changing nothing; push: update the board's skills from the files"),
        *RULES,
    ),
    "retention": (
        _arg("--apply", action="store_true",
             help="remove the rows listed, and record each removal on the ledger (default: list only)"),
        *RULES,
    ),
    "export": (
        _arg("folder", help="a new folder for the export"),
        _arg("--key", required=True, metavar="PATH",
             help="your team's signing key, as ssh-keygen reads it; it is only passed to ssh-keygen"),
        _arg("--signer", required=True, metavar="NAME",
             help="who signs, as named in the allowed signers file your auditor holds"),
        *RULES,
    ),
    "verify": (
        _arg("folder", help="the export's folder"),
        _arg("--allowed-signers", required=True, metavar="FILE",
             help="the allowed signers file with your team's published key (ssh-keygen's format)"),
    ),
    "leaks": (
        _arg("paths", nargs="*", metavar="PATH",
             help="the files and folders to read (default: `scan` in your keys.yml)"),
        _arg("--again", action="store_true",
             help="read every file from its start, not from where the last check stopped"),
        *RULES,
    ),
    "training": (
        _arg("person", help="who was trained, as your people.yml names them"),
        _arg("topic", help="what the training covered, in quotes when it has spaces"),
        _arg("--evidence", required=True, metavar="REF",
             help="where the proof is: a certificate's number, a document's path"),
        _arg("--on", metavar="DATE", help="the day it was done, like 2026-11-16 (default: today)"),
        _arg("--valid-until", metavar="DATE",
             help="the day it lapses, as your team sets it (default: it stays current)"),
        *RULES,
    ),
    "replay": (
        _arg("export", help="the export's folder, as mand export writes it"),
        _arg("--table", required=True, metavar="NAME", help="the table to read, such as loop"),
        _arg("--at", required=True, metavar="SHA", help="the old commit of Mandately, such as main's"),
        _arg("--code", metavar="DIR",
             help="the Mandately checkout that holds the old commit (default: the one this mand runs from)"),
        _arg("--rules", metavar="DIR",
             help="your rules folder (default: .mandately/ in this repository)"),
        _arg("--old-rules", metavar="DIR", help="the rules the old side reads (default: --rules)"),
        _arg("--allowed-signers", metavar="FILE",
             help="check the export's signature against your team's published key first"),
        _arg("--json", action="store_true", help="print every difference as JSON"),
    ),
    "look": (
        _arg("issue", help="the issue the look is on, such as WX-7"),
        _arg("--ask", help="the look's id, when the issue has had several (the latest, an open one first)"),
        _arg("--frames", metavar="DIR", help="write each frame and its frame before to this folder"),
        _arg("--compare", action="store_true",
             help="compare each frame with its frame before, as a look that says nothing should change does"),
        _arg("--json", action="store_true", help="print the kit as the stack's page reads it"),
        *RULES,
    ),
    "explain": (
        _arg("issue", help="the issue the watch judged, like WX-12"),
        _arg("reason", help="why they differed, in quotes"),
        _arg("--event", metavar="ID",
             help="the comparison you explain, when the issue holds more than one without an explanation"),
        _arg("--by", metavar="NAME", help="who explains it, as your people.yml names them (default: git's "
                                          "user.email)"),
        *RULES,
    ),
    "departure": RULES,
    "preflight": RULES,
    "notice": (
        _arg("summary", help="one line: what a person must know"),
        _arg("detail", nargs="?", default="", help="a few lines more, cut at 1,500 characters"),
        _arg("--kind", choices=_Of("said.KINDS"), default="job.said",
             help="job.said (default), or job.empty: it ran and had nothing to do though it should have"),
        _arg("--job", help="the job that says it (default: the scheduled job that runs this, if one does)"),
        _arg("--found", choices=_Of("said.REPORTED"), metavar="KIND",
             help="what a check found now of this kind of finding, in place of its last list: %(choices)s"),
        _arg("--subject", action="append", default=[], metavar="NAME",
             help="with --found: one thing it found, such as a box's name; give it once for each"),
        *RULES,
    ),
    "defaults": (
        _arg("--since", metavar="DATE", help="read from this date, like 2026-08-01 (default: the last 90 days)"),
        _arg("--propose", action="store_true",
             help="open the numbers that differ from your rules as one pull request on your rules' repository"),
        *RULES,
    ),
    "inbox": (
        _arg("--write", action="store_true", required=True,
             help="write each person's Inbox on their issue, when it changed"),
        _arg("--dry-run", action="store_true", help="print each person's text instead, and write nothing"),
        *RULES,
    ),
    "upgrade": (
        _arg("--apply", action="store_true",
             help="migrate the ledger and rewrite the rules files in .mandately/ (default: show only)"),
        _arg("--state", metavar="DIR", help="where the ledger and the baseline live (default: "
                                            "~/.local/share/mandately/<repo>)"),
        _arg("--postgres", action="store_true",
             help="with --apply: change the Postgres ledger even when its address came from your tokens file "
                  "(~/.config/mandately/env), not from this shell"),
        _arg(defaults={"unmerged": False}),     # it reads the rules in .mandately/ always: they change by pull request
    ),
    "adopt": (
        _arg("--preview", action="store_true",
             help="run the watch's pass with every write kept, not sent: as it would run now, and once adopted"),
        _arg("--json", action="store_true", help="the preview as JSON, as the stack's page reads it"),
        *RULES,
    ),
    "schedule": (
        _arg("action", nargs="?", choices=("install", "remove"),
             help="install: keep the jobs running on this machine, with systemd timers or in tmux, or with "
                  "--with hatchet a Hatchet worker as a systemd service or in tmux; remove: stop them and remove "
                  "what install made"),
        _arg("--tmux", action="store_true", help="with install: run the jobs in tmux, even where systemd runs"),
        _arg("--once", action="store_true", help="run the jobs that are due now, then stop"),
        _arg("--only", metavar="JOB", help="run this one job now, for its latest due time, then stop: what an "
                                            "`outside` job's own timer runs"),
        _arg("--again", action="store_true", help="with --only: run it again when its last run, for that due "
                                                   "time, failed or had nothing to do; the new run replaces it"),
        _arg("--list", action="store_true", help="list the jobs, their last and next runs; runs nothing"),
        _arg("--take", action="store_true",
             help="on Mandately's stack: run once the Run now that waits on a job the stack runs itself (the "
                  "baseline's), and say this service takes them: what the stack's baseline loop runs each minute"),
        _arg("--with", dest="scheduler", choices=("queue", "hatchet"), default="queue",
             help="queue: this machine runs the jobs, with nothing else installed (default); hatchet: Hatchet "
                  "runs them, with mandately[hatchet] installed"),
        *RULES,
    ),
    "admin": (
        _arg("--port", type=int, default=8765, help="the port on 127.0.0.1 (default: 8765; 0 picks a free one)"),
        _arg("--stack", help=_Of("laptop.DEFAULT", "your stack's page address (default: MANDATELY_UI_URL, else "
                                                     "{}, the SSH tunnel mand up prints)")),
    ),
}


def _home(verb: str):
    return importlib.import_module(f"{__name__}.{HOMES[verb]}")


class _Commands(dict):
    """{verb: its command}, each taken from its module the first time it is asked for."""

    def __missing__(self, verb: str):
        return self.setdefault(verb, _home(verb).COMMANDS[verb])


COMMANDS = _Commands()


def options(p: argparse.ArgumentParser, verb: str) -> None:
    """A verb's parser given its rows of `OPTIONS`: each row with a name an argument, one without its settings."""
    for *names, kw in OPTIONS[verb]:
        kw = {key: value.read(verb) if isinstance(value, _Of) else value for key, value in kw.items()}
        if names:
            p.add_argument(*names, **kw)
            continue
        p.set_defaults(**kw.pop("defaults", {}))
        for key, value in kw.items():
            setattr(p, key, value)


class _Verbs(argparse._SubParsersAction):
    """The verbs' parsers, each given its options (`OPTIONS`) once it is chosen, or named to `fill`."""

    def __call__(self, parser, namespace, values, option_string=None):
        self.fill(values[0])
        super().__call__(parser, namespace, values, option_string)

    def fill(self, *verbs: str) -> None:
        for verb in verbs:
            if verb in OPTIONS and verb not in self.filled:
                self.filled.add(verb)
                options(self.choices[verb], verb)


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

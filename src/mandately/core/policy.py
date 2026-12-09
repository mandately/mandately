# SPDX-License-Identifier: BUSL-1.1
"""The policy: a team's operating model as files in its own repo (`.mandately/`), edited by pull request.

Day one reads four files; each is held on load to its schema, `admin/schemas/<file>.json` (core.schema: the one
definition of its keys and their shapes, which the page's form is drawn from too), and a mistake names its file and
the path. What a schema cannot say is checked here: what spans the files (a right in classes.yml that people.yml holds,
an agent people.yml lists, a role of the register), what spans one file's parts (a state a status or a row names, a
wait's steps in order, a state Mandately names), a regular expression that must compile, and an alias of an alias.

people.yml      who is accountable, who may start work, approve a held merge, ship, answer an agent's `test` or
                `decide` ask; which actors are agents;
                and `aliases`, the other ids one person has on a source (a GitHub login beside a board email);
                optionally `timezone`, the team's time zone, which a time of day a person says is read in (`pause
                until 18:00`, core.control), the machine's without it; optionally `review_by`, the roles whose
                review passes a change on `merge: review`; optionally `release_by`, the roles whose `reviewed:
                agree` releases work by delegation (core.delegation); optionally `boxes`, each person's own test
                box: its standing issue and its hours (core.personal); optionally `rights`, what each right beyond
                release, go and ship lets a person do, one line each, which the page shows and no verdict reads; and
                optionally `ask_to`, the one person each right's asks go to (`*` for every right it does not name),
                or `filer`, the person who filed the root issue of the ask's lineage when they hold its right, the
                owner without it (core.asks `to`); optionally `waiting`, the issue each person's Inbox is written
                to as text (cli/waiting), with `waiting_order`, the order its Needs you lists the moves in (the
                default pack's when unset), and `waiting_link`, the address its first line links for what waits on
                others (no link without it); `session_hours`, how long a sign-in to the stack's page lasts, and
                `session_recheck_min`, how often the page asks Multica about a signed-in token again (cli.signin),
                each the default pack's when unset
classes.yml     the impact classes: for each, whether work starts and merges alone or needs a person's right, and
                optionally `ship`, whose `ship` a deploy that carries its work waits for (core.shipper); and
                optionally `consent`, the kinds of line its issues' `## Consent` blocks hold (core.intake checks
                them at filing); optionally `text`, a pattern that reads a class from an issue description's first
                line; and optionally `standing`, the work that takes a class by who filed it, where and under what
                title, or by its key, each with an optional `name` ("Incident triage") that only the page
                reads; and optionally `review_rounds`, how many rounds of changes a review may ask
                for before a person decides (`ROUNDS`, 2 when unset); `update_keeps`, what stands when a change is
                brought up to date with its base and its own files did not move (`review`, `go`: both when unset;
                core.gate); `built`, the files a command builds from their sources and the repository commits, which
                a change's fingerprint leaves out (none when unset; core.engine `change_of`, core.minter `own_of`);
                `consent_with_parent`, whether a sub-issue is bound by its parents' consent too (true
                when unset); `own_go`, whether the go of the person who opened a change passes it (true when
                unset); `work_classes`, the classes of work a person's word sets (below); and three rows for consent
                at release (STK-3326): `consent_delegated`, the kinds of line a release by delegation agrees to
                (`[scope, keys]` when unset; any other line, or a scope entry on a `go_paths` path, waits for a
                person's release, core.delegation); `consent_enforce`, whether a person's release of work whose
                block lacks a line its class needs is refused (`refuse` when unset, or `off`; core.engine); and
                `consent_fix`, the role whose agent a filing without those lines wakes to write them (core.intake)
sensitive.yml   paths that always need the owner's go, whatever the class, each in every repository or, written
                `<repo>:<glob>`, in that one (`holds`); and what the merge check refuses or holds
                beside them (core.gate): `keys`, the credential names a change may add only when its issue's consent
                names them; `generated`, the paths of generated output; `max_blob_mb`, the largest file a change may
                hold. Generated output and a larger file wait for the owner's go, as a path in `go_paths` does;
                optionally `steward`, the Steward's scope: the agent people.yml lists under `agents` and the owner's
                paths its pass decides alone (`merges`), and its weekly canary (core.steward);
                and `known_red`, the checks the team lists as known red, each with the issue that makes it green,
                which hold no change (core.gate, core.integrator); and `free_paths`, the paths every change may touch
                whatever its issue's consent, such as an agent's notes (`AGENTS.md` at any depth): read as `go_paths`
                are, never a way past them; and optionally `look_paths`, read as `go_paths` are: under a visual check, a
                change waits for a person's look only when it touches one (core.gate `drawn`), every change when unset
lifecycle.yml   the states a request moves through, and which board status means which state; a build's (a
                sub-issue's, `build:`, in the request's shape), a change's, an agent run's and a person's step's
                states (`change:`, `run:`, `step:`), each taken from the default pack when a file predates it; a
                train's and a budget's month (`ship:`, `spend:`), whose states Mandately names, each with an owner and
                a wait a team may set (the default pack's when the file has none); every state reachable and work in
                each with a way out (`_ways`); optionally how a board marks a fix (`fixes:`), an ask issue
                (`asks:`, the default pack's without it, and its `reach`, the rows that say which asks reach a
                person's board Inbox and which wait on the stack's Inbox alone, `_reach`; its old `quiet`, the rights
                whose asks wait on the stack's Inbox, still reads, as rows before them, core.asks `rows`; what a
                person's reply does to an ask beside answering it,
                each key the default pack's when the block lacks it: `closed_days`, `no_words`, `also`, `tell` and
                `roles`, core.asks) and a person's host-session work, with the note that takes
                it (`hosts:`); optionally `reactions:`, what Mandately does once a fact holds on a row: move, wake,
                ask or assign, once (core.reactions; the default pack's rows without it), and on a state its
                `limits` (rows of the same kind), its `unless`, its `ask` and `ask_routes` (`_limits`); `run.starts`,
                how long a run may take to start and how often it is tried again (core.starts); `step.refuse`, the
                commands the step tool refuses to file, each a pattern and why (`_step_refuse`); optionally the
                team's own words for a command (`words:`, such as `expedite` for `release`); the commands whose
                word lifts a `hold` (`hold: lifted_by:`, the default pack's without it); optionally
                `retention:`, how many days a closed row of each kind is kept (core.retention; a kind it does not
                name is kept forever); optionally `incident:`, an incident's
                states with their owner and `timeout_h` (core.incidents; the default pack's when the file has none);
                `main:`, the checks the default branch requires as they end on it (core.mainline; the default pack's
                when the file has none): which ends are red, how often the failed jobs are run again, what a red main
                holds, whom a red that stays wakes, where a repeated flake is said, and its states with their owner
                and `timeout_h`;
                `repeats:`, when a kind of finding back so often files one request (core.repeats; the default
                pack's without it); and optionally `test_command`, the one command CI runs the team's tests with,
                which a plan's briefs are read against (core.environment); without it they are not
selection.yml   optional: who is admitted, auto-released and put on a train, as rows in the control plane's shape
                (core.selection); without it the watch compares none of it. Its `loop` table, Mandately's own, stops
                a row's wakes of an agent started too often on one item (core.reactions `_breaker`), and its
                `stalled` table asks a person once about work a wake did not move (core.timeouts `stalled`): the
                default pack's selection.yml, which holds these alone, gives each where the team's file has none
ship.yml       optional: what the Shipper checks around a deploy (core.shipper): the data planes a deploy carries
                (`planes`: each a list of path patterns less its `unless`, whose word its changes need before they
                ship, whether only a `go` gives it (`word`), a `note` its ask adds, `rollback: never`, and the one
                deploy workflow that carries it (`deploy`)), the
                preflight (`preflight.checks`: `required`, the default branch's required checks green at the commit,
                or `none`; `preflight.in_flight: wait`, no deploy while a run of the same workflow is in flight, for
                at most `preflight.wait_min`; `preflight.runs`, commands the team's own machine runs before the
                deploy starts, each with its `limit_s`, the `wait_min` the deploy waits for its answer and what it
                costs, `usd`), how long a deploy has to come back with a real conclusion
                (`deploy.within_min`) and which of the forge's words are one (`deploy.conclusions`), what its run must
                show once it ended (`deploy.steps`: a job, a step of it, the conclusions that pass and what a miss
                means; `deploy.owed`: how often and how many times an owed job is run again), the reply an ask after
                a failure recommends (`deploy.recommend`), the deploy input whose value says a deploy rolls nothing
                on purpose (`deploy.nothing`, which a step row or a smoke check reads with `when: [nothing]`, and
                leaves out with `when: [rolled]`), and the smoke checks run on a deploy that came back as a
                success (`smoke`: a URL, the status it answers, the values its JSON holds and its tries, or a
                workflow the forge runs, which must conclude `success`; for every repository or one, every deploy
                workflow or one), whether the departure fixes the commit a `ship` deploys (`pin: true`, which
                `repin` moves; false, the default, deploys the newest merge), and the release candidate a deploy
                needs checked on a test box before it starts (`candidate`: for a repository's deploys or one deploy
                workflow, whether the box runs the carried requests' own checks, the deploy's own `verify` and its
                `timeout`, and how long the word waits for the verdict, `wait_min`). Without it, a deploy waits for no plane, runs no preflight or smoke, checks
                no release candidate, and has no deadline
prices.yml      optional: what a model's tokens cost, so an agent run's usage becomes its cost (the default pack's
                when the team has none; a model it does not list costs None, never 0); and optionally `caps:`, what
                each budget may spend in a month and on one task, and `subscriptions:`, each seat's monthly list price
                beside what is billed for it (core.spend)
routing.yml     optional: which agent takes an item, by its role, kind of work, lane and repository, and the seat each
                agent's runs use (core.routing); without it an item goes to its role's agent and a run names no seat
heals.yml       optional: what Mandately fixes by itself when the watch finds something wrong (core.heals): rows of
                `when / then / why`, each reading one kind of finding and taking one action of the registry, at most
                `max` times, run by core.reactions (`_heals`); the team's rows beside the default pack's, one of the
                same name in its place, `off: true` taking it out. A row's `escalate` says who a finding it did not
                heal goes to: the roles it names are woken (`_escalations`), the rights read it in the daily digest
                at `digest_at` (core.notify); its `by_hand`, what such a role may do on it by hand (the `heal` tool)
playbooks.yml   optional: how an item gets from its goal to done (core.playbooks): each playbook's phases, what each
                produces, its appetite in agent runs and the words that end it; who says each word by class; the
                optional phases each stage turns on; the board marks a kind of work and a playbook are read from (the
                default pack's file when the team has none)

Each of these files may say which layout it is written in, under `format` at the top (`RULES_FORMAT` is the newest; a
file without it is format 1, as the pre-release, main at 1249ec9, wrote it). `load` reads an older format by upgrading it in memory with
`RULES_STEPS`, and refuses a newer one, naming the file; `mand upgrade --apply` rewrites the files themselves.

Rights are the words `alone` or a role name from people.yml (`release`, `go`, `ship`, or one the team adds). The owner
holds every right but `session`, named or not. A role named `session` lets its holders' own sessions land their work
without a go (the engine reads it; the owner holds it only when listed). The rights the control plane gave beyond those
three (`RIGHTS`, STK-3318) are read under their own name once `roles` names them: `hold` (the command), `appetite` (the
command), `pause`, `stop` and `resume` (the control issue's mode, core.control), `accept` and `decide` (a reply to an
agent's `test` or `decide` ask, core.asks), and a team's own word for a command (lifecycle.yml `words:`, such as
`expedite`), and `class`, the word `class <name>` (core.commands), `release` while unnamed. `asks` has no engine
meaning yet: an ask goes to whoever holds its right, first those who filed or released its work (core.asks `whose`);
`box` is core.personal's.

The class of work (expedite, standard, ...: what admission, the WIP and a `pause` read as metadata `class`, core.selection
`lineage_class`, core.dispatch `_class_of`) is set by a person's word, as the control plane's `class <c>` and
`expedite` set it (its policy/lifecycle.yml:452 `class` event, cp/intake.py:1840-1849): classes.yml `work_classes` lists
the names a word may set (held to its schema; none in the default pack), and lifecycle.yml `words` may give a team's word
a class, `{command: release, class: expedite}`, which it sets beside its command (`word_class`, `_word_classes`; a
word with a class and no command stands for `class`; said for work released already, a word with both is the class
word alone, `CLASS_WORD`). The engine records it (core.engine `_take_class`), and intake writes it on the board
(core.intake `_write_class`).

A class may also merge on `review` (STK-2684): once the agent of a role that may review (the role register, core.roles)
passes the change at its latest commit, or a person who holds `go` says it. `load` reads that agent from the register
and `agents/`, keeps it only when people.yml lists it under `agents` (`reviewers`), and says in one line why there is
none (`no_reviewer`). With people.yml `review_by`, only the roles it names count there (STK-3030: a team's Conductor,
not its Reviewer). Who answers a release by delegation (`release_reviewers`, core.delegation) is people.yml
`release_by`, read the same way (STK-3345: the control plane's one Reviewer); without it, every role that may review,
whatever `review_by` names.
"""
from __future__ import annotations

import copy
import fnmatch
import functools
import hashlib
import re
import shlex
import string
from dataclasses import dataclass, field, replace
from datetime import date, time, timedelta, tzinfo
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml

from mandately.core import consent as _consent
from mandately.core import old_rules, schema
from mandately.core.commands import COMMANDS, KEY
from mandately.core.events import RUN_KINDS, STEP_KINDS
from mandately.core.ledger import KINDS
from mandately.core.yamlio import yaml_load

if TYPE_CHECKING:
    from mandately.core.playbooks import Playbooks
    from mandately.core.routing import Rules as RoutingRules
    from mandately.core.shift import Rules as ShiftRules

FILES = ("people.yml", "classes.yml", "sensitive.yml", "lifecycle.yml")
ALONE = "alone"
REVIEW = "review"           # classes.yml `merge: review`: the Reviewer's pass at the change's latest commit
ROUNDS = 2                  # classes.yml `review_rounds` when unset: the control plane's two round-trips (STK-3030)
HELD, ALL = "held", "all"   # classes.yml `consent_scope`: the paths a `scope:` line binds at the merge (STK-3353)
DELEGATED = ("scope", "keys")   # classes.yml `consent_delegated` when unset: what the control plane's auto-release
#                                 recorded (its tools/preapproval.py:761 AUTO_KINDS)
REFUSE, OFF = "refuse", "off"   # classes.yml `consent_enforce`: the control plane's policy/consent.yml:20 `enforce`
KEEPS = ("review", "go")    # classes.yml `update_keeps`: what stands over a clean update of a change (STK-3385)
FULL, ACCEPT, RESULT = "full", "accept", "result"   # classes.yml `depth`: how much of a class's work is read (core.zoom)
# people.yml `waiting_order`: the moves a row of the Inbox written as text takes (cli/waiting.py `_move`), each listed
# once there, in the order its Needs you shows them (the control plane's NEEDS, cp/steps/needs_you.py:610)
WAITING_MOVES = ("Answer", "Host session", "Release", "Decide", "Hand-work")
# lifecycle.yml's `waits` tables (STK-3634): rows read by core.selection `decide`, each `then` a verdict the engine
# acts on (`none`, the catch-all's: nothing holds) and `when` the facts core.waits supplies, each optionally `not`.
# `holds` and `box` take WAIT_HOLDS, `merge` WAIT_MERGE. A file of format 2 listed these names (core.old_rules `to_3`).
WAIT_HOLDS = ("after", "date", "parked", "person", "above")
WAIT_MERGE = ("parked", "cancelled", "land_after")
WAIT_FACTS = ("after_open", "after_live", "day_to_come", "parked_mark", "person_wait", "above_waits",
              "released_since_park", "released_since_wait", "named_closed", "ended_undone", "land_after_to_come")
# The tables' rows where nothing is read from a file: the default pack's lists of format 2 as rows, and for `landing`
# and `main.holds` the catch-all alone (nothing holds), as their empty lists were.
DEFAULT_WAITS = {"holds": tuple(old_rules.rows_3("waits", WAIT_HOLDS)), "box": tuple(old_rules.rows_3("box", ["after"])),
                 "merge": tuple(old_rules.rows_3("merge", WAIT_MERGE))}
NOTHING = {t: tuple(old_rules.rows_3(t, [])) for t in ("landing.holds", "landing.leaves", "main.holds")}
# lifecycle.yml `verdicts` (core.engine `decide`): its tables, the names a row's `when` reads and its `then`,
# `rule`, `say` and `needs` fill in (`{actor}`), and the keys a row carries besides `when`, `then` and `why`
VERDICT_TABLES = ("start", "merge", "land", "comment", "answer")
VERDICT_FACTS = (
    "actor", "ref", "impact", "version", "start_state", "draft_run", "host_take", "starts_alone", "awaits_review",
    "released", "start_right", "holds_start", "sensitive_path", "held_n", "held_first", "owner_consent", "consent_by",
    "consent_lines", "steward_passed", "steward_name", "steward_sha", "land", "land_proceeds", "land_reason", "lever",
    "merge_alone", "session", "author", "merge_by_review", "review_passed", "review_passes", "review_who",
    "inside_consent", "merge_right", "paths_n", "judged", "review", "edited", "steward_review", "by_reviewer", "name",
    "review_word", "review_sha", "review_sha7", "review_said", "past_rounds", "nothing_lands", "lands_pending",
    "round_n", "rounds", "take", "command", "word", "said_right", "right", "right_or_role", "by_agent", "word_hold",
    "holds_word", "word_class", "class_word_released", "draft", "undraftable", "appetite", "appetite_n", "class_cmd",
    "class_named", "class_known", "classes_listed", "widen", "widens", "widened", "widen_on", "own", "release_word",
    "filing_gaps", "refusal", "issue_comment", "exit_waits", "answer", "answer_found", "answer_ok", "answer_who",
    "answer_held", "answer_refusal", "answer_rule", "answer_word", "phase_name", "book", "whose")
VERDICT_KEYS = ("rule", "say", "needs")

# What reads as a credential's name in a change's added lines when sensitive.yml sets no `keys.pattern`: a word in
# capitals ending in TOKEN, KEY, SECRET or PASSWORD, or with one of them inside (the control plane's CRED_NAME).
CREDENTIAL = re.compile(r"\b[A-Z][A-Z0-9_]*(?:TOKEN|KEY|SECRET|PASSWORD)[A-Z0-9_]*\b")
ISSUE_KEY = re.compile(r"^[A-Za-z][A-Za-z0-9_]*-\d+$")    # a board issue's key, such as WX-12
FORMAT = "format"           # the top-level key that says which layout a rules file is written in
RULES_FORMAT = 5            # 1: the pre-release, and every file without the key; 2: selection.yml's metadata facts as operator
                            # terms (core.old_rules); 3: lifecycle.yml's waits, landing and main lists as rows; 4:
                            # routing.yml's routes, classes.yml's standing and the unasked rows as rows. A new
                            # one comes with its RULES_STEPS entry and its row in docs/reference/changelog.md
FORMATTED = (*FILES, "prices.yml", "playbooks.yml", "shift.yml", "selection.yml", "routing.yml")   # the files that
#                                                                                                carry it
OWN = ("release", "go", "ship")  # the rights every team has, named in people.yml or not
DIGEST_AT = time(9, 0)          # heals.yml `digest_at` where neither file sets it: the daily digest at 09:00
SESSION = "session"             # the right the owner holds only when people.yml lists them (core.engine)
RERUNS = 2                      # lifecycle.yml `change.reruns` when left out: a red head's failed jobs run again twice
# A state's `owner` words beside a right (core.timeouts `_owners`, core.reactions, core.outcomes): anything else names
# nobody, and fell silently to the owner before the loader refused it (STK-4135)
OWNERS = ("owner", "team", "assignee", "reviewer")
# The control plane's rights beyond those (its policy/people.json:9-23), each read as the right it
# stood for here before it had a name of its own, while people.yml `roles` does not name it (`PolicySet.right`); None:
# anyone people.yml names, as `hold` was. Its `asks` has no engine meaning yet (module doc), and `box` was named
# already (core.personal).
RIGHTS = {
    "hold": None,           # `hold` on an issue (core.commands)
    "appetite": "release",  # `appetite <n>` (core.commands, core.appetite)
    "class": "release",     # `class <name>` (core.commands, core.engine `_take_class`)
    "pause": "release",     # the control issue's mode (core.control)
    "stop": "release",
    "resume": "release",
    "accept": "owner",      # a reply to an agent's `test` ask: acceptance (core.asks)
    "decide": "owner",      # a reply to an agent's `decide` ask (core.asks)
}


class PolicyError(ValueError):
    """A policy file is missing or wrong; the message names the file and the key."""


class NewerRules(PolicyError):
    """A rules file is in a newer format than this Mandately reads; the message names the file."""


# The board connection's `writes` in connections.yml (STK-2984): `true` or `false` for every write at once, or one key
# for each of these, so a team turns them on one at a time. A key the mapping leaves out is off.
WRITES = ("asks", "intake", "dispatch", "timeouts", "shipping")


@dataclass(frozen=True)
class Writes:
    """Which of the watch's board writes are on: the asks the rules raise (`asks`), intake's comments (`intake`),
    planned items given to their agents (`dispatch`), late work chased (`timeouts`) and a person's `ship` run
    (`shipping`). The board's other writes (incident issues, spend and key asks, the shift's posts and its
    quiet-period ask, zoom's asks on the control issue, release by delegation, the Reviewer's and the Integrator's
    wake, the test boxes' verdicts, the notices to a team chat, each person's board Inbox kept in step with the ledger)
    come on only with all five, as with `true`."""
    asks: bool = False
    intake: bool = False
    dispatch: bool = False
    timeouts: bool = False
    shipping: bool = False

    @classmethod
    def every(cls, on: bool) -> Writes:
        return cls(*(on,) * len(WRITES))

    @property
    def on(self) -> tuple[str, ...]:
        return tuple(k for k in WRITES if getattr(self, k))

    @property
    def any(self) -> bool:
        return bool(self.on)

    @property
    def all(self) -> bool:
        return len(self.on) == len(WRITES)

    def value(self) -> bool | dict[str, bool]:
        """What connections.yml says, written the shortest way: `true` for all five, `false` for none, else each key."""
        return True if self.all else False if not self.any else {k: getattr(self, k) for k in WRITES}


def writes(value: object, where: str = "connections.yml: `board.writes`") -> Writes:
    """The board's `writes` as connections.yml gives it: true, false, or a mapping of WRITES keys to true or false.
    Raises PolicyError naming the key."""
    if isinstance(value, bool):
        return Writes.every(value)
    if not isinstance(value, dict):
        raise PolicyError(f"{where} is true, false, or each of {', '.join(WRITES[:-1])} and {WRITES[-1]} set to true "
                          f"or false, not {value!r}")
    for k, v in value.items():
        if k not in WRITES:
            raise PolicyError(f"{where[:-1]}.{k}` is not a write of the board (it takes {', '.join(WRITES[:-1])} and "
                              f"{WRITES[-1]})")
        if not isinstance(v, bool):
            raise PolicyError(f"{where[:-1]}.{k}` is true or false, not {v!r}")
    return Writes(**{k: v for k, v in value.items()})     # each key read above


Edit = tuple[tuple[str, ...], Any]      # a key's path in a file, and the value it gets


@dataclass(frozen=True)
class RulesStep:
    """What moves a rules file from format `to` - 1 to `to`: `edits(name, doc)` gives, for the file `name` read as
    `doc`, the values to set, by key path, None for a key it takes out (an empty list when the file is unchanged but
    for its `format`). The same edits upgrade a file in memory (`load`) and on disk, comments kept (`upgrade_text`)."""
    to: int
    edits: Callable[[str, dict], list[Edit]]


RULES_STEPS: list[RulesStep] = [RulesStep(2, old_rules.to_2), RulesStep(3, old_rules.to_3),
                                RulesStep(4, old_rules.to_4), RulesStep(5, old_rules.to_5)]


def format_of(name: str, doc: dict) -> int:
    """The format a rules file is written in: its `format`, else 1. Raises NewerRules for one newer than
    RULES_FORMAT."""
    n = doc.get(FORMAT, 1)
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise PolicyError(f"{name}: `{FORMAT}` is a whole number, 1 or more")
    if n > RULES_FORMAT:
        raise NewerRules(f"{name}: `{FORMAT}` is {n}, newer than this Mandately reads (format {RULES_FORMAT}). A newer "
                         "Mandately wrote it, so use that version, or a later one")
    return n


def rules_steps(name: str, n: int) -> list[RulesStep]:
    """The steps from format `n` to RULES_FORMAT, in order."""
    steps = [s for s in RULES_STEPS if n < s.to <= RULES_FORMAT]
    if [s.to for s in steps] != list(range(n + 1, RULES_FORMAT + 1)):
        raise PolicyError(f"{name}: this Mandately has no complete list of steps from format {n} to {RULES_FORMAT}")
    return steps


def _set(doc: dict, path: tuple[str, ...], value: Any) -> None:
    for key in path[:-1]:
        doc = doc.setdefault(key, {})
    doc[path[-1]] = value


def upgraded(name: str, doc: dict) -> dict:
    """`doc`, the file `name` as read, in RULES_FORMAT: a copy with each step's edits when it is older. Its `format` is
    read before core.schema `read` takes the file, so the read is noted here (`noted`)."""
    schema.noted(name.rsplit("/", 1)[-1], (FORMAT,))
    n = format_of(name, doc)
    if n == RULES_FORMAT:
        return doc
    doc = copy.deepcopy(doc)
    for step in rules_steps(name, n):
        for path, value in step.edits(name, doc):
            if value is not None:
                _set(doc, path, value)
            elif isinstance(parent := old_rules.at_path(doc, path[:-1]), dict):
                parent.pop(path[-1], None)
        doc[FORMAT] = step.to
    return doc


def upgrade_text(name: str, text: str, put: Callable[[str, tuple[str, ...], Any], str],
                 remove: Callable[[str, tuple[str, ...]], str] | None = None) -> str:
    """The text of the file `name` in RULES_FORMAT, each step's edits written by `put(text, path, value)` and a key a
    step takes out by `remove(text, path)` (the command line's comment-keeping editor, `cli.yamledit`), with its
    `format` set; `text` as it is when already current."""
    doc = yaml_load(text) or {}
    for step in rules_steps(name, format_of(name, doc)):
        for path, value in step.edits(name, doc):
            if value is None:
                if remove is None:
                    raise PolicyError(f"{name}: format {step.to} takes `{'.'.join(path)}` out, which this editor "
                                      "cannot")
                text = remove(text, path) if old_rules.at_path(yaml_load(text) or {}, path) is not None else text
                continue
            text = put(text, path, value)
        text = put(text, (FORMAT,), step.to)
        doc = yaml_load(text) or {}
    return text


def document(name: str, text: str) -> dict:
    """A rules file's text read as `load` reads it: YAML with a mapping at the top, upgraded to the newest format and
    held to its schema. The one read for a caller that needs one file and not the whole policy (the page's counts, the
    Agents screen's aliases, `mand up --users`). Raises PolicyError naming the file and the path."""
    try:
        doc = yaml_load(text) or {}
    except yaml.YAMLError as e:
        raise PolicyError(f"{name}: not valid YAML ({e})") from e
    if not isinstance(doc, dict):
        raise PolicyError(f"{name}: must be a mapping at the top")
    return checked(name, upgraded(name, doc))


def checked(name: str, doc: Any, at: str = "") -> Any:
    """A rules file's document held to its schema (core.schema, `admin/schemas/<name>.json`): the one definition of its
    keys and their shapes, which the page's form is drawn from too. A mistake names the file and the path."""
    try:
        return schema.read(name, doc, at)
    except schema.Invalid as e:
        raise PolicyError(str(e)) from None


@dataclass(frozen=True)
class ImpactClass:
    key: str
    name: str
    start: str              # `alone` or a role: who may move work into the started state
    merge: str              # `alone`, `review` (the review states' passes) or a role: who must approve before it merges
    ship: str = ALONE       # `alone` or a role: whose `ship` a deploy that carries the class's work waits for
    reach: str = ""         # classes.yml `merge: <state>`: the state of lifecycle.yml its change's work must reach,
    #                         every review state before it passed (`merge` is then `review`, `_merge_reach`); "": every review state
    depth: str = RESULT     # classes.yml `depth`: how much of its work reaches the people who hold `release` (core.zoom)
    autogo_on_check: bool = False   # classes.yml: an `autogo` level that names it covers it only once the box check its
    #                         issue asks for passed at the change's head (core.engine `_autogo`)
    sensitive_reads_as: str = ""    # classes.yml: playbooks.yml `zoom.sensitive_d` or more of a unit's items of this
    #                         class merged on a sensitive path make the unit read at least as this class; "": none


@dataclass(frozen=True)
class ReviewState:
    """A review step of a request's or a build's work (STK-3590): the state lifecycle.yml gives a `review`, whose role's
    agent gives the verdict there (core.review's `Review passed at <sha>`), in the order the file lists the states. A
    pass there moves the work to the next review state, after the last to the kind's `passed` state; a `changes` sends
    it back where the kind's `changes` says. `state` is "" for the one review a file whose states name none has, which
    moves nothing (people.yml `review_by`, below)."""
    state: str
    by: tuple[str, ...] = ()            # `review.by`: the roles whose agents give it; (): people.yml `review_by`, else
    #                                     every role that may review
    reviewers: tuple[str, ...] = ()     # those agents, as people.yml lists them (`_reviewers`)
    no_reviewer: str = ""               # why there is none, in one sentence; "" when there is one
    rounds: int = ROUNDS                # `review.rounds`, else classes.yml `review_rounds`: its rounds of changes


@dataclass(frozen=True)
class Standing:
    """A row of classes.yml `standing`: an issue it names by key, or the issues one creator files (in a project, under
    a title the pattern finds) take its class."""
    klass: str
    issue: str = ""                         # an issue's key; then nothing else is read
    creator: str = ""                       # who filed it, as people.yml names a person or an agent
    title: re.Pattern | None = None
    project: str = ""                       # the board project's name; "" for any
    own_agent: bool = False                 # `own_agent`: the work a row by creator finds has an agent of its own


@dataclass(frozen=True)
class Built:
    """classes.yml `built`: one set of files a command builds from their sources and the repository commits."""
    name: str
    paths: tuple[str, ...]      # the built files, each a path or a glob, `<repo>:<glob>` in one repository (`holds`)
    sources: tuple[str, ...]    # `from`: the files they are built from, never a built path
    build: str                  # the command that builds them, from the repository's root
    check: str                  # the command that proves them, as CI runs it


@dataclass(frozen=True)
class Steward:
    """sensitive.yml `steward` (core.steward): the agent whose pass decides the owner's paths in `merges`, under
    `autogo`, and its canary: the issue it asks on (`issue`; "" for the control issue), how often (`every_days`) and
    how long an answer may take (`timeout_min`)."""
    agent: str                              # the entry under people.yml `agents` that names it
    merges: tuple[str, ...]                 # path patterns, read as `go_paths` are
    issue: str = ""
    every_days: int = 7
    timeout_min: int = 120


@dataclass
class PolicySet:
    owner: list[str]
    roles: dict[str, list[str]]
    agents: list[str]
    classes: dict[str, ImpactClass]
    default_class: str
    labels: dict[str, str]                  # a board label that marks a class -> the class key
    go_paths: list[str]
    states: dict[str, dict]
    board_status: dict[str, str]            # the board's status name -> a state
    start_state: str
    aliases: dict[str, str] = field(default_factory=dict)  # an id seen on a source -> the person it is
    version: str = ""                       # a hash of the files: every verdict names the version it used
    source: dict[str, str] = field(default_factory=dict)
    done: str = ""                          # the state that means finished; see done_state
    fixes: dict = field(default_factory=dict)  # how a board marks a fix for what a deploy broke: labels, projects, metadata
    change_states: dict[str, dict] = field(default_factory=dict)  # the states a change moves through
    change_events: dict[str, str] = field(default_factory=dict)   # a forge event -> the state it moves a change to
    run_states: dict[str, dict] = field(default_factory=dict)     # the states an agent's run moves through
    reactions: tuple = ()           # lifecycle.yml `reactions:`, and `request.changes`, `build.changes`, `run.wakes`,
    #                                 `hosts.ask` and each state's `limits` as the same rows: what core.reactions does
    #                                 once a fact holds
    heals: tuple = ()               # heals.yml's rows as the same rows, on `finding.open` (core.heals, `_heals`): the
    #                                 default pack's with the team's beside them
    heal_commands: dict = field(default_factory=dict)  # heals.yml `commands`: {name: HealCommand}, what a `run` heal
    #                                 runs as the stack's job (core.heals `run`, core.queue `take_heals`)
    heal_consents: tuple = ()       # heals.yml `consents`: (command, the kind of finding it may act on) a person
    #                                 agreed to once, so a command that cannot be undone runs there unasked
    escalations: tuple = ()         # the wakes of the roles those rows' `escalate` names, on `finding.escalated`
    #                                 (core.heals `passed_on`, `_escalations`)
    digest_at: time = DIGEST_AT     # heals.yml `digest_at`: when the daily digest of escalated findings goes, in the
    #                                 team's time zone (core.notify `digest`)
    run_starts: "Starts | None" = None  # lifecycle.yml `run.starts` (core.starts); the default pack's when not given
    unstarted_after: timedelta | None = None   # lifecycle.yml `change.unstarted_after_min`: a passed change whose checks
    #                                 never started is asked about this long after it passed (core.integrator); None: never
    red_retry: bool = True      # lifecycle.yml `change.red_retry`: a change red at a head gets a fresh run there, by
    #                                 an update or its failed jobs run again, before its agent is told (core.integrator)
    reruns: int = RERUNS        # lifecycle.yml `change.reruns`: how many times a head's failed jobs run again, by the
    #                                 Integrator or on an agent's ask (core.integrator); an update spends none
    merged_to: dict[str, str] = field(default_factory=dict)      # lifecycle.yml `request.merged`, `build.merged`: the
    #                                 state a merged change moves the work it names to until it closes, by kind; a kind
    #                                 without one stays where it is (core.closing)
    merged_from: dict[str, tuple[str, ...]] = field(default_factory=dict)   # its `from`: the states it moves from, by
    #                                 kind; none listed: from any state that is not terminal
    landing_holds: tuple[dict, ...] = NOTHING["landing.holds"]  # lifecycle.yml `landing.holds`: rows over
    #                                 LANDING_FACTS whose verdicts (LANDING_HOLDS) hold the close of work whose change
    #                                 merged, each that holds said (core.closing)
    landing_leaves: tuple[dict, ...] = NOTHING["landing.leaves"]    # lifecycle.yml `landing.leaves`: rows over
    #                                 LEAVE_FACTS whose verdicts (LANDING_LEAVES) are work a merge never moves or closes
    landing_refused: str | None = None      # lifecycle.yml `landing.refused.role`: the register's role whose agent a
    #                                 land the Lander refused wakes on its issue; None: its reason is a comment there
    landing_quiet: timedelta = timedelta(0)     # lifecycle.yml `landing.quiet_min`: how long after a sub-issue closed
    #                                 the hold `quiet` keeps work that closes by its items open (core.closing)
    landing_keeps_open: tuple[str, ...] = ()    # lifecycle.yml `landing.keeps_open`: what undoes an agent's or a
    #                                 script's done while it is open, each a name of KEEPS_OPEN (core.closing `undo`)
    plan_refuses: tuple[str, ...] = ()      # lifecycle.yml `plans.refuses`: the work the `plan` tool files no plan on,
    #                                 each a name of PLAN_REFUSES (core.tools)
    waits_holds: tuple[dict, ...] = DEFAULT_WAITS["holds"]   # lifecycle.yml `waits.holds`: the rows of what keeps
    #                                 work from being planned, admitted or given out (core.waits)
    waits_box: tuple[dict, ...] = DEFAULT_WAITS["box"]   # lifecycle.yml `waits.box`: the rows of what keeps a change's
    #                                 test box from starting (core.minter)
    waits_merge: tuple[dict, ...] = DEFAULT_WAITS["merge"]   # lifecycle.yml `waits.merge`: the rows of what keeps a
    #                                 change of the issue from merging (core.gate, core.integrator)
    verdicts: dict[str, tuple[dict, ...]] = field(default_factory=lambda: _verdicts(None))   # lifecycle.yml
    #                                 `verdicts`: each table's rows of what Mandately decides on an event (core.engine)
    run_events: dict[str, object] = field(default_factory=dict)   # run.* -> a state, or {outcome: state}
    step_states: dict[str, dict] = field(default_factory=dict)    # the states a person's step moves through
    step_events: dict[str, object] = field(default_factory=dict)  # step.* -> a state, or {result: state}
    step_refuse: tuple[tuple[re.Pattern, str], ...] = ()     # lifecycle.yml `step.refuse`: a command the step tool
    #                                 refuses to file, by its pattern, and why (core.steps `refused`, `_step_refuse`)
    prices: dict[str, dict] = field(default_factory=dict)          # model (a glob) -> price per million tokens
    currency: str = ""
    class_text: re.Pattern | None = None    # classes.yml `text`: its one group names a class, on the first line
    released_with_parent: bool = False      # classes.yml: a release of an issue covers its sub-issues
    consent_stands_for_go: bool = False     # classes.yml: a change inside its issue's consent needs no go
    consent_stands_for_owner_go: bool = False   # classes.yml: a `go_paths` path named exactly in the consent the owner
    #                                         released stands for the owner's go on it (core.engine `owners_consent`)
    update_keeps: tuple[str, ...] = KEEPS   # classes.yml: what a change keeps when it is brought up to date with its
    #                                         base and its own files did not move: the review at an earlier head, a
    #                                         person's go given since those files last changed
    built: tuple[Built, ...] = ()           # classes.yml `built`: the files a change's fingerprint leaves out
    consent_with_parent: bool = True        # classes.yml: a sub-issue is bound by its parents' consent as by its own
    own_go: bool = True                     # classes.yml: the go of the person who opened a change passes it
    consent_scope: str = HELD               # classes.yml: `held`, the merge check fails a path outside its issue's
    #                                         `scope:` only where sensitive.yml `go_paths` holds it; `all`, any path
    consent_delegated: tuple[str, ...] = DELEGATED  # classes.yml: the kinds of line a release by delegation agrees
    #                                         to; any other line, or a scope entry on a `go_paths` path, is a person's
    consent_enforce: str = REFUSE           # classes.yml: `refuse`, a person's release of work whose block lacks a
    #                                         line its class needs is refused, naming each; `off`, it stands
    consent_enforce_since: date | None = None   # classes.yml: the day `consent_enforce` began; a release said before it
    #                                         is not refused (the team's rule then); None: every release is read so
    consent_fix: str | None = None          # classes.yml `consent_fix.role`: the register's role whose agent a filing
    #                                         without the lines its class needs wakes, to write them; None: nobody
    ask_metadata: dict = field(default_factory=dict)    # lifecycle.yml `asks.metadata`: the marks of an ask issue
    ask_title: re.Pattern | None = None                 # lifecycle.yml `asks.title`: the title of an ask issue
    ask_status: str | None = None                       # lifecycle.yml `asks.status`: the board status an ask issue is
    #                                                     filed in; None: the board's own (core.asks `on_child`)
    ask_extra: dict = field(default_factory=dict)       # lifecycle.yml `asks.extra`: the metadata an ask issue is filed
    #                                                     with beside its marks, `{person}` for the person it waits on
    signature: str | None = None                        # lifecycle.yml `signature`: the last line of what Mandately
    #                                                     itself posts on the board (None: unsigned)
    ask_quiet: tuple[str, ...] = ()                     # lifecycle.yml `asks.quiet`, the old form of `asks.reach`:
    #                                                     the rights whose asks stay off the board, read as rows
    #                                                     before `ask_reach` (core.asks `rows`)
    ask_reach: tuple[dict, ...] = ()                    # lifecycle.yml `asks.reach`: which asks reach a person's board
    #                                                     Inbox (`inbox`) or wait on the stack's Inbox (`page`), rows
    #                                                     of facts (core.asks `reach`); the default pack's without it
    ask_to: dict[str, tuple] = field(default_factory=dict)  # people.yml `ask_to`: a right (or `*`) -> the one person
    #                                                         its asks go to, or FILER: the root issue's filer when
    #                                                         they hold the right (core.asks `to`)
    ask_closed_days: int = 0            # lifecycle.yml `asks.closed_days`: an ask whose own issue a person closed on
    #                                     the board within this many days is answered as closed; 0 off (core.asks)
    ask_no: tuple[str, ...] = ()        # lifecycle.yml `asks.no_words`: the words that say no to a go ask (core.asks)
    ask_also: dict[str, tuple[str, ...]] = field(default_factory=dict)  # lifecycle.yml `asks.also`: a right -> the
    #                                     commands beside its own word and `hold` that answer its ask (a `go`
    #                                     answers only an ask for a `go` or one that offers it, core.asks `takes_go`)
    ask_tell: str | None = None         # lifecycle.yml `asks.tell.role`: the role whose agent is told of a reply to
    #                                     Mandately's own ask that does not answer it (core.asks); None: nobody
    ask_late_days: int = 0              # lifecycle.yml `asks.tell.late_days`: a reply this many days after the
    #                                     answer, on the ask's own issue, is still told; 0 off
    ask_tell_quiet: tuple[str, ...] = ()    # lifecycle.yml `asks.tell.quiet`: the replies told to nobody (TELL_QUIET)
    ask_roles: tuple[str, ...] = ()     # lifecycle.yml `asks.roles`: the register's roles an agent's ask may go to
    host_metadata: dict = field(default_factory=dict)   # lifecycle.yml `hosts.metadata`: the marks of host-session work
    host_line: re.Pattern | None = None                 # lifecycle.yml `hosts.first_line`: its first line
    host_note: re.Pattern | None = None                 # lifecycle.yml `hosts.note`: a comment that takes it
    host_dismiss: bool = False          # lifecycle.yml `hosts.dismiss`: any reply but `go` or `hold` closes the
    #                                     host-session ask as dismissed (core.asks `_dismissed`)
    host_go_metadata: dict = field(default_factory=dict)    # lifecycle.yml `hosts.go_metadata`: what a `go` on the
    #                                     host-session ask writes on its item, `{time}` its time (core.asks `mark_go`)
    host_how: str | None = None         # lifecycle.yml `hosts.how`: the host-session ask's Details, how to start a
    #                                     session (`{key}` the item, `{request}` what waits on it; core.reactions)
    learnings_key: str | None = None    # lifecycle.yml `learnings.metadata`: the comments a close resolves (closing)
    retention: dict[str, int] = field(default_factory=dict)       # a row kind -> days a closed row of it is kept
    words: dict[str, str] = field(default_factory=dict)            # lifecycle.yml `words`: a team's word -> a command
    hold_lifted_by: tuple[str, ...] | None = None   # lifecycle.yml `hold.lifted_by`: the commands whose word lifts a
    #                                 `hold` (core.engine `held`); None: the default pack's (`lifts_hold`)
    standing: list[Standing] = field(default_factory=list)         # classes.yml `standing`
    consent_kinds: dict[str, tuple[str, ...]] = field(default_factory=dict)  # classes.yml `classes.<X>.consent`
    incident_states: dict[str, dict] = field(default_factory=dict)  # lifecycle.yml `incident.states`
    build_states: dict[str, dict] = field(default_factory=dict)     # lifecycle.yml `build.states`: a sub-issue's
    build_status: dict[str, str] = field(default_factory=dict)      # the board's status name -> a build's state
    ship_states: dict[str, dict] = field(default_factory=dict)      # lifecycle.yml `ship.states`: a train's
    spend_states: dict[str, dict] = field(default_factory=dict)     # lifecycle.yml `spend.states`: a budget's month
    main: "Main" = None                                             # lifecycle.yml `main`: main's own checks (core.mainline)
    main_states: dict[str, dict] = field(default_factory=dict)      # lifecycle.yml `main.states`
    caps: dict[str, dict] = field(default_factory=dict)            # prices.yml `caps`: a budget -> its caps
    subscriptions: dict[str, dict] = field(default_factory=dict)   # prices.yml `subscriptions`: a seat -> its prices
    spend_rules: dict = field(default_factory=lambda: _spend_rules({}))  # prices.yml's top-level spend reading keys
    selection: dict | None = None           # selection.yml, checked (core.selection); None without the file, or with a
    #                                         file of Mandately's own tables alone (core.selection OWN)
    loop: object = None                     # selection.yml `loop` and `params.loop` (core.selection Loop): the team's,
    #                                         else the default pack's; core.reactions' breaker reads it
    refused: tuple = ((), {})               # selection.yml `refused` and `params.refused` (core.selection OWN): the
    #                                         team's, else the default pack's; core.integrator reads it when the forge
    #                                         refuses a merge
    tables: dict = field(default_factory=dict)  # selection.yml's rework, rollup and widen rows (core.selection
    #                                         THRESHOLDS): the team's, else the default pack's
    stalled: tuple = ()                     # selection.yml `stalled` (core.selection OWN): the team's, else the default
    #                                         pack's; core.timeouts `stalled` reads it, and asks nothing without it
    filing: tuple = ((), {})                # selection.yml `filing` and `params.filing.needs` (core.selection OWN):
    #                                         the rows, and {playbook: {kind: parts}}, the team's over the default
    #                                         pack's; core.intake reads what a filing lacks (`_filing`)
    trains: dict | None = None              # selection.yml's train tables (core.selection TRAIN_ISSUE), the team's own,
    #                                         {table: rows}: a train's own issue (core.shipper); None without them
    ship: dict | None = None                # ship.yml, checked (`_ship`); None without the file
    reviewers: tuple[str, ...] = ()         # the agents who give a review of any review state (`reviews`)
    no_reviewer: str = ""                   # why there is none, in one sentence; "" when there is one
    reviews: dict[str, tuple[ReviewState, ...]] = field(default_factory=dict)  # lifecycle.yml's review states, by
    #                                         kind (request, build), in order: what a class's `merge: review` waits for
    passed_to: dict[str, str] = field(default_factory=dict)    # lifecycle.yml `request.passed`, `build.passed`: the
    #                                         state a pass of the last review state moves the work to; none: it stays
    release_reviewers: tuple[str, ...] = ()     # the agents whose `reviewed: agree` releases work by delegation
    agent_files: tuple = ()                 # agents/: the team's agent files (core.agents `Definition`), which the fact
    #                                         `agents.differ` compares with the board; () when one has a mistake
    review_rounds: int = ROUNDS             # classes.yml: the rounds of changes before a person decides
    levels: dict[str, tuple[str, ...]] = field(default_factory=dict)   # classes.yml `levels`: a word `autogo` and
    #                                 `autoship` take -> the classes it covers (core.control)
    work_classes: tuple[str, ...] = ()      # classes.yml `work_classes`: the classes of work a word may set
    word_class: dict[str, str] = field(default_factory=dict)   # lifecycle.yml `words`: a team's word -> the class it
    #                                                            sets (`{command: release, class: expedite}`)
    key_names: tuple[str, ...] = ()         # sensitive.yml `keys.names`: credential names, whatever their shape
    key_pattern: re.Pattern | None = CREDENTIAL     # sensitive.yml `keys.pattern`: what else reads as one
    key_reads: tuple[tuple[tuple[str, ...], re.Pattern], ...] = ()     # sensitive.yml `keys.reads`: (files, read) rows
    generated: list[str] = field(default_factory=list)      # sensitive.yml `generated`: generated output's paths
    free_paths: list[str] = field(default_factory=list)     # sensitive.yml `free_paths`: in every issue's consent
    look_paths: list[str] | None = None     # sensitive.yml `look_paths`: what a visual change's look is of; None unset
    never_consent: list[str] = field(default_factory=list)  # sensitive.yml `never_consent`: no consent gives its go
    never_deputy: list[str] = field(default_factory=list)   # sensitive.yml `never_deputy`: no deputy's go passes it
    max_blob: int | None = None             # sensitive.yml `max_blob_mb`, in bytes: the largest file a change holds
    steward: Steward | None = None          # sensitive.yml `steward` (core.steward); None without it
    known_reds: tuple[tuple[str, str, str], ...] = ()   # sensitive.yml `known_red`: (repo, check, issue), each a check
                                                        # that holds no change until its issue makes it green
    playbooks: Playbooks | None = None      # playbooks.yml, checked (core.playbooks): the team's, else the default pack's
    shift: ShiftRules | None = None         # shift.yml, checked (core.shift); None without the file
    routing: RoutingRules | None = None     # routing.yml, checked (core.routing); None without the file
    timezone: str = ""                      # people.yml `timezone`: the team's time zone; "" for the machine's
    boxes: tuple = ()                       # people.yml `boxes`: each person's own box (core.personal `Box`)
    standing_consent: dict = field(default_factory=dict)    # people.yml `consent`: person or agent -> their standing
    #                                 consent lines, as written (core.deputies, STK-4843)
    deputies: tuple = ()                    # people.yml `deputy`: each person's deputy (core.deputies `Deputy`)
    waiting: dict = field(default_factory=dict)     # people.yml `waiting`: person -> the issue their Inbox is written to
    waiting_order: tuple[str, ...] = WAITING_MOVES  # people.yml `waiting_order`: the moves in the order that text's
    #                                 Needs you lists them (cli/waiting); the default pack's when the file has none
    waiting_link: str | None = None     # people.yml `waiting_link`: the address that text's first line links for what
    #                                 waits on others; None: no link
    session_hours: int | None = field(default_factory=lambda: _people_default("session_hours"))
    #                                 people.yml `session_hours`: how long a sign-in to the stack's page lasts
    #                                 (cli.signin); the default pack's when the file has none
    session_recheck_min: int | None = field(default_factory=lambda: _people_default("session_recheck_min"))
    #                                 people.yml `session_recheck_min`: how often the page asks Multica about a
    #                                 signed-in token again; the default pack's when the file has none
    crack_after: timedelta = timedelta(minutes=25)  # lifecycle.yml `cracks.after_min`: how long work nobody moves is
    #                                 quiet before it is a crack (core.cracks); the default pack's value
    session_for: timedelta = timedelta(minutes=480)     # lifecycle.yml `cracks.session_min`: how long a host session
    #                                 holds the host work it took after the work's last event (core.needs_you `held`)
    repeats: dict = field(default_factory=dict)     # lifecycle.yml `repeats`: how often a kind of finding comes back
    #                                 before one request is filed for it (core.repeats); the default pack's block, and
    #                                 its `min_open_min` and `normal` where the team's block has none
    repeat_sources: dict = field(default_factory=dict)  # lifecycle.yml `repeats.sources`: each source that files when
    #                                 its spells come back, by name (RepeatSource, `_repeat_sources`)
    test_command: str | None = None         # lifecycle.yml `test_command`: how CI runs the tests (core.environment)
    boxed: tuple[str, ...] | None = None    # connections.yml `cloud.repos`: the repositories a test box readies; None:
    #                                         every one (`readies`, core.boxes)
    box_rows: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = ()     # connections.yml `cloud.parts`: rows of
    #                                         (paths, issues): a change touching one runs those issues' own parts
    unboxed: tuple[str, ...] = ()           # connections.yml `cloud.unboxed`: paths no box check reads (`boxless`)
    holder_rows: tuple[dict, ...] = ()      # lifecycle.yml `holders`: who holding open work leaves it to Mandately to
    #                                 give out, rows of facts (core.dispatch `givable`); the default pack's without it
    adoption: tuple[dict, ...] = ()         # lifecycle.yml `adoption`: what each open sub-issue of an adopted request
    #                                 is on its plan, rows of facts (core.plans `adopt`); the default pack's without it
    write_rows: tuple[dict, ...] = ()       # lifecycle.yml `writes`: whether a pass makes a board write, rows of
    #                                 facts (core.writing `Gate`, STK-3622); the default pack's without it

    @property
    def run_wakes(self) -> tuple:
        """lifecycle.yml `run.wakes`, as the reactions it loads to."""
        return tuple(r for r in self.reactions if r.key.startswith("run.wakes."))

    @property
    def host_ask(self) -> str | None:
        """lifecycle.yml `hosts.ask`: `blocking`, when host work released work waits on asks the owner; else None."""
        return "blocking" if any(r.key == "hosts.ask" for r in self.reactions) else None

    @property
    def tz(self) -> tzinfo | None:
        """The team's time zone, for a time of day a person says (core.control `pause until`); None: the machine's."""
        return ZoneInfo(self.timezone) if self.timezone else None

    @property
    def alone(self) -> tuple[str, ...]:
        """The classes whose work starts alone, in classes.yml's order: the classes a release by delegation covers
        (core.delegation, the facts `impact_alone` and `delegation_on`)."""
        return tuple(k for k, c in self.classes.items() if c.start == ALONE)

    @property
    def release_level(self) -> str | None:
        """The word `autorelease` takes besides `off`: the classes that start alone with a slash between them, in
        classes.yml's order (`params.autorelease`, core.control); None when no class starts alone."""
        return "/".join(self.alone) or None

    def class_named(self, text: object) -> str | None:
        """The class `text` names, its key in any case (metadata `impact`, a first line's class); None for none."""
        t = str(text or "").strip().lower()
        return next((k for k in self.classes if k.lower() == t), None) if t else None

    def consent_of(self, klass: str) -> tuple[str, ...] | None:
        """The kinds of line class `klass`'s `## Consent` block must hold (classes.yml `consent`); None when its class
        has no `consent` key, so nothing is checked."""
        return self.consent_kinds.get(klass)

    def marks_fix(self, data: dict) -> bool:
        """Does a unit's data (its labels, project, metadata) carry the policy's mark of a fix? A metadata value of
        `*` matches any value the key holds."""
        f = self.fixes
        if set(f.get("labels") or []) & set(data.get("labels") or []):
            return True
        if data.get("project") and data["project"] in (f.get("projects") or []):
            return True
        from mandately.core import selection
        return selection.marked(data.get("metadata"), f.get("metadata") or {})

    def is_ask(self, data: dict) -> bool:
        """Is a board issue (its metadata and title) one the team asks a person on (`asks:`)? Any one metadata value
        it lists, `*` for any value, or a title its pattern finds."""
        from mandately.core import selection
        if selection.marked(data.get("metadata"), self.ask_metadata):
            return True
        return self.ask_title is not None and bool(self.ask_title.search(str(data.get("title") or "")))

    def is_host(self, data: dict) -> bool:
        """Is a board issue (its metadata and first line) a person's host-session work (`hosts:`)? A metadata key holding
        one of the values listed for it, compared in any case, or a first line its pattern finds."""
        from mandately.core import selection
        if selection.marked(data.get("metadata"), self.host_metadata):
            return True
        return self.host_line is not None and bool(self.host_line.search(str(data.get("first_line") or "")))

    def is_take(self, text: str) -> bool:
        """Is a comment a host session's take note (`hosts.note`)?"""
        return self.host_note is not None and bool(self.host_note.search(str(text or "")))

    # --- reading the policy -------------------------------------------------------------------------------------
    def person(self, actor_id: str) -> str:
        """The person (or agent) an id seen on a source belongs to: its alias target, else the id itself."""
        return self.aliases.get(actor_id, actor_id)

    def right(self, name: str | None) -> str | None:
        """The right the engine reads for `name`: itself when people.yml `roles` names it; else a team's own word as
        its command's right (lifecycle.yml `words:`, core.commands), and one of `RIGHTS` as the right it stood for;
        None for anyone people.yml names. A file that predates a right so keeps what it had."""
        seen = set()
        while name is not None and name not in self.roles and name not in seen:
            seen.add(name)
            if name in self.words:
                name = COMMANDS[self.words[name]]
            elif name in RIGHTS:
                name = RIGHTS[name]
            else:
                break
        return name

    def is_right(self, name: str) -> bool:
        """Is `name` a right people.yml gives (or the owner's, or one of `RIGHTS`), rather than a role of the
        register?"""
        return name == "owner" or name in OWN or name in RIGHTS or name in self.roles

    def has_role(self, actor: str, role: str | None) -> bool:
        """Does `actor` hold the right `role`, as `right` reads it? The owner holds every right but `session`."""
        actor = self.person(actor)
        if role == ALONE:
            return True
        return actor in self.holders(role)

    def holders(self, role: str | None) -> list[str]:
        """Who holds the right `role`, the owner first: `owner` the owner alone; one people.yml does not name and that
        stands for anyone it names (`hold`), the owner and everyone `roles` lists; else the owner (but for `session`)
        and the people the role lists. Agents too, when the file lists one."""
        role = self.right(role)
        if role == "owner":
            return list(self.owner)
        if role is None:
            return list(dict.fromkeys([*self.owner, *(p for people in self.roles.values() for p in people)]))
        return list(dict.fromkeys([*(self.owner if role != SESSION else ()), *self.roles.get(role, [])]))

    def is_agent(self, actor: str) -> bool:
        return self.person(actor) in self.agents

    def is_reviewer(self, actor: str, among: tuple[str, ...] | None = None) -> bool:
        """Is the id `actor` one of the `reviewers` (or of `among`, one review state's: `reviewers_of`): the entry
        people.yml lists under `agents` for one of them, the id itself or through an alias? A name on the board never
        makes it one."""
        return self._listed(actor, self.reviewers if among is None else among)

    def review_states(self, kind: str | None) -> tuple[ReviewState, ...]:
        """The review states of work of `kind` (request or build; a build without its own block reads a request's), in
        the order a change passes them."""
        return self.reviews.get(kind or "request") or self.reviews.get("request") or (ReviewState(""),)

    def reviewers_of(self, kind: str | None, rs: ReviewState) -> tuple[str, ...]:
        """The agents who give the review of `rs`: with one review state, the policy's `reviewers`, which are its."""
        return self.reviewers if len(self.review_states(kind)) == 1 else rs.reviewers

    def no_reviewer_of(self, kind: str | None, rs: ReviewState) -> str:
        return self.no_reviewer if len(self.review_states(kind)) == 1 else rs.no_reviewer

    def review_through(self, kind: str | None, reach: str = "") -> tuple[ReviewState, ...]:
        """The review states a change of work of `kind` passes before it merges, in order: every one for `merge: review`
        (`reach` "") or the kind's `passed` state, else those lifecycle.yml lists before the state `reach` names."""
        every = self.review_states(kind)
        if not reach or reach == REVIEW or reach == self.passed_to.get(kind or "request"):
            return every
        order = list(self.build_states if kind == "build" and self.build_states else self.states)
        at = order.index(reach) if reach in order else len(order)
        return tuple(rs for rs in every if rs.state in order and order.index(rs.state) < at)

    def review_next(self, kind: str | None, state: str) -> str | None:
        """The state a pass in the review state `state` moves work of `kind` to: the next review state, after the last
        the kind's `passed` state; None when it stays."""
        names = [rs.state for rs in self.review_states(kind)]
        if not state or state not in names:
            return None
        i = names.index(state)
        return names[i + 1] if i + 1 < len(names) else self.passed_to.get(kind or "request")

    def is_release_reviewer(self, actor: str) -> bool:
        """Is the id `actor` one of the `release_reviewers`, in the same way? `release_by` narrows them, `review_by`
        only the merge's."""
        return self._listed(actor, self.release_reviewers)

    def _listed(self, actor: str, names: tuple[str, ...]) -> bool:
        listed = {agent_entry(r, self.agents, self.aliases) for r in names}
        return self.is_agent(actor) and self.person(actor) in listed

    def impact_of(self, explicit: str | None = None, labels: list[str] | None = None,
                  first_line: str | None = None, *, key: str | None = None, title: str | None = None,
                  project: str | None = None, creator: str | None = None) -> str:
        """A unit's class: the board's `impact`, else a label that marks one, else a `standing` row it matches, else
        `text` on the description's first line, else the default."""
        return self.impact_read(explicit, labels, first_line, key=key, title=title, project=project,
                                creator=creator)[0]

    def impact_read(self, explicit: str | None = None, labels: list[str] | None = None,
                    first_line: str | None = None, *, key: str | None = None, title: str | None = None,
                    project: str | None = None, creator: str | None = None) -> tuple[str, str]:
        """`impact_of`, and where the class was read (one of CLASS_SOURCES): `impact`, `label`, `standing`,
        `first line` or `default`."""
        if explicit and explicit in self.classes:
            return explicit, "impact"
        for label in labels or []:
            if label in self.labels:
                return self.labels[label], "label"
        standing = self.standing_class(key, title, project, creator)
        if standing:
            return standing, "standing"
        if self.class_text is not None and first_line:
            m = self.class_text.search(str(first_line))
            if m and m.group(1) in self.classes:
                return m.group(1), "first line"
        return self.default_class, "default"

    def standing_key(self, key: str | None) -> str | None:
        """The class `standing` gives an issue it names by key, or None."""
        return self.standing_class(key, None, None, None) if key else None

    def standing_class(self, key: str | None, title: str | None, project: str | None,
                       creator: str | None, own: bool = False) -> str | None:
        """The class of the first `standing` row an issue matches: by its key, or filed by the row's creator (in its
        project, when it names one, under a title its pattern finds), read by core.selection `decide` (STK-3630); the
        title's pattern is a text read the row declares. With `own`, only the rows whose work has an agent of its own:
        a row by key, or one by creator that says `own_agent` (core.dispatch `own_agent`). None when none matches."""
        from mandately.core import selection
        rows = [{"when": [f"issue is {s.issue}"] if s.issue else [f"creator is {self.person(s.creator)}",
                                                                   *([f"project is {s.project}"] if s.project else [])],
                 "then": s.klass} for s in self.standing if (s.issue or s.title.search(str(title or ""))) and
                (not own or s.issue or s.own_agent)]
        fns = {"issue": lambda: key, "project": lambda: project, "creator": lambda: creator and self.person(str(creator))}
        return selection.decide([*rows, {"when": [], "then": None}], selection.Facts(fns))[0]

    def sensitive(self, paths: list[str], repo: str | None = None) -> list[str]:
        """The paths of a change in `repo` that always need the owner's go (sensitive.yml `go_paths`, read by
        `holds`); with no repository known, every entry holds."""
        return [p for p in paths if any(holds(g, p, repo) for g in self.go_paths)]

    def generated_paths(self, paths: list[str], repo: str | None = None) -> list[str]:
        """The paths that are generated output (sensitive.yml `generated`, read as `go_paths` are): the owner's go,
        never consent."""
        return [p for p in paths if any(holds(g, p, repo) for g in self.generated)]

    def unbuilt(self, change: dict) -> dict:
        """Change `change` (`repo`, `files`, `paths`) less the files a classes.yml `built` row names in its repository:
        what its fingerprint is read from (core.engine `change_of`, core.minter `own_of`), so a head whose change
        differs only in its built files holds the same change (STK-4594). Its sources stay in, and CI's check proves the
        built files match them. Unchanged without a row, a repository or a list of files."""
        repo, files = change.get("repo"), change.get("files")
        if not self.built or not repo or not isinstance(files, list):
            return change
        built = [g for b in self.built for g in b.paths]
        out = lambda p: any(holds(g, str(p), str(repo)) for g in built)    # noqa: E731
        return {**change, "files": [f for f in files if not (isinstance(f, dict) and out(f.get("path") or ""))],
                "paths": [p for p in change.get("paths") or [] if not out(p)]}

    def free(self, paths: list[str], repo: str | None = None) -> list[str]:
        """The paths every change may touch whatever its issue's consent (sensitive.yml `free_paths`, read as
        `go_paths` are): consent's scope never misses them. A path in `go_paths` still waits for the owner's go."""
        return [p for p in paths if any(holds(g, p, repo) for g in self.free_paths)]

    def looked(self, paths: list[str], repo: str | None = None) -> list[str] | None:
        """The paths of a change in `repo` a person looks at when its check is visual (sensitive.yml `look_paths`, read
        as `go_paths` are), or None when the file sets no `look_paths`: then a look is of every change (core.gate)."""
        return None if self.look_paths is None else \
            [p for p in paths if any(holds(g, p, repo) for g in self.look_paths)]

    def scope_binds(self, paths: list[str], repo: str | None = None) -> list[str]:
        """The paths of a change in `repo` an issue's `scope:` lines bind at the merge (classes.yml `consent_scope`):
        under `held`, those `go_paths` hold, as the control plane's gate read scope only on a change that asked the
        owner's go (its policy/consent.yml:21-30 at ec376dc5: "A `scope` line for a path that is not held is checked
        by nothing", as its working agreements put it, 15b); under `all`, every path. Never a `free_paths` one."""
        bound = [p for p in paths if not self.free([p], repo)]
        return bound if self.consent_scope == ALL else self.sensitive(bound, repo)

    def never_consented(self, path: str, repo: str | None = None) -> bool:
        """Is `path` one no consent gives the owner's go on (sensitive.yml `never_consent`, read as `go_paths` are):
        the control plane's policy/consent.yml `never`, what CI runs and the rules of who merges what?"""
        return any(holds(g, path, repo) for g in self.never_consent)

    def held_entry(self, repo: str, entry: str) -> bool:
        """Does the consent `scope:` entry `entry` (a path or a glob) in `repo` name or cover a path sensitive.yml
        `go_paths` holds (core.consent `overlaps`, read wide)? Such an entry is a person's to agree to, never a release
        by delegation's (core.consent `for_person`)."""
        for g in self.go_paths:
            m = _consent.ENTRY.match(g)
            if m is not None and not _consent._same_repo(m["repo"], repo):
                continue
            if _consent.overlaps(entry, m["path"] if m is not None else g):
                return True
        return False

    def for_person(self, c: "_consent.Consent") -> list[str]:
        """The lines of consent `c` only a person agrees to (core.consent `for_person`): every kind classes.yml
        `consent_delegated` does not name, and each scope entry on a `go_paths` path (`held_entry`)."""
        return _consent.for_person(c, self.consent_delegated, self.held_entry)

    def credentials(self, text: str, path: str | None = None) -> list[str]:
        """The credential names `text` (lines of the file at `path`) holds, once each in order: those `keys.names`
        lists, and words that match `keys.pattern`. With `keys.reads`, a word that matches the pattern is one only where
        a row whose `files` hold `path` reads it (STK-3249): from the environment or a secret store, never an upper-case
        word in code, a test or a doc; without a path, only the listed names count."""
        found = [n for n in self.key_names if re.search(rf"(?<![A-Za-z0-9_]){re.escape(n)}(?![A-Za-z0-9_])", text)]
        if self.key_pattern is not None and not self.key_reads:
            found += self.key_pattern.findall(text)
        elif self.key_pattern is not None and path is not None:
            for files, read in self.key_reads:
                if holds_file(files, path):
                    found += [m["name"] for m in read.finditer(text) if self.key_pattern.fullmatch(m["name"])]
        return list(dict.fromkeys(found))

    def known_red(self, repo: str | None, check: str) -> str | None:
        """The issue that makes `check` green in `repo`, when sensitive.yml lists it as known red there, else None. The
        repository matches by its short name or as owner/name, as a `<repo>:<glob>` entry does; with no repository
        known, nothing is known red."""
        return next((issue for r, c, issue in self.known_reds if repo and c == check and _consent._same_repo(r, repo)),
                    None)

    def readies(self, repo: str | None) -> bool:
        """Does a test box ready a change in `repo` (connections.yml `cloud.repos`, core.boxes `readies`)? Intake asks
        no box check, and the merge check waits for none, of a change in a repository it does not (STK-4628)."""
        from mandately.core import boxes        # it reads the adapters, which read this module
        return repo is None or boxes.readies(self.boxed, repo)

    def box_parts(self, repo: str | None, paths: list[str]) -> tuple[str, ...]:
        """The issues whose own part a box check of a change in `repo` that touches `paths` runs, by connections.yml
        `cloud.parts` (each row's paths read as `go_paths` are, `holds`), each once and in the rows' order: none in a
        repository no box readies, or one not known (core.minter `wanted`, STK-4783)."""
        if not self.box_rows or not repo or not self.readies(repo):
            return ()
        return tuple(dict.fromkeys(k for globs, keys in self.box_rows
                                   if any(holds(g, str(p), repo) for p in paths for g in globs) for k in keys))

    def boxless(self, repo: str | None, paths: list[str]) -> bool:
        """Does a change in `repo` that touches `paths` touch only paths no box check reads (connections.yml
        `cloud.unboxed`, each read as `go_paths` are, `holds`)? Such a change asks no box check, and its paths ask no
        other issue's (core.minter `wanted`, core.intake `_covered`). False with no paths, or none named."""
        return bool(self.unboxed) and bool(paths) and all(any(holds(g, str(p), repo or "") for g in self.unboxed)
                                                          for p in paths)

    def state_for(self, board_status: str) -> str | None:
        return self.board_status.get(board_status)

    def terminal(self, state: str) -> bool:
        return bool(self.states.get(state, {}).get("terminal"))

    @property
    def done_state(self) -> str:
        """The state that means finished (as opposed to cancelled): lifecycle.yml's `request.done`, else the first
        terminal state."""
        return self.done or next((s for s, spec in self.states.items() if spec.get("terminal")), "")

    @property
    def first_state(self) -> str:
        """Where a request starts when its board status maps to no state and it has none yet."""
        return next(iter(self.states))

    def change_state(self, event: str) -> str | None:
        """The state a forge event moves a change to (`pr.approved` is a review that approves)."""
        return self.change_events.get(event)

    def change_terminal(self, state: str) -> bool:
        return bool(self.change_states.get(state, {}).get("terminal"))

    def run_state(self, event: str, outcome: str | None = None) -> str | None:
        """The state a run event moves an agent's run to; for an event mapped by outcome, the outcome's."""
        to = self.run_events.get(event)
        if isinstance(to, dict):
            return to.get(str(outcome)) if outcome is not None else None
        return to

    def run_terminal(self, state: str) -> bool:
        return bool(self.run_states.get(state, {}).get("terminal"))

    def step_state(self, event: str, result: str | None = None) -> str | None:
        """The state a step event moves a person's step to; for step.closed, its result's."""
        to = self.step_events.get(event)
        if isinstance(to, dict):
            return to.get(str(result)) if result is not None else None
        return to

    def step_terminal(self, state: str) -> bool:
        return bool(self.step_states.get(state, {}).get("terminal"))

    def cost_of(self, usage: list[dict]) -> float | None:
        """What a run's token usage cost, in `currency`: None when there is no usage or a model has no price."""
        if not usage:
            return None
        total = 0.0
        for u in usage:
            price = next((v for k, v in self.prices.items() if fnmatch.fnmatchcase(str(u.get("model", "")), k)), None)
            if price is None:
                return None
            total += sum(float(u.get(f"{kind}_tokens") or 0) * float(price[kind]) for kind in PRICE_KINDS) / 1e6
        return round(total, 6)

    def rule(self, path: str) -> str:
        """How a verdict cites the policy: the line it read and the version it read it in."""
        return f"{path}@{self.version[:8]}"


def load(directory: str | Path) -> PolicySet:
    """Read a `.mandately/` directory. Raises PolicyError naming the file and key of the first problem."""
    d = Path(directory)
    docs, raw = {}, {}
    for name in FILES:
        p = d / name
        if not p.is_file():
            raise PolicyError(f"{name}: missing in {d}")
        raw[name] = p.read_text()
        docs[name] = document(name, raw[name])

    people = docs["people.yml"]
    owner = people["owner"]
    roles = {str(r): list(m or []) for r, m in (people.get("roles") or {}).items()}
    agents = people.get("agents") or []
    aliases = {str(k): str(v) for k, v in (people.get("aliases") or {}).items() if v is not None}
    for k, v in aliases.items():
        if v in aliases:
            raise PolicyError(f"people.yml: aliases.{k} points at `{v}`, which is itself an alias; name the person")
    for where, names in [("owner", owner), *[(f"roles.{r}", m) for r, m in roles.items()], ("agents", agents)]:
        for n in names:
            if n in aliases:
                raise PolicyError(f"people.yml: {where} names `{n}`, an alias of `{aliases[n]}`; name `{aliases[n]}`")
    _rights(people.get("rights"), roles)

    cdoc = docs["classes.yml"]
    cmap = cdoc["classes"]
    known_rights = {ALONE, "owner", *roles.keys(), "release", "go", "ship"}
    classes, consent_kinds, reach = {}, {}, {}
    pack = default_document("classes.yml").get("classes") or {}     # a class's key a team's file leaves out: the
    #                                                                  default pack's class of the same name's (STK-3333)
    for key, c in cmap.items():
        where = f"classes.yml: classes.{key}"
        if c is None:
            raise PolicyError(f"{where} must be a mapping")
        for right in ("start", "merge"):
            v = c[right]
            if v == REVIEW and right == "start":
                raise PolicyError(f"{where}.start: `review` is for `merge` only. Work starts `alone` or on a "
                                  "person's word, such as `release`")
            if v == REVIEW and REVIEW in roles:
                raise PolicyError(f"people.yml: roles.review: `review` is the Reviewer's pass in classes.yml, not a "
                                  "person's right. Give the role another name")
            if right == "merge" and v not in known_rights and v != REVIEW:
                reach[str(key)] = str(v)        # a state of lifecycle.yml, read below (`_reach`)
            elif v not in known_rights and not (v == REVIEW and right == "merge"):
                raise PolicyError(f"{where}.{right}: `{v}` is neither `alone` nor a role in people.yml")
        ship = c.get("ship", ALONE)
        if ship not in known_rights or ship == REVIEW:
            raise PolicyError(f"{where}.ship: `{ship}` is neither `alone` nor a role in people.yml")
        given = pack.get(str(key)) or {}
        depth, on_check, reads_as = (c.get(k) if c.get(k) is not None else given.get(k)
                                     for k in ("depth", "autogo_on_check", "sensitive_reads_as"))
        if reads_as is not None and str(reads_as) not in cmap:
            if c.get("sensitive_reads_as") is not None:
                raise PolicyError(f"{where}.sensitive_reads_as: `{reads_as}` is not one of the classes")
            reads_as = None                 # the default pack's names a class this file does not have
        classes[str(key)] = ImpactClass(str(key), str(c.get("name", key)), c["start"],
                                        REVIEW if str(key) in reach else c["merge"], ship, reach.get(str(key), ""),
                                        depth or RESULT, on_check is True, str(reads_as or ""))
        if "consent" in c:              # the kinds of line its issues' `## Consent` blocks hold; unset: none checked
            consent_kinds[str(key)] = tuple(dict.fromkeys(c["consent"]))
    default = str(cdoc["default"])
    if default not in classes:
        raise PolicyError(f"classes.yml: default `{default}` is not one of the classes")
    labels = {str(k): str(v) for k, v in (cdoc.get("labels") or {}).items()}
    for lab, k in labels.items():
        if k not in classes:
            raise PolicyError(f"classes.yml: labels.{lab} names class `{k}`, which does not exist")
    class_text = _pattern(cdoc, "text", "classes.yml")
    if class_text is not None and class_text.groups != 1:
        raise PolicyError(f"classes.yml: `text` has {class_text.groups} groups; it needs exactly one, the class")
    standing = _standing(cdoc, classes)
    released_with_parent, consent_stands_for_go, consent_stands_for_owner_go = (
        cdoc.get(k) is True for k in ("released_with_parent", "consent_stands_for_go", "consent_stands_for_owner_go"))
    consent_scope = cdoc.get("consent_scope") or HELD
    delegated, keeps = (cdoc.get(k) for k in ("consent_delegated", "update_keeps"))
    consent_delegated = tuple(dict.fromkeys(str(k) for k in (DELEGATED if delegated is None else delegated)))
    consent_enforce = cdoc.get("consent_enforce") or REFUSE
    consent_fix = cdoc["consent_fix"]["role"].strip() if cdoc.get("consent_fix") else None
    keeps = KEEPS if keeps is None else keeps
    built_rows = _built(cdoc.get("built"))
    with_parent, own_go = (cdoc.get(k) is not False for k in ("consent_with_parent", "own_go"))
    enforce_since = cdoc.get("consent_enforce_since")      # a YAML date, or its text
    enforce_since = date.fromisoformat(str(enforce_since)) if enforce_since is not None else None
    rounds = cdoc.get("review_rounds") or ROUNDS
    levels = _levels(cdoc.get("levels"), classes)
    work_classes = tuple(dict.fromkeys(cdoc.get("work_classes") or ()))
    word_class = _word_classes(docs["lifecycle.yml"], work_classes)

    sdoc = docs["sensitive.yml"]
    go_paths, free_paths, never_consent, never_deputy = (list(sdoc.get(k) or []) for k in (
        "go_paths", "free_paths", "never_consent", "never_deputy"))
    look_paths = None if sdoc.get("look_paths") is None else list(sdoc["look_paths"])
    key_names, key_pattern, key_reads, generated, max_blob = _merge_rules(sdoc)
    steward = _steward(sdoc, agents, aliases)
    known_reds = tuple(dict.fromkeys((e["repo"].strip(), e["check"].strip(), e["issue"].strip().upper())
                                     for e in sdoc.get("known_red") or ()))

    req = docs["lifecycle.yml"]["request"]
    states, board_status = req["states"], req["board_status"]
    for status, state in board_status.items():
        if state not in states:
            raise PolicyError(f"lifecycle.yml: request.board_status.{status} maps to `{state}`, not a state")
    start = req["start"]
    if start not in states:
        raise PolicyError(f"lifecycle.yml: request.start `{start}` is not a state")
    done = str(req.get("done") or "")
    if done and not (states.get(done) or {}).get("terminal"):
        raise PolicyError(f"lifecycle.yml: request.done `{done}` is not a terminal state")
    changes_to = {"request": _changes(req, "request", states, board_status)} if req.get("changes") is not None else {}
    merged_to, merged_from = {}, {}
    if req.get("merged") is not None:
        merged_to["request"], merged_from["request"] = _merged(req, "request", states)
    landing_holds, landing_leaves, landing_refused, landing_quiet, landing_keeps_open = _landing(
        docs["lifecycle.yml"].get("landing"))
    plan_refuses = _plans(docs["lifecycle.yml"].get("plans"))
    waits_holds, waits_box, waits_merge = _waits_block(docs["lifecycle.yml"].get("waits"))
    verdicts = _verdicts(docs["lifecycle.yml"].get("verdicts"))

    change = docs["lifecycle.yml"].get("change") or _default_block("lifecycle.yml", "change")
    cstates, cevents = change["states"], change["events"]
    for ev, state in cevents.items():
        if state not in cstates:
            raise PolicyError(f"lifecycle.yml: change.events.{ev} moves to `{state}`, not a state")
    unstarted = change.get("unstarted_after_min")
    red_retry = change.get("red_retry")
    reruns = change.get("reruns")
    _ways("lifecycle.yml: change", {str(k): (v or {}) for k, v in cstates.items()}, set(map(str, cevents.values())),
          "event")
    for where, sdict in (("request", states), ("change", cstates)):
        for name, spec in sdict.items():
            _waits(f"lifecycle.yml: {where}.states.{name}", spec or {}, roles, states if where == "request" else None)
    built = docs["lifecycle.yml"].get("build") or _default_block("lifecycle.yml", "build")
    bstates, bstatus = _build(built, roles)
    if isinstance(built, dict) and built.get("changes") is not None:
        changes_to["build"] = _changes(built, "build", bstates, bstatus)
    if isinstance(built, dict) and built.get("merged") is not None:
        merged_to["build"], merged_from["build"] = _merged(built, "build", bstates)

    run = docs["lifecycle.yml"].get("run") or _default_block("lifecycle.yml", "run")
    rstates, revents = _unit_block(run, "run", RUN_EVENTS, RUN_OUTCOMES, ("run.started", "run.finished"))
    step = docs["lifecycle.yml"].get("step") or _default_block("lifecycle.yml", "step")
    sstates, sevents = _unit_block(step, "step", STEP_KINDS, STEP_RESULTS, STEP_KINDS)
    of_kind = {"request": states, "build": bstates or states, "land": cstates, "run": rstates, "step": sstates,
               "ask": {s: {} for s in ASK_STATES}}
    means = {*map(str, board_status.values()), *map(str, bstatus.values())}
    reactions = (*_reactions(docs["lifecycle.yml"]["reactions"] if "reactions" in docs["lifecycle.yml"]
                             else _default_block("lifecycle.yml", "reactions"), of_kind, means),
                 *_run_wakes(run, of_kind, means),
                 *(Reaction(f"{kind}.changes", "review.changes", (kind,), move=to, wake="assignee",
                            unless=("paused", "on_hold", "parked", "after_open", "run_since"))
                   for kind, to in changes_to.items()))
    run_starts = _starts(run)
    step_refuse = _step_refuse(step)
    for where, sdict in (("run", rstates), ("step", sstates)):
        for name, spec in sdict.items():
            _waits(f"lifecycle.yml: {where}.states.{name}", spec or {}, roles, ends=rstates if where == "run" else None)
    istates, shstates, spstates = (_fixed(kind, docs["lifecycle.yml"].get(kind) or
                                          _default_block("lifecycle.yml", kind), roles)
                                   for kind in ("incident", "ship", "spend"))
    main, mstates = _main(docs["lifecycle.yml"].get("main") or _default_block("lifecycle.yml", "main"), roles)
    blocks = {"request": states, "build": bstates, "change": cstates, "run": rstates, "step": sstates,
              "incident": istates, "ship": shstates, "spend": spstates, "main": mstates}
    reactions += _limits(blocks, {**of_kind, "incident": istates, "ship": shstates, "spend": spstates,
                                  "main": mstates}, means)
    _unique(reactions)
    prices_raw = (d / "prices.yml").read_text() if (d / "prices.yml").is_file() else None
    currency, prices, caps, subscriptions, spend_rules = _prices(prices_raw if prices_raw is not None
                                                                 else _default_text("prices.yml"))

    fixes = docs["lifecycle.yml"].get("fixes") or {}
    asks = docs["lifecycle.yml"].get("asks") or _default_block("lifecycle.yml", "asks")
    closed_days, no_words, also, tell, late_days, tell_quiet, ask_roles = _ask_replies(asks)
    ask_status = asks.get("status")
    ask_extra = asks.get("extra") or {}
    quiet = asks["quiet"] if "quiet" in asks else _default_block("lifecycle.yml", "asks").get("quiet") or []
    ask_title = _pattern(asks, "title", "lifecycle.yml", "asks.title")
    signature = docs["lifecycle.yml"]["signature"] if "signature" in docs["lifecycle.yml"] else \
        _default_block("lifecycle.yml", "signature") or None
    if signature is not None and "\n" in signature.strip():
        raise PolicyError("lifecycle.yml: `signature` is the one line of text that ends what Mandately posts on the "
                          "board, or '' for none")
    hosts = docs["lifecycle.yml"].get("hosts") or {}
    host_dismiss, host_go, host_how = _host_ask(hosts)
    if hosts.get("ask") == "blocking":
        reactions += (Reaction("hosts.ask", "host.blocks", ask="owner"),)
    host_metadata = hosts.get("metadata") or {}
    host_line = _pattern(hosts, "first_line", "lifecycle.yml", "hosts.first_line")
    host_note = _pattern(hosts, "note", "lifecycle.yml", "hosts.note")
    learnings = docs["lifecycle.yml"].get("learnings")
    words = _words(docs["lifecycle.yml"])
    ask_reach = _reach(asks, {"owner", *OWN, *RIGHTS, *roles, *words, *AGENT_ASKS})
    hold_lifted_by = _hold(docs["lifecycle.yml"].get("hold") or _default_block("lifecycle.yml", "hold"))
    cracks_block = docs["lifecycle.yml"].get("cracks") or _default_block("lifecycle.yml", "cracks")
    crack_after = timedelta(minutes=cracks_block["after_min"])
    session_for = timedelta(minutes=cracks_block.get("session_min") or     # a block written before the key: the pack's
                            _default_block("lifecycle.yml", "cracks").get("session_min") or 480)
    repeats = docs["lifecycle.yml"].get("repeats") or _default_block("lifecycle.yml", "repeats")
    for key in ("min_open_min", "normal"):      # a block written before the key: the default pack's
        if key not in repeats:
            repeats = schema.over(repeats, **{key: _default_block("lifecycle.yml", "repeats")[key]})
    if wrong := _unknown_kinds(repeats.get("skip") or ()):
        raise PolicyError(f"lifecycle.yml: repeats.skip: `{wrong}` is no kind of finding: one of {', '.join(_kinds())}")
    repeat_sources = _repeat_sources(repeats, _default_block("lifecycle.yml", "repeats"))
    holder_rows = _table(docs["lifecycle.yml"], "holders", _holder_fact, HOLDER_HELP)
    adoption = _table(docs["lifecycle.yml"], "adoption", _adopt_fact, ADOPT_HELP)
    write_rows = _table(docs["lifecycle.yml"], "writes", WRITE_FACTS.__contains__, WRITE_HELP)
    test_command = docs["lifecycle.yml"].get("test_command")
    if test_command is not None and "\n" in test_command.strip():
        raise PolicyError("lifecycle.yml: `test_command` is the one command your CI runs the tests with, on one line, "
                          "such as `python -m pytest tests -q`")

    retention = {k: v for k, v in (docs["lifecycle.yml"].get("retention") or {}).items() if v is not None}

    selection_raw = (d / "selection.yml").read_text() if (d / "selection.yml").is_file() else None
    selection = _selection(selection_raw)
    loop = _loop(selection)
    refused = _own_table(selection, "refused")
    stalled = _own_table(selection, "stalled")[0]
    from mandately.core.selection import THRESHOLDS
    tables = {n: _own_table(selection, n)[0] for n in THRESHOLDS}
    own_tables = selection                  # the team's file whole, for the `filing` table read below
    trains = _trains(selection)
    selection = selection if selection is not None and _theirs(selection) else None
    ship_raw = (d / "ship.yml").read_text() if (d / "ship.yml").is_file() else None
    ship = _ship(ship_raw, known_rights)
    review_by, release_by = people.get("review_by"), people.get("release_by")
    reviews, passed_to = {}, {}
    for kind, block, sdict in (("request", req, states), ("build", built, bstates)):
        if sdict:
            reviews[kind], to = _reviews(kind, block, sdict, d, agents, aliases, review_by, rounds)
            if to:
                passed_to[kind] = to
    _merge_reach(reach, reviews, passed_to, of_kind)
    reviewers = tuple(dict.fromkeys(a for rs in reviews.values() for r in rs for a in r.reviewers))
    no_reviewer = "" if reviewers else next(r.no_reviewer for rs in reviews.values() for r in rs)
    release_reviewers = _reviewers(d, agents, aliases, release_by, "people.yml `release_by`")[0] if release_by else \
        _reviewers(d, agents, aliases)[0]
    playbooks_raw = (d / "playbooks.yml").read_text() if (d / "playbooks.yml").is_file() else None
    playbooks = _playbooks(d, playbooks_raw, list(classes), known_rights)
    filing = _filing(own_tables, playbooks)
    shift_raw = (d / "shift.yml").read_text() if (d / "shift.yml").is_file() else None
    shift = _shift(shift_raw, owner, roles, agents, aliases)
    if shift is not None and playbooks is not None:      # a due date's mark, as the pack names it (STK-3630)
        shift = replace(shift, due=playbooks.marks["due"])
    routing_raw = (d / "routing.yml").read_text() if (d / "routing.yml").is_file() else None
    routing = _routing(d, routing_raw)
    heals_raw = (d / "heals.yml").read_text() if (d / "heals.yml").is_file() else None
    heals, heal_commands, heal_consents = _heals(heals_raw)
    standing_consent, deputies = _people_consent(people, owner, roles, agents, aliases)
    _heal_grants(standing_consent, agents, aliases, heal_commands)
    escalations = _escalations(heals, {ALONE, "owner", *roles.keys(), *OWN, *RIGHTS})
    digest_at = _digest_at(heals_raw)
    version = hashlib.sha256(("".join(raw[n] for n in FILES) + (prices_raw or "")
                              + (selection_raw or "") + (ship_raw or "") + (playbooks_raw or "")
                              + (shift_raw or "") + (routing_raw or "") + (heals_raw or "")).encode()).hexdigest()
    if selection_raw is not None:
        raw["selection.yml"] = selection_raw
    if ship_raw is not None:
        raw["ship.yml"] = ship_raw
    if prices_raw is not None:
        raw["prices.yml"] = prices_raw
    if playbooks_raw is not None:
        raw["playbooks.yml"] = playbooks_raw
    if shift_raw is not None:
        raw["shift.yml"] = shift_raw
    if routing_raw is not None:
        raw["routing.yml"] = routing_raw
    if heals_raw is not None:
        raw["heals.yml"] = heals_raw
    cats = {kind: categorised(sdict, {"request": board_status, "build": bstatus}.get(kind),
                              kind in ("request", "build", "change", "run", "step"))    # the kinds that close work
            for kind, sdict in blocks.items()}
    states, bstates, cstates, rstates, sstates, istates, shstates, spstates, mstates = (
        cats[k] for k in ("request", "build", "change", "run", "step", "incident", "ship", "spend", "main"))
    return PolicySet(owner=owner, roles=roles, agents=agents, aliases=aliases, classes=classes, default_class=default, labels=labels,
                     go_paths=go_paths, states={k: (v or {}) for k, v in states.items()},
                     board_status={str(k): str(v) for k, v in board_status.items()}, start_state=start,
                     version=version, source=raw, fixes=fixes, done=done,
                     change_states={str(k): (v or {}) for k, v in cstates.items()},
                     change_events={str(k): str(v) for k, v in cevents.items()},
                     run_states=rstates, run_events=revents, reactions=reactions, heals=heals,
                     heal_commands=heal_commands, heal_consents=heal_consents, escalations=escalations,
                     digest_at=digest_at, run_starts=run_starts,
                     step_states=sstates, step_refuse=step_refuse,
                     step_events=sevents, merged_to=merged_to, merged_from=merged_from, landing_holds=landing_holds,
                     landing_leaves=landing_leaves, landing_refused=landing_refused, verdicts=verdicts,
                     landing_quiet=landing_quiet, landing_keeps_open=landing_keeps_open, plan_refuses=plan_refuses,
                     waits_holds=waits_holds, waits_box=waits_box,
                     waits_merge=waits_merge, unstarted_after=timedelta(minutes=unstarted) if unstarted is not None else None,
                     red_retry=red_retry is not False, reruns=RERUNS if reruns is None else int(reruns),
                     prices=prices, currency=currency, class_text=class_text,
                     released_with_parent=released_with_parent, consent_stands_for_go=consent_stands_for_go,
                     consent_stands_for_owner_go=consent_stands_for_owner_go, never_consent=list(never_consent),
                     never_deputy=never_deputy, consent_scope=consent_scope, update_keeps=tuple(k for k in KEEPS if k in keeps),
                     built=built_rows,
                     consent_delegated=consent_delegated, consent_enforce=consent_enforce,
                     consent_enforce_since=enforce_since, consent_fix=consent_fix,
                     consent_with_parent=with_parent, own_go=own_go,
                     ask_metadata={str(k): v for k, v in (asks.get("metadata") or {}).items()}, ask_title=ask_title,
                     ask_status=ask_status.strip() if ask_status else None,
                     ask_extra={str(k): v for k, v in ask_extra.items()},
                     signature=signature.strip() if signature and signature.strip() else None,
                     ask_quiet=tuple(q.strip() for q in quiet), ask_reach=ask_reach,
                     ask_to=_ask_to(people, owner, roles, agents, aliases),
                     ask_closed_days=closed_days, ask_no=no_words, ask_also=also, ask_tell=tell,
                     ask_late_days=late_days, ask_tell_quiet=tell_quiet, ask_roles=ask_roles,
                     host_metadata={str(k): _values(v) for k, v in host_metadata.items() if v is not None},
                     host_line=host_line, host_note=host_note, host_dismiss=host_dismiss, host_go_metadata=host_go,
                     host_how=host_how,
                     learnings_key=learnings["metadata"].strip() if learnings is not None else None,
                     retention={str(k): int(v) for k, v in retention.items()}, words=words,
                     hold_lifted_by=hold_lifted_by, standing=standing, holder_rows=holder_rows,
                     adoption=adoption, write_rows=write_rows,
                     consent_kinds=consent_kinds, incident_states=istates, caps=caps, subscriptions=subscriptions,
                     spend_rules=spend_rules,
                     build_states=bstates, build_status=bstatus, ship_states=shstates, spend_states=spstates,
                     main=main, main_states=mstates,
                     reviewers=reviewers, no_reviewer=no_reviewer, reviews=reviews, passed_to=passed_to,
                     release_reviewers=release_reviewers,
                     agent_files=_agent_files(d), review_rounds=rounds, levels=levels, selection=selection, loop=loop, trains=trains,
                     refused=refused, tables=tables,
                     stalled=stalled,
                     filing=filing,
                     ship=ship,
                     work_classes=work_classes, word_class=word_class,
                     key_names=key_names, key_pattern=key_pattern, key_reads=key_reads, generated=generated,
                     max_blob=max_blob, free_paths=list(free_paths), look_paths=look_paths,
                     steward=steward,
                     known_reds=known_reds,
                     playbooks=playbooks, shift=shift, routing=routing, timezone=_timezone(people),
                     boxes=_boxes(people, owner, roles, agents, aliases), standing_consent=standing_consent,
                     deputies=deputies,
                     waiting=_waiting(people, owner, roles, agents, aliases), crack_after=crack_after,
                     session_for=session_for, repeats=repeats,
                     repeat_sources=repeat_sources,
                     waiting_order=_waiting_order(people),
                     waiting_link=people["waiting_link"].strip() if people.get("waiting_link") else None,
                     session_hours=_people_value(people, "session_hours"),
                     session_recheck_min=_people_value(people, "session_recheck_min"),
                     test_command=" ".join(test_command.split()) if test_command else None,
                     boxed=_boxed(d), box_rows=_box_rows(d), unboxed=_unboxed(d))


def _cloud(d: Path) -> tuple[dict, dict]:
    """connections.yml as its schema holds it, and its `cloud:` section; both empty without the file, or with a
    mistake, which its own reader names (cli.local `load_connections`)."""
    p = d / "connections.yml"
    if not p.is_file():
        return {}, {}
    try:
        doc = checked("connections.yml", yaml_load(p.read_text()) or {})
    except (yaml.YAMLError, PolicyError):
        return {}, {}
    return doc, doc.get("cloud") or {}


def _box_rows(d: Path) -> tuple[tuple[tuple[str, ...], tuple[str, ...]], ...]:
    """connections.yml `cloud.parts`: rows of `paths` (read as `go_paths` are) and `issues`, whose own parts the box
    check of a change touching one of those paths runs (`box_parts`, STK-4783). Read here, beside the rules, because
    the Minter, intake and the merge check decide by it; its shape is the schema's."""
    rows = _cloud(d)[1].get("parts") or []
    return tuple((tuple(str(g) for g in r["paths"]), tuple(str(k).strip().upper() for k in r["issues"]))
                 for r in rows)


def _unboxed(d: Path) -> tuple[str, ...]:
    """connections.yml `cloud.unboxed`: the paths no box check reads (read as `go_paths` are), so a change that touches
    only those asks none and is asked none (`boxless`, STK-5021). Read here, beside the rules, as `cloud.parts` is."""
    return tuple(str(g) for g in _cloud(d)[1].get("unboxed") or ())


def _boxed(d: Path) -> tuple[str, ...] | None:
    """connections.yml `cloud.repos`, when the rules have the file and it names them: the repositories a test box
    readies, each one `git.repos` lists; None (every repository) without it. Read here, beside the rules, because intake
    and the merge check decide by it (STK-4628), and checked by the Minter's reader (core.boxes `settings`) as well."""
    doc, cloud = _cloud(d)
    if cloud.get("repos") is None:
        return None
    from mandately.core import boxes            # it reads the adapters, which read this module
    try:
        repos = boxes.repos_of(list(cloud["repos"]))
    except ValueError as e:
        raise PolicyError(str(e)) from None
    listed = [str(r).lower() for r in (doc.get("git") or {}).get("repos") or []]
    stray = next((r for r in repos if listed and r.lower() not in listed), None)
    if stray:
        raise PolicyError(f"connections.yml: `cloud.repos` names {stray}, which `git.repos` does not list. A box "
                          "readies only a repository Mandately reads")
    return repos


def _timezone(people: dict) -> str:
    """people.yml `timezone`: the team's time zone by its IANA name, such as Europe/Amsterdam; "" without one."""
    name = people.get("timezone")
    if name is None:
        return ""
    try:
        ZoneInfo(str(name))
    except (ZoneInfoNotFoundError, ValueError):
        raise PolicyError(f"people.yml: timezone `{name}` is no time zone; name one such as Europe/Amsterdam") from None
    return str(name)


FILER = "filer"     # people.yml `ask_to`'s value for the person who filed the root issue of the ask's lineage (core.asks)
ANSWERED = "answered"   # its value for who answered the latest ask needing the same right on the same work (core.asks)


def _ask_to(people: dict, owner: list[str], roles: dict, agents: list[str], aliases: dict[str, str]) -> dict:
    """people.yml `ask_to`: the one person each right's asks go to, `*` for every right it does not name, each a person
    people.yml names, `filer` (FILER: who filed the root issue, or released it when an agent filed it) or `answered`
    (ANSWERED: who answered the last such ask on the work), or a list of them tried in order (core.asks `to`; its schema
    holds the shape). Each right's values as a tuple."""
    named = {*owner, *(p for names in roles.values() for p in names), FILER, ANSWERED}
    out = {}
    for right, given in (people.get("ask_to") or {}).items():
        values = []
        for who in given if isinstance(given, list) else [given]:
            person = who if who in (FILER, ANSWERED) else aliases.get(str(who), str(who)) if who is not None else None
            if person is None or person not in named or person in agents:
                raise PolicyError(f"people.yml: ask_to.{right}: {who} is no person people.yml names as the owner or "
                                  "under a right")
            values.append(person)
        out[str(right)] = tuple(values)
    return out


def _waiting(people: dict, owner: list[str], roles: dict, agents: list[str], aliases: dict[str, str]) -> dict:
    """people.yml `waiting`: the issue each person's Inbox is written to as text (cli/waiting), each a person people.yml
    names, by an issue's key in any case (its schema holds the shape)."""
    named = {*owner, *(p for names in roles.values() for p in names)}
    out = {}
    for who, key in (people.get("waiting") or {}).items():
        person = aliases.get(str(who), str(who))
        if person not in named or person in agents:
            raise PolicyError(f"people.yml: waiting.{who}: {who} is no person people.yml names as the owner or under "
                              "a right")
        if not isinstance(key, str) or not re.fullmatch(KEY, key.strip().upper()):
            raise PolicyError(f"people.yml: waiting.{who} is an issue's key, such as WX-9")
        out[person] = key.strip().upper()
    return out


# The keys of a required file (`FILES`) that a team's file without them takes from the default pack's row, one key at a
# time (`_people_value`, `_waiting_order`): every other key of those files is the team's, or the engine's own default
# where the team's file leaves it out. Settings > Company reads it to say whose value counts (cli/company.py `origin`).
PACK_ROWS: dict[str, tuple[str, ...]] = {"people.yml": ("session_hours", "session_recheck_min", "waiting_order")}


def _waiting_order(people: dict) -> tuple[str, ...]:
    """people.yml `waiting_order`: each of WAITING_MOVES once (its schema), in the order the Inbox written as text lists
    them (cli/waiting); the default pack's when the file has none."""
    raw = people.get("waiting_order") or default_document("people.yml").get("waiting_order", list(WAITING_MOVES))
    return tuple(raw)


def _people_default(key: str):
    """The default pack's people.yml `key`: a team's file without it takes this row (None for a pack without it)."""
    return default_document("people.yml").get(key)


def _people_value(people: dict, key: str):
    """people.yml `key` (its schema holds the shape), else the default pack's row."""
    value = people.get(key)
    return _people_default(key) if value is None else value


def _boxes(people: dict, owner: list[str], roles: dict, agents: list[str], aliases: dict[str, str]) -> tuple:
    """people.yml `boxes`, checked (core.personal): each person's own test box."""
    from mandately.core import personal
    named = {*owner, *(p for names in roles.values() for p in names)}
    try:
        return personal.parse(people.get(personal.KEY), named | {aliases.get(n, n) for n in named},
                              {aliases.get(a, a) for a in agents} | set(agents), _timezone(people))
    except ValueError as e:
        raise PolicyError(str(e)) from e


def _people_consent(people: dict, owner: list[str], roles: dict, agents: list[str], aliases: dict[str, str]) -> tuple:
    """people.yml `consent` and `deputy`, checked (core.deputies): (each one's standing consent lines, the deputies)."""
    from mandately.core import deputies
    persons = {*owner, *(p for names in roles.values() for p in names)}
    persons |= {aliases.get(n, n) for n in persons}
    bots = set(agents) | {aliases.get(a, a) for a in agents}
    try:
        return (deputies.parse_standing(people.get(deputies.KEY), persons | bots),
                deputies.parse(people.get(deputies.DEPUTY_KEY), persons, bots))
    except deputies.StandingError as e:
        raise PolicyError(str(e)) from e


def _heal_grants(standing: dict, agents: list[str], aliases: dict[str, str], commands: dict) -> None:
    """Check each agent's standing `action: heal <command> on <kind>` line, the doctor's grant (STK-4666, core.doctor;
    standing consent, STK-4843): a command of `commands` acting on that kind, or on `any` kind for a command that only
    reads (HEAL_ANY, `reads`, STK-4996). A grant runs its command as the doctor, never as the stack, so it is not one of
    `heal_consents`."""
    from mandately.core import deputies
    for cmd, kind in deputies.heal_consents(standing, set(agents) | {aliases.get(a, a) for a in agents}):
        if cmd not in commands:
            raise PolicyError(f"people.yml: consent: `action: heal {cmd} on {kind}` names no command of heals.yml "
                              "`commands`")
        if kind == HEAL_ANY and not commands[cmd].reads:
            raise PolicyError(f"people.yml: consent: `action: heal {cmd} on {HEAL_ANY}`: only a command that reads "
                              f"(`reads: true`) is granted on any kind; {cmd} names its kind exactly")
        if kind != HEAL_ANY and kind not in commands[cmd].objects:
            raise PolicyError(f"people.yml: consent: {cmd} acts on {', '.join(commands[cmd].objects)}, and `{kind}` is "
                              "none of them")


def _selection(text: str | None) -> dict | None:
    """selection.yml, checked (core.selection problems), or None when the team has none."""
    if text is None:
        return None
    from mandately.core import selection
    try:
        doc = yaml_load(text)
    except yaml.YAMLError as e:
        raise PolicyError(f"selection.yml: not valid YAML ({e})") from e
    try:
        return selection.load(doc)
    except selection.SelectionError as e:
        raise PolicyError(str(e)) from e


def _theirs(doc: dict) -> bool:
    from mandately.core import selection
    return selection.theirs(doc)


def _loop(own: dict | None):
    """selection.yml `loop` and `params.loop` (core.selection OWN, Loop), each the default pack's selection.yml's where
    the team's file lacks it or the team has none, as an absent block takes the default pack's (`_default_block`); None
    only when neither names it."""
    from mandately.core import selection
    base = _selection(_default_text("selection.yml")) or {}
    rows = (own or {}).get("loop") or base.get("loop")
    nums = ((own or {}).get("params") or {}).get("loop") or (base.get("params") or {}).get("loop")
    return selection.Loop(tuple(rows), nums["runs"], nums["window_min"]) if rows and nums else None


def _own_table(own: dict | None, name: str) -> tuple[tuple, dict]:
    """selection.yml's own table `name` (core.selection OWN) and its `params.<name>`, each the default pack's
    selection.yml's where the team's file lacks it or the team has none, as `_loop` reads `loop`: ((), {}) when
    neither names it. `params.<name>` is read only where selection.yml's schema names it (a table without numbers has
    none, and a read of a key no schema names fails the coverage test), and copied by `copy`, which notes its reads."""
    base = _selection(_default_text("selection.yml")) or {}
    rows = (own or {}).get(name) or base.get(name) or ()
    if schema.at_path("selection.yml", ["params", name]) is None:
        return tuple(rows), {}
    nums = ((own or {}).get("params") or {}).get(name) or (base.get("params") or {}).get(name) or {}
    return tuple(rows), nums.copy()


def _filing(own: dict | None, playbooks: "Playbooks | None") -> tuple[tuple, dict]:
    """selection.yml `filing` and `params.filing.needs` (`_own_table`): the rows that give a work issue its kind of
    filing, and each playbook's template, {playbook: {kind: parts}} (core.intake `filing`). A team's `needs` replaces a
    playbook's template whole, and the default pack's templates stand for the playbooks it leaves out. Every playbook a
    team's `needs` names is one its rules name (playbooks.yml, the team's or the default pack's); the kinds and the
    parts are the schema's."""
    rows, params = _own_table(own, "filing")
    team = ((own or {}).get("params") or {}).get("filing")
    named = set(playbooks.playbooks) if playbooks is not None else set()
    for book in (team or {}).get("needs") or {}:
        if book not in named:
            raise PolicyError(f"selection.yml: params.filing.needs.{book}: `{book}` is not one of your playbooks "
                              f"({', '.join(sorted(named)) or 'none'})")
    needs: dict = {}
    for source in (_own_table(None, "filing")[1], params if team else {}):
        for book, kinds in (source.get("needs") or {}).items():
            needs[str(book)] = kinds
    return rows, needs


def _trains(own: dict | None) -> dict | None:
    """selection.yml's train tables (core.selection OWN, TRAIN_ISSUE), the team's own alone: the default pack has none,
    so without them a train has no issue of its own. None when the team's file holds none (it holds all four or none).
    """
    from mandately.core import selection
    got = {t: (own or {}).get(t) for t in selection.TRAIN_ISSUE}
    return got if all(got.values()) else None


def _playbooks(d: Path, text: str | None, classes: list[str], rights: set[str]) -> Playbooks | None:
    """playbooks.yml, checked (core.playbooks): the team's, else the default pack's, whose classes the team may not
    have (those are left out). None only when neither exists."""
    from mandately.core import playbooks, roles     # both read this module
    own = text is not None
    text = text if own else _default_text(playbooks.FILE)
    if text is None:
        return None
    return playbooks.parse(text, classes, rights, lambda: [r.name for r in roles.load(d)], own=own)


def _shift(text: str | None, owner: list[str], roles: dict, agents: list[str],
           aliases: dict[str, str]) -> ShiftRules | None:
    """shift.yml, checked (core.shift), or None when the team has none. A service's owner is a person people.yml
    names (the owner, or someone with a right; never an agent), by name or by an alias."""
    if text is None:
        return None
    from mandately.core import shift
    people = {*owner, *(p for names in roles.values() if isinstance(names, list) for p in names)} - set(agents)
    return shift.parse(text, lambda name: aliases.get(name, name) in people)


def _routing(d: Path, text: str | None) -> RoutingRules | None:
    """routing.yml, checked (core.routing) against the team's role register, or None when the team has none."""
    if text is None:
        return None
    from mandately.core import roles, routing     # both read this module
    return routing.parse(text, lambda: roles.load(d))


CONCLUSIONS = ("success", "failure", "error")     # the forge's words for a deploy that ran to its end (ship.yml)


def _ship(text: str | None, rights: set[str]) -> dict | None:
    """ship.yml, checked, as {planes: {name: {paths, needs}, with `unless`, `word`, `rollback`, `note` and `deploy` where
    its row has them}, checks, in_flight, wait_min, within_min, conclusions, recommend, steps: [{job, step, is, miss,
    when}], owed: {every_min, tries, within_min} or None, nothing: {input, is, repo, deploy} or None, runs: [{name, run,
    limit_s, wait_min, usd, when}], pin: bool, smoke: [{url, status, when}, with `json`, `tries` and `timeout` where
    its row has them, or {workflow, when}], never_deploys: {match, unless} or None, asks_again: `change` or
    `departure`, candidate: [{when, requests, verify, timeout, wait_min}, with `wake` and `stall_min` where its row has
    them], train: {kinds} or None, alone_wait_h: hours or None}, or None when the team has none. Each key's shape is
    its schema's (`admin/schemas/ship.yml.json`); what a schema cannot say is checked here: a plane's right, a regular
    expression, a smoke check's url or workflow, a candidate that checks nothing or stalls with nobody to wake, a
    preflight run's name and command. A mistake names the file and the key. Each row's `when`
    is the facts core.shipper reads it by (`_ship_when`).

    `asks_again: departure`: a `ship` ask whose range moved is never asked again on its own; the team's daily departure
    names what waits (the control plane's train, whose members never asked on their own: tools/shipper.py 519-521).
    `alone_wait_h`: how long merged code of a class that ships alone may wait for a deploy before Health names it
    (core.health `alone_unshipped`); the departure names it either way (core.shipper `alone`)."""
    if text is None:
        return None
    try:
        doc = yaml_load(text) or {}
    except yaml.YAMLError as e:
        raise PolicyError(f"ship.yml: not valid YAML ({e})") from e
    if not isinstance(doc, dict):
        raise PolicyError("ship.yml: must be a mapping at the top")
    doc = checked("ship.yml", upgraded("ship.yml", doc))   # its `format` read, as each file's: a newer one is refused
    never = doc.get("never_deploys") or {}
    nd = {k: tuple(never.get(k) or ()) for k in ("match", "unless")}
    for k, given in nd.items():
        for x in given:
            try:
                re.compile(x)
            except re.error as e:
                raise PolicyError(f"ship.yml: never_deploys.{k}: `{x}` is not a regular expression ({e})") from e
    planes = doc.get("planes") or {}
    if not isinstance(planes, dict):        # the schema's table reads a list as its rows; the engine reads a mapping
        raise PolicyError("ship.yml: `planes` maps a plane's name to its `paths` and `needs`")
    out: dict[str, dict] = {}
    for name, spec in planes.items():
        where = f"ship.yml: planes.{name}"
        needs = spec.get("needs") or ALONE
        if needs not in rights or needs == REVIEW:
            raise PolicyError(f"{where}.needs: `{needs}` is neither `alone` nor a role in people.yml")
        row = out[str(name)] = {"paths": list(spec["paths"]), "needs": needs}
        if spec.get("unless") is not None:
            row["unless"] = list(spec["unless"])
        for k in ("word", "rollback", "note", "deploy"):
            if spec.get(k) is not None:
                row[k] = spec[k].strip()
    smoke = []
    for where, c in _ship_rows(doc.get("smoke"), "smoke"):
        if c.get("workflow") is not None:
            if any(c.get(k) is not None for k in ("url", "status", "json", "tries", "timeout")):
                raise PolicyError(f"{where}: a `workflow` check takes no `url`, `status`, `json`, `tries` or `timeout`")
            smoke.append({"workflow": c["workflow"].strip(), "when": _ship_when(c)})
            continue
        if c.get("url") is None:            # a check without a `workflow` needs its `url`
            raise PolicyError(f"{where}.url is an http or https address")
        more = {k: c[k] for k in ("tries", "timeout") if c.get(k) is not None}
        if c.get("json") is not None:
            if not isinstance(c["json"], dict):     # the schema's table reads a list as its rows
                raise PolicyError(f"{where}.json maps a key of the answer's JSON to the value it must hold")
            more["json"] = {str(k): str(v) for k, v in c["json"].items()}
        smoke.append({"url": c["url"], "status": c.get("status") or 200, **more, "when": _ship_when(c)})
    pre, dep = doc.get("preflight") or {}, doc.get("deploy") or {}
    owed = dep.get("owed")
    return {"planes": out, "checks": pre.get("checks") or "none", "within_min": dep.get("within_min"),
            "conclusions": tuple(dep.get("conclusions") or CONCLUSIONS), "smoke": smoke,
            "never_deploys": nd if nd["match"] else None, "asks_again": doc.get("asks_again") or "change",
            "in_flight": pre.get("in_flight") or "none", "wait_min": pre.get("wait_min"),
            "recommend": dep.get("recommend") or "rollback", "steps": _ship_steps(dep.get("steps")),
            "owed": {k: owed[k] for k in ("every_min", "tries", "within_min")} if owed else None,
            "candidate": _ship_candidates(doc.get("candidate")), "nothing": _ship_nothing(dep.get("nothing")),
            "runs": _ship_runs(pre.get("runs")), "pin": doc.get("pin") or False, "train": _ship_train(doc.get("train")),
            "alone_wait_h": doc.get("alone_wait_h")}


def _ship_train(row) -> dict | None:
    """ship.yml `train`: the labels of a train's own issue (core.shipper), as {kinds}: the word its title calls a deploy
    workflow by, such as `{deploy.yml: web}` (one it does not name: the workflow file). A label, never a decision: where
    the issue is filed, and when it is taken again, asked on or closed, are selection.yml's train tables. None without
    it. The schema holds its shape."""
    if row is None:
        return None
    return {"kinds": {str(k).strip(): v.strip() for k, v in (row.get("kinds") or {}).items()}}


def _ship_rows(rows, where: str) -> list[tuple[str, dict]]:
    """A list of rows in ship.yml, its schema checked (a row left empty, `- ` alone, is refused there), each with its
    place for a mistake (`ship.yml: smoke[0]`)."""
    return [(f"ship.yml: {where}[{i}]", r) for i, r in enumerate(rows or ())]


# A ship.yml row's `when` (`deploy.steps`, `smoke`, `preflight.runs`, `candidate`): the facts of one deploy that
# core.selection `decide` reads it by (core.shipper `read_rows`, STK-3627). The schema holds each term's shape.
SHIP_FACTS = ("rolled", "nothing")      # it rolls something; it rolls nothing on purpose (`deploy.nothing`)
SHIP_REPO = "repo_"                     # `repo_<owner/name>`: the deploy is of that repository
SHIP_DEPLOY = "deploy_"                 # `deploy_<file>`: the deploy runs that deploy workflow


def _ship_when(r: dict) -> list[str]:
    """The row `r`'s `when` as the facts core.selection `decide` reads, each optionally `not <fact>`: its own, after
    its `repo` and `deploy` keys, the short way to write `repo_<repo>` and `deploy_<file>`. The one word of the first
    form, `when: rolled`, reads as `[rolled]`, which `mand upgrade --apply` writes. No `when`: every deploy reads it.
    The control plane had no row for this: its steps were code in its tools/shipper.py (:2866-2872 skipped the
    preflight for a range that rolled nothing), which the team's rows cite."""
    when = r.get("when")
    own = [when] if isinstance(when, str) else list(when or ())
    keys = [f"{fact}{r[k].strip()}" for k, fact in (("repo", SHIP_REPO), ("deploy", SHIP_DEPLOY)) if r.get(k)]
    return [*keys, *(str(t).strip() for t in own)]


def _ship_nothing(row) -> dict | None:
    """ship.yml `deploy.nothing`: the deploy input whose value says a deploy rolls nothing on purpose, such as a
    `services` input of `none` that builds and rolls no image while a later job installs by state (the control plane's
    alerts-only ship, its tools/shipper.py:2857-2872 and :2296-2310, STK-1554). A deploy the Shipper starts with
    `input` at the value `is` rolls nothing: the rows whose `when` names `nothing` are read for it, and those naming
    `rolled` are not. `repo` and `deploy` keep it to one repository and to one deploy workflow. None without it."""
    if row is None:
        return None
    return {"input": row["input"].strip(), "is": row["is"].strip(), "repo": row.get("repo"),
            "deploy": row.get("deploy")}


def _ship_candidates(rows) -> list[dict]:
    """ship.yml `candidate`: the deploys whose commit is checked on a test box before they start, as rows read in
    order, the first whose `when` holds for a deploy deciding (`_ship_when`: `repo_<owner/name>` and `deploy_<file>`,
    never `rolled` or `nothing`, which are read only once the deploy's inputs are); `requests` (true unless the row says false) runs the carried requests' own `fixture`, `verify` and
    `shots`; `verify` is the deploy's own check, run after them, within `timeout` seconds; `wait_min`, which every row
    needs, is how long a `ship` waits for the verdict before its place stops. With `pin`, `wake` names the role whose
    agent is woken on the train's issue when the check FAILED, and again when it has no verdict `stall_min` minutes past
    its start and its `timeout` (the control plane's boxminter.py:3150-3166 and policy/lifecycle.yml:575). Each is in a
    row's dict only where the row gives it."""
    out = []
    for where, r in _ship_rows(rows, "candidate"):
        requests = r.get("requests") is not False
        if not requests and not r.get("verify"):
            raise PolicyError(f"{where} checks nothing: give it a `verify`, or leave `requests` true")
        wake, stall = r.get("wake"), r.get("stall_min")
        if stall is not None and wake is None:
            raise PolicyError(f"{where}.stall_min needs a `wake`: the role told when the check has no verdict")
        out.append({"when": _ship_when(r), "requests": requests,
                    "verify": r["verify"].strip() if r.get("verify") else None, "timeout": r.get("timeout"),
                    "wait_min": r["wait_min"], **({"wake": wake.strip()} if wake else {}),
                    **({"stall_min": stall} if stall is not None else {})})
    return out


def _ship_runs(rows) -> list[dict]:
    """ship.yml `preflight.runs`: the commands the team's own machine runs before a deploy starts, each asked for by the
    Shipper and answered on the ledger by the schedule's `mand preflight` job (core.shipper `_preflights`,
    cli/preflight.py). The control plane refreshed a stale path smoke itself right before a dispatch (its
    tools/shipper.py:2896-2920 preflight). Each row: its `name` (as a schedule job's), the command it `run`s (as a
    schedule job's `run`, core.schedule: no shell), at most `limit_s` seconds, how many minutes the deploy waits for the
    answer (`wait_min`), what one run costs (`usd`, shown in the wait), and `when` as a step row's (`_ship_when`).
    Every key is in each row, None where it gives none."""
    from mandately.core import schedule    # it reads this module, so it is read here
    out: list[dict] = []
    for where, r in _ship_rows(rows, "preflight.runs"):
        name, run = r["name"], r["run"].strip()
        if any(o["name"] == name for o in out):
            raise PolicyError(f"{where}.name: `{name}` names another row already")
        problem = schedule._command_problem(run)
        if problem:
            raise PolicyError(f"{where}.run {problem}")
        out.append({"name": name, "run": run, "limit_s": r["limit_s"], "wait_min": r["wait_min"], "usd": r.get("usd"),
                    "when": _ship_when(r)})
    return out


def _ship_steps(rows) -> list[dict]:
    """ship.yml `deploy.steps`: what a deploy's run must show once it ended, as rows read in order. Each names a `job`
    of the run, a `step` of it (without one, the job itself), the conclusions it `is` to pass (the git connection's
    words, and `absent` for a job or step the run does not hold), and what a `miss` means (`failed`, the default: the
    deploy failed with its commit live; `not live`: the commit is not live, never rolled or rolled back by the workflow,
    so nothing needs rolling back; `owed`: the train ships, and the job is run again as `deploy.owed` says); `when`
    (`_ship_when`) the facts of the deploys that read it: `rolled` only one that rolled, `nothing` only one that rolls
    nothing (`deploy.nothing`), `repo_<owner/name>` and `deploy_<file>` one repository's and one deploy workflow's."""
    out = []
    for _, r in _ship_rows(rows, "deploy.steps"):
        out.append({"job": r["job"].strip(), "step": r["step"].strip() if r.get("step") else None,
                    "is": (r["is"],) if isinstance(r["is"], str) else tuple(r["is"]), "miss": r.get("miss") or "failed",
                    "when": _ship_when(r)})
    return out


# Where `impact_read` found a class, in the order it looks.
CLASS_SOURCES = ("impact", "label", "standing", "first line", "default")


def _reviewers(d: Path, listed: list[str], aliases: dict[str, str],
               by: list[str] | None = None, key: str = "people.yml `review_by`") -> tuple[tuple[str, ...], str]:
    """The agents whose review counts: the agent of each role in the register (`roles/` over the default pack's,
    core.roles) that may `review`, when a file in `agents/` defines it and people.yml lists it under `agents`
    (`agent_entry`), the roles that do the fewest other things first; with `by` (the key `key` names: a review state's
    `review.by`, people.yml `review_by`, or `release_by` for the release by delegation), only the roles it names, in
    any case, in that same order. And, when there is none, why, in one sentence. A mistake in those files leaves no
    reviewer, rather than stopping the rules."""
    from mandately.core import agents, roles        # both read this module
    try:
        register = roles.load(d)
        defined = {a.name.lower() for a in agents.load(roles.files(d / agents.DIR, agents.DIR))}
    except PolicyError as e:
        return (), f"Your register or agents/ has a mistake, so no role may review: {e}."
    if by:
        wanted = {b.strip().lower() for b in by}
        register = [r for r in register if r.name.lower() in wanted]
        if not any(REVIEW in r.may and r.agent for r in register):
            return (), f"{key} names {' and '.join(by)}, and no role of that name may review."
    # a role that does nothing but review comes first: the merge check asks the first one
    named = list(dict.fromkeys(r.agent for r in sorted(register, key=lambda r: len(r.may))
                               if REVIEW in r.may and r.agent))
    have = [a for a in named if a.lower() in defined]
    found = tuple(a for a in have if agent_entry(a, listed, aliases))
    if found:
        return found, ""
    if not named:
        return (), "No role in your register may review."
    if not have:
        return (), f"{' and '.join(named)} may review, but no file in .mandately/agents/ defines it."
    return (), f"{' and '.join(have)} may review, but people.yml does not list it under agents."


def _agent_files(d: Path) -> tuple:
    """`agents/` in `d`: each agent's file, read as `mand agents push` sends it (core.agents). A mistake in one leaves
    none, rather than stopping the rules: `mand agents check` names it, as the reviewers' line does."""
    from mandately.core import agents, roles        # both read this module
    try:
        return tuple(agents.load(roles.files(d / agents.DIR, agents.DIR)))
    except PolicyError:
        return ()


def agent_entry(name: str, listed: list[str], aliases: dict[str, str]) -> str | None:
    """The entry under people.yml `agents` that names the agent `name`, in any case: the entry itself, or the one an
    alias of that name points at. None when people.yml lists it nowhere."""
    n = name.lower()
    return next((a for a in listed if a.lower() == n), None) or \
        next((v for k, v in aliases.items() if k.lower() == n and v in listed), None)


# The forge events a connection emits for a change; a team's lifecycle.yml names the state each one moves it to.
CHANGE_EVENTS = ("pr.opened", "pr.review", "pr.approved", "pr.merged", "push.main", "pr.closed", "change.reverted")


# The run events a runner or a board's runtime emits for an agent's run; lifecycle.yml's `run.events` names the state
# each moves a run to (run.finished by its outcome: ok, failed, cancelled).
RUN_EVENTS = RUN_KINDS
RUN_OUTCOMES = ("ok", "failed", "cancelled", "timed_out")
STEP_RESULTS = ("ok", "failed", "cancelled")
PRICE_KINDS = ("input", "output", "cache_read", "cache_write")
DEFAULT_PACK = Path(__file__).resolve().parent.parent / "packs" / "default"


def _default_text(name: str) -> str | None:
    p = DEFAULT_PACK / name
    return p.read_text() if p.is_file() else None


@functools.lru_cache(maxsize=32)
def _default_doc(name: str, text: str) -> dict:
    return schema.settled(name, upgraded(name, yaml_load(text) or {}))


def default_document(name: str) -> dict:
    """The default pack's file `name` as `document` reads it, held to its schema, its reads noted as a team's file's
    are (core.schema `read`): a team's file without a block takes the default's. A new copy on every call."""
    text = _default_text(name)
    return schema.tracked(name, copy.deepcopy(_default_doc(name, text))) if text else {}


def _built(raw: list | None) -> tuple[Built, ...]:
    """classes.yml `built`: each row's built paths, sources and commands. The schema holds a row's shape, a built path
    included; here, that no path is both built and a source, in its own row or another, read in one repository: each
    entry read as a path against the other as a pattern, either way round. Such a file would leave the fingerprint
    while a build reads it, so a change to it would carry what was never checked."""
    rows = tuple(Built(str(r["name"]), tuple(str(p) for p in r["paths"]), tuple(str(p) for p in r["from"]),
                       str(r["build"]), str(r["check"])) for r in raw or ())
    for b in rows:
        for a in b.paths:
            for o in rows:
                for s in o.sources:
                    if _both(a, s):
                        raise PolicyError(f"classes.yml: built row {b.name}: `{a}` is built and also a source of "
                                          f"row {o.name} (`{s}`). A built file is never a source: take it out of "
                                          "one of them")
    return rows


def _both(a: str, b: str) -> bool:
    """Could path patterns `a` and `b` (`<repo>:<glob>` or a glob) name one file: in the same repository, or either in
    every one, one matches the other read as a path?"""
    ma, mb = _consent.ENTRY.match(a), _consent.ENTRY.match(b)
    if ma is not None and mb is not None and not _consent._same_repo(ma["repo"], mb["repo"]):
        return False
    pa, pb = (ma["path"] if ma else a), (mb["path"] if mb else b)
    return fnmatch.fnmatchcase(pa, pb) or fnmatch.fnmatchcase(pb, pa)


def _levels(raw: dict | None, classes: dict) -> dict[str, tuple[str, ...]]:
    """classes.yml `levels`: each word `autogo` and `autoship` take and the classes it covers. A file without the key
    takes the default pack's, less the classes the file does not have."""
    if raw is None:
        return {str(w): tuple(str(k) for k in ks or () if str(k) in classes)
                for w, ks in (default_document("classes.yml").get("levels") or {}).items()}
    for w, ks in raw.items():
        for k in ks or ():
            if str(k) not in classes:
                raise PolicyError(f"classes.yml: levels.{w} names class `{k}`, which does not exist")
    return {str(w): tuple(dict.fromkeys(str(k) for k in ks or ())) for w, ks in raw.items()}


REPEAT_SOURCES = ("findings", "hand_fixes", "answers", "escapes", "learnings")   # lifecycle.yml `repeats.sources`
REPEAT_FILES = {"request": "a request to make a tool for it, a heal row or a fix", "drain": "a request to write back "
                "what is open", "rule": "a one-line rule change, as a pull request"}     # a source's `files`


@dataclass(frozen=True)
class RepeatSource:
    """One row of lifecycle.yml `repeats.sources` (core.repeats, core.proposals): the times its spells must come back
    in `days` days, or for an `open` row how many must stand open since its last request closed, and what it files."""
    name: str
    times: int                      # `times`, else the block's: 0 files nothing
    days: int | None                # `days`, else the block's; None for an `open` row
    files: str = "request"          # `files`: REPEAT_FILES
    issue: str = ""                 # `issue`: the issue whose comments are its spells (`learnings`)
    open: bool = False              # `open`: `times` counts the spells since its last request closed, in no window


def _repeat_sources(repeats: dict, pack: dict) -> dict[str, RepeatSource]:
    """lifecycle.yml `repeats.sources`: the default pack's rows, a team's row of the same name in its place, each with
    the block's `times` and `days` where it names none; `answers` files a rule change alone, and `learnings` names its
    issue. A block written before `sources` takes the pack's rows."""
    out: dict[str, RepeatSource] = {}
    for rows in ((pack.get("sources") or {}), (repeats.get("sources") or {})):
        for name in rows:
            row, at = rows[name], f"lifecycle.yml: repeats.sources.{name}"
            files = str(row.get("files") or ("rule" if name == "answers" else "request"))
            if (files == "rule") != (name == "answers"):
                raise PolicyError(f"{at}.files: " + ("`answers` files `rule`, a one-line rule change" if name ==
                                                     "answers" else f"`{files}` is the `answers` row's alone: "
                                                                    "`request` or `drain`"))
            if name == "learnings" and not row.get("issue"):
                raise PolicyError(f"{at}.issue: name the issue whose comments are your learnings, such as WX-79")
            opened = row.get("open") is not None
            if opened and (row.get("times") is not None or row.get("days") is not None):
                raise PolicyError(f"{at}: `open` counts what stands open, so it takes no `times` or `days`")
            out[name] = RepeatSource(name, int(row["open"] if opened else row.get("times", repeats["times"])),
                                     None if opened else int(row.get("days", repeats["days"])), files,
                                     str(row.get("issue") or "").strip().upper(), opened)
    return out


def _default_block(name: str, key: str) -> dict:
    """A file written before a block existed takes the default pack's block: data, not code."""
    return default_document(name).get(key) or {}


# `asks.tell.quiet`: the replies nobody is told of (the control plane's quiet cases, cp/intake.py:1516-1529 `waker` and
# :1702-1703 `reply`): a near miss on Mandately's own ask, consent lines (a bounds reply or a `## Consent` block, which
# the engine takes itself), a late reply that is a word Mandately reads, and a reply that mentions the agent it would
# tell (the mention starts that agent's run itself)
TELL_QUIET = ("near_miss", "bounds", "late_word", "mentioned")


def _ask_replies(asks: dict) -> tuple[int, tuple[str, ...], dict[str, tuple[str, ...]], str | None, int,
                                      tuple[str, ...], tuple[str, ...]]:
    """lifecycle.yml `asks`' rows for a person's reply, checked, each the default pack's when the block lacks it:
    `closed_days`, `no_words`, `also`, `tell` (`role`, `late_days`, `quiet`, each key of it the default's when left
    out) and `roles`."""
    base = _default_block("lifecycle.yml", "asks")

    def row(key: str):
        return asks[key] if key in asks else base.get(key)
    days = row("closed_days") or 0
    no = row("no_words") or []
    also = {k: v for k, v in (row("also") or {}).items() if v is not None}
    own, dflt = row("tell") or {}, base.get("tell") or {}

    def told(key: str):                     # each of its keys the default pack's when left out
        return own[key] if key in own else dflt.get(key)
    role, late, quiet = told("role"), told("late_days") or 0, told("quiet") or []
    roles = row("roles") or []
    return (days, tuple(dict.fromkeys(no)), {str(k): tuple(v) for k, v in also.items()},
            role.strip() if role else None, late, tuple(dict.fromkeys(quiet)), tuple(r.strip() for r in roles))


# lifecycle.yml `asks.reach`: which asks reach a person's board Inbox and which wait on the stack's Inbox alone, rows
# read by core.selection `decide` over the facts core.asks `reach` supplies (STK-3557, the owner 2026-11-15)
REACH = ("inbox", "page")       # a row's verdicts: posted on the ask's own issue for its person; posted nowhere
REACH_FACTS = ("expedite", "holds_work", "holds_approved_work", "blocks_merge", "agent_ask", "proposed",
               "deputy")
NEEDS_FACT = "needs_"           # `needs_<right>`: the ask's right, as people.yml names it or a word stands for it
WAITED_FACT = re.compile(r"^waited_(\d+)h$")     # `waited_<n>h`: the ask has been open at least n hours
AGENT_ASKS = ("decide", "test")     # the kinds an agent asks beside the rights (core.asks AGENT_KINDS)
CATCH_ALL = {"when": [], "then": "inbox", "why": "every ask reaches its person"}    # rows that catch nothing yet


def _reach(asks: dict, known: set[str]) -> tuple[dict, ...]:
    """lifecycle.yml `asks.reach`, checked, the default pack's when the block lacks it: rows of `when` (facts, each
    optionally `not <fact>`: REACH_FACTS, `needs_<right>` for a right or word in `known`, `waited_<n>h` for a whole
    number n), `then` (REACH) and `why`, the last row catching all. The schema holds each row's shape; here, a
    `needs_` fact's right, which people.yml and the words name, and the catch-all last row. A mistake names the row and
    its key."""
    rows = asks["reach"] if "reach" in asks else _default_block("lifecycle.yml", "asks").get("reach")
    if rows is None:
        return (dict(CATCH_ALL),)
    return _rows("asks.reach", rows, lambda name: name in REACH_FACTS or bool(WAITED_FACT.match(name)) or (
        name.startswith(NEEDS_FACT) and name[len(NEEDS_FACT):] in known),
        f"A fact is one of {', '.join(REACH_FACTS)}, `{NEEDS_FACT}<right>` for a right or word your rules name (such "
        f"as `{NEEDS_FACT}release`), or `waited_<n>h` for a whole number of hours, each optionally `not` and the fact")


# lifecycle.yml `holders` and `adoption` (STK-3230): rows read by core.selection `decide`, as `asks.reach` is, over the
# facts core.dispatch `holder_facts` and core.plans `adopt_facts` supply
HOLDER_FACTS = ("unheld", "person", "agent", "squad", "started")
SQUAD_FACT = "squad:"                   # `squad:<name>`: a squad of that name holds it
HOLDER_HELP = ("`holders` is a list of rows, the last with `when: []`, such as [{when: [unheld], then: give, why: "
               "nobody holds it}, {when: [], then: keep, why: someone holds it}]")
ADOPT_FACTS = ("item", "host", "ask", "step", "request", "role", "lane", "lane_none", "held", "started")
META_FACT = re.compile(r"^[A-Za-z_][\w-]*=[^\s=]+$")     # `<key>=<value>`: its metadata `key` reads `value`, any case
ADOPT_HELP = ("`adoption` is a list of rows, the last with `when: []`, such as [{when: [role], then: role, why: its "
              "metadata names its role}, {when: [], then: unmapped, why: no role can be read from it}]")


# lifecycle.yml `writes` (STK-3622): rows read by core.selection `decide` over the facts core.writing `Gate` supplies
WRITE_FACTS = ("declared", "watching", "adopting", "stopped", "paused", "step_on", "every")
WRITE_HELP = ("`writes` is a list of rows, the last with `when: []`, over the facts declared, watching, adopting, "
              "stopped, paused, step_on and every, such as [{when: [not declared], then: skip, why: the board's writes "
              "are off}, {when: [], then: write, why: every write is on}]")


def _holder_fact(name: str) -> bool:
    return name in HOLDER_FACTS or name.startswith(SQUAD_FACT) and bool(name[len(SQUAD_FACT):].strip())


def _adopt_fact(name: str) -> bool:
    return name in ADOPT_FACTS or bool(META_FACT.match(name))


def _table(doc: dict, key: str, fact, help_: str) -> tuple[dict, ...]:
    """lifecycle.yml `key`, checked, the default pack's when the file lacks it: rows of `when` (facts `fact` knows, each
    optionally `not <fact>`), `then` and `why`, the last row catching all. The schema holds each row's shape; here, its
    facts and the catch-all last row. A mistake names the row and its key."""
    rows = doc[key] if key in doc else _default_text_block("lifecycle.yml", key)
    return () if rows is None else _rows(key, rows, fact, f"{help_[0].upper()}{help_[1:]}")


def _default_text_block(name: str, key: str):
    """The default pack's value of a top-level key that is a list, None when it has none."""
    text = _default_text(name)
    return (yaml_load(text) or {}).get(key) if text else None


def _values(v) -> tuple[str, ...]:
    """A `hosts.metadata` value, or list of values, as the lower-case words a board's metadata is compared with: YAML's
    `true` reads `true`, as a board that keeps a flag as text writes it."""
    return tuple(str(x).lower() for x in (v if isinstance(v, list) else [v]))


def _host_ask(hosts: dict) -> tuple[bool, dict[str, str], str | None]:
    """lifecycle.yml `hosts`' rows for the host-session ask (`ask: blocking`), the control plane's (cp/intake.py:
    1578-1582 and :2558-2560, cp/steps/timeouts.py:565 `HOST_ASK_WHY`): `dismiss` (any reply but `go` or `hold` closes
    it, off without it), `go_metadata` (the metadata a `go` writes on the host item, each value text with `{time}` the
    go's time; none without it) and `how` (the text its Details shows, `{key}` the item and `{request}` what waits on
    it; none without it). Each is for the ask alone: the schema holds their shapes, and here that `ask: blocking` is
    given beside them."""
    dismiss, go, how = hosts.get("dismiss") or False, hosts.get("go_metadata") or {}, hosts.get("how")
    if (dismiss or go or how) and hosts.get("ask") != "blocking":
        raise PolicyError("lifecycle.yml: hosts.dismiss, hosts.go_metadata and hosts.how are for the host-session ask: "
                          "give `hosts` `ask: blocking`")
    return dismiss, {str(k): str(v).lower() if isinstance(v, bool) else str(v) for k, v in go.items()}, \
        " ".join(how.split()) if how else None


def _pattern(doc: dict, key: str, where: str, name: str | None = None) -> re.Pattern | None:
    """An optional regular expression at `key` (named `name` in a mistake), compiled; None when it is not there."""
    raw, name = doc.get(key), name or key
    if raw is None:
        return None
    if not isinstance(raw, str) or not raw:
        raise PolicyError(f"{where}: `{name}` is a regular expression, written as text")
    try:
        return re.compile(raw)
    except re.error as e:
        raise PolicyError(f"{where}: `{name}` is not a regular expression ({e})") from e


def _words(doc: dict) -> dict[str, str]:
    """lifecycle.yml `words`: a team's own word, one word in lower case, mapped to the command it stands for, or to
    `{command, class}`: the command, `class` when it names none, and the class of work it sets (`_word_classes`). A
    word never redefines one of Mandately's own."""
    out = {}
    for word, cmd in (doc.get("words") or {}).items():
        where = f"lifecycle.yml: words.{word}"
        if word in COMMANDS:
            raise PolicyError(f"{where}: `{word}` is already one of Mandately's words")
        if isinstance(cmd, dict):
            if not cmd.get("class") and cmd.get("command", "class") == "class":
                raise PolicyError(f"{where}: a word's mapping takes `command` and `class`, such as `{{command: release, "
                                  "class: expedite}`: a word with no command sets its `class`")
            cmd = cmd.get("command", "class")
        if cmd is not None:
            out[str(word)] = str(cmd)
    return out


def _hold(block) -> tuple[str, ...]:
    """lifecycle.yml `hold`, checked: the commands whose word, said later on the held issue or an issue above it, lifts
    a `hold` (`lifted_by`). The control plane's were `release` and `appetite` (its policy/lifecycle.yml:431)."""
    return tuple(dict.fromkeys(block["lifted_by"]))


@functools.lru_cache(maxsize=1)
def _default_hold() -> tuple[str, ...]:
    return _hold(_default_block("lifecycle.yml", "hold"))


def lifts_hold(policy: PolicySet | None) -> tuple[str, ...]:
    """The commands whose word lifts a `hold` (lifecycle.yml `hold.lifted_by`): the rules', else the default pack's,
    for a caller that loads no rules (core.rerun)."""
    if policy is not None and policy.hold_lifted_by is not None:
        return policy.hold_lifted_by
    return _default_hold()


def _rights(raw, roles: dict) -> None:
    """people.yml `rights`: what a right beyond release, go and ship lets a person do, one line each, for the page (the
    Library's People). Each names a right under `roles`; no verdict reads it."""
    for k in raw or ():
        if k in ("release", "go", "ship") or k not in roles:
            raise PolicyError(f"people.yml: rights.{k}: `{k}` is no right beyond release, go and ship under `roles`")


STANDING_KEYS = {"issue", "creator", "project", "title", "class", "name", "own_agent"}


def _standing(doc: dict, classes: dict) -> list[Standing]:
    """classes.yml `standing`: rows that give a class by key, or by who filed an issue, where and under what title.
    A row by creator names the creator and a title: a project and a title alone would let anyone who files an issue
    under that title give it the row's class. Its `own_agent: true` says the work it finds has an agent of its own, as
    a row by key's work has (core.dispatch `own_agent`); the schema holds it to a boolean."""
    out = []
    for i, row in enumerate(doc.get("standing") or []):
        where = f"classes.yml: standing[{i}]"
        if row is None:
            raise PolicyError(f"{where} is a mapping, such as {{issue: STK-353, class: E}}")
        klass = str(row.get("class", ""))
        if klass not in classes:
            raise PolicyError(f"{where}.class: `{klass}` is not one of the classes")
        if "issue" in row:
            if set(row) - {"issue", "class", "name"}:
                raise PolicyError(f"{where}: a row by `issue` takes only `class` and `name` beside it")
            if not re.fullmatch(KEY, str(row["issue"])):
                raise PolicyError(f"{where}.issue: `{row['issue']}` is not an issue key, such as STK-353")
            out.append(Standing(klass, issue=str(row["issue"])))
            continue
        for need in ("creator", "title"):
            if not isinstance(row.get(need), str) or not row[need].strip():
                raise PolicyError(f"{where}.{need}: a row without `issue` names who files the work and its title")
        out.append(Standing(klass, creator=row["creator"], title=_pattern(row, "title", where),
                            project=row.get("project") or "", own_agent=row.get("own_agent") is True))
    return out


def _word_classes(doc: dict, work_classes: tuple[str, ...]) -> dict[str, str]:
    """lifecycle.yml `words`: each team word that sets a class of work (`{command, class}`), and the class, one of
    classes.yml `work_classes`. `_words` checks the rest of the mapping."""
    out = {}
    for word, cmd in (doc.get("words") or {}).items() if isinstance(doc.get("words"), dict) else ():
        klass = cmd.get("class") if isinstance(cmd, dict) else None
        if klass is None:
            continue
        if klass not in work_classes:
            listed = ", ".join(work_classes) or "none: classes.yml has no `work_classes`"
            raise PolicyError(f"lifecycle.yml: words.{word}: `{klass}` is not one of classes.yml `work_classes` "
                              f"({listed})")
        out[str(word)] = str(klass)
    return out


def holds_file(files: tuple[str, ...], path: str) -> bool:
    """Do the path patterns `files` hold `path`: one matches it (the whole path, or its name for a pattern with no /)
    and no `!` pattern after it takes it out, as a .gitignore reads them?"""
    held = False
    for f in files:
        out = f.startswith("!")
        g = f[1:] if out else f
        if fnmatch.fnmatchcase(path, g) or "/" not in g and fnmatch.fnmatchcase(path.rsplit("/", 1)[-1], g):
            held = not out
    return held


def _reads(raw) -> tuple[tuple[tuple[str, ...], re.Pattern], ...]:
    """sensitive.yml `keys.reads`: rows of `files` (path patterns, `!` taking one out) and `read`, a regular expression
    that captures the name as (?P<name>...), read line by line (^ and $ hold at each line). The schema holds the rows'
    shape; a regular expression that compiles, with its group, is checked here."""
    out = []
    for i, row in enumerate(raw, 1):
        files = [row["files"]] if isinstance(row["files"], str) else row["files"]
        try:
            read = re.compile(row["read"], re.M)
        except re.error as e:
            raise PolicyError(f"sensitive.yml: `keys.reads` row {i}'s `read` is not a regular expression ({e})") from e
        if "name" not in read.groupindex:
            raise PolicyError(f"sensitive.yml: `keys.reads` row {i}'s `read` captures the name as (?P<name>...), such "
                              "as getenv\\(\"(?P<name>[A-Z_]+)\"")
        out.append((tuple(files), read))
    return tuple(out)


def _merge_rules(doc: dict) -> tuple[tuple[str, ...], re.Pattern | None, tuple, list[str], int | None]:
    """sensitive.yml's rules beside `go_paths`: `keys` ({names, pattern, reads}), `generated` and `max_blob_mb`.
    Without `keys`, CREDENTIAL reads the names; `pattern: ""` reads only `names`; with `reads`, a name the pattern
    reads counts only where a row reads it (`_reads`). Without the other two, nothing is generated output and no file
    is too large. The schema holds their shapes; the pattern's regular expression is checked here."""
    keys = doc.get("keys") or {}
    pattern = CREDENTIAL
    if keys.get("pattern") is not None:
        try:
            pattern = re.compile(keys["pattern"]) if keys["pattern"] else None
        except re.error as e:
            raise PolicyError(f"sensitive.yml: `keys.pattern` is not a regular expression ({e})") from e
        if pattern is not None and pattern.groups:
            raise PolicyError("sensitive.yml: `keys.pattern` matches a whole name, with no groups; write (?:...)")
    mb = doc.get("max_blob_mb")
    return (tuple(dict.fromkeys(keys.get("names") or ())), pattern, _reads(keys.get("reads") or ()),
            list(doc.get("generated") or ()), None if mb is None else int(mb * 1024 * 1024))


RULES = ".mandately/"        # the rules folder, in every repository: never the Steward's (`_steward`, core.steward)


def _steward(doc: dict, agents: list[str], aliases: dict[str, str]) -> Steward | None:
    """sensitive.yml `steward`; None without it. Its shape is the schema's; here, what spans the files: the agent is one
    people.yml lists under `agents`, and none of `merges` (path patterns, read as `go_paths` are) may hold a path under
    `.mandately/`: the rules that judge a change never merge on the Steward's pass."""
    raw = doc.get("steward")
    if raw is None:
        return None
    name = raw["agent"]
    entry = agent_entry(name.strip(), agents, aliases)
    if entry is None:
        raise PolicyError(f"sensitive.yml: `steward.agent` is `{name}`, which people.yml does not list under `agents`")
    merges = raw["merges"]
    for m in merges:
        if any(holds(m, f"{RULES}{f}", None) for f in FILES):
            raise PolicyError(f"sensitive.yml: `steward.merges` entry \"{m}\" holds your rules in {RULES}. A change "
                              "to the rules always waits for the owner's go; narrow the pattern")
    canary = raw.get("canary") or {}
    issue = canary.get("issue") or ""
    if issue and not re.fullmatch(KEY, issue):
        raise PolicyError("sensitive.yml: `steward.canary.issue` is an issue's key, such as WX-2")
    return Steward(entry, tuple(merges), issue, canary.get("every_days") or 7, canary.get("timeout_min") or 120)


def holds(entry: str, path: str, repo: str | None) -> bool:
    """Does a sensitive.yml path pattern hold `path` in `repo`? `<repo>:<glob>` holds in that repository only, matched
    by its short name or as owner/name, as a consent `scope:` line is (core.consent); a bare glob holds in every
    repository. When the repository is not known, every pattern holds: the stricter reading."""
    m = _consent.ENTRY.match(entry)
    if m is None:
        return fnmatch.fnmatch(path, entry)
    return (not repo or _consent._same_repo(m["repo"], repo)) and fnmatch.fnmatch(path, m["path"])


def _unit_block(block: dict, key: str, kinds: tuple, outcomes: tuple, needed: tuple) -> tuple[dict, dict]:
    """A `run:` or `step:` block's states and events; both empty when no pack has the block yet (the unit then keeps
    its connection's word: started or opened, or the outcome). The schema holds the events' names and outcomes; here,
    that each moves to a state of the block."""
    if not block:
        return {}, {}
    states, events = block["states"], block["events"]
    for ev, to in events.items():
        targets = to.items() if isinstance(to, dict) else [(None, to)]
        for outcome, state in targets:
            if state not in states:
                where = f"{key}.events.{ev}" + (f".{outcome}" if outcome is not None else "")
                raise PolicyError(f"lifecycle.yml: {where} moves to `{state}`, not a state")
    closed_to = {str(v["close_to"]) for v in states.values() if isinstance(v, dict) and v.get("close_to")}
    _ways(f"lifecycle.yml: {key}", {str(k): (v or {}) for k, v in states.items()},
          {str(s) for to in events.values() for s in (to.values() if isinstance(to, dict) else [to])} | closed_to,
          "event")                             # a run's `close_to` moves one into its state too (core.timeouts)
    return ({str(k): (v or {}) for k, v in states.items()},
            {str(k): ({str(o): str(s) for o, s in v.items()} if isinstance(v, dict) else str(v))
             for k, v in events.items()})


# lifecycle.yml `reactions:` (core.reactions): the facts the engine reads, the holds a row may name, who an action
# reaches beside a register role's name, and the actions.
# A train's facts (core.trains, STK-4960), each about a place of a train or of a departure that waits for its pass: its
# release candidate passed, FAILED or stalled; a fix for it (`fixes_main`) merged since its FAIL; the place it starts
# after shipped, failed or stopped; its deploy or its smoke failed; a person said `repin` or `ship` on it
TRAIN_FACTS = ("train.passed", "train.failed", "train.stalled", "train.fixed", "train.after_shipped",
               "train.after_failed", "train.after_stopped", "train.deploy_failed", "train.smoke_failed", "train.repin",
               "train.ship")
FACTS = ("review.changes", "run.ended", "host.blocks", "after.closed", "request.unplanned", "state.entered",
         "step.blocks", "agents.differ", "wait.replied", "change.waits", "hold.stands", "hold.lifted", "run.committed",
         "request.adoptable", *TRAIN_FACTS)
RUN_FACTS = ("run.ended", "run.committed")     # the facts of a worker's run that ended: `states` are its end states
HOLDS = ("paused", "on_hold", "unreleased", "waits_elsewhere", "run_going", "run_since", "usage_stopped",
         "control_cancelled", "left_something", "moved_since", "reviewed_at_head", "passed_at_head", "lands_again",
         "items_open", "seat_out", "no_slot", "waits_slot", "parked", "after_open", "ask_open", "command",
         "red_elsewhere", "box_due", "box_queued", "passed_newer", "person_waits", "waits_admission", "quiet_time",
         "head_on_main")
WHO = ("assignee", "holder", "owner", "planner", FILER)    # FILER, in a reaction: the agent that filed the work, a
#                                                         step's `filed_by` (core.reactions `_target`)
ACTS = ("move", "wake", "ask", "assign", "stop", "restore", "adopt")
ADOPT = "plan"                  # what `adopt` makes: the request's plan, of its open sub-issues (core.plans `adopt`)
TREE = "tree"                   # what `stop` and `restore` act on: the held issue and its open sub-issues
KINDED = ("review.changes", "state.entered")    # the facts read on rows of the kinds a row names
ASK_STATES = ("unposted", "open", "answered", "held", "moved", "repeated", "withdrawn")    # an ask row's (core.asks)
ASKED = "asked"                 # `wake: asked`: the people an ask is for, on its own issue (core.reactions)
HOLDERS_OF = "holders of "      # `ask holders of <right>`: the people who hold a right, on a train's fact (core.reactions)
NOTE = "note"                   # `wake: note`: a comment on a change's issue that mentions nobody (core.reactions)
LIMIT_KEYS = ("after_min", "when", "then", "why", "max", "counts", "title", "does")    # a `limits` row (format 5)
# Why a change that passed its merge check has not merged, from what the forge said (core.integrator `_wait`): a
# required check not finished or red, behind or in conflict with its base, a branch rule or another refusal, its issue
# held or parked (it or one above it), red only where main is red, its land set, a person's own change (theirs) and one
# of theirs with a red required check (`own_red`, so a row can say it on its issue: the operating team's #1824 and
# mandately#613 sat red for hours on 2026-12-03 and 12-04 under `own`, which no row reads), red only through jobs that ended with no verdict
# (cancelled, at a time limit: CI's re-run, core.integrator), or no run of its checks started
# `change.unstarted_after_min` after it passed, which Mandately could not start (STK-4125)
FORGE_WAITS = ("pending", "red", "behind", "conflict", "rule", "refused", "held", "main_red", "land_set", "own",
               "own_red", "no_verdict", "no_run")
WAITS = "waits"                 # where a change's row keeps it: `data.judged.waits` (core.reactions `waits_why`)
# Why a change's merge check passes or waits, by name (core.gate `Check.why`), `unjudged`, a head the watch could not
# judge (core.watch `_checks`), and in place of `passed` the forge's reason (FORGE_WAITS): what a `change.waits` row's
# `why` reads (core.reactions)
CHANGE_WAITS = ("passed", "review", "changes", "rounds", "go", "steward", "consent", "box", "hold", "parked",
                "cancelled", "land_after", "look", "unjudged", *FORGE_WAITS)
LIMIT_REPLIES = ("continue", "park", "cancel")    # a state's `ask_replies`: its time limit's ask's words (core.timeouts)
ROUTES = ("request", "item", "ask", "step", "host")    # the routes core.intake gives work (its KINDS), read by `routes`
ROUTED = ("request", "build")   # the row kinds whose work intake routes


@dataclass(frozen=True)
class Reaction:
    """One rule row core.reactions executes: when the fact `on` holds on a row of `kinds` in one of `states` (a run's
    end state for `run.ended`, whose work must be in one of `work`), `after_min` minutes past it and no older than
    `within_h` hours, and none of the holds `unless` names stands, `move` the work to a state, `wake` someone on it,
    `ask` the owner (or, on `step.blocks`, the step's `person`) or `assign` it, at most `max` times; on `agents.differ`,
    `details` is the team's text its ask shows under Details. On `state.entered`, `routes` names the routes intake gave
    the work it reads (ROUTES; every route without it), and `held` what holds the close of merged work it reads (core.
    closing `data.held`, LANDING_HOLDS; any of them), or `held_only` what alone holds it (one or more of them and
    nothing else: a state's limit with it counts from when `data.held` last changed, `data.held_at`). On `change.waits`, `why` names the merge check's reasons it reads
    (CHANGE_WAITS), the forge's in place of `passed` (FORGE_WAITS), and `wake: note` comments on the change's issue,
    mentioning nobody. On `hold.stands`, `stop: tree` stops the held issue's tree, moving its open sub-issues in `moves`
    to backlog; on `hold.lifted`, `restore: tree` puts them back (core.reactions). `key` is where the row is written:
    `reactions.<name>`, or one of the rows that load into the same type, `request.changes`, `build.changes`,
    `run.wakes.<name>`, `hosts.ask`. On `request.adoptable`, `adopt: plan` records a released request's open sub-issues,
    on no plan, as its plan (core.plans `adopt`). A state's limit alone takes `counts`: `spell`, its `max` counted
    anew in each spell (a hold's lift starts one), or `work`, over the work's whole time in the state (STK-3803)."""
    key: str
    on: str
    kinds: tuple[str, ...] = ()
    states: tuple[str, ...] = ()
    work: tuple[str, ...] = ()
    after_min: float = 0
    within_h: float | None = None
    max: int = 1
    unless: tuple[str, ...] = ()
    move: str | None = None
    wake: str | None = None
    ask: str | None = None
    assign: str | None = None
    details: str | None = None
    routes: tuple[str, ...] = ()
    held: tuple[str, ...] = ()
    why: tuple[str, ...] = ()
    stop: str | None = None
    restore: str | None = None
    moves: tuple[str, ...] = ()
    adopt: str | None = None
    held_only: tuple[str, ...] = ()  # `held only [...]`: what alone holds the close of the merged work it reads
    counts: str = "spell"           # a state's limit: what its `max` counts over (core.reactions `counted`)
    title: str = ""                 # a `reactions` row's name as a person reads it on Loops; empty without one
    does: str = ""                  # a `reactions` row's one line on what it does, as Loops shows it; empty without one
    rows: tuple[dict, ...] = field(default=(), compare=False)   # its `when / then / why` rows, what its keys say
    #                                 (checked so at load), read by core.selection `decide` (core.reactions `verdict`);
    #                                 the keys above are what the fact readers read by
    heal: str | None = None         # a heals.yml row's action (core.heals ACTIONS, or `wake` with `wake` its whom)
    text: str = ""                  # a heals.yml row's `text`: what its wake says (core.heals `said`)
    verify_min: float = 0           # a heals.yml row's `verify_min`: how long after a heal its finding must be gone
    escalate: tuple[str, ...] = ()  # a heals.yml row's `escalate`: who a finding it did not heal goes to, in order
    command: str = ""               # a heals.yml row's `run <command>`: the name of the command it runs (`commands`)
    of_heal: str = ""               # a role's wake on `finding.escalated` (`_escalations`): the heals.yml row whose
    #                                 findings it reads
    by_hand: tuple[str, ...] = ()   # a heals.yml row's `by_hand`: what a role it goes to may do on its finding by hand
    normal: bool = False            # a heals.yml row that waits its kind's normal time (core.repeats `waits`), at
    #                                 least its `after_min`: `after_min: normal`, and the row of `finding is other`
    #                                 (core.heals `by_hand`, the `heal` tool); empty: its own `then`

    def __post_init__(self) -> None:
        if not self.rows and self.on:   # a row made of its keys (the engine's `changes`, `hosts.ask`): what they say
            object.__setattr__(self, "rows", tuple(old_rules.reaction_rows(_keys(self), self.key)))

    @property
    def name(self) -> str:
        """Its own name, the last part of its key: a run's wake is recorded by it (`<run row>#wake.<name>`). A state's
        limit is named by its state, its action and its minutes (`built.wake.60`), as the control plane named its
        rules (`built.state.stall.60`), so its record stays when a team reorders the list."""
        head, sep, tail = self.key.partition(LIMITS)
        return f"{head.rsplit('.', 1)[-1]}.{tail}" if sep else self.key.rsplit(".", 1)[-1]

    @property
    def limit(self) -> bool:
        """Is it a row of a state's `limits` (`_limits`)?"""
        return LIMITS in self.key


LIMITS = ".limits."             # in a key: `<block>.states.<state>.limits.<action>.<minutes>`


def _reactions(block: object, of_kind: dict[str, dict], means: set[str]) -> tuple[Reaction, ...]:
    """lifecycle.yml `reactions:`: each a name and its row (`_reaction`); the schema holds the rows' keys. A row's
    `title` and `does` are its words on Loops (STK-3867), empty when the file gives none (Loops then says its name and
    its action), so an older file loads as it did; the rows the engine makes itself (`run.wakes`, a state's `limits`)
    take neither."""
    out = []
    for name, spec in (block or {}).items():           # a bare `on`, which YAML 1.1 reads as true, is `on` here
        row = _reaction(f"reactions.{name}", f"lifecycle.yml: reactions.{name}", spec, of_kind, means)
        out.append(replace(row, title=str(spec.get("title") or "").strip(), does=str(spec.get("does") or "").strip()))
    return tuple(out)


# What one key of a reaction means beside another, each a test over the row (`_reaction`'s `c`) and what a row that
# breaks it is told, in the order they are read; a field's and a state's values are `_listed`'s.
REACTION_RULES = (
    (lambda c: c.on not in FACTS, f".on is one of the facts Mandately reads: {', '.join(FACTS)}"),
    (lambda c: not c.acts, " does nothing: give it a `move`, `wake`, `ask`, `assign`, `stop`, `restore` or `adopt`"),
    (lambda c: ("adopt" in c.set or c.on == "request.adoptable") and (c.on != "request.adoptable" or
                                                                     c.acts != {"adopt": ADOPT}),
     f": `adopt: {ADOPT}` records a released request's open sub-issues as its plan, alone, on `on: request.adoptable`"),
    (lambda c: (c.on == "hold.stands") != ("stop" in c.set) or (c.on == "hold.stands" and c.set != {"stop"}),
     f": `stop: {TREE}` stops a held issue's tree, alone, on `on: hold.stands`"),
    (lambda c: (c.on == "hold.lifted") != ("restore" in c.set) or (c.on == "hold.lifted" and c.set - {"restore", "wake"}),
     f": `restore: {TREE}` puts back what a hold's stop moved, on `on: hold.lifted`, with a `wake` or alone"),
    (lambda c: c.acts.get("ask") == "person" and c.on != "step.blocks",
     ".ask: `person` is a step's person, on `on: step.blocks` alone"),
    (lambda c: str(c.acts.get("ask") or "").startswith(HOLDERS_OF) and c.on not in TRAIN_FACTS,
     ".ask: `holders of` a right asks on a train's issue, on a train's fact alone, such as `on: train.fixed`"),
    (lambda c: c.on in TRAIN_FACTS and c.set - {"wake", "ask"},
     ": a train's fact wakes someone on the train's issue or asks the holders of a right there: give it `wake` or "
     "`ask holders of <right>`, such as `ask holders of ship`"),
    (lambda c: ("assign" in c.set or c.on == "request.unplanned") and (c.on != "request.unplanned" or c.set != {"assign"}),
     ": `assign` gives a released request with no plan to its planner, alone, on `on: request.unplanned`"),
    (lambda c: c.spec.get("details") is not None and c.on != "agents.differ", ".details is for `on: agents.differ` "
     "alone: the text its ask shows under Details, such as the command that pushes your agents"),
    (lambda c: c.on == "agents.differ" and c.set != {"ask"},
     ": `on: agents.differ` asks the owner, alone: give it `ask: owner`"),
    (lambda c: c.on == "change.waits" and c.set != {"wake"},
     ": `on: change.waits` wakes someone on the change's issue, alone: give it `wake`"),
    (lambda c: (c.on == "change.waits") != bool(c.spec.get("why")), ".why names the merge check's reasons a "
     "`change.waits` row reads, such as [passed]: it is for `on: change.waits` alone, and one needs it"),
    (lambda c: c.on not in KINDED and c.spec.get("kinds") is not None,
     f".kinds is for `on: {'` and `on: '.join(KINDED)}`: the other facts read their own"),
    (lambda c: c.acts.get("wake") == NOTE and c.on != "change.waits",
     f".wake: `{NOTE}` is a comment on a change's issue that wakes nobody, on `on: change.waits` alone"),
    (lambda c: c.acts.get("wake") == ASKED and (c.on != "state.entered" or c.kinds != ["ask"]),
     f".wake: `{ASKED}` is the people an ask is for, on `kinds: [ask]` alone"),
    (lambda c: c.on == "state.entered" and "ask" in c.kinds and (c.kinds != ["ask"] or c.acts != {"wake": ASKED}),
     f": on `kinds: [ask]` a row reminds the people an ask is for, alone: give it `wake: {ASKED}`"),
    (lambda c: c.on == "state.entered" and not c.spec.get("states"),
     ".states names the states whose entry it reacts to"),
    (lambda c: c.spec.get("work") and c.on not in RUN_FACTS, ".work is for `on: run.ended` and `on: run.committed`: "
     "the states of the run's work where its end counts"),
    (lambda c: c.move is not None and (c.move not in c.known or c.move not in c.means or any(
        (c.of_kind.get(k, {}).get(c.move) or {}).get("terminal") for k in c.kinds)),
     ".move `{move}` is not a state of its kinds that a board status means and work goes on from"),
    (lambda c: c.spec.get("routes") and (c.on != "state.entered" or set(c.kinds) - set(ROUTED)),
     ".routes reads the route intake gave a request: it is for `on: state.entered` rows of requests and builds, and "
     "their states' `limits`"),
    (lambda c: (c.spec.get("held") or c.spec.get("held_only")) and (c.on != "state.entered" or
                                                                    set(c.kinds) - set(ROUTED)),
     ".held reads what holds the close of merged work: it is for `on: state.entered` rows of requests and builds, and "
     "their states' `limits`"),
    (lambda c: (c.on == "hold.stands") != bool(c.spec.get("moves")), ".moves names the states of the open sub-issues "
     "a hold's stop moves to backlog, such as [todo, in_progress]: it is for `on: hold.stands` alone, and one needs it"),
)


def _reaction(key: str, at: str, spec: dict, of_kind: dict[str, dict], means: set[str],
              keep: tuple[str, ...] = ("after_min", "within_h", "max", "details", "moves")) -> Reaction:
    """One row, written at `key`: a mistake names it (`at`). `of_kind` holds each kind's states, `means` the states a
    board status means. The schema holds each key's shape; here, what one key means beside another and the states. A
    row the file writes is `when / then / why` (format 5): read as the keys it says (`_said`) and its timing keys
    (`keep`, the table's), checked as they are, and its rows must be what those keys read as (old_rules
    `reaction_rows`); a row the engine makes is the keys alone."""
    rows = list(spec["rows"] if "rows" in spec else [spec]) if "when" in spec or "rows" in spec else None  # in place
    if rows is None and LIMITS not in key:      # a file's row, read after the step to format 5: never its old keys
        raise PolicyError(f"{at}: a reaction is a row: `when` (its fact, fields and holds), `then` (its acts) and `why`")
    if rows is not None:
        spec = {**{k: spec[k] for k in keep if k in spec and spec[k] is not None}, **_said(rows)}
    on, acts = spec.get("on"), {a: spec[a] for a in ACTS if spec.get(a) is not None}
    kinds = list(spec.get("kinds") or (["request", "build"] if on in KINDED else ["request"]))
    known = {s for s, v in of_kind["run"].items() if (v or {}).get("terminal")} if on in RUN_FACTS else \
        set(of_kind["step"]) if on == "step.blocks" else {s for k in kinds for s in of_kind.get(k, {})}
    c = SimpleNamespace(on=on, acts=acts, set=set(acts), kinds=kinds, spec=spec, known=known, of_kind=of_kind,
                        means=means, move=acts.get("move"))
    bad = next((m for test, m in REACTION_RULES if test(c)), None)
    if bad is not None:
        raise PolicyError(f"{at}{bad.format(move=c.move)}")
    states = _listed(spec, "states", at, known, "a state of its kinds" if on not in RUN_FACTS else
                     "one of run's terminal states")
    work = _listed(spec, "work", at, {*of_kind["request"], *of_kind["build"]}, "a state of work")
    moves = _listed(spec, "moves", at, {s for s in of_kind["request"] if s in means and not
                                        (of_kind["request"].get(s) or {}).get("terminal")},
                    "an open state of a request that a board status means")
    routes, why, _, held, only = (_listed(spec, k, at, known, what) for k, known, what in (
        ("routes", ROUTES, f"a route intake gives work: one of {', '.join(ROUTES)}"),
        ("why", CHANGE_WAITS, "a reason a change waits"), ("kinds", KINDS, "a kind of row"),
        ("held", LANDING_HOLDS, "what may hold the close of merged work"),
        ("held_only", LANDING_HOLDS, "what may hold the close of merged work")))   # format 5: `route in [...]`, ...
    move, details = acts.get("move"), spec.get("details")
    within, most, after = spec.get("within_h"), spec.get("max") or 1, spec.get("after_min") or 0
    holds = tuple(dict.fromkeys(spec.get("unless") or ()))
    r = Reaction(key, on, tuple(kinds) if on in KINDED else (), states, work, float(after),
                 float(within) if within is not None else None, most, holds, move, acts.get("wake"),
                 acts.get("ask"), acts.get("assign"), details.strip() if details else None,
                 *(tuple(dict.fromkeys(v)) for v in (routes, held, why)),
                 acts.get("stop"), acts.get("restore"), moves, acts.get("adopt"), tuple(dict.fromkeys(only)))
    shape = [(frozenset(x["when"]), str(x["then"])) for x in old_rules.reaction_rows(_keys(r), "")]
    if rows is not None and [(frozenset(map(str, x.get("when") or ())), str(x.get("then"))) for x in rows
                             if str(x.get("why") or "").strip()] != shape:
        raise PolicyError(f"{at}: a reaction is the row of its act, or with `run_since` that row after one whose `then` "
                          f"is `{old_rules.NOBODY}` (any `move` kept) and whose `when` is the act's with `run_since` in "
                          "place of `not run_going`")
    return replace(r, rows=tuple(rows)) if rows is not None else r


EVENTS = {f.replace(".", "_"): f for f in FACTS}       # a reaction's fact as a `when` term names it (`state_entered`)
FIELD_KEYS = {f: k for k, f in old_rules.FIELDS_5}     # a fact's field a term reads (`state in [built]`), by its key


def _said(rows: list[dict]) -> dict:
    """The keys a reaction's rows say (format 5, their terms and acts the schema's), read off the act's row, the last:
    its fact, its fields' values, the holds it names `not`, its acts; `run_since` when a row is before it."""
    from mandately.core import selection
    spec: dict = {"unless": [n for n, want in map(selection.term, map(str, rows[-1].get("when") or ())) if not want]
                  + ["run_since"] * (len(rows) > 1)}
    for name in (str(t) for t in rows[-1].get("when") or () if selection.term(str(t))[1]):
        m = selection.operand(name)
        if m is not None and m["fact"] in FIELD_KEYS:
            spec["held_only" if (m["fact"], m["op"]) == ("held", "only") else FIELD_KEYS[m["fact"]]] = \
                [v.strip() for v in m["value"].strip("[]").split(",")]
        elif name in EVENTS:
            spec.setdefault("on", EVENTS[name])
    then = rows[-1].get("then")
    spec.update(str(a).partition(" ")[::2] for a in ([then] if isinstance(then, str) else then or ()))
    return spec


def _keys(r: Reaction) -> dict:
    """The keys a reaction row is made of (old_rules `reaction_rows` reads them)."""
    return {"on": r.on, "kinds": r.kinds, "states": r.states, "work": r.work, "routes": r.routes, "held": r.held,
            "held_only": r.held_only, "why": r.why, "unless": r.unless, **{a: getattr(r, a) for a in ACTS}}


def _listed(spec: dict, key: str, at: str, known, what: str) -> tuple:
    """A row's list of states under `key` (its shape the schema's), each one of `known`."""
    raw = spec.get(key) or []
    wrong = next((x for x in raw if x not in known), None)
    if wrong is not None:
        raise PolicyError(f"{at}.{key}: `{wrong}` is not {what}")
    return tuple(raw)


def _run_wakes(block: object, of_kind: dict[str, dict], means: set[str]) -> tuple[Reaction, ...]:
    """`run.wakes`, each a `run_ended` row of format 5 (`when / then / why`, `_reaction`) that wakes a role: the run's
    end states (`state in [...]`), its work's (`work in [...]`), the holds it waits behind (`not ...`; before format 5
    every row took `paused`, `usage_stopped`, `control_cancelled`, `on_hold` and `run_going`, old_rules RUN_HOLDS_5),
    and its wait after the end. The schema holds the rows' shape."""
    raw = block.get("wakes") if isinstance(block, dict) else None
    out = []
    for name, spec in (raw or {}).items():
        r = _reaction(f"run.wakes.{name}", at := f"lifecycle.yml: run.wakes.{name}", spec, of_kind, means,
                      ("after_min", "within_h"))
        if r.on != "run.ended" or any(getattr(r, a) for a in ACTS if a != "wake"):
            raise PolicyError(f"{at}: a run's wake reads `run_ended` and wakes: `then: wake <role>`")
        out.append(r)
    return tuple(out)


# heals.yml (core.heals): the fact its rows read, the actions of the registry beside `wake <whom>` and `run <command>`,
# and the names its `text` may give
HEAL_FACT = "finding.open"
HEAL_ACTIONS = ("clear wait", "after own", "set date", "close ask", "cancel step", "look again", "rerun check",
                "give work", "put back", "escalate")
ESCALATED_FACT = "finding.escalated"    # the fact a role a finding goes to is woken on (`_escalations`)
HEAL_TEXT = ("issue", "kind", "subject", "since", "attempt", "max")   # and the facts of the kinds read (TEXT_FACTS)
HEAL_OTHER = "other"            # `finding is other`: every finding no other row reads, but those of a kind a person hears
#                                 of another way (core.health OPS, TOLD and LEVERS), so none is ever silent (`_heals`)
HEAL_UNREAD = "unread"          # the fact `finding is other` reads as: no other heal row reads it (core.reactions)
HEAL_NORMAL = "normal"          # `after_min: normal`: the kind's normal time from its own history (core.repeats)
HEAL_ANY = "any"                # a grant's kind, `action: heal <command> on any`, for a command that only reads
HEAL_READS = ("health", "ledger", "headline", "report")     # the `mand` verbs a command that only reads may run
HEAL_WRITES = ("--push",)       # the flags that make one of them write: `mand health --push` posts notices; any
#                                 start of one counts, as argparse reads `--pu` as `--push` (`reads_only`)
HEAL_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")     # a name a command's words may give: `{subject}`, a fact's


@dataclass(frozen=True)
class HealCommand:
    """A command a team declares in heals.yml `commands`, that a `run <name>` heal runs as the stack's job (core.heals
    `run`, core.queue `take_heals`), never in an agent's container."""
    name: str
    words: tuple[str, ...]          # its `run`, split as a shell splits it; each word may name `{subject}`, `{issue}`,
    #                                 `{kind}` or a name of the finding's facts, filled in word by word
    objects: tuple[str, ...]        # `object`: the kinds of finding it may act on, the finding's subject its object
    undo: bool = False              # `undo`: what it does can be undone, so it runs unasked
    by: str = "owner"               # `by`: the right of people.yml whose holders may run it, and are asked
    prod: bool = False              # `prod`: it acts in production, so it always asks
    why: str = ""
    cost: str = ""                  # `cost`: what one run costs, such as 0.30 USD: the doctor runs it only within a
    #                                 cap a person set (core.doctor `capped`)
    reads: bool = False             # `reads`: a `mand` verb that changes nothing (`reads_only`): it may act on any kind,
    #                                 a grant may name it `on any`, and the doctor may add words of its own (core.heals)
    grant_only: bool = False        # `grant_only`: it runs only as the doctor under its grant, never as the stack and
    #                                 never asking a person, whose own ask is the team's rules' (core.heals `run`)


def reads_only(words) -> str | None:
    """Why the command `words` changes something, or None when it only reads: `mand` and one of HEAL_READS, with none
    of HEAL_WRITES, nor any start of one that argparse would take for it, such as `--pu` (a heals.yml command's
    `reads`, and the doctor's own words for one, core.heals)."""
    from mandately.core.schedule import MAND
    words = list(words)
    if not words or words[0] not in MAND:
        return "it runs no `mand`"
    if len(words) > 1 and words[1] not in HEAL_READS:
        return f"`mand {words[1]}` is none of the verbs that only read: {', '.join(HEAL_READS)}"
    if wrote := next((w for w in words if _writes(w)), None):
        return f"`{wrote}` makes it write"
    return None


def _writes(word: str) -> bool:
    """Whether `word` names one of HEAL_WRITES: the flag itself, with or without `=value`, or any start of it past the
    `--`, which `mand`'s parser takes for the flag (argparse's `allow_abbrev`)."""
    flag = word.split("=", 1)[0]
    return flag.startswith("--") and len(flag) > 2 and any(w.startswith(flag) for w in HEAL_WRITES)


def _kinds() -> tuple[str, ...]:
    """The kinds of finding (core.health KINDS)."""
    from mandately.core import health          # its kinds: core.health reads this module
    return health.KINDS


def _unknown_kinds(named) -> str | None:
    """The first of `named` that is no kind of finding, or None."""
    return next((str(k) for k in named if str(k) not in _kinds()), None)


def _heals(text: str | None) -> tuple[tuple[Reaction, ...], dict[str, HealCommand], tuple[tuple[str, str], ...]]:
    """heals.yml: the default pack's rows, then the team's file's beside them, a row of the same name in place of the
    pack's and one with `off: true` taking it out, each a reaction on `finding.open` (`_heal`); the commands a `run`
    row runs (`commands`, the team's in place of the pack's of the same name), and the standing consents (`consents`,
    each a command and the one kind of finding it may act on unasked)."""
    from mandately.core import health          # its kinds: core.health reads this module
    docs = (default_document("heals.yml"), document("heals.yml", text) if text is not None else {})
    commands: dict[str, HealCommand] = {}
    for doc in docs:
        for name, spec in (doc.get("commands") or {}).items():
            commands[str(name)] = _heal_command(str(name), spec, f"heals.yml: commands.{name}", health)
    consents: list[tuple[str, str]] = []
    for doc in docs:
        for i, row in enumerate(doc.get("consents") or ()):
            at, cmd, obj = f"heals.yml: consents[{i}]", str(row.get("command") or ""), str(row.get("object") or "")
            if cmd not in commands:
                raise PolicyError(f"{at}.command: `{cmd}` is no command of `commands`")
            if obj not in commands[cmd].objects:
                raise PolicyError(f"{at}.object: {cmd} acts on {', '.join(commands[cmd].objects)}, and `{obj}` is "
                                  "none of them")
            consents.append((cmd, obj))
    out: dict[str, Reaction] = {}
    for doc in docs:
        for name, spec in (doc.get("heals") or {}).items():
            if spec.get("off") is True:
                out.pop(str(name), None)
            else:
                out[str(name)] = _heal(str(name), spec, f"heals.yml: heals.{name}", health.KINDS, commands, health.OPS,
                                    health.TEXT_FACTS)
    rest = tuple(k for k in health.KINDS if k not in (*health.OPS, *health.TOLD, *health.LEVERS))
    rows = (_others(r, rest) if r.kinds == (HEAL_OTHER,) else r for r in out.values())
    return tuple(r for r in rows if r.kinds), commands, tuple(dict.fromkeys(consents))


def _others(r: Reaction, rest: tuple[str, ...]) -> Reaction:
    """A row that reads `finding is other` (HEAL_OTHER), made to read each finding of the kinds `rest`, those a person
    hears of no other way, that no other row of the file reads (HEAL_UNREAD, core.reactions `row_reads`), the team's rows
    included: a kind no other row names, and a finding whose kind a row names but whose `when` leaves it out. STK-5010's
    `machine_held` named nothing that held it, so its row's `held in [...]` read none of it and it went nowhere: no
    wake, no doctor, no digest; until then this row read only the kinds no other row named. Nobody chose a time for
    them, so it waits each one's kind's normal time, at least its own `after_min` (`normal`, STK-5011)."""
    from mandately.core import selection
    when = [HEAL_UNREAD if (m := selection.operand(t)) is not None and m["fact"] == "finding" else t
            for t in r.rows[0]["when"]]
    return replace(r, kinds=rest, rows=({**r.rows[0], "when": when},), normal=True)


def catches(r: Reaction) -> bool:
    """Is `r` the row that reads every finding no other row reads (`_others`)?"""
    return HEAL_UNREAD in r.rows[0]["when"]


def _heal_command(name: str, spec: dict, at: str, health) -> HealCommand:
    """One heals.yml command: its words, which split and name only names a word may give, and its objects, each a kind
    of finding that is Mandately's own (a product alert's is Ops', core.health OPS). The schema holds each key's
    shape."""
    try:
        words = tuple(shlex.split(str(spec.get("run") or "")))
        names = [f for w in words for _, f, _, _ in string.Formatter().parse(w) if f is not None]
    except ValueError as e:
        raise PolicyError(f"{at}.run: {e}") from None
    if not words:
        raise PolicyError(f"{at}.run is the command it runs, such as tools/box.sh down {{subject}}")
    if wrong := next((f for f in names if not HEAL_NAME.match(f)), None):
        raise PolicyError(f"{at}.run: {{{wrong}}} is no name: {{subject}}, {{issue}}, {{kind}} or a name of the "
                          "finding's facts")
    objects = tuple(str(k) for k in spec.get("object") or ())
    if wrong := next((k for k in objects if k not in health.KINDS), None):
        raise PolicyError(f"{at}.object: `{wrong}` is no kind of finding: one of {', '.join(health.KINDS)}")
    if ops := next((k for k in objects if k in health.OPS), None):
        raise PolicyError(f"{at}.object: `{ops}` is a product alert, which Ops takes through the incidents connection, "
                          "so no command acts on it")
    reads = spec.get("reads") is True
    if not objects and not reads:
        raise PolicyError(f"{at}.object lists the kinds of finding it acts on, such as [orphan_boxes]")
    if reads and (why := reads_only(words)):
        raise PolicyError(f"{at}.reads: {why}, so it is no command that only reads: `mand` and one of "
                          f"{', '.join(HEAL_READS)}")
    if reads and not objects:                   # it changes nothing, so it may act on any kind of Mandately's own
        objects = tuple(k for k in health.KINDS if k not in health.OPS)
    return HealCommand(name, words, objects, undo=spec.get("undo") is True, by=str(spec.get("by") or "owner"),
                       prod=spec.get("prod") is True, why=str(spec.get("why") or "").strip(),
                       cost=str(spec.get("cost") or "").strip(), reads=reads, grant_only=spec.get("grant_only") is True)


def _heal(name: str, spec: dict, at: str, kinds: tuple[str, ...], commands: dict[str, HealCommand] | None = None,
          ops: tuple[str, ...] = (), text_facts: dict[str, tuple[str, ...]] | None = None) -> Reaction:
    """One heals.yml row, written at `at`: `finding_open` first, the kinds of finding it reads (`finding is` or `in`),
    none of them Ops' (`ops`), the holds it waits behind (`not ...`), its action (a `run` names one of `commands`
    that acts on each kind it reads), its `text`'s names (HEAL_TEXT, and the facts `text_facts` gives every kind it
    reads, core.health TEXT_FACTS), and its timing. The schema holds each key's shape."""
    from mandately.core import selection
    when, then, why = [str(t) for t in spec.get("when") or ()], str(spec.get("then") or ""), spec.get("why")
    if not when or not then or not why:
        raise PolicyError(f"{at}: a heal is a row: `when` (finding_open, the finding's kind and the holds), `then` (its "
                          "action) and `why`")
    if when[0] != "finding_open":
        raise PolicyError(f"{at}.when: a heal's first term is finding_open")
    reads = []
    for m in (selection.operand(t) for t in when[1:]):
        if m is not None and m["fact"] == "finding":
            reads += [v.strip() for v in m["value"].strip("[]").split(",")] if m["op"] == "in" else [m["value"].strip()]
    if HEAL_OTHER in reads and (reads != [HEAL_OTHER] or not any(
            (m := selection.operand(t)) is not None and m["fact"] == "finding" and m["op"] == "is" for t in when[1:])):
        raise PolicyError(f"{at}.when: `{HEAL_OTHER}` stands alone, as `finding is {HEAL_OTHER}`: the kinds no other row "
                          "reads")
    wrong = next((k for k in reads if k not in kinds and k != HEAL_OTHER), None)
    if wrong is not None or not reads:
        raise PolicyError(f"{at}.when: " + (f"`{wrong}` is no kind of finding: one of {', '.join(kinds)}" if reads else
                                            "a heal names the kind of finding it reads, `finding is <kind>`"))
    if wrong := next((k for k in reads if k in ops), None):
        raise PolicyError(f"{at}.when: `{wrong}` is a product alert, which Ops takes through the incidents connection, "
                          "so no heal acts on it")
    wake = then.removeprefix("wake ").strip() if then.startswith("wake ") else None
    command = then.removeprefix("run ").strip() if then.startswith("run ") else ""
    if command and command not in (commands or {}):
        raise PolicyError(f"{at}.then: `{command}` is no command of `commands`, which names each command a heal runs")
    if command and reads == [HEAL_OTHER]:
        raise PolicyError(f"{at}.then: a row that reads `finding is {HEAL_OTHER}` runs no command: each command names "
                          "the kinds it acts on")
    if command and (wrong := next((k for k in reads if k not in commands[command].objects), None)):
        raise PolicyError(f"{at}.then: {command} acts on {', '.join(commands[command].objects)}, so it runs on no "
                          f"`{wrong}`")
    said = str(spec.get("text") or "").strip()
    if said and wake is None:
        raise PolicyError(f"{at}.text is what a wake says, and this row does `{then}`")
    if then == "escalate" and not spec.get("escalate"):
        raise PolicyError(f"{at}.escalate: a row that does `escalate` names who the finding goes to, such as "
                          "[doctor, owner]")
    try:
        names = [f for _, f, _, _ in string.Formatter().parse(said) if f is not None]
    except ValueError as e:
        raise PolicyError(f"{at}.text: {e}") from None
    given = [(text_facts or {}).get(k, ()) for k in reads]     # a fact every kind it reads gives
    known = (*HEAL_TEXT, *(f for f in given[0] if all(f in g for g in given)))
    if wrong := next((f for f in names if f not in known), None):
        raise PolicyError(f"{at}.text: {{{wrong}}} is not one of " + ", ".join(f"{{{f}}}" for f in known))
    normal = spec.get("after_min") == HEAL_NORMAL
    return Reaction(f"heals.{name}", HEAL_FACT, tuple(dict.fromkeys(reads)),
                    after_min=0.0 if normal else float(spec.get("after_min") or 0), normal=normal,
                    max=int(spec.get("max") or 1), unless=tuple(n for n, want in map(selection.term, when) if not want),
                    wake=wake, title=str(spec.get("title") or "").strip(), does=str(spec.get("does") or "").strip(),
                    rows=({"when": when, "then": then, "why": str(why)},),
                    heal="wake" if wake else "run" if command else then, command=command, text=said,
                    verify_min=float(spec.get("verify_min") or 0),
                    escalate=tuple(str(e) for e in spec.get("escalate") or ()),
                    by_hand=tuple(dict.fromkeys(str(a) for a in spec.get("by_hand") or ())))


def _escalations(heals: tuple[Reaction, ...], rights: set[str]) -> tuple[Reaction, ...]:
    """The wake of each role a heals.yml row's `escalate` names before or between its rights (people.yml's, `rights`),
    as a row on `finding.escalated` (core.heals `passed_on`): keyed `heals.<row>.<role>`, read for the findings that
    row escalated (`of_heal`), with the row's kinds and holds; once a spell. Whether the register names the role, with
    an agent, is read when the finding goes on (core.heals `escalate`)."""
    out = []
    for r in heals:
        when = [t for t in r.rows[0]["when"][1:] if not t.startswith("finding ") and t != HEAL_UNREAD]
        for role in dict.fromkeys(e for e in r.escalate if e not in rights):
            out.append(Reaction(f"{r.key}.{role}", ESCALATED_FACT, r.kinds, max=1, unless=r.unless, wake=role,
                                rows=({"when": ["finding_escalated", *when], "then": f"wake {role}",
                                       "why": r.rows[0]["why"]},),
                                heal="wake", verify_min=r.verify_min, escalate=r.escalate, of_heal=r.name))
    return tuple(out)


def _digest_at(text: str | None) -> time:
    """heals.yml `digest_at`, "HH:MM" in the team's time zone; DIGEST_AT without it. The schema holds its shape."""
    v = (document("heals.yml", text).get("digest_at") if text is not None else None) or \
        default_document("heals.yml").get("digest_at")
    if v is None:
        return DIGEST_AT
    if not isinstance(v, str) or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v):
        raise PolicyError("heals.yml: digest_at is a time of day, such as \"09:00\", in your rules' time zone")
    return time(int(v[:2]), int(v[3:]))


def _unique(reactions: tuple[Reaction, ...]) -> None:
    """A run's wake and a state's entry are recorded by the row's own name: two rows of one name that read the same
    kind would act once. A request's limit and a build's of the same state share a name and read apart."""
    seen: dict[tuple[str, str], str] = {}
    for r in reactions:
        for kind in (r.kinds or ("",)) if r.on in ("run.ended", "state.entered") else ():
            if seen.setdefault((r.name, kind), r.key) != r.key:
                raise PolicyError(f"lifecycle.yml: {r.key} has the name of {seen[(r.name, kind)]}: give one of them "
                                  "another name")


def _limits(blocks: dict[str, dict], of_kind: dict[str, dict], means: set[str]) -> tuple[Reaction, ...]:
    """Each state's `limits`, checked, as the rows they load to: `{on: state.entered, kinds: [<the block's kind>],
    states: [<the state>], after_min, max, wake, routes, unless: <the state's unless and the row's own>}`, keyed
    `<block>.states.<state>.limits.wake.<minutes>` (core.reactions runs them, core.timeouts reads the state's
    `unless` for its asks too), with its `counts` (`spell` without it) and its `title` and `does`, Loops' words for it
    as for a `reactions` row. Only `wake` in a limit. The schema holds each
    row's shape; here, two of one state that wake at the same minutes are a mistake."""
    out = []
    for block, sdict in blocks.items():
        kind = {"change": "land"}.get(block, block)
        for state, spec in sdict.items():
            at, spec = f"lifecycle.yml: {block}.states.{state}", spec or {}
            held = tuple(spec.get("unless") or ())
            seen: set[float] = set()
            for i, row in enumerate(spec.get("limits") or ()):
                where, after = f"{at}.limits[{i}]", row["after_min"]
                if float(after) in seen:
                    raise PolicyError(f"{at}.limits: two rows wake at {after:g} minutes: give one of them other "
                                      "minutes")
                seen.add(float(after))
                terms = ["state_entered", f"kind is {kind}", f"state is {state}", *(f"not {h}" for h in held)]
                r = _reaction(f"{block}.states.{state}{LIMITS}wake.{after:g}", where, {
                    "after_min": after, "max": row.get("max"), "rows": [schema.over(row, when=list(dict.fromkeys(
                        [*terms, *(row.get("when") or ())])))]}, of_kind, means)
                if any(getattr(r, a) for a in ACTS if a != "wake"):
                    raise PolicyError(f"{where}: a state's limit wakes: `then: wake <whom>`")
                out.append(replace(r, counts=row.get("counts") or "spell", title=str(row.get("title") or "").strip(),
                                   does=str(row.get("does") or "").strip()))      # its words on Loops, as a row's
    return tuple(out)


@dataclass(frozen=True)
class Starts:
    """lifecycle.yml `run.starts` (core.starts): how many minutes after an assignment or a mention a run of that agent
    must have started (`within_min`), how many times it is woken again when none did (`retries`), and how many minutes
    apart (`every_min`, from the first retry on)."""
    within_min: float
    retries: int
    every_min: float


STARTS = Starts(5.0, 1, 5.0)    # `run.starts` when no pack names it: core.starts' numbers before the key


def _starts(block: object) -> Starts:
    """`run.starts`, the default pack's when the team's `run:` has none. The schema holds its shape: each of its three
    keys given."""
    raw = block.get("starts") if isinstance(block, dict) and "starts" in block else \
        _default_block("lifecycle.yml", "run").get("starts")
    if raw is None:
        return STARTS                   # no pack names it: a pack from before the key, and its default pack too
    return Starts(float(raw["within_min"]), raw["retries"], float(raw["every_min"]))


def _step_refuse(block: object) -> tuple[tuple[re.Pattern, str], ...]:
    """`step.refuse`, the default pack's when the team's `step:` has none: each row's `pattern`, a regular expression
    a command is searched for, compiled, with its `why`. The schema holds each row's shape; here, that the pattern
    compiles."""
    rows = block.get("refuse") if isinstance(block, dict) and "refuse" in block else \
        _default_block("lifecycle.yml", "step").get("refuse")
    out = []
    for i, r in enumerate(rows or ()):
        try:
            out.append((re.compile(str(r["pattern"])), str(r["why"]).strip()))
        except re.error as e:
            raise PolicyError(f"lifecycle.yml: step.refuse[{i}].pattern is no regular expression Python reads ({e})")
    return tuple(out)


def _waits(at: str, spec: dict, roles: dict, closes: dict | None = None, ends: dict | None = None,
           fixed: bool = False) -> None:
    """A state's wait (core.timeouts): `timeout_h`, then `repeat_h` for a second ask, then `escalate_to` for a third,
    to a role (STK-2969). Each needs the one before it. `close_after_h` and `close_to` then close the work the last ask
    left waiting (STK-3005): only in a request's or a build's states (`closes`, the block's states), to one of its
    terminal states. In a run's states (`ends`), `close_to` alone ends a run no end was seen for at `timeout_h`, with no
    ask (core.timeouts `ENDS`). A state Mandately names (`fixed`) has no close: its schema takes none. The numbers'
    shapes are the schema's; here, what each key needs beside it."""
    if spec.get("repeat_h") is not None and spec.get("timeout_h") is None:
        raise PolicyError(f"{at}.repeat_h needs a `timeout_h`: the second ask comes `repeat_h` hours after the first")
    after, end = (None, None) if fixed else (spec.get("close_after_h"), spec.get("close_to"))
    if ends is not None and (after is not None or end is not None):
        if after is not None:
            raise PolicyError(f"{at}.close_after_h: a run ends at its `timeout_h`, with nobody asked first. Give "
                              "`timeout_h` and `close_to` only")
        if spec.get("timeout_h") is None:
            raise PolicyError(f"{at}.close_to needs a `timeout_h`: a run ends once no end was seen in that many hours")
        terminal = [str(k) for k, v in ends.items() if (v or {}).get("terminal")]
        if end not in terminal:
            raise PolicyError(f"{at}.close_to is a terminal state of the same block ({', '.join(terminal) or 'none'})")
        end = None                              # checked: the rest is a request's or a build's
    if after is not None or end is not None:
        if closes is None:
            raise PolicyError(f"{at}: `close_after_h` and `close_to` close a request or a build, the work on your board")
        if after is None or end is None:
            raise PolicyError(f"{at}: `close_after_h` and `close_to` go together, the hours and the state work closes to")
        if spec.get("timeout_h") is None:
            raise PolicyError(f"{at}.close_after_h needs a `timeout_h`: work closes only after its last ask")
        ends = [str(k) for k, v in closes.items() if (v or {}).get("terminal")]
        if end not in ends:
            raise PolicyError(f"{at}.close_to is a terminal state of the same block ({', '.join(ends) or 'none'})")
    ask = spec.get("ask")
    if ask is not None and spec.get("timeout_h") is None:
        raise PolicyError(f"{at}.ask needs a `timeout_h`: it names whom the time limit's asks go to")
    if not fixed:                               # a state Mandately names takes none of these: its schema refuses them
        if spec.get("ask_routes") is not None and spec.get("timeout_h") is None:
            raise PolicyError(f"{at}.ask_routes needs a `timeout_h`: it names the work the time limit's asks are for")
        if spec.get("ask_routes") is not None and closes is None:
            raise PolicyError(f"{at}.ask_routes reads the route intake gave a request: it is for a request's or a build's "
                              "state")
        if spec.get("ask_held") is not None and (spec.get("timeout_h") is None or closes is None):
            raise PolicyError(f"{at}.ask_held reads what holds the close of merged work for the time limit's asks: it "
                              "needs a `timeout_h`, in a request's or a build's state")
        replies = spec.get("ask_replies")
        if replies is not None:
            if spec.get("timeout_h") is None:
                raise PolicyError(f"{at}.ask_replies needs a `timeout_h`: it names the replies of the time limit's asks")
            if "continue" in replies and not spec.get("limits"):
                raise PolicyError(f"{at}.ask_replies: `continue` wakes the role the state's first limit names, and it has "
                                  "no `limits`")
    if ask is not None and ask not in ("owner", *roles):
        raise PolicyError(f"{at}.ask is `owner` or a role in people.yml ({', '.join(sorted(roles)) or 'none'})")
    owner = spec.get("owner")
    if owner is not None and owner not in (*OWNERS, *OWN, *RIGHTS, *roles):     # the words `PolicySet.is_right` takes
        raise PolicyError(f"{at}.owner: `{owner}` names nobody Mandately knows. Give {', '.join(OWNERS[:-1])} or "
                          f"{OWNERS[-1]}, or a right in people.yml ({', '.join(sorted({*OWN, *RIGHTS, *roles}))})")
    to = spec.get("escalate_to")
    if to is None:
        return
    if spec.get("repeat_h") is None:
        raise PolicyError(f"{at}.escalate_to needs a `repeat_h`: its ask comes `repeat_h` hours after the second")
    if to not in ("owner", *roles):
        raise PolicyError(f"{at}.escalate_to is `owner` or a role in people.yml ({', '.join(sorted(roles)) or 'none'})")


def _build(block: object, roles: dict) -> tuple[dict[str, dict], dict[str, str]]:
    """lifecycle.yml `build:`: a sub-issue's states and the board status that means each, in a request's shape, without
    `start` and `done` (a build starts and ends inside its request). Both empty when no pack has the block. The schema
    holds its keys; here, the states each status and wait names."""
    if not block:
        return {}, {}
    where = "lifecycle.yml: build"
    states, status = block["states"], block["board_status"]
    for name, state in status.items():
        if state not in states:
            raise PolicyError(f"{where}.board_status.{name} maps to `{state}`, not a state")
    out = {str(k): (v or {}) for k, v in states.items()}
    for name, spec in out.items():
        _waits(f"{where}.states.{name}", spec, roles, out)
    to = block.get("merged")
    _ways(where, out, {str(v) for v in status.values()} | ({str(to.get("to") if isinstance(to, dict) else to)}
                                                           if to else set()) | _passed_into(block),
          "board status")
    return out, {str(k): str(v) for k, v in status.items()}


def _passed_into(block: dict) -> set[str]:
    """The states a review's pass moves work of a request's or a build's `block` into (STK-3590): each review state but
    the first, and its `passed` state. No board status need mean them: the issue keeps the status it was handed in
    with, as `merged` keeps it."""
    named = [str(k) for k, v in (block.get("states") or {}).items() if isinstance(v, dict) and v.get("review") is not None]
    return set(named[1:]) | ({str(block["passed"])} if block.get("passed") else set())


# A state's `category` (UI30, STK-3862): what it means whatever its name, so a screen can group any team's states. The
# board's own words for its statuses' categories (Multica's, which its default statuses are named by and `mand init`
# maps a board's own statuses with) read as one of them.
CATEGORIES = ("backlog", "unstarted", "started", "completed", "cancelled")
BOARD_CATEGORIES = {"backlog": "backlog", "todo": "unstarted", "in_progress": "started", "in_review": "started",
                    "blocked": "started", "done": "completed", "cancelled": "cancelled"}
CANCEL = re.compile(r"cancel", re.I)


def categorised(states: dict, status: dict | None = None, closes: bool = True) -> dict[str, dict]:
    """Each state of a block, by name, with its `category`: its own, else the default, said here once (and in
    docs/reference/rules/lifecycle.md): a terminal state is `cancelled` when its name says cancel or a state's `close_to` names
    it (`closes`: a block whose states take one, not a kind Mandately names), else `completed`; else a request's or a
    build's state takes the category of the first board status `status` maps to it whose key is one of the board's
    words (BOARD_CATEGORIES); else `started`."""
    closed_to = {str(spec.get("close_to")) for spec in states.values() if spec and spec.get("close_to")} \
        if closes else set()
    means: dict[str, str] = {}
    for key, state in (status or {}).items():
        if str(key) in BOARD_CATEGORIES:
            means.setdefault(str(state), BOARD_CATEGORIES[str(key)])
    out = {}
    for name, spec in states.items():
        spec = spec or {}
        if spec.get("category"):
            out[str(name)] = spec
            continue
        if spec.get("terminal"):
            category = "cancelled" if CANCEL.search(str(name)) or str(name) in closed_to else "completed"
        else:
            category = means.get(str(name), "started")
        out[str(name)] = schema.over(spec, category=category)
    return out


def _reviews(kind: str, block: dict, states: dict[str, dict], d: Path, agents: list[str], aliases: dict[str, str],
             review_by: list[str] | None, rounds: int) -> tuple[tuple[ReviewState, ...], str | None]:
    """lifecycle.yml's review states of `kind` (STK-3590), in the order its `states` lists them, and its `passed` state.
    A state's `review` names the roles whose agents give it (`by`; without it people.yml `review_by`, else every role
    that may review: `_reviewers`) and its rounds of changes (`rounds`, else classes.yml `review_rounds`). A file whose
    states name no review has one, as before review states: people.yml `review_by`'s, on the first state the reviewer
    owns, which a pass moves nowhere. `passed` is a state that does not end the work and is no review state, and needs
    one: a pass of the last moves the work there (the control plane's built -> approved, its policy/lifecycle.yml:61-63,
    :151)."""
    where = f"lifecycle.yml: {kind}"
    named = [(str(k), v["review"]) for k, v in states.items() if (v or {}).get("review") is not None]
    out = []
    for name, spec in named:
        if (states[name] or {}).get("terminal"):
            raise PolicyError(f"{where}.states.{name}.review: a review is given on work that goes on, and "
                              f"`{name}` ends it")
        by = tuple(dict.fromkeys(str(b).strip() for b in (spec or {}).get("by") or ()))
        found, why = _reviewers(d, agents, aliases, list(by or review_by or ()) or None,
                                f"lifecycle.yml `{kind}.states.{name}.review.by`" if by else "people.yml `review_by`")
        out.append(ReviewState(name, by, found, why, int((spec or {}).get("rounds") or rounds)))
    passed = block.get("passed")
    if passed is not None:
        passed = str(passed)
        if not named:
            raise PolicyError(f"{where}.passed `{passed}`: no state of {kind} names a `review`, so no pass moves "
                              "work there")
        if passed not in states or (states[passed] or {}).get("terminal") or passed in dict(named):
            raise PolicyError(f"{where}.passed `{passed}` is a state of {kind} that is no review state and does not "
                              "end the work")
    if out:
        return tuple(out), passed
    first = next((str(k) for k, v in states.items() if (v or {}).get("owner") == "reviewer"), "")
    found, why = _reviewers(d, agents, aliases, review_by)
    return (ReviewState(first, (), found, why, rounds),), None


def _merge_reach(reach: dict[str, str], reviews: dict[str, tuple[ReviewState, ...]], passed: dict[str, str],
           of_kind: dict[str, dict]) -> None:
    """classes.yml `merge: <state>` (STK-3590): a state of every kind of work that review states come before, or its
    `passed` state, so a change of the class merges once its work may reach it."""
    for key, state in reach.items():
        for kind, rs in reviews.items():
            order = list(of_kind[kind])
            if state not in order:
                raise PolicyError(f"classes.yml: classes.{key}.merge: `{state}` is neither `alone`, `review` nor a role "
                                  f"in people.yml, nor a state of lifecycle.yml {kind}")
            if state != passed.get(kind) and not any(r.state in order and order.index(r.state) < order.index(state)
                                                     for r in rs):
                raise PolicyError(f"classes.yml: classes.{key}.merge `{state}`: no review state of lifecycle.yml "
                                  f"{kind} comes before it, so nothing reviews the change. Name a state after one, or "
                                  "`review`")


def _changes(block: dict, kind: str, states: dict, status: dict) -> str:
    """lifecycle.yml `<kind>.changes`: the state a review that asks for changes sends work of that kind back to, a
    state that is not terminal and that a board status means, so Mandately can move the issue there: the row
    `{on: review.changes, move: <state>, wake: assignee, unless: [paused, on_hold, parked, after_open, run_since]}`
    (core.reactions), with no `within_h`: a wake a wait held is sent once it ends, however long that took, and the
    park, the day and the `after` hold it as the control plane held its fix run (cp/steps/dispatch.py:811-816,
    STK-1161; STK-3702)."""
    to, where = block["changes"], f"lifecycle.yml: {kind}.changes"
    if not isinstance(to, str) or to not in states:
        raise PolicyError(f"{where} `{to}` is not a state")
    if (states.get(to) or {}).get("terminal"):
        raise PolicyError(f"{where} `{to}` is a terminal state: a review that asks for changes sends work back to the "
                          "state where it is built")
    if to not in {str(v) for v in status.values()}:
        raise PolicyError(f"{where} `{to}`: no board status means it, so the issue cannot be moved there")
    return to


def _merged(block: dict, kind: str, states: dict) -> tuple[str, tuple[str, ...]]:
    """lifecycle.yml `<kind>.merged`: (the state a merged change moves work of that kind to until it closes, the states
    it moves from). A state's name, or `{to: <state>, from: [<states>]}` (the schema's two shapes): with no `from` it
    moves from any state that is not terminal. `to` is a state that is not terminal (core.closing). No board status
    need mean it: the issue keeps its status on the board, as the control plane's `merged` kept `in_review` (its
    policy/lifecycle.yml `states`), which a row reached from its released states on, never from `filed` (its
    transitions `land_opened` and `merged`)."""
    raw, where = block["merged"], f"lifecycle.yml: {kind}.merged"
    to, frm = (raw["to"], raw.get("from") or []) if isinstance(raw, dict) else (raw, [])
    if to not in states:
        raise PolicyError(f"{where} `{to}` is not a state")
    if (states.get(to) or {}).get("terminal"):
        raise PolicyError(f"{where} `{to}` is a terminal state: work whose change merged waits there for what is "
                          "still open under it, then closes")
    if any(x not in states or (states.get(x) or {}).get("terminal") for x in frm):
        raise PolicyError(f"{where}.from is a list of states that are not terminal, such as "
                          f"[{', '.join(x for x in states if not (states.get(x) or {}).get('terminal'))}]")
    return to, tuple(str(x) for x in frm)


# What may hold the close of work whose change merged or whose items closed, and the work a merge never moves or
# closes: the verdicts of lifecycle.yml's `landing` rows, over the facts core.closing supplies (`HOLDS`, `LEAVES`).
LANDING_HOLDS = ("change", "pass", "more_lands", "sub_issue", "step", "ask", "run", "quiet", "exit_check")
LANDING_FACTS = ("change_open", "pass_owed", "more_lands", "sub_issue_open", "step_open", "ask_open", "run_live",
                 "quiet_time", "exit_waits")
LEAVE_FACTS = ("host_work", "parked_stands", "planned", "epic", "released")
# What undoes an agent's or a script's done (`keeps_open`): the holds but `exit_check`, a phase's rows waiting (STK-3605),
# which holds Mandately's own close and never moves anyone's status back.
KEEPS_OPEN = tuple(h for h in LANDING_HOLDS if h != "exit_check")
LANDING_LEAVES = ("host", "parked", "planned", "epic", "unreleased")
# The work the `plan` tool files no plan on: the names lifecycle.yml `plans.refuses` takes (core.tools `_plan`).
PLAN_REFUSES = ("closed", "parked", "run")


def _rows(where: str, rows, facts, help_: str = "", keep: tuple[str, ...] = ()) -> tuple[dict, ...]:
    """lifecycle.yml's table `where`, rows read by core.selection `decide`, checked: each `when` term a fact `facts`
    holds (a tuple, or a test of a name), optionally `not`, and the last row the catch-all; the keys `keep` kept. The
    schema holds each row's shape and its verdicts; a mistake names the row and its key, and `help_` the facts."""
    from mandately.core import selection
    known = facts.__contains__ if isinstance(facts, tuple) else facts
    help_ = help_ or f"A fact is one of {', '.join(facts)}, each optionally `not` and the fact"
    out = []
    for i, row in enumerate(rows):
        when = [str(t).strip() for t in row.get("when") or ()]
        bad = next((t for t in when if not known(selection.term(t)[0])), None)
        if bad is not None:
            raise PolicyError(f"lifecycle.yml: `{where}[{i}]`.when: `{bad}` is no fact. {help_}")
        out.append({"when": when, "then": str(row["then"]).strip(), "why": str(row["why"]).strip(),
                    **{k: str(row[k]).strip() for k in keep if row.get(k) is not None}})
    if not out or out[-1]["when"]:
        raise PolicyError(f"lifecycle.yml: `{where}`: the last row catches all (`when: []`)")
    return tuple(out)


def _landing(block: object) -> tuple[tuple[dict, ...], tuple[dict, ...], str | None, timedelta, tuple[str, ...]]:
    """lifecycle.yml `landing`: (`holds` and `leaves`, rows; the role `refused` names or None, `quiet_min` as a time,
    `keeps_open`, holds' verdicts). A file with no block, or a block without one of them, takes the default pack's.
    The schema holds each key's shape and names. With no `quiet` row, `quiet_min` holds nothing (core.selection
    `lineage_wait` reads only the time)."""
    default = _default_block("lifecycle.yml", "landing")
    block = default if block is None else block
    holds, leaves = (_rows(f"landing.{key}", block[key] if block.get(key) is not None else default[key], facts)
                     for key, facts in (("holds", LANDING_FACTS), ("leaves", LEAVE_FACTS)))
    keeps = block["keeps_open"] if block.get("keeps_open") is not None else default.get("keeps_open", KEEPS_OPEN)
    refused = block.get("refused")
    quiet = block["quiet_min"] if block.get("quiet_min") is not None else default.get("quiet_min", 0)
    quiet = quiet if any(r["then"] == "quiet" for r in holds) else 0
    return holds, leaves, refused["role"].strip() if refused else None, timedelta(minutes=quiet), \
        tuple(dict.fromkeys(str(x) for x in keeps))


def _plans(block: object) -> tuple[str, ...]:
    """lifecycle.yml `plans`: `refuses`, the work the `plan` tool files no plan on (its schema holds the names). A file
    with no block takes the default pack's."""
    block = _default_block("lifecycle.yml", "plans") if block is None else block
    return tuple(dict.fromkeys(str(x) for x in block["refuses"]))


def _waits_block(block: object) -> tuple[tuple[dict, ...], ...]:
    """lifecycle.yml `waits`: (`holds`, `box`, `merge`), each rows over WAIT_FACTS (core.waits) and the work's own
    metadata, mark or title as an operator term (`metadata.train_members`, core.selection OPERATOR), so a row can keep
    `after_live` to the work that waits for a fix's code (STK-4129). A file with no block, or a block without one of
    them, takes the default pack's."""
    from mandately.core import selection
    default = _default_block("lifecycle.yml", "waits")
    block = default if block is None else block

    def known(name: str) -> bool:
        m = selection.operand(name)
        return name in WAIT_FACTS or (m is not None and not m["fact"])
    return tuple(_rows(f"waits.{key}", block[key] if block.get(key) is not None else default[key], known,
                       f"A fact is one of {', '.join(WAIT_FACTS)}, or a term over the work's metadata such as "
                       "`metadata.train_members`, each optionally `not` and the fact")
                 for key in ("holds", "box", "merge"))


def _verdicts(block: object) -> dict[str, tuple[dict, ...]]:
    """lifecycle.yml `verdicts`: each of VERDICT_TABLES, rows over VERDICT_FACTS whose `then`, `rule`, `say` and
    `needs` fill in only names of it. A file with no block, or a block without a table, takes the default pack's."""
    default = _default_block("lifecycle.yml", "verdicts")
    block = default if block is None else block
    out = {t: _rows(f"verdicts.{t}", block[t] if block.get(t) is not None else default[t], VERDICT_FACTS,
                    keep=VERDICT_KEYS) for t in VERDICT_TABLES}
    for t, rows in out.items():
        for i, row in enumerate(rows):
            bad = next((n for k in ("then", *VERDICT_KEYS) for n in re.findall(r"\{([^{}]*)\}", row.get(k) or "")
                        if n not in VERDICT_FACTS), None)
            if bad is not None:
                raise PolicyError(f"lifecycle.yml: `verdicts.{t}[{i}]`: `{{{bad}}}` names no value. A value is one of "
                                  f"{', '.join(VERDICT_FACTS)}")
    return out


def _ways(where: str, states: dict[str, dict], reached: set[str], by: str) -> None:
    """Every state is reachable: a board status or an event (`by`) moves work into it. And work in each state has a way
    out: a terminal state that work can reach, so it ends. Work moves from any state to any other, so that one terminal
    state is a way out of every state that is not one."""
    for name in states:
        if name not in reached:
            raise PolicyError(f"{where}.states.{name}: no {by} moves work into it, so work never reaches it. Map one "
                              "to it, or remove the state")
    if not any(states[name].get("terminal") for name in reached if name in states):
        raise PolicyError(f"{where}.states: none of them is terminal, so work in it never ends. Give the state that "
                          "ends it `terminal: true`")


# The kinds whose states Mandately moves a unit between by its own rules (core.incidents, core.shipper's train,
# core.spend's reading): a team may give each state an owner and a wait, never rename one or add another. Each kind's
# states, the one that is always terminal, and whose states they are, in a mistake's words.
FIXED = {
    "incident": (("open", "triaging", "waiting", "resolved", "closed"), "closed", "an incident's"),
    "ship": (("riding", "stopped", "failed", "shipped"), "shipped", "a train's"),
    "spend": (("open", "warned", "past_cap", "unknown", "closed"), "closed", "a budget's"),
}
INCIDENT_STATES = FIXED["incident"][0]


def _fixed(kind: str, block: object, roles: dict) -> dict[str, dict]:
    """lifecycle.yml `incident:`, `ship:` or `spend:`: each of the kind's states (FIXED), with an `owner` and a wait
    (`timeout_h`, `repeat_h`, `escalate_to`) if the team gives one; only the kind's last state is terminal. Empty when
    no pack has the block. The schema holds each state's keys; here, the kind's names and its one terminal state."""
    if not block:
        return {}
    names, end, whose = FIXED[kind]
    where = f"lifecycle.yml: {kind}"
    if block.get("states") is None:
        raise PolicyError(f"{where}: missing `states`")
    states = block["states"]
    given = [str(k) for k in states]
    if sorted(given) != sorted(names):
        missing = [n for n in names if n not in given]
        extra = [n for n in given if n not in names]
        raise PolicyError(f"{where}.states: " + (f"`{extra[0]}` is not one of {whose} states" if extra else
                                                 f"`{missing[0]}` is missing") +
                          f" (its states are {', '.join(names)}; give each an owner or a timeout_h)")
    out = {}
    for name in names:
        spec = states[name] or {}
        at = f"{where}.states.{name}"
        _waits(at, spec, roles, fixed=True)
        if bool(spec.get("terminal")) != (name == end):
            raise PolicyError(f"{at}: only `{end}` is terminal, and it always is")
        out[name] = spec.copy()
    return out


@dataclass(frozen=True)
class Main:
    """lifecycle.yml `main`: how the checks the default branch requires are read as they end on it (core.mainline)."""
    red: tuple[str, ...] = ()           # the ends that make a check red there; any other end is no verdict
    rerun: int = 0                      # how many times its failed jobs are run again at a commit before it is real
    holds: tuple[dict, ...] = NOTHING["main.holds"]     # rows over MAIN_FACTS: `same_check`, a change red only
    #                                     where main is red waits for main (core.integrator `main_holds`)
    wake: str | None = None             # the register's role whose agent a red that stays wakes; None: nobody
    flaky: tuple[tuple[str, str, str], ...] = ()    # (repo, check or job pattern, issue): where a repeated flake is said
    flaky_days: int = 14                # the days a flake counts as "again" in
    test_line: str | None = None        # how a job's log names a failed test (one group): a flake's record
    incident: tuple[dict, ...] = ()     # rows: when a repository's red is an incident, its severity or `none`


MAIN_STATES = (("rerun", "red", "flaky", "green"), ("flaky", "green"))     # its states, and the terminal ones
MAIN_HOLDS = ("same_check",)
MAIN_FACTS = ("own_change",)            # a person people.yml names opened the change (core.integrator `person_of`)


def _main(block: object, roles: dict) -> tuple[Main, dict[str, dict]]:
    """lifecycle.yml `main:`: (its rows, its states with an `owner` and a wait if the team gives one). The states are
    Mandately's (MAIN_STATES); `flaky` and `green` end a red. Off (no red, no state) when no pack has it. The schema
    holds its keys and their shapes; here, the pattern's group and which states end a red."""
    if not block:
        return Main(), {}
    where = "lifecycle.yml: main"
    line = block.get("test_line")
    if line is not None:
        try:
            if re.compile(line).groups != 1:
                raise re.error("groups")
        except re.error:
            raise PolicyError(f"{where}.test_line is a pattern with one group, the failed test's name, such as "
                              "'^FAILED (\\S+)'") from None
    names, ends = MAIN_STATES
    out = {}
    for name in names:
        spec = block["states"][name] or {}
        at = f"{where}.states.{name}"
        _waits(at, spec, roles, fixed=True)
        if bool(spec.get("terminal")) != (name in ends):
            raise PolicyError(f"{at}: `flaky` and `green` are terminal, and no other state is")
        out[name] = spec.copy()
    wake = block.get("wake")
    flaky = tuple((e["repo"].strip(), e["check"].strip(), e["issue"].strip().upper()) for e in block.get("flaky") or ())
    # a team's block without `incident` takes the default pack's rows (STK-3765): a red main is an incident everywhere
    # unless the rows say otherwise
    incident = block["incident"] if "incident" in block else _default_block("lifecycle.yml", "main").get("incident")
    if incident and incident[-1].get("when"):
        raise PolicyError(f"{where}.incident: the last row catches all (`when: []`)")
    return Main(tuple(x.strip() for x in block.get("red") or ()), block.get("rerun") or 0,
                _rows("main.holds", block["holds"], MAIN_FACTS) if block.get("holds") is not None
                else NOTHING["main.holds"], wake["role"].strip() if wake else None, flaky,
                block.get("flaky_days") or 14, line, tuple(incident or ())), out


# prices.yml's keys, their shapes and their words are its schema's (admin/schemas/prices.yml.json); here, its defaults.
WARN_SHARE = 0.7                # the share of a month's cap at which the owner is asked, unless the budget says
RUN_HOUR_UTC = 0                # prices.yml `run_hour_utc`: the UTC hour from which the day's spend reading runs
PACE_MIN_DAYS = 1               # prices.yml `pace_min_days`: the days of the month before the pace warns or asks
BACKFILL_FROM = None            # prices.yml `backfill_from`: the day a spend connection's first read reaches back to;
                                # None: the month's first day
# Its tables: the schema reads a list there as the page's rows, where the file holds a mapping of mappings, and a row
# with nothing after it is refused in so many words before the schema reads it as a row without its prices.
PRICE_TABLES = ("models", "caps", "subscriptions")


def _caps(doc: dict) -> dict[str, dict]:
    """prices.yml `caps:`: each budget's caps in the file's currency, `month` per calendar month (UTC) and `task` per
    request, with its `warn` share, whether its pace to the month's end warns (`pace`, true unless it says) and the
    `models` whose runs it counts (else every run); `runs: false` counts no run, only the bills its spend connections
    name (STK-3008); when the owner is asked (`asks`: `warn`, at the warn share, unless it says; `cap`, at the cap or
    a pace that reaches it, the warn share a report) and whether the provider stops the work at the cap
    (`stops_work`, false unless it says). `counts: approved` makes it a pot (STK-3343): it counts only the paid steps
    approved from it, as estimates, never a run or a bill, and `kinds` names the other kinds of paid step that draw on
    it (the control plane's `credit_follows`); its `box_checks` rows (`match`, a regular expression over a box check's
    command, and `per_run`, what one run costs) make a box check that runs such a command draw on it, each run (core.spend
    `box_pot`, STK-4783). Empty when there are none."""
    out = {}
    for name, spec in (doc.get("caps") or {}).items():      # each key's shape: the schema
        where = f"prices.yml: caps.{name}"
        spec = {k: v for k, v in spec.items() if v is not None}
        if "month" not in spec and "task" not in spec:
            raise PolicyError(f"{where}: give a `month` cap, a `task` cap or both")
        warn, pace = spec.get("warn", WARN_SHARE), spec.get("pace", True)
        models, runs = spec.get("models", []), spec.get("runs", True)
        if not runs and "models" in spec:
            raise PolicyError(f"{where}: `models` names the runs it counts, and `runs: false` counts none. Keep one")
        if not runs and "task" in spec:
            raise PolicyError(f"{where}: a `task` cap counts the agents' runs on one task, and `runs: false` counts "
                              "none. Drop `task`, or `runs`")
        asks, stops = spec.get("asks", "warn"), spec.get("stops_work", False)
        counts = spec.get("counts", "usage")
        if counts == "approved" and ({"models", "runs"} & set(spec)):
            raise PolicyError(f"{where}: a pot counts only the paid steps approved from it, never a run or a bill. "
                              f"Drop `{'models' if 'models' in spec else 'runs'}`, or `counts`")
        kinds = spec.get("kinds", [])
        if kinds and counts != "approved":
            raise PolicyError(f"{where}.kinds names the paid steps that draw on a pot, and it counts usage. Add "
                              "`counts: approved`, or drop `kinds`")
        box_checks = []
        for i, r in enumerate(spec.get("box_checks") or [], 1):
            if counts != "approved":
                raise PolicyError(f"{where}.box_checks names the box checks that draw on a pot, and it counts usage. "
                                  "Add `counts: approved`, or drop `box_checks`")
            try:
                box_checks.append((re.compile(r["match"]), float(r["per_run"])))
            except re.error as e:
                raise PolicyError(f"{where}.box_checks row {i}'s `match` is not a regular expression ({e})") from e
        out[name] = {"month": float(spec["month"]) if "month" in spec else None,
                     "task": float(spec["task"]) if "task" in spec else None,
                     "warn": float(warn), "pace": pace, "models": [m.strip() for m in models],
                     "runs": runs and counts == "usage", "asks": asks, "stops_work": stops, "counts": counts,
                     "kinds": list(kinds), "box_checks": tuple(box_checks)}
    pots = {n for n, c in out.items() if c["counts"] == "approved"}
    drawn: dict[str, str] = {}
    for name, c in out.items():
        for kind in c["kinds"]:
            if kind in pots:
                raise PolicyError(f"prices.yml: caps.{name}.kinds names {kind}, which is a pot of its own")
            if kind in drawn:
                raise PolicyError(f"prices.yml: caps.{name}.kinds names {kind}, which draws on {drawn[kind]} already")
            drawn[kind] = name
    return out


def _spend_rules(doc: dict) -> dict:
    """prices.yml's top-level keys for the day's spend reading, each with its default: the UTC hour it runs from
    (`run_hour_utc`, RUN_HOUR_UTC), the days of the month before a pace warns or asks (`pace_min_days`,
    PACE_MIN_DAYS), the hours a spend connection may go without a good read before one notice (`no_reading_h`) and
    the days a budget may have no total before one ask (`unknown_days`), both off unless it says, and the day a spend
    connection that bills by day reads back to on its first read (`backfill_from`, BACKFILL_FROM: the month's first
    day unless it says)."""
    hour = doc.get("run_hour_utc")          # each key's shape and range: the schema
    out = {"run_hour_utc": RUN_HOUR_UTC if hour is None else hour}
    for key, default in (("pace_min_days", PACE_MIN_DAYS), ("no_reading_h", None), ("unknown_days", None)):
        v = doc.get(key)
        v = default if v is None else v
        out[key] = float(v) if v is not None else None
    back = doc.get("backfill_from", BACKFILL_FROM)
    out["backfill_from"] = _day(back, "prices.yml: backfill_from") if back is not None else None
    return out


def _day(v: Any, where: str) -> str:
    """A date in the file (YAML reads 2026-10-14 as a date) as YYYY-MM-DD."""
    text = v.isoformat() if hasattr(v, "isoformat") else str(v)
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise PolicyError(f"{where} is a date, such as 2026-10-14") from None


def _subscriptions(doc: dict) -> dict[str, dict]:
    """prices.yml `subscriptions:`: each seat's monthly `list` price and what is `billed` for it, in the file's
    currency, with what covers the difference (`covered_by`, such as credits) and its first day (`since`). `billed` is
    the list price unless the seat says, 0 when `covered_by` says and `billed` does not. Empty when there are none."""
    out = {}
    for name, spec in (doc.get("subscriptions") or {}).items():     # each key's shape: the schema
        where = f"prices.yml: subscriptions.{name}"
        covered = str(spec.get("covered_by") or "").strip()
        billed = spec["billed"] if spec.get("billed") is not None else (0 if covered else spec["list"])
        out[name] = {"list": float(spec["list"]), "billed": float(billed), "covered_by": covered or None,
                     "since": _day(spec["since"], f"{where}.since") if spec.get("since") is not None else None,
                     "provider": str(spec.get("provider") or "").strip() or None,
                     "plan": str(spec.get("plan") or "").strip() or None}
    return out


def _prices(text: str | None) -> tuple[str, dict, dict, dict, dict]:
    """(currency, model glob -> {input, output, cache_read, cache_write} per million tokens, budget -> caps,
    seat -> subscription, the spend reading's keys), checked."""
    if not text:
        return "", {}, {}, {}, _spend_rules({})
    try:
        doc = yaml_load(text) or {}
    except yaml.YAMLError as e:
        raise PolicyError(f"prices.yml: not valid YAML ({e})") from e
    if not isinstance(doc, dict):
        raise PolicyError("prices.yml: must be a mapping at the top")
    doc = upgraded("prices.yml", doc)
    for key in PRICE_TABLES:
        rows = doc.get(key)
        if rows is not None and not isinstance(rows, dict):
            checked("prices.yml", 0, key)       # refused in the schema's words for a table that is no mapping
        empty = [name for name, spec in (rows or {}).items() if spec is None]
        if empty:
            raise PolicyError(f"prices.yml: {key}.{empty[0]} has nothing after it")
    doc = checked("prices.yml", doc)
    out = {str(model): {kind: float(spec[kind]) for kind in PRICE_KINDS} for model, spec in doc["models"].items()}
    return str(doc["currency"]), out, _caps(doc), _subscriptions(doc), _spend_rules(doc)

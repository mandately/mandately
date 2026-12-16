# SPDX-License-Identifier: BUSL-1.1
"""Playbooks and kinds of work (STK-2760): how an item gets from its goal to done, and what kind of work it is.

A pack names its playbooks in `playbooks.yml`, optional like `prices.yml`: a team without one runs the default pack's.

    format: 1
    marks:                                      # the board metadata keys Mandately reads, each optional
      kind: kind                                # the kind of work
      playbook: playbook                        # the playbook
      serves: serves                            # a request's outcome item: its number in its project's list, or a
                                                # standing issue's key (core.intake's filing check, STK-3605)
      after: after                              # the issues an item waits on (core.checks: each owns the wait)
      waits_on: waiting_on                      # whom or what it waits on, as a first line's `Waits on:` says
      parked: parked                            # why it is parked
      until: start_date                         # the day it may start: it dates a park, or a wait on nothing else
      more_lands: more_lands                    # another change of the item lands later (core.closing)
      ship: {playbook: rollout}                 # what marks a ship: a key and the value, or values, it holds
      host: {}                                  # what marks a person's or the machine's item, which builds nothing
      zoom: zoom                                # a request's zoom (core.zoom), when its project has no zoom
      type: type                                # product or harness work (selection.yml `params.split`)
      released_at: released_at                  # when another system released it, and held it (the admission order)
      held_at: held_at
      release_pos: release_pos                  # its place in another system's release order
      signature: signature                      # a fault signature that tells alike issues apart (core.twins)
      severity: severity                        # a filed incident's severity
    kinds: [feature, defect, risk, debt]        # optional; when written, exactly the four
    checks:                                     # optional: the plan checks' table (core.checks), all 3 asks in it
      - {when: [not serves_outcome], then: ask_serves, why: every item serves the outcome}
      - {when: [not build_waits_on_building], then: ask_builds, why: building waits only on building}
      - {when: [not live_path], then: ask_live, why: every outcome item has a live path}
      - {when: [], then: none, why: nothing is asked where every check passes}
    default: change                             # optional: the playbook of an item that has none (STK-3179)
    playbooks:
      change:
        when: One piece of work in one lane.    # one line: when an item runs this playbook (required)
        standing: false                         # true: it starts without a release, as an incident does
        phases:                                 # in order (required)
          - name: plan                          # (required), unique in the playbook
            produces: [a brief, a dispatch]     # what the phase leaves behind (required)
            appetite: 3                         # agent runs the squad may spend on it, a whole number above 0
          - name: design
            produces: [the first render on the branch]
            exit: [ok, changes]                 # the words that end it
            who: {"*": owner}                   # who says them, by impact class; `*` for every other class
            optional: a surface people see      # the condition that turns it on; without it the phase always runs
          - name: merge
            produces: [the merged change]
            exit: [go]
            who: {"*": go, D: alone, E: alone}
    projects:                                   # optional: a project's stages (STK-3055)
      stages:                                   # in order: a path from the first to the last
        - name: new_development                 # (required), unique, one word in lower case letters
          exit: [live]                          # the words that move a project on to the next stage
          who: {"*": owner}                     # who says them, by impact class, as a phase's `who`
          turns_on: []                          # the optional phases it turns on in every piece of work under it
          stay: 21                              # optional: the days a project may stay before `who` is asked
        - name: business_as_usual
          exit: [retire]
          who: {"*": owner}
          turns_on: [check, epic.switch_on]
        - name: retire                          # the last stage: where a project ends, so it has no `exit`
    mix:                                        # optional
      intent: {feature: 60}                     # the owner's intent: a share of run cost per kind, in percent
    zoom:                                       # optional (core.zoom): the roll-up and the rework lines
      sensitive_d: 3                            # items on a sensitive path of a class with classes.yml
      #                                           `sensitive_reads_as`: their unit reads as that class
      rework:                                   # the share of a playbook's last `window` closed items with rework
        window: 20
        change: 0.28

An item that has no playbook runs `default`, wherever its playbook is read (`book_of`), for past and new work alike:
nothing is written on the board or the row, and a playbook that is set always wins, even one the pack does not name
(it reads as `not typed`). Without `default` an item with none stays without one.

The intent is what the owner means the mix of work to be, by kind, in percent of run cost (`intent`). The report shows
it beside the mix it measures (core.outcomes); it limits nothing. A kind it leaves out has no intent, and the shares
add up to 100 at most.

Who says a phase's exit words is `alone`, a right of people.yml (`owner`, `release`, `go`, `ship` or one the team
adds), or a role of the register (core.roles). A person's word (`release`, `go`, `ship`) is never a role's, as in the
register. A stage names an optional phase by its name, in every playbook that has it, or as `<playbook>.<phase>`.

A project's stages are the team's (STK-3055): `projects.stages`, a path in order. Each stage but the last names the
words that end it (`exit`) and whose words they are (`who`, by class: the project's class is its open requests'
highest, core.projects `class_of`), and every stage the optional phases it turns on (`turns_on`). A stage without
`exit` before the last is a project's dead end: `mand health` names a project in one. A stage before the last may say
how long a project may stay in it (`stay`, whole days): a project there longer, counted from its start or its last move,
brings in whoever its `who` names for the project's class with one ask (core.projects `stays`, STK-3108). A stage
without `stay` never asks. Without `projects`, the path is
the default pack's (`PATH`: new development, business as usual and retire), turning nothing on. A file written before
it names the optional phases per stage in a `stages` mapping of those three: it loads as `projects` with the default
pack's exits (`renamed`), and `mand upgrade --apply` rewrites it (cli.upgrade `playbook_rename`).

The playbook for an outcome that splits into several builds is `epic` (UI15, STK-3071), never `feature`: kind says what
the work is (feature, defect, risk, debt), the playbook how it runs (change, epic, measurement, incident, rollout). A
file that still names the playbook `feature` loads as `epic` (`renamed`: its `playbooks.feature`, a stage's
`feature.<phase>` and `zoom.rework.feature`), a board's `playbook: feature` reads as `epic` (`named`), and
`mand upgrade --apply` rewrites the file (cli.upgrade `playbook_rename`).

The four kinds of work are the core's own (the Flow Framework: feature, defect, risk, debt), and a pack cannot add or
remove one; nor can it remove one of the three checks every plan change runs (core.checks). Kind and playbook are apart: a small feature runs the change playbook and is still a feature.
The engine records both on a board row from its first event (`data.work_kind`, `data.playbook`), and a later change as a
transition of its own (`kinds.retyped`, `playbooks.changed`). A value outside the four is kept as written and read as
`not typed`; so is a row with none, and a playbook the pack does not name.

The three checks are the rows of `checks`, the plan checks' table (PLAN_CHECKS), read by core.selection `decide` on each
issue a check finds something on, with one fact per check (CHECKS): it holds when that check found nothing there. The
first row that holds decides which check asks there (core.checks `evaluate`): a row asks one check where it found
something (`when: [not <check>]`, `then: ask_...`, CHECK_ASKS), and the last, `when: []`, asks nothing. A pack orders the
rows and words their `why`, and keeps all of them: the file's check refuses a table that drops one, reads a check
another way, or asks nothing before its end (`_plan_checks`). A file written before the rows lists the three checks'
names instead, all three as before: it reads as the core's rows (PLAN_CHECKS), and stays as it is.

Without `zoom`, no unit counts its class D items on a sensitive path and no rework line asks: as before core.zoom.

A phase may hold `exit_check` rows (PHASE_TABLES, STK-3605): whether what it produces is on the record, and `again`
rows: whether work that ended it goes back to it; both read by core.selection `decide` with the facts core.phases
supplies (PHASE_FACTS); core.phases says what each verdict does. The
last row catches all, which the file's check says (`_rows`); the schema holds each row's facts, verdict and `why`. A
playbook's `done` lists the columns of a matrix every project starts from, its definition of done (core.phases
`columns`).

A project is a board project with a stage and its outcome list, written in the project's description, and
optionally a zoom (core.zoom): one class to read its items at, such as `C`, or phases, such as `plan` or `plan, build`:

    ## Outcomes
    stage: new development
    outcome:
    - Wexby Labs runs the watch on its own machine
    - The first week's report reads from the ledger alone
    zoom: plan

A block may also list the rows and columns of the matrix of a breakdown (STK-3605): `inventory:`, one line for each
row, naming the outcome item it serves and the file and heading it was copied from (`Entry`, `screen Overview, serves 1,
from ui.md#overview`); `done:`, the columns it adds to its playbook's, each `<word>: <done when>`; and `dropped:`, the
playbook's columns it leaves out, each `<word>: n/a, <why>`. A part an inventory line or a drop does not name stays
None, for the matrix check to name (core.phases `matrix_gaps`); a line listed twice is a mistake.

A block may name its milestones (UI25, STK-3822): `milestone:`, one line each, a named checkpoint in the outcome list,
the requests it groups by key and its done-when, `Partial refunds for staff: WX-12, WX-13; done when support uses it on
10 orders` (`MILESTONE`). A stage may offer some as templates (`projects.stages[].milestones`, each a `name` and a
`done_when`), which the Projects page offers when a person adds one; a milestone never moves the stage. One is reached
once every request it names is closed and one of them done (core.projects `milestones`).

The stage it names is where the project starts: after that it moves on a person's exit word (core.projects). The
block was headed `## Initiative` before STK-3055, and that heading still reads the same (`Block.old`, which `mand
ready` names). `block` reads it; a stage is any name in words, and whether the pack names it is core.health's to say.
Reading project descriptions off the board is a connection's (adapters/*): it sends the block on each issue event as
`outcomes_block` (`initiative_block` from a connection written before it), and core.checks keeps the list.
`block_text` writes a block that reads back the same, for a change given on the Projects page (core.projects,
STK-3106).
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, Iterable, Union

import yaml

from mandately.core import schema
from mandately.core.consent import NEXT_HEADING, unescape
from mandately.core.lines import and_list, or_list
from mandately.core.policy import ALONE, REVIEW, PolicyError, upgraded
from mandately.core.yamlio import yaml_load

FILE = "playbooks.yml"
KINDS = ("feature", "defect", "risk", "debt")          # the Flow Framework's four: the core's, never a pack's
EPIC = "epic"                                           # the playbook for an outcome that splits into several builds
RENAMED = {"feature": EPIC}                             # a playbook's old name -> its name now (UI15, STK-3071)
NOT_TYPED = "not typed"
STAGES = ("new_development", "business_as_usual", "retire")     # the default pack's stages, and an old `stages`'s
# The default pack's path (packs/default/playbooks.yml `projects`): what an old `stages` mapping loads as, by stage.
PATH = {"new_development": {"exit": ["live"], "who": {"*": "owner"}},
        "business_as_usual": {"exit": ["retire"], "who": {"*": "owner"}}, "retire": {}}
STAGE_KEYS = ("name", "exit", "who", "turns_on", "stay", "milestones")
MARKS = {"kind": "kind", "playbook": "playbook", "serves": "serves",  # the board metadata keys, unless the pack
         "due": "due",                                                   # names others, each on its own; `due`: a
#                                                                        due date when the board's own has none
         "type": "type",                    # product or harness work, for selection.yml `params.split` (kind_of)
         "released_at": "released_at",      # when another system released it, and held it: the admission order
         "held_at": "held_at",              # and the release state read them before the ledger's words
         "release_pos": "release_pos",      # its place in another system's release order (`order.admission`)
         "signature": "signature",          # a fault signature: two alike issues with different ones are two (core.twins)
         "severity": "severity"}            # a filed incident's severity, as Work > Incidents orders them
# core.checks reads the first four; `more_lands` is the mark that another change of the item lands later (core.closing),
# and `land_after` the day before which its change does not merge (core.gate); `after_kind` what of the issues its
# `after` names it waits for, `code` for their code live where it runs (a lifecycle.yml `waits` row reads it beside the
# `after_live` fact, core.waits; STK-4168), else their close; `public_pr` the outside pull request an item tries against
# main, whose change lands as a draft (core.lander) and never merges here (a lifecycle.yml `waits.merge` row, core.gate)
WAIT_MARKS = {"after": "after", "waits_on": "waiting_on", "parked": "parked", "until": "start_date",
              "more_lands": "more_lands", "land_after": "land_after", "after_kind": "after_kind",
              "public_pr": "public_pr"}
MATCH_MARKS = ("ship", "host")                          # each maps a metadata key to the values that mark one
ZOOM_MARK = "zoom"                                      # a request's zoom (core.zoom), unless the pack names another
CHECKS = ("serves_outcome", "live_path", "build_waits_on_building")     # core.checks: the core's, never a pack's
CHECK_ASKS = {"serves_outcome": "ask_serves", "live_path": "ask_live", "build_waits_on_building": "ask_builds"}
PASSES = "none"                                         # the plan checks' last row: nothing is asked
# The core's plan checks (`checks`, the default pack's rows): where two checks find something on one issue, check 1
# asks before check 3 and check 3 before check 2 (core.checks' module doc).
PLAN_CHECKS = ({"when": ["not serves_outcome"], "then": "ask_serves", "why": "every item serves the outcome"},
               {"when": ["not build_waits_on_building"], "then": "ask_builds",
                "why": "building waits only on building"},
               {"when": ["not live_path"], "then": "ask_live", "why": "every outcome item has a live path"},
               {"when": [], "then": PASSES, "why": "nothing is asked where every check passes"})
PERSON = ("release", "go", "ship")                      # a person's words: never a role's (core.roles PERSON)
ANY = "*"                                               # in `who`: every class it does not name
WORD = re.compile(r"^[a-z][a-z_]*$")
# A phase's own rows (STK-3605): `when / then / why` rows read by core.selection `decide`, as selection.yml's tables are,
# kept on the phase they belong to. `exit_check` says whether what the phase produces is on the record: `end` lets its
# exit word or its result end it, `wait` refuses the word and leaves the result unread (core.phases `exit_check`). The
# facts, each core.phases' to read (`facts`): `before_rule` the phase began before these rows first ran on this ledger;
# `filed` its filing lacks no part (core.intake `filing`); `matrix_named` its project's block names an inventory and the
# columns of its definition of done; `matrix_full` its matrix fills every cell of the rows its outcome item owns
# (`matrix_gaps`); `matrix_cells_full` the same, less an issue under it that no cell names, which core.checks asks
# about on that issue (STK-4159); `box_passed` a box check passed on a change of it or of an issue under it; `box_asked`
# it or an issue under it asks a box check that runs something (`shots`, or a part: core.minter `parts_of`); `items_shipped`
# it has no change of its own and its items each shipped, or need no ship (core.phases `items_shipped`); `watch_listed` a
# comment on it holds a `## Watch` block. `again` (on the phase work goes back to) says whether work that ended the phase is
# sent back to it (core.phases `again`): `again` reopens it, holds the work and asks the planner to re-shape it, `stay`
# leaves it. Its facts besides: `planned` its plan is filed; `body_changed` its description changed, its first line
# kept, after its plan and the phase's end; `matrix_moved` the rows or columns of its matrix changed since the phase ended.
PHASE_FACTS = ("before_rule", "filed", "matrix_named", "matrix_full", "matrix_cells_full", "box_passed", "box_asked",
               "items_shipped", "watch_listed", "planned", "body_changed", "matrix_moved")
PHASE_TABLES = {"exit_check": ("end", "wait"), "again": ("again", "stay")}      # a phase's rows -> their verdicts
# `ended_<phase>`: that phase of the issue's own playbook has ended, or does not count for it (an optional phase its
# project's stage does not turn on); `<phase>` is one before the phase whose rows read it, in the same playbook, as
# lifecycle.yml's `asks.reach` reads `needs_<right>` (core.asks): a held check holds the ship
ENDED = "ended_"
FACT = re.compile(r"^(?:not )?(?:" + "|".join(PHASE_FACTS) + r"|ended_[a-z][a-z_]*)$")     # a row's fact
Roles = Union[Iterable[str], Callable[[], Iterable[str]]]     # the register's role names, or what reads them


@dataclass(frozen=True)
class Phase:
    name: str
    produces: tuple[str, ...]
    appetite: int | None = None     # agent runs; None where the squad does not work it
    exit: tuple[str, ...] = ()      # the words that end it; () when the phase ends on its result
    who: dict[str, str] | None = None   # class -> who says the exit words, every class of classes.yml; None: no exit
    optional: str | None = None     # the condition that turns it on; None: it always runs
    exit_check: tuple = ()          # its `exit_check` rows (PHASE_TABLES), as the file holds them; (): it ends as before
    again: tuple = ()               # its `again` rows: what sends work that ended it back to it; (): nothing does


@dataclass(frozen=True)
class Playbook:
    name: str
    when: str
    phases: tuple[Phase, ...]
    standing: bool = False          # it starts without a release
    done: tuple[str, ...] = ()      # the columns of its matrix every project starts from: its definition of done

    def phase(self, name: str) -> Phase | None:
        return next((p for p in self.phases if p.name == name), None)


@dataclass(frozen=True)
class Stage:
    """One stage of a project's path (playbooks.yml `projects.stages`)."""
    name: str
    exit: tuple[str, ...] = ()      # the words that move a project on to the next stage; () for none
    who: dict[str, str] | None = None   # class -> who says them, every class of classes.yml; None: no exit
    turns_on: tuple[tuple[str, str], ...] = ()  # (playbook, phase) of each optional phase it turns on
    stay: int | None = None         # the whole days a project may stay before `who` is asked; None: never asked
    milestones: tuple[tuple[str, str], ...] = ()    # the milestones it offers a project: (name, done when)


@dataclass(frozen=True)
class Lines:
    """playbooks.yml `zoom` (core.zoom): when a unit's class D items count as C, and each playbook's rework line."""
    sensitive_d: int | None = None  # this many items merged on a sensitive path, of a class with classes.yml
    #                                 `sensitive_reads_as`, make their unit read as that class
    window: int | None = None       # a playbook's rework is read over its last `window` closed items
    rework: dict[str, float] = field(default_factory=dict)  # playbook -> the share of them with rework that asks


@dataclass(frozen=True)
class Playbooks:
    playbooks: dict[str, Playbook]
    projects: tuple[Stage, ...]             # a project's stages, in order (`projects.stages`)
    marks: dict[str, str]                   # each of MARKS -> the metadata key it is read from
    waits: dict[str, str] = field(default_factory=lambda: dict(WAIT_MARKS))  # a wait's marks -> their metadata keys
    ship: dict[str, tuple[str, ...]] = field(default_factory=dict)  # metadata key -> the values that mark a ship
    host: dict[str, tuple[str, ...]] = field(default_factory=dict)  # the same for a person's or the machine's item
    intent: dict[str, float] = field(default_factory=dict)  # `mix.intent`: kind -> the owner's share, in percent
    zoom_mark: str = ZOOM_MARK              # the board metadata key a request's zoom is read from (core.zoom)
    lines: Lines | None = None              # `zoom`: the roll-up's count and the rework lines; None without it
    default: str | None = None              # the playbook of an item that has none; None: it stays without one
    checks: tuple[dict, ...] = PLAN_CHECKS  # `checks`: the plan checks' rows (core.checks `evaluate`)

    def who(self, playbook: str, phase: str, klass: str) -> str | None:
        """Who says the exit words of `phase` in `playbook` for work of class `klass`: `alone`, a right or a role;
        None for a phase that ends on its result, or one the pack does not have."""
        pb = self.playbooks.get(playbook)
        ph = pb.phase(phase) if pb else None
        return (ph.who or {}).get(klass) if ph else None

    def on_by_default(self, stage: str, playbook: str) -> tuple[str, ...]:
        """The optional phases of `playbook` that `stage` turns on."""
        st = self.stage(stage)
        return tuple(ph for pb, ph in st.turns_on if pb == playbook) if st else ()

    def stage(self, name: str | None) -> Stage | None:
        """The stage of that name, or None for one the pack does not name."""
        return next((s for s in self.projects if s.name == name), None)

    def next_stage(self, name: str | None) -> Stage | None:
        """The stage after `name` on the path; None after the last, or for a stage the pack does not name."""
        i = next((i for i, s in enumerate(self.projects) if s.name == name), None)
        return self.projects[i + 1] if i is not None and i + 1 < len(self.projects) else None

    def stuck(self, name: str | None) -> str:
        """Why a project at stage `name` has no way out, in words a person reads; "" when it has one, or is at the
        end of its path."""
        st = self.stage(name)
        if st is None:
            return f"`{stage_name(name)}` is not one of your stages, which are " \
                   f"{and_list(stage_name(s.name) for s in self.projects)}"
        if not st.exit and self.next_stage(name) is not None:
            return f"`{stage_name(name)}` has no `exit`, so nothing moves it on"
        return ""


def stage_name(stage: str | None) -> str:
    """A stage as a person reads it: `business_as_usual` is "business as usual"."""
    return (stage or "").replace("_", " ")


def named(value: object) -> str:
    """A playbook's name as the board or an old row wrote it, under its name now: `feature` is `epic`; any other name as
    written, and "" for none."""
    v = str(value or "").strip()
    return RENAMED.get(v.lower(), v)


def book_of(value: object, playbooks: Playbooks | None) -> str:
    """The playbook an item runs, by its name now: the one it has (`named`), else the pack's `default`; "" for none."""
    return named(value) or (playbooks.default if playbooks and playbooks.default else "")


def _rename_keys(mapping: dict, at: str, where: str) -> dict:
    out = {}
    for k, v in mapping.items():
        new = RENAMED.get(k, k) if isinstance(k, str) else k
        if new in out or (new != k and new in mapping):
            raise PolicyError(f"{where}: {at}.{k} and {at}.{new} are both here. `{k}` is now called `{new}`: keep one")
        out[new] = v
    return out


def _stage_name(name: object) -> object:
    book, dot, phase = name.partition(".") if isinstance(name, str) else (None, "", "")
    return RENAMED[book] + dot + phase if book in RENAMED and dot else name


def old_stages(raw: object, where: str = FILE) -> dict:
    """An old `stages` mapping (each of STAGES -> the optional phases it turns on) as the `projects` it loads as: the
    default pack's path (`PATH`), each stage turning on what the mapping names. Raises PolicyError for a mapping that
    is not one."""
    raw = raw or {}
    if not isinstance(raw, dict):
        raise PolicyError(f"{where}: `stages` maps a stage ({', '.join(STAGES)}) to the optional phases it turns on. "
                          "It is called `projects` now: run `mand upgrade --apply` to write it so")
    for stage in raw:
        if stage not in STAGES:
            raise PolicyError(f"{where}: stages.{stage}: `{stage}` is not a stage. The stages are {and_list(STAGES)}")
    return {"stages": [{"name": s, **PATH[s], "turns_on": raw.get(s) or []} for s in STAGES]}


def renamed(doc: dict, where: str = FILE) -> dict:
    """`doc`, playbooks.yml as read, with a playbook still named `feature` named `epic`: the playbook, a stage's
    `feature.<phase>`, and the rework line of `zoom`; and an old `stages` mapping as `projects` (`old_stages`). Raises
    PolicyError when a file has both names of one thing."""
    out = dict(doc)
    if isinstance(doc.get("playbooks"), dict):
        out["playbooks"] = _rename_keys(doc["playbooks"], "playbooks", where)
    if "stages" in doc:
        if "projects" in doc:
            raise PolicyError(f"{where}: stages and projects are both here. `stages` is now part of `projects`: keep "
                              "`projects`, with each stage's `turns_on`")
        out["projects"] = old_stages(doc["stages"], where)
        del out["stages"]
    projects = out.get("projects")
    if isinstance(projects, dict) and isinstance(projects.get("stages"), list):
        out["projects"] = {**projects, "stages": [
            {**s, "turns_on": [_stage_name(n) for n in s["turns_on"]]}
            if isinstance(s, dict) and isinstance(s.get("turns_on"), list) else s for s in projects["stages"]]}
    zoom = doc.get("zoom")
    if isinstance(zoom, dict) and isinstance(zoom.get("rework"), dict):
        out["zoom"] = {**zoom, "rework": _rename_keys(zoom["rework"], "zoom.rework", where)}
    return out


def work_kind(value: object) -> str:
    """The kind of work a board mark says: one of KINDS, in any case, else `not typed`."""
    v = str(value or "").strip().lower()
    return v if v in KINDS else NOT_TYPED


def parse(text: str, classes: Iterable[str], rights: Iterable[str], roles: Roles,
          own: bool = True, where: str = FILE) -> Playbooks:
    """`playbooks.yml` from its text, checked. `classes` are classes.yml's keys, `rights` people.yml's rights, `roles`
    the register's role names, or what gives them (asked only when an exit names neither a right nor `alone`). `own`
    is false for the default pack's file standing in for a team's: a class it names that the team's classes.yml lacks
    is then left out, as no mistake of the team's. Raises PolicyError naming the file and the key."""
    try:
        doc = yaml_load(text) or {}
    except yaml.YAMLError as e:
        raise PolicyError(f"{where}: not valid YAML ({e})") from e
    if not isinstance(doc, dict):
        raise PolicyError(f"{where}: must be a mapping at the top")
    doc = renamed(upgraded(where, doc), where)
    _yaml_words(doc, where)
    try:
        doc = schema.read(FILE, doc)
    except schema.Invalid as e:
        raise PolicyError(where + str(e)[len(FILE):]) from None
    marks, waits, match, zoom_mark = _marks(doc.get("marks"), where)
    _all_or_none(doc, where)
    checks = _plan_checks(doc.get("checks"), where)
    books = keyed_table(doc["playbooks"], "`playbooks` maps each playbook's name to its `when` and `phases`", where)
    who = _Who(list(classes), {ALONE, *rights}, roles, own)
    playbooks = {str(n): _playbook(str(n), spec, f"{where}: playbooks.{n}", who) for n, spec in books.items()}
    projects = _projects(doc.get("projects"), playbooks, where, who)
    default = named(doc.get("default")) if doc.get("default") is not None else None
    if default is not None and default not in playbooks:
        raise PolicyError(f"{where}: default: `{default}` is not one of your playbooks ({', '.join(playbooks)})")
    return Playbooks(playbooks=playbooks, projects=projects, marks=marks, waits=waits, ship=match["ship"],
                     host=match["host"], intent=_intent(doc.get("mix"), where), zoom_mark=zoom_mark,
                     lines=_lines(doc.get("zoom"), playbooks, where), default=default, checks=checks)


def keyed_table(raw: object, says: str, where: str) -> dict:
    """A table the file keeps as a mapping, one row per key. The schema reads a list there as the page's rows; the
    engine reads the file's mapping, each row filled (a row left empty that is a mapping reaches here as `{}`)."""
    if raw is not None and (not isinstance(raw, dict) or any(v is None for v in raw.values())):
        raise PolicyError(f"{where}: {says}")
    return raw or {}


def _all_or_none(doc: dict, where: str) -> None:
    """`kinds`, when written, names each of the core's (the schema holds every entry to them): a pack never removes
    one."""
    missing = [k for k in KINDS if doc.get("kinds") is not None and k not in doc["kinds"]]
    if missing:
        raise PolicyError(f"{where}: kinds: `{missing[0]}` is missing. A pack names all 4 kinds of work or none: "
                          f"{and_list(KINDS)}")


def _plan_checks(raw: list | None, where: str) -> tuple[dict, ...]:
    """`checks`, the plan checks' rows, read in place: the core's (PLAN_CHECKS) when the file has none, or names the
    three checks as before the rows. The schema holds each row's fact, verdict and `why`; what it cannot say is that the
    rows are the core's in an order of the pack's: each check asked once, where it found something, and the last row
    catching all and asking nothing. A pack never removes a check."""
    if raw is None or all(isinstance(r, str) for r in raw):
        missing = [k for k in CHECKS if raw is not None and k not in raw]
        if missing:
            raise PolicyError(f"{where}: checks: `{missing[0]}` is missing. Every plan change runs all 3 checks, and a "
                              f"pack names all 3 or none: {and_list(CHECKS)}")
        return PLAN_CHECKS
    rows = tuple({"when": list(r.get("when") or []), "then": r["then"], "why": r["why"]} for r in raw
                 if isinstance(r, dict))
    got, core = ([(r["when"], r["then"]) for r in t] for t in (rows, PLAN_CHECKS))
    if len(rows) != len(raw) or got[-1] != core[-1] or sorted(got[:-1]) != sorted(core[:-1]):
        raise PolicyError(f"{where}: checks: each of the 3 checks has one row, in the order you choose, such as "
                          "`{when: [not live_path], then: ask_live}`. The last row catches all and asks nothing: "
                          "`{when: [], then: none}`")
    return rows


def _yaml_words(doc: dict, where: str) -> None:
    """YAML 1.1 reads a bare `on`, `off`, `yes` or `no` as true or false. Where a word is meant (an exit word, a stage's
    key), say so before the schema's check, which would read it only as a value of the wrong type."""
    books = doc.get("playbooks")
    for name, book in books.items() if isinstance(books, dict) else ():
        phases = book.get("phases") if isinstance(book, dict) else None
        for i, ph in enumerate(phases if isinstance(phases, list) else ()):
            _exit_words(ph, f"{where}: playbooks.{name}.phases[{i}]")
    projects = doc.get("projects")
    stages = projects.get("stages") if isinstance(projects, dict) else None
    for i, st in enumerate(stages if isinstance(stages, list) else ()):
        at = f"{where}: projects.stages[{i}]"
        if isinstance(st, dict) and any(k is True for k in st):
            raise PolicyError(f"{at}: `True` is not a key here ({', '.join(STAGE_KEYS)}). `on` reads as true in YAML: "
                              "the key is `turns_on`")
        _exit_words(st, at)


def _exit_words(spec: object, at: str) -> None:
    words = spec.get("exit") if isinstance(spec, dict) else None
    if isinstance(words, list) and any(isinstance(w, bool) for w in words):
        raise PolicyError(f"{at}.exit: a word reads as true or false, as `on`, `off`, `yes` and `no` do in YAML. "
                          "Put it in quotes, such as \"on\"")


def _intent(raw: object, where: str) -> dict[str, float]:
    """`mix.intent`: {kind: percent}, the owner's intent for the mix of work by run cost; {} without one."""
    out = {str(k): float(v) for k, v in keyed_table((raw or {}).get("intent"), "mix.intent maps a kind of work to a share "
                                                 "in percent, such as {feature: 60}", where).items()}
    if sum(out.values()) > 100:
        raise PolicyError(f"{where}: mix.intent adds up to {sum(out.values()):g}%. The shares add up to 100 at most")
    return out


def _lines(raw: object, playbooks: dict[str, Playbook], where: str) -> Lines | None:
    """`zoom`: `sensitive_d`, and `rework`, a `window` and a share for each playbook it names."""
    if raw is None:
        return None
    n, rework = raw.get("sensitive_d"), raw.get("rework")
    if rework is None:
        return Lines(sensitive_d=n)
    shares = {}
    for name, share in rework.items():
        if name == "window" or share is None:
            continue
        if name not in playbooks:
            raise PolicyError(f"{where}: zoom.rework.{name}: `{name}` is not one of your playbooks "
                              f"({', '.join(playbooks)})")
        shares[str(name)] = float(share)
    return Lines(sensitive_d=n, window=rework["window"], rework=shares)


def _marks(raw: object, where: str) -> tuple[dict[str, str], dict[str, str], dict[str, dict[str, tuple[str, ...]]],
                                            str]:
    """(the kind and playbook marks, the wait marks, the ship and host matches, the zoom mark), each a pack's or the
    default."""
    raw = raw or {}
    out = {**MARKS, **WAIT_MARKS, "zoom": ZOOM_MARK}
    out.update({str(k): v.strip() for k, v in raw.items() if k not in MATCH_MARKS and v is not None})
    match = {"ship": {out["playbook"]: ("rollout",)}, "host": {}}
    for k in MATCH_MARKS:                       # its shape is the schema's: {key: value or [values]}
        if k in raw:
            match[k] = {str(f).strip(): tuple(str(x).strip() for x in (v if isinstance(v, list) else [v]))
                        for f, v in (raw[k] or {}).items()}
    return ({k: out[k] for k in MARKS}, {k: out[k] for k in WAIT_MARKS}, match, out["zoom"])


def _playbook(name: str, spec: dict, where: str, who: _Who) -> Playbook:
    phases, seen = [], set()
    for i, ph in enumerate(spec["phases"]):
        p = _phase(ph, f"{where}.phases[{i}]", who)
        if p.name in seen:
            raise PolicyError(f"{where}.phases[{i}].name: `{p.name}` is already a phase here. Give each phase its own "
                              "name")
        seen.add(p.name)
        phases.append(p)
    _ended(phases, name, where)
    return Playbook(name=name, when=spec["when"].strip(), phases=tuple(phases), standing=bool(spec.get("standing")),
                    done=tuple(dict.fromkeys(str(c) for c in spec.get("done") or ())))


def _ended(phases: list[Phase], book: str, where: str) -> None:
    """Each `ended_<phase>` a phase's rows read names a phase before it in the same playbook (ENDED)."""
    for i, p in enumerate(phases):
        earlier = [q.name for q in phases[:i]]
        for table in PHASE_TABLES:
            for j, row in enumerate(getattr(p, table)):
                for t in row.get("when") or ():
                    name = t.removeprefix("not ").strip()
                    if name.startswith(ENDED) and name[len(ENDED):] not in earlier:
                        raise PolicyError(
                            f"{where}.phases[{i}].{table}[{j}]: `{name}` names no phase before `{p.name}` in the "
                            f"playbook `{book}`" + (f"; name one of {and_list(earlier)}" if earlier else
                                                    ", which is its first"))


def _words(raw: object) -> list[str]:
    """One word or a list of them, as a list."""
    return [raw] if isinstance(raw, str) else list(raw or [])


def _exit(spec: dict, at: str, what: str) -> list[str]:
    """A phase's or a stage's exit words, with its `who` there exactly when it has words."""
    words = _words(spec.get("exit"))
    if words and spec.get("who") is None:
        raise PolicyError(f"{at}.who: no one says {or_list(words)}. Name who does, by class, such as {{\"*\": owner}}")
    if not words and spec.get("who") is not None:
        raise PolicyError(f"{at}.who names who says the {what}'s exit words, and it has no `exit`")
    return words


def _phase(spec: dict, at: str, who: _Who) -> Phase:
    exit_ = _exit(spec, at, "phase")
    optional = spec.get("optional")
    return Phase(name=spec["name"], produces=tuple(x.strip() for x in _words(spec["produces"])),
                 appetite=spec.get("appetite"), exit=tuple(dict.fromkeys(exit_)),
                 who=who.check(spec["who"], exit_, f"{at}.who") if exit_ else None,
                 optional=optional.strip() if optional else None,
                 exit_check=_rows(spec.get("exit_check"), f"{at}.exit_check"),
                 again=_rows(spec.get("again"), f"{at}.again"))


def _rows(raw, at: str) -> tuple:
    """A phase's rows (PHASE_TABLES), read in place: the schema holds each row's facts, verdict and `why`; what it
    cannot say is that the last row catches all, as core.selection `problems` says of a selection.yml table."""
    rows = tuple(raw or ())
    if rows and rows[-1].get("when"):
        raise PolicyError(f"{at}: the last row catches all (`when: []`), so the phase always has a verdict")
    return rows


class _Who:
    """Checks a phase's `who` against the classes, the rights and the register, read once and only when needed."""

    def __init__(self, classes: list[str], rights: set[str], roles: Roles, own: bool):
        self.classes, self.rights, self.roles, self.own = classes, rights, roles, own
        self.register: dict[str, str] | None = None

    def role(self, name: str) -> str | None:
        if self.register is None:
            r = self.roles
            names = r() if callable(r) else r
            self.register = {n.lower(): n for n in names}
        return self.register.get(name.lower())

    def check(self, spec: object, words: list[str], at: str) -> dict[str, str]:
        """{class: who} for every class, from a phase's `who`: one name for every class, or a class (or `*`, every
        other class) mapped to one."""
        if isinstance(spec, str):
            spec = {ANY: spec}
        if not isinstance(spec, dict):
            raise PolicyError(f"{at} maps an impact class, or `*` for every other, to who says the exit words")
        by: dict[str, str] = {}
        for klass, who in spec.items():
            klass = str(klass)
            if klass != ANY and klass not in self.classes:
                if self.own:
                    raise PolicyError(f"{at}.{klass}: `{klass}` is not one of the classes in classes.yml "
                                      f"({', '.join(self.classes)})")
                continue
            if who is None:
                raise PolicyError(f"{at}.{klass}: `alone`, a right in people.yml or a role of the register")
            who = who.strip()
            if who == REVIEW:
                raise PolicyError(f"{at}.{klass}: `review` is the Reviewer's pass in classes.yml. Name the "
                                  "Reviewer's role instead")
            if who not in self.rights:
                role = self.role(who)
                if role is None:
                    raise PolicyError(f"{at}.{klass}: `{who}` names nothing: it is neither `alone`, a right in "
                                      "people.yml nor a role of the register")
                person = next((w for w in words if w in PERSON), None)
                if person:
                    raise PolicyError(f"{at}.{klass}: `{person}` is a person's word, and {role} is a role. An "
                                      "agent's word, or Mandately's, never counts as a person's: name a right in "
                                      "people.yml")
                who = role
            by[klass] = who
        rest = [c for c in self.classes if c not in by]
        if rest and ANY not in by:
            raise PolicyError(f"{at}: class {rest[0]} has no one to say it. Name it, or give `*` for every other "
                              "class")
        return {c: by.get(c, by.get(ANY, "")) for c in self.classes}


def _projects(raw: object, playbooks: dict[str, Playbook], where: str, who: _Who) -> tuple[Stage, ...]:
    """`projects`: its `stages` in order, each with its exit words, who says them and what it turns on. Without it, the
    default pack's path (`PATH`) turning nothing on."""
    stages = raw["stages"] if raw is not None else [{"name": s, **PATH[s]} for s in STAGES]
    out, seen = [], set()
    for i, spec in enumerate(stages):
        st = _stage(spec, f"{where}: projects.stages[{i}]", playbooks, who, last=i == len(stages) - 1)
        if st.name in seen:
            raise PolicyError(f"{where}: projects.stages[{i}].name: `{st.name}` is already a stage here. Give each "
                              "stage its own name")
        seen.add(st.name)
        out.append(st)
    return tuple(out)


def _stage(spec: dict, at: str, playbooks: dict[str, Playbook], who: _Who, last: bool) -> Stage:
    name, stay = spec["name"], spec.get("stay")
    if spec.get("exit") and last:
        raise PolicyError(f"{at}.exit: `{name}` is the last stage, where a project ends, so nothing follows it. Take "
                          "out its `exit`, or add the stage it moves on to")
    exit_ = _exit(spec, at, "stage")
    if stay is not None and last:
        raise PolicyError(f"{at}.stay: `{name}` is the last stage, where a project ends, so nobody is asked to move it "
                          "on. Take out its `stay`")
    on = []
    for n in spec.get("turns_on") or []:
        book, _, phase = n.rpartition(".")
        found = [(pb.name, ph.name) for pb in playbooks.values() if not book or pb.name == book
                 for ph in pb.phases if ph.name == phase]
        if not found:
            raise PolicyError(f"{at}.turns_on: `{n}` names no phase of your playbooks")
        fixed = [f"{pb}.{ph}" for pb, ph in found if playbooks[pb].phase(ph).optional is None]
        if fixed:
            what = f"`{n}` always runs" if book else f"`{n}` names {fixed[0]}, which always runs"
            raise PolicyError(f"{at}.turns_on: {what}. A stage turns on optional phases only")
        on += found
    return Stage(name=name, exit=tuple(dict.fromkeys(exit_)),
                 who=who.check(spec["who"], exit_, f"{at}.who") if exit_ else None, turns_on=tuple(dict.fromkeys(on)),
                 stay=stay, milestones=tuple((m["name"], m["done_when"]) for m in spec.get("milestones") or ()))


# --- recording ------------------------------------------------------------------------------------------------------

def marked(metadata: dict | None, playbooks: Playbooks | None) -> tuple[str | None, str | None]:
    """The kind of work and the playbook a board unit's metadata marks, as written (a kind of the four in lower case);
    None for a mark it does not hold."""
    marks = playbooks.marks if playbooks else MARKS
    md = metadata or {}
    kind = str(md.get(marks["kind"]) or "").strip() or None
    book = named(md.get(marks["playbook"])) or None
    if kind and kind.lower() in KINDS:
        kind = kind.lower()
    return kind, book


# --- the read -------------------------------------------------------------------------------------------------------

def mix(ledger, playbooks: Playbooks | None = None) -> dict[str, dict[str, int]]:
    """The ledger's request and build rows counted by kind of work and by playbook: {"kind": {...}, "playbook":
    {...}}. A row without a kind, or with one outside the four, counts as `not typed`; so does a playbook the pack does
    not name (any playbook, without `playbooks`). The report's lines are its caller's (STK-2764)."""
    kinds, books = Counter(), Counter()
    for kind in ("request", "build"):
        for row in ledger.rows(kind=kind):
            kinds[work_kind(row.data.get("work_kind"))] += 1
            book = book_of(row.data.get("playbook"), playbooks)
            books[book if book and (playbooks is None or book in playbooks.playbooks) else NOT_TYPED] += 1
    return {"kind": dict(sorted(kinds.items())), "playbook": dict(sorted(books.items()))}


# --- a project's block -----------------------------------------------------------------------------------------------

HEADING = re.compile(r"^\s{0,3}#{2,3}\s*\**\s*(?:outcomes|initiative)\b.*$", re.I)
OLD_HEADING = re.compile(r"^\s{0,3}#{2,3}\s*\**\s*initiative\b", re.I)     # the heading before STK-3055
LINE = re.compile(r"^\s*\**\s*(?P<key>[A-Za-z][\w -]*?)\s*\**\s*:\s*(?P<value>.*?)\s*$")
ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?P<item>.+?)\s*$")
BLOCK_KEYS = ("stage", "outcome", "zoom", "inventory", "done", "dropped", "milestone")
LISTS = ("outcome", "inventory", "done", "dropped", "milestone")    # the block's keys that list one entry a line under
CLASS = re.compile(r"^[A-Za-z]$")                       # a zoom's class: one letter, as classes.yml names it
# An inventory line (STK-3605): what it names, the outcome item it serves and the file and heading it was copied from,
# `screen Overview, serves 1, from 11_ui_gaps.md#overview`, so a script beside the project can read the source again
ENTRY = re.compile(r"^(?P<name>.+?)(?:,\s*serves\s+(?P<serves>[1-9][0-9]*))?(?:,\s*from\s+(?P<source>\S+))?\s*$")
SOURCE = re.compile(r"^[^\s#]+#[^\s#]+$")              # `<file>#<heading>`
COLUMN = re.compile(r"^(?P<id>[a-z][a-z_]*)\s*:\s*(?P<text>\S.*?)\s*$")     # a column of the definition of done
DROP = re.compile(r"^(?P<id>[a-z][a-z_]*)\s*(?::\s*n/a\s*(?:,\s*(?P<reason>\S.*?))?)?\s*$", re.I)   # `watch: n/a, why`
# A milestone (UI25): `<name>: <key>, <key>; done when <test>`, its keys left out while no request carries it yet
MILESTONE = re.compile(r"^(?P<name>[^:;]*?[^:;\s])\s*(?::\s*(?P<keys>[a-z][a-z0-9]*-[0-9]+(?:\s*,\s*[a-z][a-z0-9]*-[0-9]+)*)?)?"
                       r"\s*;\s*done when\s+(?P<when>\S.*?)\s*$", re.I)


class BlockError(ValueError):
    """A project's `## Outcomes` block is wrong; the message names the key."""


@dataclass(frozen=True)
class Entry:
    """One row of a project's inventory (its block's `inventory:`, STK-3605): what it names, the outcome item it serves
    by its number in the list, and the `<file>#<heading>` it was copied from; None for a part the line does not name,
    which the matrix check names (core.phases `matrix_gaps`)."""
    name: str
    serves: int | None = None
    source: str | None = None

    def text(self) -> str:
        return self.name + (f", serves {self.serves}" if self.serves else "") + \
            (f", from {self.source}" if self.source else "")


@dataclass(frozen=True)
class Block:
    stage: str                      # the stage it starts at, as a stage's name (`business_as_usual`)
    outcomes: tuple[str, ...]       # what must be true at its end, in the order written
    zoom: tuple[str, ...] = ()      # its zoom (core.zoom): one class, or phases; () for none
    old: bool = False               # headed `## Initiative`, as before STK-3055: it reads the same
    inventory: tuple[Entry, ...] = ()   # the rows of its matrix, as copied from what the project names (STK-3605)
    done: tuple[tuple[str, str], ...] = ()  # the columns it adds to its playbook's `done`: (id, done when)
    dropped: tuple[tuple[str, str | None], ...] = ()    # the playbook's columns it leaves out: (id, why; None: no why)
    milestones: tuple[tuple[str, tuple[str, ...], str], ...] = ()  # its named checkpoints, in the order written:
    #                                       (name, the keys of its requests, done when), UI25


def zoom_of(text: object) -> tuple[str, ...]:
    """A zoom as a person writes it: one class (`C`), or one or more phases (`plan`, `plan, build`); () for none.
    Raises ValueError for anything else."""
    words = [w for w in re.split(r"[\s,]+", str(text or "").strip().strip("`")) if w]
    if not words:
        return ()
    if len(words) == 1 and CLASS.match(words[0]):
        return (words[0].upper(),)
    if any(CLASS.match(w) or not WORD.match(w.lower()) for w in words):
        raise ValueError("a zoom is one class, such as C, or phases, such as plan or plan, build")
    return tuple(dict.fromkeys(w.lower() for w in words))


def stage_of(text: str) -> str | None:
    """A stage as a person writes it (`new development`, `Business as usual`, `retire`) as a stage's name, or None for
    words that make none. Whether the pack names it is the caller's to check."""
    s = re.sub(r"[\s-]+", "_", text.strip().strip("`").lower())
    return s if WORD.match(s) else None


def block(description: str | None, where: str = "the project") -> Block | None:
    """The `## Outcomes` block of a board project's description (or its older `## Initiative`), or None when it has
    none. Raises BlockError naming the key at fault."""
    lines = unescape(description).splitlines()
    start = next((i for i, line in enumerate(lines) if HEADING.match(line)), None)
    if start is None:
        return None
    old = bool(OLD_HEADING.match(lines[start]))
    at = f"{where}: {'## Initiative' if old else '## Outcomes'}"
    stage, outcomes, zoom, key = None, [], None, None
    lists: dict[str, list] = {"outcome": outcomes, "inventory": [], "done": [], "dropped": [], "milestone": []}
    for line in lines[start + 1:]:
        if NEXT_HEADING.match(line):
            break
        if not line.strip():
            continue
        item = ITEM.match(line)
        if item and key in LISTS:
            lists[key].append(_listed(key, item["item"], at))
            continue
        m = LINE.match(line)
        if not m:
            raise BlockError(f"{at}: `{line.strip()}` is neither `stage:`, `outcome:`, `zoom:`, `inventory:`, "
                             "`done:`, `milestone:` nor an entry under one")
        key = m["key"].strip().lower()
        if key not in BLOCK_KEYS:
            raise BlockError(f"{at}: `{key}` is not a key here ({', '.join(BLOCK_KEYS)})")
        if key == "stage":
            if stage is not None:
                raise BlockError(f"{at}: `stage` is written twice. Keep one")
            stage = stage_of(m["value"])
            if stage is None:
                raise BlockError(f"{at}: stage `{m['value']}` is not a stage's name. Write it in words, such as new "
                                 "development")
        elif key == "zoom":
            if zoom is not None:
                raise BlockError(f"{at}: `zoom` is written twice. Keep one")
            try:
                zoom = zoom_of(m["value"])
            except ValueError:
                raise BlockError(f"{at}: zoom `{m['value']}` is neither a class nor phases. Write one class, such as "
                                 "C, or phases, such as plan or plan, build") from None
        elif m["value"]:
            lists[key].append(_listed(key, m["value"], at))
    if stage is None:
        raise BlockError(f"{at}: `stage` is missing. Write the stage it starts at, such as new development")
    if not outcomes:
        raise BlockError(f"{at}: `outcome` is missing. List what must be true at its end, one item a line")
    for name, got in (("inventory", [e.name for e in lists["inventory"]]), ("done", [c[0] for c in lists["done"]]),
                      ("dropped", [c[0] for c in lists["dropped"]]), ("milestone", [m[0] for m in lists["milestone"]])):
        twice = next((x for i, x in enumerate(got) if x in got[:i]), None)
        if twice is not None:
            raise BlockError(f"{at}: `{twice}` is listed twice under `{name}`. Keep one")
    return Block(stage=stage, outcomes=tuple(outcomes), zoom=zoom or (), old=old, inventory=tuple(lists["inventory"]),
                 done=tuple(lists["done"]), dropped=tuple(lists["dropped"]), milestones=tuple(lists["milestone"]))


def _listed(key: str, text: str, at: str):
    """One entry of a list the block keeps: an outcome as written, an inventory row (`Entry`: a part it does not name
    stays None, for the matrix check to name), a column it adds to its playbook's definition of done, `<word>: <done
    when>`, or one of the playbook's it drops, `<word>: n/a, <why>` (a drop without its why keeps None there, for the
    matrix check to name)."""
    if key == "dropped":
        m = DROP.match(text)
        if not m:
            raise BlockError(f"{at}: dropped `{text}` is not a column left out. Write each as one word, then `: n/a,` "
                             "and why, such as `watch: n/a, nothing runs after it ships`")
        return m["id"].lower(), m["reason"]
    if key == "milestone" and (m := MILESTONE.match(text)):
        return m["name"], tuple(dict.fromkeys(k.strip().upper() for k in (m["keys"] or "").split(",") if k.strip())), m["when"]
    if key == "milestone":
        raise BlockError(f"{at}: milestone `{text}` is not a milestone. Write its name, a colon, the requests it "
                             "groups by key and when it is done, such as `Refunds for staff: WX-12, WX-13; done when "
                             "support uses it on 10 orders`")
    if key == "inventory":
        m = ENTRY.match(text)
        source = m["source"] if m["source"] and SOURCE.match(m["source"]) else None
        return Entry(m["name"].strip(), int(m["serves"]) if m["serves"] else None, source)
    if key == "done":
        m = COLUMN.match(text)
        if not m:
            raise BlockError(f"{at}: done `{text}` is not a column. Write each as one word, a colon and when it is "
                             "done, such as `docs: its docs page`")
        return m["id"], m["text"]
    return text


def block_text(found: Block) -> str:
    """The `## Outcomes` block that `block` reads back as `found`: what the watch writes on the board for a change given
    on the Projects page (core.projects)."""
    lines = ["## Outcomes", f"stage: {stage_name(found.stage)}", "outcome:", *(f"- {o}" for o in found.outcomes)]
    lines += ["inventory:", *(f"- {e.text()}" for e in found.inventory)] if found.inventory else []
    lines += ["done:", *(f"- {k}: {v}" for k, v in found.done)] if found.done else []
    lines += ["dropped:", *(f"- {k}: n/a" + (f", {why}" if why else "") for k, why in found.dropped)] \
        if found.dropped else []
    lines += ["milestone:", *(f"- {n}" + (f": {', '.join(keys)}" if keys else "") + f"; done when {when}"
                              for n, keys, when in found.milestones)] if found.milestones else []
    return "\n".join(lines + ([f"zoom: {', '.join(found.zoom)}"] if found.zoom else []))

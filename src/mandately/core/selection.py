# SPDX-License-Identifier: BUSL-1.1
"""Selection rows: who is admitted, who is auto-released and who rides a train, as the team's control plane decides
them, in its own row shape (the control plane's `policy/selection.yml`, cleanup C6, STK-2894). Optional: a team
without `.mandately/selection.yml` gets none of this, and Mandately behaves as before.

A table is a list of rows, first match wins:

    auto_candidate:
      - {when: ["not backlog"], then: skip, why: "B6: not in backlog"}
      - {when: [metadata.host_session is true, rule_impact], then: candidate, why: "B5: ..."}
      - {when: [], then: skip, why: "the rest"}

`when` names facts of the table (TABLES), or in a table that reads one issue terms over its metadata (OPERATOR), each
optionally `not <fact>`; `then` is one of its verdicts; the last row catches all; `order` names each ordered list's
sort keys. A file of rules format 1 named a fact for each of one team's metadata words: it reads as these terms
(core.old_rules). The facts and verdicts are the control plane's, by the same
names, so the pack's file is its file: the watch compares the same rules. `params` (Mandately's only key the control
plane's file has not) holds the values its facts read there from other files (`auto_release`, `standing`, the
delegation's `autorelease`), each naming its source.

What the watch compares. The control plane says what it decided on the board; for each, the watch evaluates the same
table over what the ledger knows and records whether they agree (core.engine `decide`: rule `selection.<table>.agree`,
`.disagree` or `.not_compared`, the deciding row's `why` in the reason, and the watch's `agrees` True, False or None):

    `PROPOSAL (auto-release): STK-N by rule `impact D`` on an issue   auto_candidate (its lane) and auto_rule
    `Admitted: class X, ...` on an issue                              admission and class
    `ASK (release): STK-N is filed with a recommended class of expedite`   expedite_ask

Only the control plane's own comments are judged: posted by an id `params.control_plane` names, the shape on the first
line (a person's comment, or a line quoted further down, is never one; without `control_plane` nothing is compared).

Facts only the control plane has (trains, its Ops agent, research projects, the guard's slot bookkeeping and pass state) are
CONTROL_PLANE_ONLY, outside what the core computes: each reads NOT_COMPARED, and a row that needs one to decide makes the
comparison "not compared" (three-valued: a row already false on another fact does not need it). A fact the watch cannot
see reads NOT_COMPARED too: an issue it holds no row for, an issue or ancestor an `unasked` rule may release whose
filer neither the judged event nor its row (`creator`) names, its impact when neither metadata nor the first line it saw
names one.
Judging the control plane's own action, the pass-level facts that action implies (GIVEN: the squad had room when it
proposed squad work; an admitted issue was waiting for admission and not running) are taken as the action says, and
named in the reason.

Released, as the control plane reads it (release_guard release_of): the nearest own stamp in the issue's lineage
(the `released_at` and `held_at` marks, playbooks.yml `marks`, the later wins), or an `unasked` rule (`params.unasked`, pickup.yml's) that
matches it, or a train. The metadata is the board's now, so a stamp after the comment judged says nothing of the time
before it; then, as when no stamp is there yet, the ledger's last `release` or `hold` word on that issue decides, a
word that lifted a `hold` counting as a `release` (`worded`, the control plane's `unhold`, STK-4171). A
`reviewed: agree` from the Reviewer counts as that word, as the guard's review_of reads it: the first review after a
proposal, within `params.review_timeout_min` (60), in a comment not edited since (the delegated release, pack README
item 2); its `reviewed: object` releases nothing. Mandately's own release on that agree (core.delegation) counts the
same.

What the watch executes (STK-2986). The live watch admits work by the same rows: core.dispatch gives a planned request's
items to agents only once `admissions` admitted the request, and an admitted request holds its admission slot until it
closes, or until the same `admission` rows, read as holding it (HOLDING), say `freed` (A6, STK-3003): its lineage waits
on no agent (`lineage_wait`, the `lineage_waits` fact the comparison reads too: its own changes too, once no item is
open, where `params.waits_on_no_agent.changes` names their merge check's reason, `change_wait`); it takes a slot back
through `admissions` once they say `slot` again and it has work an agent can take now (core.dispatch `_agents_work`).
Per request, in the `order.admission` order: the `admission` table with `candidate` beneath it, read with the same
facts as the comparison of an `Admitted:` comment (one evaluator, two callers), then `class`, then `admit`. Its pass
gives what its own point of admission says (LIVE): the comparison's GIVEN, and not past admission, as a request is
admitted when its first item is to be given, whatever state its own row is in. The `admit` facts the core computes from
the optional `params` below and the slots dispatch counts: `window_open`, `wip_full`, `expedite_full`, `share_full`,
`expedite` and `holds_slot`. The pass gives its mode (`mode_stop` while the control issue's `hold` stands, else
`mode_run`; the core has no seat limit, so `mode_limit` is false) and `lower_blocked`. Judging the control plane, those
pass facts are the control plane's and stay CONTROL_PLANE_ONLY, so `admit` is not compared. A live verdict is never three-valued:
NOT_COMPARED admits nothing, and the request is held with the facts it could not read (`mand health` names it). Without
the `params` keys nothing caps: windows always open, no WIP, no split; `expedite_limit` is 1, the control plane's
default.

The live release by delegation (STK-3000). With `params.delegated_release: true`, work of a class that starts alone
waits for a release instead (core.intake's route `review`), and the watch releases it as the control plane's guard does
(core.delegation): `auto_pass`, then one proposal of a request `auto_candidate` and `auto_rule` make a candidate,
read by `auto_candidate()` below, the evaluator the comparison of a `PROPOSAL` comment calls too (one evaluator, two
callers). The proposal is recorded under PROPOSED (`PROPOSED_HERE`), so the Reviewer's answer is read by `_review`, as
the comparison reads it; `agree` releases it (`RELEASED`), and an objection or no answer in time asks a person
(`ASKED`). A counted `reviewed: agree` and that release count as a release wherever the core asks whether work was
released (core.engine `started`). Without the switch, a class that starts alone starts alone.

The live expedite ask (STK-3042 B45). The watch asks, once and at once, for a `release` of each open request the
`expedite_ask` rows say `ask` about (core.delegation `expedite`), with the same facts the comparison reads; a fact the
core cannot read asks nothing. Its record is ASKED on the request, which the `release_asked` fact reads.

A train's own issue (STK-3458). With the four optional tables `train_file`, `train_reuse`, `train_ask` and
`train_close`, core.shipper files each place's train as an issue of its own, takes it again or supersedes it, puts the
ship ask on one, and closes it, each by those rows with the facts it supplies (`given`). It reads the `train_board` rows
for each request a train's issue lists the same way: a request they skip still deploys, since its commit is in the
train's, and is listed as riding along, not accepted there.

Work a wake did not move (STK-3605). The `stalled` table, the default pack's where a team's file lacks it, says
whether a person is asked once about open work whose state's own ask does not read it, after the last of the state's
limits that reads it acted and the work stayed (core.timeouts `stalled`, with the facts it supplies). The ask is the
state's own ask's shape, so its replies, its reminder and its close on a move are theirs.

Widening on evidence (STK-3002). `explain` records why a difference the watch judged is no fault of the rows: a
`selection.<table>.explained` transition beside the judged one, on the same row. core.proposals counts the comparisons
per decision and class against `params.widen` (`compared`, and `unexplained`, the differences that may go without an
explanation) and proposes the wider rule as a pull request; nothing reads a comment's text for an explanation.

Mandately's own tables (OWN). Rows of the same shape, read by the same `decide`, that decide what Mandately does rather
than compare a control plane's choice; each is the default pack's selection.yml's where a team's file lacks it
(core.policy `_loop`, `_own_table`). `loop` stops a rule's wakes of an agent started too often on one item
(core.reactions `_breaker`); the train issue's four tables file and close a train's own issue (core.shipper); `refused`
(STK-3605) says whether the Integrator brings a change the forge would not merge up to date or leaves it
(core.integrator `run`): the default pack's rows keep an agent's change brought up to date and a person's own change
theirs, and a team may add a row that brings a person's change up to date when it is only behind and a person's `go`
or `release` stands for it. A fact the engine cannot read leaves it.

The filing contract (STK-3605, the owner 2026-11-15: "the issue is the harness"). The own table `filing` says which kind
of filing a work issue is (FILING_KINDS), and its playbook's template for that kind (`params.filing.needs`, playbook
-> kind -> parts) says what it must name: its board project, its playbook, its class, the outcome item it serves, its
consent lines and the box check its scope calls for (FILING_PARTS). core.intake reads it on every event of a work
issue (`filing`): the one place that decides what a filing lacks, of which the consent lines checked at filing since
STK-3326 are one part. The template is the issue's own playbook's, else the nearest above an item, else playbooks.yml
`default`. The default pack's rows check every part of an issue filed after the table first ran on a ledger, and of
older work (`before_rule`) its consent alone, as before (the kind `before`), so an upgrade changes nothing for old
work; a team that takes the `before_rule` rows out checks every part of every open issue.

A phase's own rows (STK-3605, the filing contract's point 2). The filing is checked once for the issue; what each phase
of its playbook produces is checked where the phase ends, by rows of this shape kept on the phase in playbooks.yml
(`exit_check`, and `again`, which sends work back to it, core.playbooks PHASE_TABLES and PHASE_FACTS), read by this
module's `decide` with the facts core.phases supplies (`facts`), as lifecycle.yml's `asks.reach` rows are read where
they sit (core.asks). They are not tables of this file: each belongs to its phase.
"""
from __future__ import annotations

import functools
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from mandately.core import ends, old_rules, schema
from mandately.core.lines import and_list
from mandately.core.playbooks import MARKS, WAIT_MARKS
from mandately.core.policy import PolicyError, upgraded

NOT = "not "
FILE = "selection.yml"


class _NotCompared:
    def __repr__(self) -> str:
        return "NOT_COMPARED"

    def __bool__(self) -> bool:            # never read as a truth value by mistake
        raise TypeError("a fact that is not compared has no truth value")


NOT_COMPARED = _NotCompared()

# The control plane's tables: their verdicts and facts, by its names (cp/selection.py TABLES). A fact here that the
# core cannot compute is listed in CONTROL_PLANE_ONLY.
TABLES: dict[str, dict] = {
    "admission": {"verdicts": ("skip", "freed", "slot", "candidate"),
                  "facts": ("released", "running", "ops_held", "holder_counted", "lineage_waits", "awaits_admission",
                            "holder_self", "after_holds", "start_to_come", "candidate")},
    "candidate": {"verdicts": ("candidate", "skip"),
                  "facts": ("no_row", "request_row", "row_released", "row_filed", "past_admission", "row_waits")},
    "admit": {"verdicts": ("admit", "skip", "block", "hold"),
              "facts": ("holds_slot", "expedite", "mode_stop", "mode_limit", "mode_run", "expedite_full",
                        "lower_blocked", "window_open", "wip_full", "share_full")},
    # fixes_red_main is Mandately's own (STK-3765): it, an issue above it or an open one under it names, in the
    # metadata `fixes_main`, a repository whose main has an open incident (core.mainline `fixes`)
    "class": {"verdicts": ("expedite", "fixed_date", "standard", "intangible", "lineage_class", "rule_class"),
              "facts": ("lineage_class", "rule_class", "due_date", "fixes_red_main")},
    "auto_pass": {"verdicts": ("idle", "settle", "propose"),
                  "facts": ("no_config", "autorelease_off", "proposal_waits", "mode_run", "window_open")},
    "auto_rule": {"verdicts": ("impact", "size", "no_rule"),
                  "facts": ("delegation_on", "impact_alone")},
    "auto_candidate": {"verdicts": ("candidate", "skip"),
                       "facts": ("backlog", "sub_issue", "auto_project", "released", "held", "release_asked",
                                 "impact_on_word", "person_assigned", "after_holds", "start_to_come",
                                 "defects_only_project", "standing", "rule_impact", "has_rule", "squad_room")},
    "expedite_ask": {"verdicts": ("ask", "skip"),
                     "facts": ("backlog", "sub_issue", "release_asked", "released", "held", "person_assigned")},
    "train_departs": {"verdicts": ("depart", "stay"), "facts": ("train_on", "before_departure", "departed_today")},
    "train_board": {"verdicts": ("board", "skip"),
                    "facts": ("closed", "train_member", "is_train", "rehearsal", "live_check", "after",
                              "builds_missing", "builds_open", "expedite", "no_code", "visual_unlooked")},
    "train_wait": {"verdicts": ("train_asks", "rides_web", "wait", "ask"),
                   "facts": ("train_member", "rides_web", "is_train", "expedite", "train_on")},
}
# Mandately's own tables: the same rows, read by the same `decide`, with facts the engine supplies. Each is optional in a
# file and the default pack's selection.yml where a team's lacks it (core.policy `_loop`); a file of these alone holds
# none of the control plane's, which are then not required, and the policy's `selection` stays None.
# `loop` (core.reactions `_breaker`): before a row wakes an agent on an item, `over_line` (the agent started more than
# `params.loop.runs` times there within `params.loop.window_min` minutes, since the last reset), `tripped` (a trip of
# the row stands there for that agent) and `reset` (a person's record or another kind of event on the item since it).
OWN: dict[str, dict] = {"loop": {"verdicts": ("stopped", "trip", "act"), "facts": ("tripped", "reset", "over_line")},
    # A train's own issue (core.shipper `_file_trains`, `_tell_tickets`, STK-3458): the four together, or none
    # (core.policy `_trains`; the default pack has none: a train has no issue).
    # train_file: where a place's train issue is filed, per place when its train forms: a board project's name (`any`,
    # checked when the board files it), or `control`: no issue of its own, its ask under the control issue as before.
    "train_file": {"verdicts": ("control",), "any": "a board project's name",
                   "facts": ("board_files", "has_work")},
    # train_reuse: a place's open train issue when its train forms again: taken again, superseded by a new one (one
    # line names it), or left as it is beside a new one.
    "train_reuse": {"verdicts": ("reuse", "supersede", "new"), "facts": ("by_word", "same_departure", "same_commit")},
    # train_ask: whether a place's issue carries the departure's ask, or names the issue of the one it follows.
    "train_ask": {"verdicts": ("ask", "follows"), "facts": ("goes_after",)},
    # train_close: whether a train issue closes when its place moves, or its train ends unasked.
    "train_close": {"verdicts": ("close", "open"),
                    "facts": ("shipped", "superseded", "held", "nothing_left", "shipped_elsewhere", "failed", "stopped",
                              "waiting")},
    # refused (core.integrator `run`, STK-3605): what the Integrator does with an open change whose merge check passed
    # and whose required checks are green when the forge refused to merge it. `update` brings it up to date through the
    # forge, once per head (an agent's conflict gets one recovery job; a person's is recorded as theirs, nobody woken);
    # `leave` leaves a person's own change to them and wakes the Integrator on an agent's. Facts: `own_change` (a person
    # people.yml names opened it, core.integrator `person_of`), `behind` (the forge says being behind its base is why it
    # would not merge, and it merges cleanly: the optional `Forge.behind`), `go_given` (a person's `go` counts for it at
    # its head as the merge check counts one, core.gate `go_from`, or a person's `release` was taken on the issue it
    # names).
    "refused": {"verdicts": ("update", "leave"), "facts": ("own_change", "behind", "go_given")},
    # stalled (core.timeouts `stalled`, STK-3605): whether a person is asked once about open work whose state's own ask
    # does not read it (`asked_after`), after the state's limits woke an agent and the work did not move. `wake_spent`:
    # the last of the state's `limits` that reads the work has nothing more to do in its current spell (it woke its
    # agent its `max` times, or recorded that it wakes nobody since the work entered before the rule first ran), that
    # limit's own `after_min` has passed since its last act, no hold of the state or of that limit's own `unless`
    # (a run going) stands, and the request it is part of does not wait as dispatch reads it before it gives an item
    # (an `after`, a park, a day to come, a person's wait or a hold: core.timeouts `waits_above`); `item` and
    # `request`: the route intake gave the work (core.intake `kind_of`). `ask` asks once, in the state's own ask's
    # shape; `wait` asks nobody (core.health names work whose last limit acted).
    "stalled": {"verdicts": ("ask", "wait"), "facts": ("wake_spent", "item", "request")},
    # filing (core.intake `filing`, STK-3605): what a work issue must name, read on its filing and on every edit. The
    # verdict is the kind of filing (FILING_KINDS), and the parts it needs are its playbook's template for that kind,
    # `params.filing.needs` (playbook -> kind -> parts: the playbook's "request template"); `none` needs nothing, and so
    # does a kind a template leaves out. A part is missing when its fact (FILING_PARTS) is false. Facts the rows choose
    # by: `request`, `item` and `host` (intake's route kind), `standing` (a classes.yml `standing` row, a standing
    # playbook, or an incident's issue), `released_with_parent` (an item released with its request, classes.yml
    # `released_with_parent`: the route's start `parent`) and `before_rule` (it was filed before this table first ran
    # on this ledger, kept by core.reactions `table_first`, and no edit of it came since). core.intake records and names
    # what is missing and tells whoever filed it; core.engine refuses a person's `release`, core.delegation proposes
    # nothing, and core.dispatch gives no item and hands no request to plan, while a part is missing. An ask, a step, a
    # closed issue and a board read are never checked. The check is the filing's, not a phase's: a phase's own exit
    # checks are another table. `before` is the kind of work filed before the table first ran: its template names
    # `consent`, read as it was before STK-3605 (core.intake `_before`: the same comment, the same version, the same
    # refusal, and nothing held by dispatch), so an upgrade changes nothing for old work.
    "filing": {"verdicts": ("none", "request", "item", "item_alone", "before"),
               "facts": ("request", "item", "host", "standing", "released_with_parent", "before_rule")},
    # The thresholds of the zoom and the widening (STK-3631), their numbers in the team's files: `rework` (core.zoom
    # `_rework`), whether a playbook's rework asks a person, `over_line` its share of rework over its last
    # `zoom.rework.window` closed items passed its playbooks.yml `zoom.rework` line; `rollup` (core.zoom `unit_of`),
    # whether a unit reads as the class its items' class `sensitive_reads_as`, `sensitive_over` its items of that class
    # merged on a sensitive path are at least playbooks.yml `zoom.sensitive_d`; `widen` (core.proposals `widenings`),
    # whether a class's decision is proposed to start alone, `compared_enough` it was compared at least
    # `params.widen.compared` times, `unexplained_over` more of its differences went unexplained than
    # `params.widen.unexplained`.
    "rework": {"verdicts": ("ask", "none"), "facts": ("over_line",)},
    "rollup": {"verdicts": ("reads_higher", "own"), "facts": ("sensitive_over",)},
    "widen": {"verdicts": ("propose", "wait"), "facts": ("compared_enough", "unexplained_over")},
}
THRESHOLDS = ("rework", "rollup", "widen")      # OWN's tables a threshold's fact is read by (PolicySet `tables`)
# A filing's parts and the fact that holds each (core.intake `filing`): `has_project` it is in a board project;
# `has_playbook` playbooks.yml `marks.playbook` names one of the pack's playbooks (never the `default` an issue with
# none runs); `has_class` its impact class was read from the issue, not the policy's default; `serves_outcome` an item
# serves the outcome (core.checks `serves`), a request's project has no outcome list or its `marks.serves` names an
# item of it or a standing issue; `consent_complete` its consent holds every kind its class needs (classes.yml
# `consent`, its parents' under `consent_with_parent`); `scope_has_check` its consent scope touches no path another
# issue's box check covers, or it asks that check itself (core.minter's `verify` and `shots`); `cause_sorted` it is no
# request lifecycle.yml `repeats` filed, or its cause is written on it (core.repeats `unsorted`).
FILING_PARTS = {"project": "has_project", "playbook": "has_playbook", "class": "has_class",
                "outcome": "serves_outcome", "consent": "consent_complete", "check": "scope_has_check",
                "cause": "cause_sorted"}
FILING_KINDS = OWN["filing"]["verdicts"]     # the kinds of filing a template names parts for; `none` needs none
LOOP = ("runs", "window_min")       # params.loop's keys, each a whole number above 0
TRAIN_ISSUE = ("train_file", "train_reuse", "train_ask", "train_close")     # OWN's train tables: all four or none
ORDER_KEYS = {"admission": ("class", "research_last", "due_date", "released_at", "release_pos"),
              "auto_candidates": ("oldest",), "auto_release": ("project_released_longest_ago", "oldest")}
# Facts only the control plane has: they load, and read NOT_COMPARED (the owner 2026-11-06, STK-2895). The mode and
# lower_blocked are pass state: the live pass gives its own (LIVE), a comparison has none of the control plane's.
CONTROL_PLANE_ONLY = {
    "ops_held", "holder_counted",                                         # the Ops agent, the guard's slot bookkeeping
    "mode_stop", "mode_limit", "mode_run",                                 # the guard's mode
    "squad_room", "proposal_waits", "lower_blocked",                       # its slot count and pass state
    "train_on", "before_departure", "departed_today", "train_member", "is_train", "rehearsal", "live_check",
    "after", "builds_missing", "builds_open", "no_code", "visual_unlooked", "rides_web", "closed",
}
# The tables the watch compares. admit is executed live (`admissions`, by core.dispatch) and not compared: the guard's
# mode and pass state are CONTROL_PLANE_ONLY. auto_pass (the guard's mode) is not compared. train_board and the train
# issue's four tables are executed by core.shipper (`given`, with the facts it supplies); train_departs and train_wait
# (the departure's time is the schedule's, and every request waits for its train) load and are not evaluated.
COMPARED = ("admission", "candidate", "class", "auto_rule", "auto_candidate", "expedite_ask")
EXECUTED = ("admission", "candidate", "class", "admit", "auto_pass", "auto_rule", "auto_candidate",   # core.delegation
            "expedite_ask", "train_board", *TRAIN_ISSUE)                                             # core.shipper
# What the control plane's own action says of a pass-level fact when the watch judges that action.
GIVEN = {"auto_candidate": {"squad_room": True}, "admission": {"running": False, "awaits_admission": True}}
# What the live admission's own point says (`admissions`): Mandately admits a request when its first item is to be
# given, so it is waiting for admission, not running, and not past admission whatever state its own row is in (its
# Planner may have moved it on).
LIVE = {**GIVEN["admission"], "past_admission": False}
# What the live slot count's point says (core.dispatch `_holding`): the request holds a slot, so it is running and not
# waiting for admission; the core has no Ops agent, and each request is counted once, on its own row.
HOLDING = {"running": True, "awaits_admission": False, "ops_held": False, "holder_counted": False}
CLASSES = ("expedite", "fixed_date", "standard", "intangible")
CLASS_KEY = "class"             # the board metadata a request's class of work is read from (A16 `lineage_class`), and
#                                 what a person's word writes (core.engine `_take_class`, core.intake `_write_class`)
# Verdicts that take the value of the fact of that name: a row giving one holds that fact (else its value is None).
FACT_VERDICTS = {"class": ("lineage_class", "rule_class")}
RULE = "selection"
ADMIT = f"{RULE}.admit"         # a live admission decision: ADMIT.<admit|block|hold|skip|not_compared> (core.dispatch)
FREED = f"{ADMIT}.freed"        # an admitted request gives its slot up while its work waits on no agent (A6)
RETAKE = f"{ADMIT}.retake"      # a freed request takes a slot again, admitted by the rows when one is free
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DAY_SETS = {"daily": DAYS, "weekdays": DAYS[:5], "weekends": DAYS[5:]}
SPLIT = re.compile(r"^\s*(\d{1,3})\s*/\s*(\d{1,3})\s*$")
PRODUCT, HARNESS = "product", "harness"


class SelectionError(ValueError):
    """selection.yml is wrong; the message names the key."""


def term(t: str) -> tuple[str, bool]:
    return (t[len(NOT):].strip(), False) if t.startswith(NOT) else (t.strip(), True)


# A term over an issue's metadata (STK-3626), in a table whose facts read one issue (READS): `metadata.<key>` (its board
# metadata key as written), `mark.<name>` (the key the pack gives that mark, playbooks.yml `marks`) or `title` (its
# board title: a text read, which the row says it is), each optionally `holder.` first (the issue whose release it
# rides, as the `class` facts read it), then one operator:
#   (none)                      holds a value: not missing, empty, false or 0
#   is true | is <text>         true, yes, 1 or on | equals that text
#   in [a, b] | in params.<p>   one of those texts | of the `params` list at path p
#   starts <text>               begins with that text
# A fact of the table takes the same operators, `<fact> is <text>`, `<fact> in [a, b]` (STK-3630, STK-3635): its
# function gives a text, several (any one holds) or NOT_COMPARED, and the operator is required, so a bare name stays a
# yes or no. A fact that gives several also takes `<fact> only [a, b]`: it gives one or more, each of those (the
# reactions' `held only [...]`, which lifecycle.yml's schema alone takes; STK-4564). Text compares in any case, spaces around it dropped. The control plane named a fact per metadata word
# (cp/selection.py:44-190); one term form for every word is new design.
MARK_NAMES = (*MARKS, *WAIT_MARKS, "zoom")
OPERATOR = re.compile(r"^(?:(?P<holder>holder\.)?(?:(?P<src>metadata|mark)\.(?P<key>[A-Za-z_][A-Za-z0-9_-]*)"
                      r"|(?P<src_title>title))|(?P<fact>[a-z][a-z0-9_]*)(?= (?:is|in|starts|only) ))"
                      r"(?: (?P<op>is|in|starts|only) (?P<value>\S.*))?$")
# The same, with its `not`, as the schema's `when` takes it (JavaScript's regular expressions too: no named groups)
TERM_PATTERN = (r"^(?:not )?(?:(?:holder\.)?(?:metadata\.[A-Za-z_][A-Za-z0-9_\-]*|mark\.(?:" + "|".join(MARK_NAMES)
                + r")|title)(?: (?:is|in|starts) \S.*)?|[a-z][a-z0-9_]* (?:is|in|starts) \S.*)$")
READS = ("admission", "candidate", "class", "auto_rule", "auto_candidate", "expedite_ask")   # issue_facts' tables
READ = ".read"                  # issue_facts' entry that reads an operator term (a name no fact can have)


def operand(name: str) -> re.Match | None:
    """The operator term `name` (without its `not`), parsed (OPERATOR), or None when it is a fact's name."""
    m = OPERATOR.match(name.strip())
    return m if m is not None and (m["src"] != "mark" or m["key"] in MARK_NAMES) else None


def marks_of(policy) -> dict[str, str]:
    """Each mark's metadata key, as the pack names it (playbooks.yml `marks`), else the default."""
    pb = policy.playbooks
    return {**(pb.marks if pb else MARKS), **(pb.waits if pb else WAIT_MARKS), "zoom": pb.zoom_mark if pb else "zoom"}


def rule_value(sel: dict, verdict: str, data: dict) -> str:
    """What an issue holds under the metadata key the first `auto_rule` row giving `verdict` reads, as the proposal
    names the rule it took (`size S`); "" when no such row reads one."""
    for row in (r for r in sel.get("auto_rule") or () if r.get("then") == verdict):
        m = next((operand(t) for t in row.get("when") or () if operand(t) is not None), None)
        if m is not None and m["src"] == "metadata":
            return str((data.get("metadata") or {}).get(m["key"]) or "")
    return ""


def marked(metadata: dict | None, match: dict) -> bool:
    """Does an issue's metadata hold one of the values `match` names for a key (`{key: value or [values]}`, `*` for any
    value): a pack's mark of a ship, a host item, an ask or a fix (STK-3629), each key read as a metadata term by
    `decide`, so a mark reads as a row's `when` does."""
    rows = [{"when": [f"metadata.{k}" if "*" in (v if isinstance(v, (list, tuple)) else [v]) else
                      f"metadata.{k} in [{', '.join(str(x) for x in (v if isinstance(v, (list, tuple)) else [v]))}]"],
             "then": True} for k, v in match.items()]
    data = {"metadata": metadata or {}}
    return decide([*rows, {"when": [], "then": False}], Facts({READ: lambda m: holds(m, data, {}, {})}))[0]


def holds(m: re.Match, data: dict, params: dict, marks: dict) -> bool:
    """Does an issue's board data (its `metadata`, its `title`) hold operator term `m` (`operand`)? `marks`: each
    mark's key, as the pack names it."""
    md = data.get("metadata") or {}
    key = marks.get(m["key"], m["key"]) if m["src"] == "mark" else m["key"]
    return compare(data.get("title") if m["src_title"] else md.get(key), m, params)


def compare(v, m: re.Match, params: dict, op: str | None = None) -> bool:
    """Does value `v` (a text, or several: any one of them, or with `only` each) hold term `m`'s operator (`op` in its
    place); with none, has it a value?"""
    op = op or m["op"]
    if not op or v is None:
        return bool(v)
    if op == "only":                            # one or more, each of them
        vs = v if isinstance(v, (list, tuple)) else (v,)
        return bool(vs) and all(compare(x, m, params, "in") for x in vs)
    if isinstance(v, (list, tuple)):
        return any(compare(x, m, params, op) for x in v)
    text, want = lambda x: str(x).strip().casefold(), m["value"]
    if op != "in":
        return text(v).startswith(text(want)) if op == "starts" else \
            text(v) in (("true", "yes", "1", "on") if want == "true" else (text(want),))
    for k in want.removeprefix("params.").split(".") if want.startswith("params.") else ():
        params = params.get(k) if isinstance(params, dict) else None
    items = (params if isinstance(params, list) else []) if want.startswith("params.") else want.strip("[]").split(",")
    return text(v) in {text(x).strip("'\"") for x in items}


def title(*path: str) -> str:
    """What the page calls a table or a value of selection.yml: its schema's title (Admission, Work that counts as
    released), as the setting draws it above its rows; the last key where the schema gives none."""
    node = schema.at_path(FILE, list(path))
    return str((node or {}).get("title") or path[-1])


def problems(raw: object) -> list[str]:
    """The control plane's check (cp/selection.py problems) on a parsed selection.yml, plus `params`: first its schema
    (admin/schemas/selection.yml.json: every table, each row's facts and verdict its table's, a `why`, every order key
    known, each param's shape), then what a schema cannot say: a catch-all last row, a row that takes a fact's value
    holding that fact, an `until` that is no day of the calendar, an `unasked` row's project or title, the time zone,
    and a split that makes 100. Each in the page's words (a table's title, its rows counted from 1, Otherwise for the
    catch-all), then what to do (STK-4144)."""
    if not isinstance(raw, dict):           # an empty file reads as nothing, which a schema passes as unset
        return ["it holds no tables. Write each table as its name, with its rows under it, such as `loop:`"]
    try:
        raw = upgraded(FILE, raw)           # an older format reads as the newest (core.old_rules)
    except PolicyError as e:
        return [str(e).split(": ", 1)[1]]
    old = old_rules.named(raw)
    if old:
        return [old]
    try:
        raw = schema.read(FILE, raw)        # a key with nothing after it is unset from here on
    except schema.Invalid as e:
        return [str(e).split(": ", 1)[1]]
    out = []
    if theirs(raw):                         # the control plane's tables come all together, with their order
        missing = [k for k in (*TABLES, "order") if k not in raw]
        if missing:
            out.append(f"{title(missing[0])} is missing. A file with any of the control plane's tables holds them all, "
                       f"with {title('order')}: add {title(missing[0])}, or take the control plane's tables out")
    present = [t for t in TRAIN_ISSUE if t in raw]
    if present and len(present) != len(TRAIN_ISSUE):
        gone = [title(t) for t in TRAIN_ISSUE if t not in raw]
        out.append(f"a train's issue takes its four tables together, and {and_list(gone)} "
                   f"{'is' if len(gone) == 1 else 'are'} missing. Add {'it' if len(gone) == 1 else 'them'}, or take out "
                   f"{and_list([title(t) for t in present])}")
    for name in [*(t for t in TABLES if t in raw), *(t for t in OWN if t in raw)]:
        rows = raw[name]
        if rows[-1].get("when"):
            out.append(f"{title(name)}: its last row names facts, so some work matches no row. Make the last row "
                       "Otherwise, a row with no facts (`when: []`)")
        elif rows[-1].get("until"):
            out.append(f"{title(name)}: its last row, Otherwise, has an Until, so one day nothing would match. "
                       "Take its Until out")
        for i, row in enumerate(rows):
            if row.get("then") in FACT_VERDICTS.get(name, ()) and \
                    (row["then"], True) not in [term(t) for t in row.get("when") or []]:
                out.append(f"{title(name)}, row {i + 1}: its Then, {row['then']}, gives that fact's value, so the row "
                           f"needs the fact. Add {row['then']} to its When, or choose another Then")
    for name, rows in ends._tables(raw):    # a day's form the schema takes, on a day the calendar has not (2026-02-30)
        for i, row in enumerate(rows):
            m = ends.UNTIL.match(str(row.get("until") or ""))
            if m and m["day"]:
                try:
                    datetime.fromisoformat(m["day"])
                except ValueError:
                    out.append(f"{title(*name.split('.'))}, row {i + 1}: its Until, {m['day']}, is no day of the "
                               "calendar. Write one that is, such as 2026-12-01")
    params = raw.get("params") or {}
    unnamed = [i for i, r in enumerate(params.get("unasked") or []) if not r or not (r.get("project") or r.get("title_prefix"))]
    if unnamed:
        at = ("params", "unasked", "0")
        out.append(f"{title('params', 'unasked')}, row {unnamed[0] + 1}: fill in {title(*at, 'project')}, "
                   f"{title(*at, 'title_prefix')} or both, so the row says which work counts as released")
    if params.get("timezone") is not None:
        try:
            ZoneInfo(params["timezone"])
        except (ZoneInfoNotFoundError, ValueError):
            out.append(f"{title('params', 'timezone')}: `{params['timezone']}` is no time zone. Write it as a region "
                       "and a city, such as Europe/Amsterdam")
    if params.get("split") is not None and _split(params["split"]) is None:
        m = SPLIT.match(str(params["split"]))
        made = f"{params['split']} makes {int(m.group(1)) + int(m.group(2))}, not 100" if m else \
            f"{params['split']} is no share"
        out.append(f"{title('params', 'split')}: {made}. Write two whole numbers that make 100, product first, "
                   "such as 60/40")
    return out


def theirs(raw: dict) -> bool:
    """Does the file hold the control plane's tables (TABLES), or only Mandately's own (OWN), as the default pack's?"""
    return any(k in raw for k in TABLES)


@dataclass(frozen=True)
class Loop:
    """The `loop` table and `params.loop` (OWN), as the team's selection.yml or the default pack's gives them."""
    rows: tuple
    runs: int
    window_min: int


def load(raw: object) -> dict:
    """A checked selection.yml, or SelectionError naming the first problem. An older format reads as the newest
    (core.old_rules): a row that names a fact by its old name is that fact's row in the newest form."""
    bad = problems(raw)
    if bad:
        raise SelectionError(f"{FILE}: {bad[0]}")
    return schema.read(FILE, upgraded(FILE, raw))


def decide(rows: list[dict], facts) -> tuple[object, dict | None, list[str]]:
    """(verdict, the row, the facts not compared it met) of the first row that holds; a row a fact not compared could
    make hold, before any row that surely holds, gives (NOT_COMPARED, that row, its facts). facts[name] -> bool or
    NOT_COMPARED. A row whose end came (`until`, core.ends) is passed by."""
    for row in rows:
        if dict.get(row, "until") and row.get("when") and ends.came(row["until"]) is not None:
            continue                            # read where a row has one: only selection.yml's rows take it
        unknown, holds = [], True
        for t in row.get("when") or ():
            name, want = term(t)
            got = facts[name]
            if got is NOT_COMPARED:
                unknown.append(name)
            elif bool(got) != want:
                holds = False
                break
        if not holds:
            continue
        if unknown:
            return NOT_COMPARED, row, unknown
        return row["then"], row, []
    raise LookupError("no row holds: the table has no catch-all")


def only(rows, verdicts) -> list[dict]:
    """The rows of a table whose verdict is one of `verdicts`, and its catch-all: what a reader that asks for some of a
    table's verdicts reads (core.waits: a reader that asks only whether an `after` holds reads only its rows). None:
    every row."""
    return list(rows) if verdicts is None else [r for r in rows if r["then"] in verdicts or not r.get("when")]


def every(rows, facts) -> list[dict]:
    """Every row of a table that holds, in its order, the catch-all aside: each read by `decide` on its own before a
    catch-all, as `decide` read from the row after each one that held reads it (lifecycle.yml `landing`, where each hold
    that stands is said). A row a fact not compared could make hold is not one."""
    return [r for r in rows if r.get("when") and (d := decide([r, {"when": [], "then": None}], facts))[1] is r and
            d[0] is not NOT_COMPARED]


def said(row: dict, facts):
    """What the row's first fact that holds says, in a person's words: a fact's value is its words where it has any
    (core.waits: `after_open` is "after STK-1"); None when the row says nothing past its verdict."""
    return next((v for t in row.get("when") or () if (n := term(t))[1] and (v := facts[n[0]]) not in (True, NOT_COMPARED)
                 and v), None)


VALUE = re.compile(r"^\{(\w+)\}$")             # a row's text that is one value, given whole


def fill(text: str | None, facts):
    """A row's text (lifecycle.yml `verdicts`' `say`, `change.stands`' `clears`) with the values it names in braces
    filled from `facts`: one value alone (`{land}`) is that value whole; None stays None."""
    return None if text is None else facts[v[1]] if (v := VALUE.match(text)) else text.format_map(facts)


def given(rows: list[dict], facts: dict) -> tuple[str, str]:
    """A table's rows read by `decide` with every fact the engine supplies (core.shipper names each fact's source, for
    `train_board` and the train issue's tables): (the verdict, the deciding row's `why`). A CONTROL_PLANE_ONLY fact the
    caller did not give reads as not compared, and the first row it could make hold decides, saying so; any other fact
    it did not give raises KeyError, as the caller supplies every fact its table names."""
    verdict, row, _ = decide(rows, Facts({}, given=facts))
    if verdict is NOT_COMPARED:
        return str(row["then"]), f"{row['why']} (not compared)"
    return str(verdict), str(row["why"])


class Facts:
    """Lazy facts: each computed once; a CONTROL_PLANE_ONLY one is NOT_COMPARED unless `given`. An operator term is read
    by the facts' READ entry (issue_facts), with its parse."""

    def __init__(self, fns: dict, given: dict | None = None):
        self.fns, self.given, self.got = fns, dict(given or {}), {}

    def __getitem__(self, name: str):
        if name in self.given:
            return self.given[name]
        if name in CONTROL_PLANE_ONLY:
            return NOT_COMPARED
        if name not in self.got:
            m = operand(name) if name not in self.fns else None
            if m is not None and m["fact"]:         # a fact's value under an operator: `state in [filed, admitted]`
                v = self[m["fact"]]
                self.got[name] = v if v is NOT_COMPARED else compare(v, m, {})
            else:
                self.got[name] = self.fns[READ](m) if m is not None and READ in self.fns else self.fns[name]()
        return self.got[name]


# --- what the control plane said on the board ------------------------------------------------------------------
# Each read on the comment's first line only (the control plane writes its shape there; a line quoted below is not it).
PROPOSAL = re.compile(r"PROPOSAL \(auto-release\): (?P<ref>[A-Z][A-Z0-9]*-\d+) by rule `(?P<rule>impact|size) "
                      r"(?P<value>\w+)`")
ADMITTED = re.compile(r"^\s*(?:/note\s+)?Admitted: class (?P<klass>\w+)")
EXPEDITE_ASK = re.compile(r"^\s*ASK \(release\): (?P<ref>[A-Z][A-Z0-9]*-\d+) is filed with a recommended class of "
                          r"expedite")
RELEASE_ASK = re.compile(r"^\s*ASK \(release\):")
REVIEWED = re.compile(r"^\W*reviewed\s*:\s*(?P<v>agree|object)\b", re.I)    # the control plane's REVIEW_RE
PROPOSED = (f"{RULE}.auto_candidate.", f"{RULE}.auto_rule.")              # the rules a judged proposal is recorded by
REVIEWS = (f"{RULE}.reviewed.agree", f"{RULE}.reviewed.object")           # a review that answered one
PROPOSED_HERE = f"{RULE}.auto_candidate.proposed"     # a proposal Mandately made itself (core.delegation)
RELEASED = f"{RULE}.released"                         # its release on the Reviewer's agree
ASKED = f"{RULE}.release_ask"                         # a release ask: the control plane's, or Mandately's (delegation)
RELEASES = (REVIEWS[0], RELEASED)                     # what counts as a release besides a person's `release`
EXPLAINED = "explained"                               # selection.<table>.explained: why the rows differed (`explain`)


@dataclass(frozen=True)
class Judged:
    table: str
    verdict: str            # proceed (agrees), refuse (disagrees), record (not compared, or nothing to compare)
    rule: str
    reason: str


def _md(row) -> dict:
    return dict((row.data if row else {}).get("metadata") or {})


def _when(value) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _not(v):
    return NOT_COMPARED if v is NOT_COMPARED else not v


def _and(a: bool, fn):
    """a and fn(), three-valued: fn() is read only when a holds."""
    return a and fn()


def stamped(md: dict, at: datetime, marks: dict[str, str]) -> str | None:
    """The control plane's own_state at `at` from the board metadata under the `released_at` and `held_at` marks
    (`marks`, marks_of): released, held, None (no stamp), or "" when a stamp is later than `at` (the board keeps only
    the latest, so the one before is not known)."""
    rel, held = (_when(md[k]) if md.get(k) else None for k in (marks["released_at"], marks["held_at"]))
    if (rel and rel > at) or (held and held > at):
        return ""
    return "released" if rel and (not held or rel > held) else ("held" if held else None)


def worded(rid: str, at: datetime, ledger, policy=None) -> str | None:
    """released or held by the ledger's last word on the issue before `at`: a `release` or `hold` the engine took, the
    Reviewer's counted agree, or a word that lifted a `hold` (lifecycle.yml `hold.lifted_by`, an `appetite`, or
    Mandately's own lift of its appetite hold, core.engine `hold_word`), which releases the work again as the control
    plane's `unhold` did (cp/rollback.py:34 `release_of`, cp/intake.py:1850-1852: STK-3668, held by its appetite, read
    as not released after `appetite 70` and never took its slot back, STK-4171). A `hold` given as the reply to an ask
    for a `go` or a `ship` holds that merge or that deploy alone (core.engine `bound`, STK-5335, STK-6114), so it is
    passed by, as `held` passes it for every reader but that word's. None when there is none."""
    from mandately.core import engine
    words = [t for t in engine.history(rid, ledger) if t.at <= at]
    asked, last = engine.bound(words), None
    for t in words:
        if t.event in asked:
            continue
        if t.rule in ("command.release", "command.hold") and t.verdict == "proceed" or t.rule in RELEASES:
            last = t
        elif last is not None and last.rule == "command.hold" and engine.hold_word(t, policy):
            last = t                            # the hold's lift
    return None if last is None else "held" if last.rule == "command.hold" else "released"


def issue_facts(ref: str, at: datetime, policy, ledger, params: dict, own: dict | None = None) -> dict:
    """The fact functions of issue `ref` the core computes, from its ledger row and its lineage's (core.engine). `own`:
    the data of the event judged when it is on `ref` itself (who filed it, its first line), else None (not known); the
    live release gives `first_line_class`, the class intake read from its first line, instead (core.delegation)."""
    from mandately.core import checks, engine, mainline

    rid = f"board:{ref}"
    row = ledger.get(rid)
    md, data = _md(row), (row.data if row else {})
    parent = data.get("parent")
    today = checks.instant(at)                  # a wait on a time holds until it, as dispatch reads it (STK-5555)
    lineage = engine.lineage(rid, parent, ledger)
    ar = params.get("auto_release") or {}
    got: dict = {}

    def impact():
        # the control plane's impact_of: metadata `impact`, else the description's first line (classes.yml `text`, its
        # IMPACT_RE); never the row's class, which is the policy's default when nothing names one
        v = str(md.get("impact") or "").strip()
        if not v and policy.class_text is not None:
            if own is None:
                return NOT_COMPARED                   # the first line comes with the issue's own events only
            m = policy.class_text.search(str(own.get("first_line") or ""))
            v = m.group(1) if m else str(own.get("first_line_class") or "")
        return policy.class_named(v)

    def state(r: str) -> str | None:
        return stamped(_md(ledger.get(r)), at, marks_of(policy)) or worded(r, at, ledger, policy)

    def unasked(r: str):
        """The `unasked` rule that releases row r (matches_rule), None, or NOT_COMPARED: a rule's project and title
        match and who filed it is not known. Read by `decide` (STK-3630): its project and creator as facts, its title's
        start a text read the row declares. Who filed it is the judged event's (`own`), else what the row keeps of it
        (core.engine ROW_DATA `creator`): the live admission judges with no event, and read it as not known, so a fix
        of a red main the Conductor filed waited for a person's `release` every time (STK-4570 13 hours on
        2026-12-02, STK-4778, STK-4907). A row from before `creator` was kept is still not compared."""
        d = (ledger.get(r).data if ledger.get(r) else {})
        creator = (own or {}).get("creator") if own is not None and r == rid else d.get("creator") or NOT_COMPARED
        rows = [{"when": [*([f"project is {u['project']}"] if u.get("project") else []),
                          f"creator is {policy.person(str(u['creator']))}"], "then": u}
                for u in params.get("unasked") or []
                if str(d.get("title") or "").lower().startswith(str(u.get("title_prefix") or "").lower())]
        fns = {"project": lambda: d.get("project"),
               "creator": lambda: creator if creator is NOT_COMPARED else creator and policy.person(str(creator))}
        return decide([*rows, {"when": [], "then": None}], Facts(fns))[0]

    def release_of():
        """(released, the row that decides, its unasked rule) as release_guard.release_of, or NOT_COMPARED."""
        if "rel" not in got:
            got["rel"] = (False, None, None)
            for r in lineage:
                st = state(r)
                if st:
                    got["rel"] = (st == "released", r, None)
                    break
                u = unasked(r)
                if u is NOT_COMPARED or u:
                    got["rel"] = NOT_COMPARED if u is NOT_COMPARED else (True, r, u)
                    break
            else:
                if md.get("train_members"):           # a train is its metadata; who filed it is not read
                    got["rel"] = (True, rid, None)
        return got["rel"]

    def released():
        rel = release_of()
        return NOT_COMPARED if rel is NOT_COMPARED else rel[0]

    def holder():
        """The row the class reads: the release's, else the issue's own."""
        rel = release_of()
        return NOT_COMPARED if rel is NOT_COMPARED else rel[1] or rid

    def of_holder(fn):
        h = holder()
        return NOT_COMPARED if h is NOT_COMPARED else fn(h, (ledger.get(h).data if ledger.get(h) else {}))

    def rule_class():
        def cls(h, _):
            u = unasked(h)
            return u if u is NOT_COMPARED else (u or {}).get("class") if (u or {}).get("class") in CLASSES else None
        return of_holder(cls)

    def after_holds() -> bool:
        # an open issue holds, less its own lineage and the items of its own plan (core.waits `after_left`, STK-6726);
        # a date holds nothing (STK-3026, the owner 2026-11-08),
        # where the control plane waits for the day, so a dated `after` is a difference the comparison shows
        from mandately.core import waits
        return bool(waits.held(row, policy, ledger, today, ("after",)))

    def start_to_come() -> bool:
        return bool(_start_to_come(data, md, today, policy))

    def read(m):
        """An operator term on the issue, or on its holder's (`holder.`), as the pack names its marks."""
        marks = marks_of(policy)
        return of_holder(lambda h, d: holds(m, d, params, marks)) if m["holder"] else holds(m, data, params, marks)

    def asked() -> bool:
        return any(t.rule == f"{RULE}.release_ask" or t.rule.startswith(f"{RULE}.expedite_ask.")
                   for t in engine.history(rid, ledger))

    def projects() -> bool:
        names = ar.get("projects") or []
        project = data.get("project")
        if names == "all":
            return project not in set(ar.get("exclude") or []) | set(ar.get("parked") or [])
        return project in names

    def impact_alone(alone: bool):
        """Does its class start alone (`alone`), or on a person's word? False for both without a class."""
        v = impact()
        return NOT_COMPARED if v is NOT_COMPARED else v is not None and (v in policy.alone) == alone

    filed = row is not None and row.state == _filed(policy)
    return {
        READ: read,
        "released": released,
        "held": lambda: state(rid) == "held",                     # its own last stamp, not its lineage's
        "holder_self": lambda: _nc_or(holder(), lambda h: h == rid),
        "after_holds": after_holds,
        "start_to_come": start_to_come,
        "no_row": lambda: row is None,
        "request_row": lambda: row is not None and row.kind == "request",
        "row_released": lambda: _and(filed, released),
        "row_filed": lambda: _and(filed, lambda: _not(released())),
        "past_admission": lambda: row is not None and row.state not in (_filed(policy), _admitted(policy)),
        # its open sub-issues are its work (`mine`), as `lineage_wait` reads them: a request in `merged` whose released
        # items are open is no "no agent" wait (STK-5012, K32)
        "row_waits": lambda: row_wait(ref, at, policy, ledger, open_below(ref, policy, ledger)) is not None,
        "lineage_waits": lambda: of_holder(lambda h, _: lineage_wait(h.removeprefix("board:"), at, policy, ledger)),
        "lineage_class": lambda: next((c for r in lineage for c in [_md(ledger.get(r)).get(CLASS_KEY)]
                                       if c in CLASSES), None),
        "rule_class": rule_class,
        "fixes_red_main": lambda: mainline.fixes(ledger, ref, lineage),
        # the holder's board due date, or its `due` mark, as class_of reads the holder's
        "due_date": lambda: of_holder(lambda h, d: bool(_due(d, policy))),
        # the release by delegation covers the classes that start alone, and `params.autorelease` names them
        "delegation_on": lambda: policy.release_level is not None and params.get("autorelease") == policy.release_level,
        "impact_alone": lambda: impact_alone(True),
        "backlog": lambda: row is not None and row.state == _filed(policy),
        "sub_issue": lambda: bool(parent),
        "auto_project": projects,
        "release_asked": asked,
        "impact_on_word": lambda: impact_alone(False),
        "person_assigned": lambda: data.get("assignee_type") in ("person", "member"),
        "defects_only_project": lambda: data.get("project") in (ar.get("defects_only") or []),
        "standing": lambda: ref in set(params.get("standing") or []),
    }


def _start_to_come(data: dict, md: dict, today: str, policy) -> str | None:
    """Its start date (the board's, else its `until` mark), while that is still to come."""
    until = (policy.playbooks.waits if policy.playbooks else WAIT_MARKS)["until"]
    s = str(data.get("start_date") or md.get(until) or "")[:10]
    return s if s and s > today else None      # a day against a day or an instant (core.checks `to_come`)


def _due(data: dict, policy) -> str:
    """An issue's due date: the board's, else its `due` mark (playbooks.yml `marks`)."""
    due = (policy.playbooks.marks if policy.playbooks else MARKS)["due"]
    return str(data.get("due_date") or (data.get("metadata") or {}).get(due) or "")


def _no_agent(policy) -> dict:
    return ((policy.selection or {}).get("params") or {}).get("waits_on_no_agent") or {}


def no_agent(row, policy, state: bool = True) -> str | None:
    """Why the open row waits on no agent by what it is, or None: selection.yml `params.waits_on_no_agent`, a row of
    one of its `kinds` (a person's step: the control plane's row_wait, cp/lineage.py:470 "step: a person's or the
    host's") or in one of its `states` (merged work whose close waits on a step or a ship: its board status
    `in_review`, which held no slot, tools/release_guard.py:629 `running`). `state` False reads its kind only: a row
    with open sub-issues is read through them (`row_wait`). Without the key, None."""
    spec = _no_agent(policy)
    if row.kind in (spec.get("kinds") or ()):
        return f"a {row.kind}: a person's"
    if state and row.state in (spec.get("states") or ()):
        return f"in `{row.state}`, where no agent acts on it"
    return None


def row_wait(ref: str, at: datetime, policy, ledger, mine: frozenset = frozenset()) -> str | None:
    """Why issue `ref`'s own row waits on no agent at `at`, or None: the control plane's row_wait (cp/lineage.py), the
    WIP rule's own half (`lineage_wait` adds the family) and the `row_waits` fact. It waits as a task for a person (an
    ask issue, or `human_task`), as host-session work, on a `hold` that is its latest word (core.engine `held`), on a
    day to come, a park or a person's wait that stands (core.waits, lifecycle.yml `waits.holds`), as a row that waits
    on no agent by its kind or state (`no_agent`, selection.yml `params.waits_on_no_agent`), on an open ask to a
    person on it (core.asks; not one the plan check raised that waits on nobody, core.checks `own`, STK-3229, nor an
    agent's ask to a role, agent work: cp/lineage.py:389 AGENT_ASKS), or on an `after` that names open work outside its
    lineage and `mine` (its own sub-issues, which are its work); a date
    there waits on nothing (STK-3026). With open sub-issues (`mine`) a `waits_on_no_agent` state is no wait of its own:
    a planned request whose own change merged still has its items to build, and `lineage_wait` reads them (the control
    plane kept that slot: tools/release_guard.py:629 `running`, cp/lineage.py:537, STK-3231). So is a person's ask on
    it while open work is under it (`mine` less its asks' own issues): the ask's own issue is one of its sub-issues,
    and an ask whose subject names one issue under it alone is that issue's wait, read here for that issue as if the
    ask were on it. STK-4609 gave its slot up at 16:06Z on 2026-12-11 on an ask to the owner about STK-5476 alone,
    while seven of its items waited on nobody (STK-5505). The control plane had no answer: its
    row_wait read the row's own person-ask first too (cp/lineage.py:480-483), before slot_waits read the children
    (:515-533), and its asks were flags on the issue they were about. A hold, a park, a day, a person's wait and a
    host session's or a person's task on the request still hold its whole family. Every one counts, not only the
    first: work that waits on another's cannot finish whatever an agent answers. No row: None."""
    from mandately.core import asks, checks, engine, waits
    rid = f"board:{ref}"
    row = ledger.get(rid)
    if row is None:
        return None
    now, route = checks.instant(at), row.data.get("route") or {}    # a wait on a time holds until it (STK-5555)
    if route.get("kind") == "ask":
        return "a task for a person"
    marked = decide([*(_no_agent(policy).get("rows") or ()), {"when": [], "then": None, "why": None}],
                    Facts({READ: lambda m: holds(m, row.data, {}, marks_of(policy))}))[1]["why"]
    if marked:                              # params.waits_on_no_agent.rows: a person's task, a host session's work
        return marked
    who = engine.held([rid], ledger, policy)
    if who:
        return f"on hold by {who}"
    why = waits.held(row, policy, ledger, now, ("date", "parked", "person"), waits.own_work(row)) or \
        no_agent(row, policy, state=not mine)
    if why:
        return why
    work = any(k is not None and not asks.is_issue(k, policy) for k in (ledger.get(f"board:{m}") for m in mine))
    # an ask on the request above it whose subject names it alone, a text read: an agent's `ask` from a run on a
    # request keeps no ref of the item it is about, only its question (core.tools `_ask`; STK-5484: "STK-5476: ...")
    asked = [r for r in ledger.rows("ask", open_only=True) if r.closed is None and (rid in r.refs and not work or
             r.refs[:1] == [f"board:{row.data.get('parent')}"] and set(asks.KEY.findall(str(r.data.get("what") or (
                 r.data.get("shape") or {}).get("what") or ""))) - {x.removeprefix("board:").upper() for x in r.refs}
             == {ref.upper()}) and not checks.own(r, policy, ledger)
             and not r.data.get("to_role")]         # an ask to an agent is agent work
    if asked:
        return f"an ask to {', '.join(asked[0].data.get('who') or []) or asked[0].owner or 'a person'}"
    return waits.held(row, policy, ledger, now, ("after",), mine)


PERSON_HOLD = "person_waits"    # the hold of a `change.waits` row that keeps its wake for a person (`change_wait`)


def change_wait(key: str, policy, ledger, today: str = "", but: tuple[str, ...] = (), at: datetime | None = None
                ) -> str | None:
    """Why issue `key`'s own changes wait on no agent, or None: selection.yml `params.waits_on_no_agent.changes` names
    the merge check's reasons that do (core.policy CHANGE_WAITS: a person's `look` or `go`, the box check's `box`, the
    forge's `pending` while the checks run), and every open change of the issue (a `land` row whose first board ref is
    it, as core.reactions `_issue_row` reads one) waits at its head for one of them, read as a `change.waits` row reads
    it (core.reactions `waits_why`: the forge's reason in place of `passed`). A change held for its issue's `land_after`
    day waits on no agent with or without the key, while that day is still to come on `today`, or while the mark names
    no day (core.waits `land_after_day`), until a person writes it as one (lifecycle.yml `waits.merge`, core.waits
    `merge`): a day is nobody's, as a start date is (`row_wait`), and the control plane read
    such work as waiting while the gate held its merge (cp/steps/timeouts.py:330, cp/projection.py:493; STK-4407 kept
    a `freed_waits` finding from 2026-12-01 while STK-4462's change waited for 2026-12-07, STK-4745). None with no
    open change, or with one judged at an older head or for a reason not named (a review, a red check: an agent's), or
    whose box check failed (an agent's to fix, STK-4887) or passed as a record run (its builder commits the recordings,
    STK-5968: core.minter `verdict_in`), or for one of `but` (the reasons a caller reads itself:
    core.health `_named_wait` reads a look or a go with its ask open). The control plane held no slot for such work: its land was in review, and a slot was an issue in todo or in progress
    that an agent held (tools/release_guard.py:629 `running`, :443 `agent_held`); the land's next move was cp-land's or
    a person's, never an agent's (cp/lineage.py:209-214 `LAND_STATES`, :268-275). STK-3669 held its slot from 19:36Z
    on 2026-12-02 with every item closed while its own change waited for a look; STK-4487 and STK-4538 held two while
    their items' changes waited on box checks.
    With `at`, a change that waits for a reason an agent answers (a failed box check, a red check) whose
    `change.waits` row keeps its wake for a person's step or ask (`person_waits`, core.reactions `owed`) waits on that
    person, not an agent: the slot count reads whose move it is as the row that would wake the agent reads it (STK-5802:
    STK-5401's box FAIL on 2026-12-13, which the operating team's `reactions.box` held for its request's open step
    STK-5456, held its request's slot as an agent's, and `slots` woke the Conductor on it at 22:58Z and 05:53Z)."""
    from mandately.core import minter, waits
    from mandately.core.reactions import owed, waits_why
    names = set(_no_agent(policy).get("changes") or ()) - set(but)
    row = ledger.get(f"board:{key}") if today else None
    if row is not None and (waits.merge(row, policy, ledger, today, ("land_after",)) or ("",))[0] == "land_after":
        names.add("land_after")
    if not names:
        return None
    rid, out = f"board:{key}".upper(), []
    for r in ledger.rows(kind="land", open_only=True):
        if r.closed is not None or next((x for x in r.refs if x.startswith("board:")), "").upper() != rid:
            continue
        j = r.data.get("judged") or {}
        why, head = waits_why(j)[0], str(r.data.get("head_sha") or j.get("sha") or "").lower()
        if not j.get("sha") or str(j["sha"]).lower() != head:
            return None
        if why not in names or minter.verdict_in(j):
            got = owed(key, policy, ledger, at) if at is not None and why not in but else None
            if got is None or got.change != r.id.removeprefix("git:") or got.hold != PERSON_HOLD:
                return None
            out.append(f"{got.change} on `{why}`, its wake kept for a person: {got.held}")
            continue
        out.append(f"{r.id.removeprefix('git:')} on `{why}`")
    return f"its change waits, no agent's: {', '.join(out)}" if out else None


def _open_kids(policy, ledger) -> dict[str, list[str]]:
    """The open sub-issues of each issue, by its key: its open requests, and each open row of a
    `params.waits_on_no_agent` kind on it (a person's step, `no_agent`), which is of its family too."""
    from mandately.core import reads
    kids: dict[str, list[str]] = {}
    for r in reads.peek(ledger, "request"):         # read, never changed: no copy of each (STK-4742)
        if r.closed is None and r.data.get("parent"):
            kids.setdefault(str(r.data["parent"]), []).append(r.id.removeprefix("board:"))
    for kind in _no_agent(policy).get("kinds") or ():       # a person's step under work is of its family (`no_agent`)
        for r in reads.peek(ledger, kind):
            on = next((x.removeprefix("board:") for x in r.refs if x.startswith("board:")), None)
            if r.closed is None and r.id.startswith("board:") and on:
                kids.setdefault(on, []).append(r.id.removeprefix("board:"))
    return kids


def below(kids: dict[str, list], key: str, key_of: Callable = str) -> dict:
    """Everything under `key` in `kids` (each key's children: keys, as `_open_kids` gives them, or rows with `key_of`),
    at any depth, by its key, in the order found."""
    out, todo = {}, [key]
    while todo:
        for k in kids.get(todo.pop(), []):
            if key_of(k) not in out:
                out[key_of(k)] = k
                todo.append(key_of(k))
    return out


def open_below(ref: str, policy, ledger) -> frozenset:
    """The open sub-issues of issue `ref` at any depth, a person's step on one included (`_open_kids`): its own work,
    the `mine` of `row_wait`."""
    return frozenset(below(_open_kids(policy, ledger), ref))


def lineage_wait(ref: str, at: datetime, policy, ledger) -> str | None:
    """Why the work of issue `ref` waits on no agent at `at`, its family included, or None: the control plane's
    slot_waits (cp/lineage.py), the WIP rule (A6). Its own row waits (`row_wait`, its sub-issues' work counted as its
    own, and a person's ask on it read through that work, STK-5505); or, with no open sub-issue, its own changes wait
    on no agent (`change_wait`, `params.waits_on_no_agent`
    `changes`: a request whose land waits on a person's look or go, an item whose change waits on its box check or
    CI; or its `land_after` day to come, with or without the key); or an ancestor is on hold (core.engine `held`), or
    open work above it has a date to come, a park or a person's wait that stands (core.waits `above`, cp/lineage.py:232
    `inherited`); or
    it has open sub-issues and every one of them waits, each read the same way (with `params.waits_on_no_agent`
    `kinds`, an open row of such a kind on it, a person's step, is one: cp/lineage.py:537 `children_hold_no_slot`
    named a step among the children that hold no slot, STK-3212), but for a row planned onto itself (core.plans
    `names_itself`) whose own build has not landed (`own_landed`): that build is an agent's work, whatever its
    sub-issues wait on, so its own changes are read as with no open sub-issue (`change_wait`: its land at a person's
    look waits on no agent, host child or not), and once it landed the row reads as before. STK-5721, released and
    planned onto itself at 12:23Z on 2026-12-14, was never given to the Lander: its one sub-issue, host-session work
    STK-5730, waited for its merge (STK-5840). The control plane's `children_wait` (cp/lineage.py:168) read a request past `planned` whose own
    build is part of its wait (`own_work`, cp/closing.py:144-155) as no wait on its children; its `slot_waits`
    (cp/lineage.py:491) and `children_hold_no_slot` (:537) did not apply `own_work`, and its admission read them through
    the `lineage_waits` fact before `running` (tools/release_guard.py:629: a slot was an issue in todo or in progress an
    agent held, whatever its children), so it had the same gap; or every sub-issue of it is closed
    and it only waits out the quiet time before it closes (lifecycle.yml `landing.holds` `quiet`, core.closing): no
    agent acts on it then, and in the control plane such a request held no slot either (its tools/release_guard.py:629
    `running`: a slot is an issue in todo or in progress that an agent holds, and a request whose children were done
    was neither). The quiet time is read as the close reads it (core.closing `_quiet`, a person's step's close
    included): only for a request that closes by its items, which an ask's own issue is not one of (core.asks
    `is_issue`), and never for one planned onto itself
    (core.plans `names_itself`), whose own build is its work: STK-3956, given to the Lander and building, gave its slot
    up at 00:20Z on 2026-11-20 when its ask's issue, answered at 00:18Z, read as its last sub-issue closed. A request
    lifecycle.yml `repeats` holds open for its class's quiet days (core.repeats `held_quiet`) waits on Mandately,
    planned onto itself or not: its work closed done, and core.repeats closes it (STK-5425: every such request is
    planned onto itself, and held its slot for the 7 days). One reading for the `lineage_waits` fact of the comparison
    and the live slot count (core.dispatch), so the two never differ."""
    from mandately.core import asks, checks, engine, plans, reads, repeats
    from mandately.core.waits import held as waits_held, own_work
    kids = _open_kids(policy, ledger)
    last: datetime | None = None                # when the newest sub-issue of `ref` that closed, closed
    items = False                               # one of them is work: not an ask's own issue
    for r in reads.peek(ledger, "request"):
        if r.closed is not None and str(r.data.get("parent") or "").upper() == ref.upper():
            last, items = max(last, r.closed) if last else r.closed, items or not asks.is_issue(r, policy)
    for r in reads.peek(ledger, "step"):        # a person's step that closed starts the quiet time too (core.closing)
        if r.closed is not None and f"board:{ref.upper()}" in (x.upper() for x in r.refs):
            last = max(last, r.closed) if last else r.closed
    today = checks.instant(at)                  # as `row_wait` and the live slot count read it (STK-5555)
    memo: dict[str, str | None] = {}
    held_open = repeats.held_quiet(ledger)

    def waits(key: str, depth: int = 0) -> str | None:
        if key in memo:
            return memo[key]
        memo[key] = None                        # a cycle reads as an agent's: it holds its slot
        mine = frozenset(below(kids, key))
        why = row_wait(key, at, policy, ledger, mine)
        row = ledger.get(f"board:{key}")
        own = bool(mine) and row is not None and plans.names_itself(row) and not plans.own_landed(row, policy, ledger)
        if why is None and (own or not mine):   # with open sub-issues its changes are read through them, as a state
            # is, but for its own build's, which are its own work (STK-5840)
            why = change_wait(key, policy, ledger, today, at=at)
        if why is None and key.upper() in held_open:
            why = f"lifecycle.yml `repeats` closes it once its class reads zero for " \
                f"{(policy.repeats or {}).get('quiet_days')} days since its work closed"
        for rid in engine.lineage(f"board:{key}", row.data.get("parent") if row else None, ledger)[1:]:
            who = engine.held([rid], ledger, policy) if why is None else None
            why = f"{rid.removeprefix('board:')} on hold by {who}" if who else why
        if why is None:     # a date, a park or a person's wait above, as the holds rows read them; the row's own were
            # read by `row_wait` just before, and its `after` there is less `mine`
            why = waits_held(row, policy, ledger, today, ("date", "parked", "person", "above"), own_work(row))
        if why is None and kids.get(key) and depth < 20 and not own:
            each = [(k, waits(k, depth + 1)) for k in kids[key]]
            if all(w for _, w in each):
                why = "every sub-issue waits: " + ", ".join(f"{k} ({w})" for k, w in each[:4])
        memo[key] = why
        return why

    why = waits(ref)
    quiet = policy.landing_quiet            # 0 without a `quiet` row (core.policy `_landing`)
    own = ledger.get(f"board:{ref}")
    if why is None and quiet and items and not (own and plans.names_itself(own)) and not kids.get(ref) and \
            timedelta(0) <= at - last < quiet:
        return f"every sub-issue is closed, and it stays open {int(quiet.total_seconds() // 60)} min after the last"
    return why


def _filed(policy) -> str:
    return policy.state_for("backlog") or policy.start_state


def _admitted(policy) -> str:
    return policy.state_for("todo") or ""


def _evaluate(sel: dict, table: str, fns: dict, given: dict | None = None):
    """decide() on `table` for one issue, with the facts other tables give it (admission's `candidate`, auto_candidate's
    rule) and what the control plane's action says of its pass-level facts (GIVEN; `given` in its place, LIVE)."""
    given = GIVEN.get(table) if given is None else given
    if table == "admission":
        fns["candidate"] = lambda: _nc_or(decide(sel["candidate"], Facts(fns, given))[0], lambda v: v == "candidate")
    if table == "auto_candidate":
        rule = decide(sel["auto_rule"], Facts(fns))[0]
        fns["rule_impact"] = lambda: _nc_or(rule, lambda v: v == "impact")
        fns["has_rule"] = lambda: _nc_or(rule, lambda v: v in ("impact", "size"))
    return decide(sel[table], Facts(fns, given))


def _nc_or(v, fn):
    return NOT_COMPARED if v is NOT_COMPARED else fn(v)


def _say(table: str, want: str, got, row, unknown, given) -> Judged:
    if got is NOT_COMPARED:
        return Judged(table, "record", f"{RULE}.{table}.not_compared",
                      f"Not compared: the row \"{row['why']}\" needs {', '.join(unknown)}, which the watch does not "
                      "know. Only the control plane has it, or the events the watch read do not carry it.")
    taken = f" Taken as the control plane's: {', '.join(f'{k} {v}' for k, v in given.items())}." if given else ""
    if got == want:
        return Judged(table, "proceed", f"{RULE}.{table}.agree", f"The rows say {got} too: {row['why']}.{taken}")
    return Judged(table, "refuse", f"{RULE}.{table}.disagree",
                  f"The control plane said {want}; the rows say {got}: {row['why']}.{taken}")


def _unseen(table: str, ref: str) -> Judged:
    return Judged(table, "record", f"{RULE}.{table}.not_compared",
                  f"Not compared: the watch holds no row for {ref}, so it cannot see its facts.")


def _from_control_plane(event, policy, params: dict) -> bool:
    ids = {policy.person(str(i)) for i in params.get("control_plane") or []}
    return policy.person(event.actor.id) in ids


def _review(event, policy, ledger, params: dict, v: str, spent: datetime | None = None) -> Judged:
    """The Reviewer's answer, as the guard's review_of and settle_proposals read it: the first review after the
    proposal, within the timeout, in a comment not edited since. With `spent`, the time a plan's paid step was put to
    it (core.delegation `spends`), the answer is that proposal's, under the rules `spend.reviewed.*`."""
    rule, what = ("spend", "is spent") if spent else (RULE, "is released")

    def said(r: str, why: str) -> Judged:
        return Judged("auto_candidate", "record", r, why)
    if event.data.get("edited"):
        return said(f"{rule}.reviewed.edited", "The review is in an edited comment, so it counts for nothing.")
    from mandately.core import engine
    hist = [t for t in engine.history(f"board:{event.ref}", ledger) if t.at <= event.at]
    proposed = spent or max((t.at for t in hist if t.rule.startswith(PROPOSED)), default=None)
    if proposed is None:
        return said(f"{rule}.reviewed.unasked", "No proposal waits on this issue, so the review releases nothing.")
    if any(t.rule in (f"{rule}.reviewed.agree", f"{rule}.reviewed.object") and t.at >= proposed for t in hist):
        return said(f"{rule}.reviewed.again", "The Reviewer answered this proposal already; the first answer stands.")
    timeout = int(params.get("review_timeout_min") or 60)
    if event.at - proposed > timedelta(minutes=timeout):
        return said(f"{rule}.reviewed.late", f"Past the {timeout} min a proposal waits: it went to the owner, and "
                                             f"nothing {what} on the review.")
    if spent:
        return said(f"{rule}.reviewed.{v}", "The Reviewer agreed to the paid step." if v == "agree" else
                    "The Reviewer objected: nothing is spent.")
    return said(f"{rule}.reviewed.{v}", "The Reviewer agreed: a delegated release." if v == "agree" else
                "The Reviewer objected: nothing is released.")


def judge(event, policy, ledger) -> Judged | None:
    """What the watch says of a control plane decision on the board (module docstring), or None: no selection.yml,
    not a comment, not the control plane's (or the Reviewer's), or not one of its shapes. Reads only; records nothing."""
    sel = getattr(policy, "selection", None)
    if event.kind != "issue.comment":
        return None
    first = next((ln for ln in str(event.data.get("text", "") or "").splitlines() if ln.strip()), "")
    params = (sel or {}).get("params") or {}
    r = REVIEWED.match(first.strip())
    if r:
        from mandately.core import delegation, engine, review
        if not review.by_release_reviewer(event.actor, policy):
            return None
        spent = delegation.proposed(str(event.ref), ledger)       # a plan's paid step put to the Reviewer (STK-3343)
        release = max((t.at for t in engine.history(f"board:{event.ref}", ledger) if t.rule.startswith(PROPOSED)),
                      default=None) if sel else None
        if spent is not None and spent <= event.at and (release is None or spent >= release):
            return _review(event, policy, ledger, params, r.group("v").lower(), spent)
        return None if not sel else _review(event, policy, ledger, params, r.group("v").lower())
    if not sel:
        return None
    if not _from_control_plane(event, policy, params):
        return None                                   # a person's words, or an agent's quote: never the guard's

    def own(ref: str) -> dict | None:                # who filed it and its first line: on its own events only
        return event.data if ref == event.ref else None

    m = PROPOSAL.search(first)
    if m:
        ref = m.group("ref")
        if ledger.get(f"board:{ref}") is None:
            return _unseen("auto_candidate", ref)
        got, row, unknown, rule, _ = auto_candidate(sel, ref, event.at, policy, ledger, own(ref))
        out = _say("auto_candidate", "candidate", got, row, unknown, GIVEN["auto_candidate"])
        if out.verdict == "proceed" and rule is not NOT_COMPARED and rule != m.group("rule"):
            return Judged("auto_rule", "refuse", f"{RULE}.auto_rule.disagree",
                          f"The control plane proposed it by `{m.group('rule')}`; the rows' rule is {rule}.")
        return out
    m = EXPEDITE_ASK.match(first)
    if m:
        ref = m.group("ref")
        if ledger.get(f"board:{ref}") is None:
            return _unseen("expedite_ask", ref)
        fns = issue_facts(ref, event.at, policy, ledger, params, own(ref))
        got, row, unknown = decide(sel["expedite_ask"], Facts(fns))
        return _say("expedite_ask", "ask", got, row, unknown, {})
    if RELEASE_ASK.match(first):
        return Judged("expedite_ask", "record", ASKED, "A release ask: it is the owner's now.")
    m = ADMITTED.match(first)
    if m:
        got, row, unknown, fns = admission(sel, event.ref, event.at, policy, ledger, event.data)
        out = _say("admission", "candidate", got, row, unknown, GIVEN["admission"])
        if out.verdict != "proceed":
            return out
        klass, row, unknown = class_of(sel, fns)
        return _say("class", m.group("klass"), klass, row, unknown, {})
    return None


def admission(sel: dict, ref: str, at: datetime, policy, ledger, own: dict | None = None, live: bool = False,
              holding: bool = False):
    """(verdict, the row, the facts not compared it met, the fact functions) of the `admission` table for issue `ref`,
    `candidate` beneath it: what the comparison of an `Admitted:` comment (with GIVEN), the live admission (`live`,
    with LIVE) and the live slot count (`holding`, with HOLDING: `slot` or `freed`, core.dispatch) all read."""
    fns = issue_facts(ref, at, policy, ledger, sel.get("params") or {}, own)
    fns["lineage_waits"] = functools.cache(fns["lineage_waits"])     # the verdict's and core.dispatch `_holding`'s
    got, row, unknown = _evaluate(sel, "admission", fns, HOLDING if holding else LIVE if live else None)
    return got, row, unknown, fns


def auto_candidate(sel: dict, ref: str, at: datetime, policy, ledger, own: dict | None = None):
    """(verdict, the row, the facts not compared it met, the `auto_rule` verdict, the fact functions) of the
    `auto_candidate` table for issue `ref`, `auto_rule` beneath it, with GIVEN's squad_room: what the comparison of a
    `PROPOSAL` comment and the live release (core.delegation) both read. The live release takes squad_room as given too:
    a request it releases still waits for its admission slot (core.dispatch), so a release never runs past the WIP."""
    fns = issue_facts(ref, at, policy, ledger, sel.get("params") or {}, own)
    got, row, unknown = _evaluate(sel, "auto_candidate", fns)
    return got, row, unknown, decide(sel["auto_rule"], Facts(fns))[0], fns


def delegates(policy) -> bool:
    """Is the live release by delegation on: a selection.yml with `params.delegated_release: true` (core.delegation)?"""
    sel = getattr(policy, "selection", None)
    return bool(sel) and (sel.get("params") or {}).get("delegated_release") is True


def class_of(sel: dict, fns: dict):
    """(the class, its row, the facts not compared it met) by the `class` table; a row whose verdict is a fact's name
    gives that fact's value."""
    v, row, unknown = decide(sel["class"], Facts(fns))
    return (v if v is NOT_COMPARED or v not in FACT_VERDICTS["class"] else fns[v]()), row, unknown


# --- the live admission (STK-2986) ------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Slot:
    """A request that holds an admission slot (core.dispatch counts them)."""
    ref: str
    klass: object               # its class; an expedite one holds no WIP slot
    kind: str                   # product or harness


@dataclass(frozen=True)
class Admission:
    """One live admission decision. verdict: admit, block, hold, skip or not_compared; `why` the deciding row's."""
    ref: str
    verdict: str
    why: str
    table: str = "admit"                    # the table whose row decided: admission or admit
    unknown: tuple[str, ...] = ()           # not_compared: the facts it could not read
    klass: object = None
    kind: str = PRODUCT

    @property
    def rule(self) -> str:
        return f"{ADMIT}.{self.verdict}"


def kind_of(ref: str, ledger, params: dict, policy) -> str:
    """product or harness, as the control plane's shares.type_of: the `type` mark (playbooks.yml `marks`) wins, else a
    project in `params.harness_projects` is harness."""
    row = ledger.get(f"board:{ref}")
    t = str(_md(row).get(marks_of(policy)["type"]) or "").strip().lower()
    if t in (PRODUCT, HARNESS):
        return t
    return HARNESS if (row.data if row else {}).get("project") in (params.get("harness_projects") or []) else PRODUCT


def in_window(at: datetime, params: dict) -> bool:
    """Inside one of `params.windows` at `at`, in `params.timezone` (the control plane's in_window); no windows, the key
    absent or an empty list, always (STK-3012: the control plane's `[]` never opens). A window whose `to` is before its
    `from` runs past midnight into the next day."""
    windows = params.get("windows")
    if not windows:
        return True
    local = at.astimezone(ZoneInfo(params["timezone"])) if params.get("timezone") else at
    t, d, prev = local.hour * 60 + local.minute, DAYS[local.weekday()], DAYS[(local.weekday() - 1) % 7]
    for w in windows:
        days = DAY_SETS[w["days"]] if isinstance(w["days"], str) else [x.lower()[:3] for x in w["days"]]
        a, b = (int(w[k][:2]) * 60 + int(w[k][3:]) for k in ("from", "to"))
        if (a < b and d in days and a <= t < b) or (a >= b and ((d in days and t >= a) or (prev in days and t < b))):
            return True
    return False


def _split(value) -> tuple[int, int] | None:
    m = SPLIT.match(str(value or ""))
    return (int(m.group(1)), int(m.group(2))) if m and int(m.group(1)) + int(m.group(2)) == 100 else None


def _may_admit(kind: str, harness: int, wip: int | None, split, product_waits: bool) -> bool:
    """The control plane's shares.may_admit: harness work holds at most floor(wip * harness% / 100) slots while product
    work waits; product takes any free slot. No split or no WIP: nothing to split."""
    if not split or wip is None or kind == PRODUCT:
        return True
    return harness < (wip * split[1]) // 100 or not product_waits


def _released_at(ref: str, ledger, policy) -> datetime:
    """When it was released, for the order: the `released_at` mark (playbooks.yml `marks`), else the last `release` word
    on it or the Reviewer's release (core.delegation), else filed."""
    from mandately.core import engine
    row = ledger.get(f"board:{ref}")
    stamp = _when(v) if (v := _md(row).get(marks_of(policy)["released_at"])) else None
    word = max((t.at for t in engine.history(f"board:{ref}", ledger)
                if t.rule == "command.release" and t.verdict == "proceed" or t.rule == RELEASED), default=None)
    return stamp or word or (row.opened if row else datetime.max.replace(tzinfo=timezone.utc))


def _order(sel: dict, ref: str, klass, policy, ledger, shift=None) -> tuple:
    """The `order.admission` sort key. Research projects are the control plane's (STK-2895): `research_last` orders nothing.
    While a shift stands (core.shift), its group comes first: the classes it keeps, the kinds of work it starts first,
    the rest."""
    row = ledger.get(f"board:{ref}")
    data, md = (row.data if row else {}), _md(row)
    group = (shift.group(klass, data.get("work_kind")),) if shift is not None else ()
    keys = {"class": lambda: CLASSES.index(klass) if klass in CLASSES else len(CLASSES),
            "research_last": lambda: False,
            "due_date": lambda: _due(data, policy) or "9999",
            "released_at": lambda: _released_at(ref, ledger, policy),
            "release_pos": lambda: int(pos) if (pos := str(md.get(marks_of(policy)["release_pos"]) or "0")).isdigit()
            else 0}
    return group + tuple(keys[k]() for k in (sel.get("order") or {}).get("admission") or ()) + (ref,)


def admissions(refs: list[str], slots: list[Slot], at: datetime, policy, ledger, mode: str = "run",
               shift=None, retaking: frozenset[str] = frozenset()) -> list[Admission]:
    """The live admission (module docstring) of the requests `refs`, released and holding no slot, while `slots` hold
    one: a decision for each, in the `order.admission` order. `mode`: the pass's, run, or stop while a hold stands.
    `shift`: the shift that stands (core.shift), whose group goes before that order; the rows decide as ever.
    `retaking`: the requests of `refs` that gave their slot up (core.dispatch `_free`), read by the `admission` rows as
    holding one (HOLDING), whose `slot` makes them a candidate: the rows that let a request hold a slot take it back,
    never the first admission's (A8, A9), which a request past its admission never passes (STK-4129: STK-3991 freed
    its slot in `merged` on 2026-11-22 and was skipped by A8 from 20:09 while its item STK-4013 waited 3.4 hours).
    The control plane read every request's slot anew each pass from the same rows, so a freed one took its slot back
    at its first `slot` (tools/release_guard.py:602-644 `wip_slots`, policy/selection.yml:21-23 A5-A7). A request
    skipped says what it waits on (`row_wait`, else `lineage_wait`), which an item's wake quotes (core.dispatch)."""
    sel = policy.selection
    params = sel.get("params") or {}
    slots, held = list(slots), {s.ref for s in slots}
    wip, limit = params.get("wip"), int(params.get("expedite_limit", 1))
    split, window = _split(params.get("split")), in_window(at, params)
    first = {}
    for ref in refs:
        if ref in retaking:
            got, row, unknown, fns = admission(sel, ref, at, policy, ledger, holding=True)
            got = "candidate" if got == "slot" else got
        else:
            got, row, unknown, fns = admission(sel, ref, at, policy, ledger, live=True)
        first[ref] = (got, row, unknown, class_of(sel, fns) if got == "candidate" else (None, None, []),
                      kind_of(ref, ledger, params, policy))
    product_waits = any(f[0] == "candidate" and f[3][0] != "expedite" and f[4] == PRODUCT for f in first.values())

    def n_exp() -> int:
        return sum(1 for s in slots if s.klass == "expedite")

    def n_harness() -> int:
        return sum(1 for s in slots if s.klass != "expedite" and s.kind == HARNESS)

    out, blocked = [], False
    for ref in sorted(refs, key=lambda r: _order(sel, r, first[r][3][0], policy, ledger, shift)):
        got, row, unknown, (klass, class_row, class_unknown), kind = first[ref]
        if got is NOT_COMPARED:
            out.append(Admission(ref, "not_compared", row["why"], "admission", tuple(unknown), None, kind))
            continue
        if got != "candidate":
            wait = row_wait(ref, at, policy, ledger)
            wait = wait if wait is not None else lineage_wait(ref, at, policy, ledger)
            out.append(Admission(ref, "skip", row["why"] + (f" ({wait})" if isinstance(wait, str) else ""),
                                 "admission", (), klass, kind))
            continue
        fns = {"holds_slot": lambda: ref in held,
               "expedite": lambda: NOT_COMPARED if klass is NOT_COMPARED else klass == "expedite",
               "expedite_full": lambda: n_exp() >= limit,
               "window_open": lambda: window,
               "wip_full": lambda: wip is not None and len(slots) - n_exp() >= wip,
               "share_full": lambda: not _may_admit(kind, n_harness(), wip, split, product_waits)}
        live = {"mode_stop": mode == "stop", "mode_limit": False, "mode_run": mode == "run", "lower_blocked": blocked}
        v, row, unknown = decide(sel["admit"], Facts(fns, live))
        if v is NOT_COMPARED and klass is NOT_COMPARED and "expedite" in unknown:     # its class is what is not known
            out.append(Admission(ref, "not_compared", class_row["why"], "class", tuple(class_unknown), klass, kind))
            continue
        if v is NOT_COMPARED:
            out.append(Admission(ref, "not_compared", row["why"], "admit", tuple(unknown), klass, kind))
            continue
        out.append(Admission(ref, v, row["why"], "admit", (), klass, kind))
        if v == "block":
            blocked = True                  # a lower class never jumps a waiting higher one
        elif v == "admit":
            slots.append(Slot(ref, klass, kind))
            held.add(ref)
    return out


def agrees(rule: str, verdict: str) -> bool | None:
    """The watch's agreement for a `selection.` verdict: True when the rows agree with the control plane, False when
    not, None for everything else (not compared, a release ask, the Reviewer's own answer)."""
    parts = rule.split(".")
    if len(parts) == 3 and parts[0] == RULE and parts[1] in TABLES:
        return {"agree": True, "disagree": False}.get(parts[2])
    return None


def explain(ledger, row_id: str, event: str, by: str, by_type: str, reason: str, at: datetime) -> bool:
    """Record why a difference the watch judged is no fault of the rows: the `selection.<table>.disagree` transition on
    `row_id` that `event` caused gets one transition beside it on the same row, rule `selection.<table>.explained`, its
    event `<event>#explained` and `event` its data's `base` (ledger `made_from`), `reason` the explanation (redacted),
    by `by`. The widening on evidence (core.proposals) counts a difference as explained by this record only, never by a
    comment's text. False when it is explained already; ValueError when the row holds no such difference, or the
    reason is empty."""
    from mandately.core import engine
    from mandately.core.ledger import Transition, made_from
    from mandately.evidence import redact
    why = redact.text(str(reason or "").strip())[0]
    if not why:
        raise ValueError("an explanation says why the rows and the control plane differ")
    hist = engine.history(row_id, ledger)
    judged = next((t for t in hist if t.event == event and t.rule.startswith(f"{RULE}.")
                   and t.rule.endswith(".disagree")), None)
    if judged is None:
        raise ValueError(f"{row_id} holds no difference the watch judged for {event}")
    mark, data = made_from(judged, f"#{EXPLAINED}")
    if any(t.event == mark for t in hist):
        return False
    state = ledger.get(row_id).state
    return ledger.record(Transition(row_id, at, state, by, by_type, from_state=state, event=mark, verdict="record",
                                    rule=f"{RULE}.{judged.rule.split('.')[1]}.{EXPLAINED}", reason=why, data=data))


# The must-haves in selection.yml: a row that keeps people's word, and every table's catch-all. The page shows them
# locked; a draft that removes one, changes one, or puts a row above one is refused.
# A must-have row: one that names one of these terms (not `not` it), each with why the page says it is one. A task for a
# person is the terms format 1's `human_task` reads as (core.old_rules).
LOCKED = {"impact_on_word": "Work of a class that starts on a person's word always waits for their release.",
          **{t: "A task for a person is never an agent's." for r in old_rules.TO_2["human_task"] for t in r},
          "held": "Held work waits for a person's word.",
          "person_assigned": "Work a person holds stays theirs.",
          "release_asked": "Once a person is asked, it is theirs to answer."}
LOCKED_FACTS = tuple(LOCKED)


def locked(row: dict) -> bool:
    when = row.get("when") or []
    return not when or any(term(t)[0] in LOCKED_FACTS and term(t)[1] for t in when if isinstance(t, str))


def must_have_problem(before: dict | None, after: dict | None) -> str | None:
    """The first must-have row of `before` (a selection.yml) the draft's `after` removes, changes or moves a row above."""
    if not isinstance(before, dict):
        return None
    # a row that names a fact by its old name (core.old_rules) is the same row
    before, after = (upgraded("selection.yml", d) if isinstance(d, dict) else {} for d in (before, after))
    for table in TABLES:
        old = [r for r in before.get(table) or [] if isinstance(r, dict)]
        new = [r for r in after.get(table) or [] if isinstance(r, dict)]
        key = lambda r: (tuple(r.get("when") or []), r.get("then"), r.get("why"))
        held = [(i, key(r)) for i, r in enumerate(old) if locked(r)]
        now = [(i, key(r)) for i, r in enumerate(new) if locked(r)]
        if [k for _, k in held] != [k for _, k in now]:
            gone = next((k for k in [k for _, k in held] if k not in [k for _, k in now]), held[0][1] if held else None)
            return (f"selection.yml: {title(table)} keeps its must-have rows as they are, and the "
                    f"row \"{gone[2] if gone else ''}\" is changed or gone. Put it back as it was")
        for (i, k), (j, _) in zip(held[:-1], now[:-1]):
            if j > i:
                return (f"selection.yml: {title(table)}: a row went above the must-have row "
                        f"\"{k[2]}\". Move it below that row")
    return None

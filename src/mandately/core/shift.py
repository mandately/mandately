# SPDX-License-Identifier: BUSL-1.1
"""The shift (STK-2762): a change in which kinds of work start first, agreed beforehand as data and raised by an
event, as SRE error budgets run it. It ends on its own exit, or on a person's word.

A pack writes it in `shift.yml`, optional like `selection.yml`: a team without one gets no shift raised by the rules.
A person can still say `shift` on the control issue (core.control), with the defaults below.

    format: 1
    services:                       # what the team measures, each with its owner (a person in people.yml)
      api:
        measures: share of api requests answered under 500 ms
        target: 99.5%
        window: 28 days
        owner: ann@wexby.example
        alert: api-error-budget     # the alert (its key or name) whose firing means the budget is spent
    triggers:                       # the events that raise the shift, each a table of rows with its exit
      sev1:
        rows:
          - {when: [incident, resolved], then: end, why: the incident is resolved}
          - {when: [incident, closed], then: end, why: the incident is closed}
          - {when: [incident, severity=critical], then: raise, why: "the incident {name} ({severity}){again}"}
          - {when: [], then: none, why: any other incident or item raises nothing}
      api-budget:
        rows:
          - {when: [incident, resolved], then: end, why: the incident is resolved}
          - {when: [incident, closed], then: end, why: the incident is closed}
          - {when: [budget_api], then: raise, why: "the api service has spent its budget: {name} fired"}
          - {when: [], then: none, why: any other incident or item raises nothing}
      audit:
        starts_first: [risk]
        rows:
          - {when: [request, closed], then: end, why: the item closes}
          - {when: [request, has_compliance, due_within_14d], then: raise, why: "the compliance item {ref}, due {due}"}
          - {when: [], then: none, why: any other incident or item raises nothing}
    starts_first: [defect, risk]    # the kinds of work a shift starts first, unless a trigger names its own
    keeps: [expedite]               # the classes that keep their place ahead of them
    quiet: {below: 0.3, passes: 6}  # the quiet period: released work under 30% of capacity for 6 passes in a row

A trigger is a table of `when / then / why` rows read by core.selection `decide`, the one evaluator of every rule
(first match wins, the last row catches all), for one incident or item at a time, with the facts this module supplies
(`Facts`): `incident` and `request` (the kind of row), `resolved` (its state is resolved), `closed` (it closed),
`<field>=<value>` (a field of it, any case: its board metadata, else its own data, such as an incident's `severity`,
`key` and `name` or an item's `work_kind`), `budget_<service>` (it is an incident whose key or name is the service's
`alert`), `has_<mark>` (its metadata `mark` holds a value that is not empty, false, no, 0 or off) and
`due_within_<n>d` (its due date, the board's, else metadata `due`, is within n days). The verdicts: `raise` (it raises
the shift), `end` (it reached the trigger's exit: what it raised ends) and `none`. A raise row's `why` names what
raised it in the step's reason, its `{name}`, `{ref}` (an item's key, an incident's name), `{due}`, `{again}` (", fired
again" or ", reopened" for a later occurrence) and `{<field>}` filled in; the first `end` row's `why` says when the
shift ends. Only an open incident or item raises it.

Each pass of the watch, writes on or off, reads the triggers against the ledger (`run`). What one raises (the
occurrence: an incident's firing, an item's opening) raises the shift once, and its exit ends it once: `shift.raised`
and `shift.ended` on the control issue's row (`shift:<trigger>:<occurrence>#raised`), the trigger, the occurrence and
the incident or item it belongs to in its data (`trigger`, `subject`, `ref`), the reason in words. An incident that
fires again after it resolved, or an item reopened after it closed, is a new occurrence (`<row>~<n>`: its n-th firing
again, `data.again`, or reopening, `data.reopened`), and raises the shift anew. With the board's writes on, the reason
is also posted on the control issue, mentioning nobody. While several occurrences stand, the shift stands until each
one's exit has come, and an incident or item already standing raises nothing more. A person's `shift end` ends every
occurrence that stands, and those never raise it again: only the next firing or reopening does, or a new incident or
item. Without a control issue there is no shift.

While a shift stands, admission takes the classes in `keeps` first, then the requests whose kind of work is in
`starts_first`, then the rest, each group in its usual order (core.selection with selection.yml, core.dispatch
without). The WIP, the expedite limit, the windows and the split stay as they are, and nothing is dropped.

The quiet period is measured, not raised: when released work holds less than `quiet.below` of capacity for
`quiet.passes` passes in a row, it is recorded once on the control issue (`shift.quiet`), and with writes on the owner
gets one ask there: start the next project, or a push on debt. The owner answers it with `project` or `debt` on
the control issue (core.control), which closes it with the word (`ask.project`, `ask.debt`); starting either stays
a person's. It ends, recorded (`shift.quiet_ended`), once the share rises again, and an ask still open then closes as
moved. Released work is the open requests that are released and wait on nothing (core.dispatch `ready`);
capacity is `params.wip` with selection.yml, else the slots of the roles that take items.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Callable

import yaml

from mandately.core import asks, schema, selection
from mandately.core.events import Event
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.playbooks import MARKS
from mandately.core.policy import PolicyError, upgraded
from mandately.core.yamlio import yaml_load

if TYPE_CHECKING:
    from mandately.core.control import Levers
    from mandately.core.policy import PolicySet
    from mandately.core.roles import Role

FILE = "shift.yml"
RAISE, END, NONE = "raise", "end", "none"      # a trigger row's verdicts
FACTS = ("incident", "request", "resolved", "closed")
EXIT_FACTS = ("resolved", "closed")     # the state an `end` row names: the exit the page shows
BUDGET, HAS = "budget_", "has_"         # `budget_<service>`, `has_<mark>`
DUE = re.compile(r"^due_within_(\d+)d$")
FIELD = re.compile(r"^[A-Za-z_][\w-]*=\S(?:[^=]*\S)?$")     # `<field>=<value>`, a value such as `sev 1` included
OLD = (True, "on", "exit")      # a trigger's keys before it was rows (YAML 1.1 reads a bare `on` as true)
PLACE = re.compile(r"\{([A-Za-z_][\w-]*)\}")   # `{name}` in a raise row's why
STARTS_FIRST = ("defect", "risk")
KEEPS = ("expedite",)
RAISED, ENDED = "shift.raised", "shift.ended"
QUIET, QUIET_ENDED = "shift.quiet", "shift.quiet_ended"
QUIET_MARK = "shift:quiet"          # the quiet period being counted: passes in a row, and what was recorded
POST_MARK = "shift:post:"           # a step's reason the board did not take yet, by its event id
BOT = asks.ASKER


@dataclass(frozen=True)
class Service:
    name: str
    measures: str
    target: str
    window: str
    owner: str
    alert: str | None = None


@dataclass(frozen=True)
class Trigger:
    name: str
    rows: tuple[dict, ...]          # when / then / why, read by core.selection `decide` over `Facts`
    starts_first: tuple[str, ...]

    @property
    def until(self) -> str:
        """When what it raised ends, in words: its first `end` row's `why`."""
        return next(r["why"] for r in self.rows if r["then"] == END)

    @property
    def exit(self) -> str | None:
        """The state its first `end` row names (`resolved` or `closed`), for the page; None when it names none."""
        when = next(r["when"] for r in self.rows if r["then"] == END)
        return next((n for n, want in map(selection.term, when) if want and n in EXIT_FACTS), None)


@dataclass(frozen=True)
class Quiet:
    below: float                    # a share of capacity, above 0 and at most 1
    passes: int


@dataclass(frozen=True)
class Rules:
    services: dict[str, Service] = field(default_factory=dict)
    triggers: dict[str, Trigger] = field(default_factory=dict)
    starts_first: tuple[str, ...] = STARTS_FIRST
    keeps: tuple[str, ...] = KEEPS
    quiet: Quiet | None = None
    due: str = MARKS["due"]         # the metadata key a due date is read from when the board's is empty (its mark)


# --- the file ---------------------------------------------------------------------------------------------------------
def parse(text: str, is_person: Callable[[str], bool], where: str = FILE) -> Rules:
    """`shift.yml` from its text, checked: its shape against its schema (core.schema, `admin/schemas/shift.yml.json`),
    then what a schema cannot say: each owner a person, each trigger's rows raising it, ending it and catching all, and
    a budget's service. `is_person`: is a name a person in people.yml (never an agent)? Raises PolicyError naming the
    file and the key."""
    try:
        doc = yaml_load(text) or {}
    except yaml.YAMLError as e:
        raise PolicyError(f"{where}: not valid YAML ({e})") from e
    if not isinstance(doc, dict):
        raise PolicyError(f"{where}: must be a mapping at the top")
    for name, spec in (doc.get("triggers") or {}).items() if isinstance(doc.get("triggers"), dict) else ():
        if isinstance(spec, dict) and any(k in spec for k in OLD):
            raise PolicyError(f"{where}: triggers.{name}: a trigger has `rows` now, not `on` and `exit`. "
                              "Write it as rows: the shift's page in the docs shows how")
    try:
        doc = schema.read(FILE, upgraded(where, doc))
    except schema.Invalid as e:
        raise PolicyError(where + str(e)[len(FILE):]) from None
    services = _services(doc.get("services"), is_person, where)
    starts = _kinds(doc.get("starts_first"), STARTS_FIRST)
    keeps = _kinds(doc.get("keeps"), KEEPS)
    triggers = _triggers(doc.get("triggers"), services, starts, where)
    quiet = doc.get("quiet")
    return Rules(services, triggers, starts, keeps,
                 Quiet(float(quiet["below"]), quiet["passes"]) if quiet is not None else None)


def _mapping(raw: object, says: str, where: str) -> dict:
    """A table the file keeps as a mapping, one row per key. The schema reads a list there as the page's rows; the
    engine reads the file's mapping, each row filled (a row left empty that is a mapping reaches here as `{}`)."""
    if raw is not None and (not isinstance(raw, dict) or any(v is None for v in raw.values())):
        raise PolicyError(f"{where}: {says}")
    return raw or {}


def _services(raw: object, is_person: Callable[[str], bool], where: str) -> dict[str, Service]:
    out = {}
    for name, spec in _mapping(raw, "`services` maps each service's name to what it measures and its owner",
                               where).items():
        at = f"{where}: services.{name}"
        owner = spec["owner"].strip()
        if not is_person(owner):
            raise PolicyError(f"{at}.owner: {owner} is not a person in people.yml. Name the owner or someone with a "
                              "right there, never an agent")
        alert = spec.get("alert")
        out[str(name)] = Service(str(name), str(spec["measures"]).strip(), str(spec["target"]).strip(),
                                 str(spec["window"]).strip(), owner, alert.strip() if alert else None)
    return out


def _triggers(raw: object, services: dict[str, Service], starts: tuple[str, ...], where: str) -> dict[str, Trigger]:
    """Each trigger's rows, its schema checked (the shape of a row and of each fact): a row that raises it, a row that
    ends it, a catch-all last row, and the service of each `budget_` fact listed with its alert."""
    out = {}
    for name, spec in _mapping(raw, "`triggers` maps each trigger's name to its `rows`", where).items():
        at = f"{where}: triggers.{name}.rows"
        rows = tuple({"when": [str(t).strip() for t in r.get("when") or []], "then": r["then"], "why": r["why"].strip()}
                     for r in spec["rows"])
        if rows[-1]["when"]:
            raise PolicyError(f"{at}: the last row catches all (`when: []`)")
        for verdict, does in ((RAISE, "raises the shift"), (END, "ends what it raised: its exit")):
            if not any(r["then"] == verdict for r in rows):
                raise PolicyError(f"{at}: a row says `then: {verdict}`, where an incident or item {does}")
        for i, r in enumerate(rows):
            for t in r["when"]:
                fact = selection.term(t)[0]
                service = fact[len(BUDGET):] if fact.startswith(BUDGET) else None
                if service is not None and service not in services:
                    raise PolicyError(f"{at}[{i}].when: `{t}`: {service} is not a service in `services`")
                if service is not None and not services[service].alert:
                    raise PolicyError(f"{where}: services.{service}.alert: the trigger {name} reads this service's "
                                      "budget, so the service names its alert")
        out[str(name)] = Trigger(str(name), rows, _kinds(spec.get("starts_first"), starts))
    return out


def _kinds(raw: object, default: tuple[str, ...]) -> tuple[str, ...]:
    """A list of kinds of work or classes, its schema checked: each once, in order; `default` without one."""
    return default if raw is None else tuple(dict.fromkeys(raw))


# --- what stands, read from the ledger --------------------------------------------------------------------------------
@dataclass
class Shift:
    """The shift that stands now, read from the control issue's row: the occurrences the rules raised and their
    triggers' ends not yet come, and a person's `shift` with no `shift end` after it."""
    issue: str | None = None
    open: dict[tuple[str, str], Transition] = field(default_factory=dict)   # (trigger, occurrence) -> its raise
    word: Transition | None = None      # a person's `shift` that stands
    starts_first: tuple[str, ...] = ()
    keeps: tuple[str, ...] = KEEPS

    @property
    def standing(self) -> bool:
        return bool(self.open or self.word)

    def group(self, klass: object, kind: object) -> int:
        """Where a request goes in admission while the shift stands: 0 its class keeps its place, 1 its kind of work
        starts first, 2 the rest; 0 for every request when nothing stands."""
        if not self.standing:
            return 0
        return 0 if klass in self.keeps else 1 if kind in self.starts_first else 2


def standing(issue: str | None, ledger: Ledger, rules: Rules | None, levers: Levers | None = None) -> Shift:
    """The shift on the control issue `issue` now: read from the rules and data of its row's steps, never the
    reasons."""
    rules = rules or Rules()
    out = Shift(issue, keeps=rules.keeps)
    row = ledger.get(f"board:{issue}") if issue else None
    if row is None:
        return out
    for t in ledger.transitions(row.id):
        step = step_of(t)
        if step and step[2] == "raised":
            out.open[step[:2]] = t
        elif step:
            out.open.pop(step[:2], None)
    out.word = levers.shift if levers is not None else None
    kinds = [k for trig, _ in out.open for k in _starts(trig, rules)] + (list(rules.starts_first) if out.word else [])
    out.starts_first = tuple(dict.fromkeys(kinds))
    return out


def step_of(t: Transition) -> tuple[str, str, str] | None:
    """(trigger, occurrence, `raised` or `ended`) of a shift step on the control issue's row, from its data; None for
    any other transition. The report reads shifts by this (core.outcomes)."""
    if t.rule not in (RAISED, ENDED) or "trigger" not in t.data:
        return None
    return t.data["trigger"], t.data["subject"], "raised" if t.rule == RAISED else "ended"


def _starts(trigger: str, rules: Rules) -> tuple[str, ...]:
    t = rules.triggers.get(trigger)
    return t.starts_first if t else rules.starts_first


def raised_ever(issue: str, ledger: Ledger) -> set[tuple[str, str]]:
    """Every (trigger, occurrence) that raised the shift once: none raises it again. A firing or reopening after its
    exit is another occurrence (`occurrence`), so this never keeps the incident or item itself from raising it."""
    return {step[:2] for t in ledger.transitions(f"board:{issue}") if t.rule == RAISED and (step := step_of(t))}


_AGAIN = re.compile(r"~(?P<n>[0-9]+)$")


def occurrence(row: Row) -> str:
    """The occurrence an incident or item row stands for now: its id (an item's key), and after it fired again or was
    reopened, `~<n>` for the n-th time."""
    ref = row.id.removeprefix("board:") if row.kind == "request" else row.id
    n = len(row.data.get("again") or []) if row.kind == "incident" else int(row.data.get("reopened") or 0)
    return f"{ref}~{n}" if n else ref


def base(subject: str) -> str:
    """The incident's row id or the item's key an occurrence made from its row (`occurrence`) belongs to; a step
    carries it as data, `ref`."""
    return _AGAIN.sub("", subject)


def _again(subject: str, incident: bool) -> str:
    return "" if not _AGAIN.search(subject) else ", fired again" if incident else ", reopened"


# --- the triggers, read against the ledger ----------------------------------------------------------------------------
class Facts(dict):
    """The facts a trigger's rows read of one incident or item (the module doc), each computed when a row first reads
    it; `now` for `due_within_<n>d`."""

    def __init__(self, row: Row, rules: Rules, now: datetime):
        super().__init__()
        self.row, self.rules, self.now = row, rules, now

    def __missing__(self, name: str) -> bool:
        r, got = self.row, False
        if name in FACTS:
            got = r.kind == name if name in ("incident", "request") else \
                r.state == "resolved" if name == "resolved" else r.closed is not None
        elif name.startswith(BUDGET):
            alert = self.rules.services[name[len(BUDGET):]].alert
            got = r.kind == "incident" and alert in (r.data.get("key"), r.data.get("name"))
        elif name.startswith(HAS):
            got = _marked(field_of(r, name[len(HAS):]))
        elif (m := DUE.match(name)) is not None:
            due = due_of(r, self.rules)
            got = due is not None and due - self.now <= timedelta(days=int(m.group(1)))
        elif FIELD.match(name):
            key, _, value = name.partition("=")
            got = str(field_of(r, key) or "").strip().lower() == value.strip().lower()
        self[name] = got
        return got


def field_of(row: Row, key: str) -> object:
    """A field of an incident or item, as a trigger's rows read it: its board metadata, else its own data."""
    md = row.data.get("metadata") or {}
    return md[key] if key in md else row.data.get(key)


def due_of(row: Row, rules: Rules) -> datetime | None:
    """An item's due date: the board's, else its `due` mark's (playbooks.yml `marks`)."""
    v = row.data.get("due_date") or (row.data.get("metadata") or {}).get(rules.due)
    return selection._when(v) if v else None


def decide(trigger: Trigger, row: Row, rules: Rules, now: datetime) -> tuple[str, dict]:
    """(`raise`, `end` or `none`, the deciding row) of `trigger`'s rows for the incident or item `row`."""
    verdict, got, _ = selection.decide(list(trigger.rows), Facts(row, rules, now))
    return str(verdict), got


def raises(trigger: Trigger, rules: Rules, rows: list[Row], now: datetime) -> dict[str, str]:
    """What `trigger` raises now among `rows` (the open incidents and items): occurrence -> what it is, in words (its
    raise row's `why`, filled in)."""
    out = {}
    for r in rows:
        verdict, got = decide(trigger, r, rules, now)
        if verdict == RAISE:
            occ = occurrence(r)
            out[occ] = _said(got["why"], r, occ, rules)
    return out


def _said(why: str, row: Row, occ: str, rules: Rules) -> str:
    """A raise row's `why` with its places filled in (the module doc); a place with nothing to fill stays as written."""
    name = row.data.get("name") or row.id if row.kind == "incident" else row.id.removeprefix("board:")
    due = due_of(row, rules)
    words = {"name": name, "ref": name, "again": _again(occ, row.kind == "incident"),
             "due": f"{due.day} {due:%B %Y}" if due is not None else None}

    def fill(m: re.Match) -> str:
        v = words[m[1]] if m[1] in words else field_of(row, m[1])
        return m[0] if v is None else str(v)
    return PLACE.sub(fill, why)


def row_of(ref: str, ledger: Ledger) -> Row | None:
    """The incident or item `ref` (`base`, a step's data `ref`): an incident by its row id, an item by its key."""
    return ledger.get(ref if ":" in ref else f"board:{ref}")


def at_exit(trigger: Trigger, ref: str, ledger: Ledger, rules: Rules, now: datetime) -> str | None:
    """Has the incident or item `ref` (`base`) reached the trigger's exit (its rows say `end`)? Its state in words, or
    None while it stands. One gone from the ledger has reached it: no row is left to read."""
    r = row_of(ref, ledger)
    if r is None:
        return "gone from the ledger"
    if decide(trigger, r, rules, now)[0] != END:
        return None
    return "closed" if r.kind == "request" and r.closed is not None else r.state


def _marked(v: object) -> bool:
    return v not in (None, "") and str(v).strip().lower() not in ("false", "no", "0", "off")


# --- a pass -----------------------------------------------------------------------------------------------------------
@dataclass
class Result:
    shift: Shift = field(default_factory=Shift)
    steps: list[str] = field(default_factory=list)      # the reasons recorded on this pass
    lines: list[str] = field(default_factory=list)      # what the shift does now, for the pass line of `mand watch`
    failed: list[str] = field(default_factory=list)     # posts the board did not take, tried again: "<what>: <why>"


Post = Callable[..., tuple]     # the watch's ask poster: (ref, text, who, ask)


def run(policy: PolicySet, ledger: Ledger, register: list[Role], levers: Levers, now: datetime, board=None,
        post: Post | None = None, writes: bool = False) -> Result:
    """One pass: end what reached its exit or a person's `shift end`, raise what a trigger's rows raise, measure the
    quiet period, and with `writes` post each step on the control issue. The shift that stands after it."""
    issue = levers.issue
    rules: Rules | None = policy.shift
    res = Result(Shift(issue, keeps=(rules or Rules()).keeps))
    if not issue or ledger.get(f"board:{issue}") is None:
        return res
    now_rules = rules or Rules()
    st = standing(issue, ledger, now_rules, levers)
    ever = raised_ever(issue, ledger)
    open_ = [r for kind in ("incident", "request") for r in ledger.rows(kind=kind) if r.closed is None] \
        if now_rules.triggers else []
    for name, trig in now_rules.triggers.items():         # raised first: a `shift end` ends only what stood before it
        for subject, what in sorted(raises(trig, now_rules, open_, now).items()):
            if (name, subject) in ever or any(k == name and t.data["ref"] == base(subject)
                                              for (k, _), t in st.open.items()):
                continue                        # raised once, or the same incident or item stands already
            head = "The shift stands on, now also because" if st.standing else "The shift starts:"
            why = (f"{head} `{name}` raised it: {what}. {_kinds_phrase(trig.starts_first)} first, "
                   f"{_keeps_phrase(now_rules.keeps)}, until {trig.until}.")
            _step(RAISED, name, subject, base(subject), why, issue, ledger, now, res, writes)
            st = standing(issue, ledger, now_rules, levers)
    end = levers.shift_end
    for (trig, subject), t in sorted(st.open.items()):
        why, ref = None, t.data["ref"]
        if end is not None and end.at >= t.at:
            again = "it fires again" if ref.startswith("incident:") else "it is reopened"
            why = f"{end.actor} said `shift end` on {issue}, so `{trig}` ends, and " \
                  f"{_subject(ref, ledger)} does not raise it again until {again}."
        elif trig not in now_rules.triggers:
            why = f"`{trig}` is no longer in {FILE}, so the shift it raised ends."
        elif (state := at_exit(now_rules.triggers[trig], ref, ledger, now_rules, now)) is not None:
            why = f"`{trig}` reached its exit: {_subject(ref, ledger)} is {state}."
        if why is None:
            continue
        left = sorted({k for k, s in standing(issue, ledger, now_rules).open if (k, s) != (trig, subject)})
        why += f" The shift stands on for {_and(f'`{k}`' for k in left)}." if left else \
            f" The shift stands on: {levers.shift.actor} said `shift` on {issue}." if levers.shift is not None else \
            " The shift ends: admission goes back to its usual order."
        _step(ENDED, trig, subject, ref, why, issue, ledger, now, res, writes)
    res.shift = standing(issue, ledger, now_rules, levers)
    if res.shift.open:
        names = _and(sorted({f"`{k}`" for k, _ in res.shift.open}))
        res.lines.append(f"Shift on {issue}, raised by {names}: {_kinds_phrase(res.shift.starts_first)} first, "
                         f"{_keeps_phrase(res.shift.keeps)}.")
    if writes and board is not None:
        _post_steps(issue, board, ledger, res)
    if rules is not None and rules.quiet is not None:
        _quiet_pass(rules.quiet, policy, ledger, register, levers, issue, now, post if writes else None, res)
    return res


def _step(rule: str, trig: str, subject: str, ref: str, reason: str, issue: str, ledger: Ledger, now: datetime,
          res: Result, writes: bool) -> None:
    """Record one step on the control issue's row, once, for the occurrence `subject` of the incident or item `ref`;
    with `writes`, keep its reason to post there."""
    row = ledger.get(f"board:{issue}")
    event = f"shift:{trig}:{subject}#{'raised' if rule == RAISED else 'ended'}"
    if ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state, event=event,
                                verdict="record", rule=rule, reason=reason,
                                data={"trigger": trig, "subject": subject, "ref": ref})):
        res.steps.append(reason)
        if writes:
            ledger.set_mark(f"{POST_MARK}{event}", reason)


def _post_steps(issue: str, board, ledger: Ledger, res: Result) -> None:
    """Post each step's reason the board has not taken yet on the control issue, mentioning nobody, oldest first."""
    if board is None:
        return
    for name, text in sorted(ledger.marks(POST_MARK).items()):
        try:
            board.comment(issue, text)
        except NotImplementedError:
            return                              # this board cannot write: it waits
        except Exception as err:  # noqa: BLE001 - a post the board refused is tried again on the next pass
            res.failed.append(f"the shift on {issue}: {err}")
            return
        ledger.set_mark(name, None)


# --- the quiet period -------------------------------------------------------------------------------------------------
def load(policy: PolicySet, ledger: Ledger, register: list[Role], levers: Levers) -> tuple[int, int]:
    """(released work, capacity): the open requests that are released and wait on nothing (not the control issue nor a
    sub-issue of other work, core.intake `sub_issue`), and `params.wip` with selection.yml, else the slots of the roles
    that take items."""
    from mandately.core import dispatch, intake  # it reads this module through core.control
    work = sum(1 for r in ledger.rows(kind="request", open_only=True) if r.closed is None and not intake.sub_issue(r)
               and r.id != f"board:{levers.issue}" and dispatch.ready(r, None, policy, ledger))
    wip = ((policy.selection or {}).get("params") or {}).get("wip")
    cap = wip if wip is not None else sum(levers.slots(r) for r in register if r.takes_items)
    return work, int(cap)


def _quiet_pass(q: Quiet, policy: PolicySet, ledger: Ledger, register: list[Role], levers: Levers, issue: str,
                now: datetime, post: Post | None, res: Result) -> None:
    """Count the passes in a row released work stays below `q.below` of capacity; record the quiet period once at
    `q.passes`, ask the owner once, and end it when the share rises again."""
    work, cap = load(policy, ledger, register, levers)
    st = json.loads(ledger.marks(QUIET_MARK).get(QUIET_MARK) or "{}")
    if st.get("at") == now.isoformat():
        return                                  # this pass counted already
    row = ledger.get(f"board:{issue}")
    share = f"{work} of {cap}"
    if cap <= 0 or work / cap >= q.below:
        if st.get("event"):
            reason = f"The quiet period ends: released work holds {share} slots, at or above {_pct(q.below)}."
            ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                                     event=f"{st['event']}#ended", verdict="record", rule=QUIET_ENDED, reason=reason))
            res.steps.append(reason)
            ask = ledger.get(st["ask"]) if st.get("ask") else None
            if ask is not None and ask.closed is None:
                asks.moot(ask, "The quiet period ended first: released work rose again.", now,
                          f"{st['event']}#ask-moved", ledger)
        ledger.set_mark(QUIET_MARK, None)
        return
    st = {**st, "at": now.isoformat(), "since": st.get("since") or now.isoformat(),
          "passes": int(st.get("passes") or 0) + 1}
    if st["passes"] >= q.passes and not st.get("event"):
        st["event"] = f"shift:quiet@{st['since']}"
        reason = (f"Quiet: released work held {share} slots, under {_pct(q.below)} of capacity, for {st['passes']} "
                  "passes in a row. The owner is asked what starts next.")
        ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state, event=st["event"],
                                 verdict="record", rule=QUIET, reason=reason))
        res.steps.append(reason)
    if st.get("event") and not st.get("ask") and post is not None:
        made, why = asks.post(_quiet_ask(q, policy, issue, share, st["passes"]),
                              Event("board", "shift", now, issue, BOT, id=st["event"]), QUIET, now, post, ledger)
        if made is not None:
            st["ask"] = made.id
        if why:
            res.failed.append(f"{issue}: {why}")
    ledger.set_mark(QUIET_MARK, json.dumps(st, sort_keys=True))


def _quiet_ask(q: Quiet, policy: PolicySet, issue: str, share: str, passes: int) -> asks.Ask:
    who = [p for p in policy.owner if not policy.is_agent(p)]
    return asks.Ask(ref=issue, needs="owner", who=who,
                    what=f"Released work holds {share} slots: what starts next?",
                    why=f"It has stayed under {_pct(q.below)} of capacity for {passes} passes in a row, and your rules "
                        f"ask you then ({FILE}: quiet).",
                    options=[("project", "you file and release the next project"),
                             ("debt", "you release a push on debt")],
                    recommended="none", none_because="which comes next is yours: the ledger shows the room, not what "
                                                     "matters more",
                    if_no_answer="the released work goes on as it is. Nobody is asked again until released work rises "
                                 "and falls again.",
                    own_replies=True)


# --- words ------------------------------------------------------------------------------------------------------------
def _and(items) -> str:
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def _kinds_phrase(kinds, capital: bool = True) -> str:
    """"Defects and risks start", as a sentence starts (`capital`) or inside one."""
    words = [k if k == "debt" else f"{k}s" for k in kinds]
    out = f"{_and(words)} {'starts' if words == ['debt'] else 'start'}" if words else "nothing starts"
    return out[:1].upper() + out[1:] if capital else out


def _keeps_phrase(keeps) -> str:
    keeps = [f"`{k}`" for k in keeps]
    if not keeps:
        return "no class keeps its place"
    return f"{_and(keeps)} {'keeps its' if len(keeps) == 1 else 'keep their'} place"


def _subject(ref: str, ledger: Ledger) -> str:
    """The incident or item `ref` (`base`) as a person reads it: the incident by its alert's name, an item by its
    key."""
    if not ref.startswith("incident:"):
        return ref
    row = ledger.get(ref)
    return f"the incident {(row.data.get('name') if row else None) or ref}"


def _pct(share: float) -> str:
    return f"{round(share * 100)}%"

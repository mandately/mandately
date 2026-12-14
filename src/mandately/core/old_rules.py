# SPDX-License-Identifier: BUSL-1.1
"""The rules files' older formats, read once (core.policy RULES_STEPS): what each step to a newer format changes. The
old words stay here and nowhere else, as the ledger's old event id shapes stay in core.migrations. They are the
operating team's (the one team on format 1, from the pre-release, main at 1249ec9); the first release after 0.1.0
reads format 1 no more, and its step goes with it.

Format 2 (STK-3626): the selection facts that read one team's board metadata words are terms of the one metadata
operator (core.selection OPERATOR), and the facts named after class letters have the names STK-3333 gave them. A row of
format 1 that names one reads as the rows that say the same with the operator: a fact that held when any one of several
terms held gives one row per term, in its place and with its verdict and why, so the first that holds decides as the
one row did; `not` of it puts each term's `not` in the one row. A file of format 2 that names an old fact is refused,
naming what replaces it (`named`). `mand upgrade --apply` writes the new rows into the file.

Format 3 (STK-3634): lifecycle.yml's `waits` (`holds`, `box`, `merge`), `landing` (`holds`, `leaves`) and `main.holds`
are rows read by core.selection `decide`, where format 2 listed names the engine read in an order of its own. Each name
reads as the row it stood for (`TO_3`): `holds` and `box` in the order the engine read them (after, date, parked,
person, then above), `merge` as the merge check read them (cancelled, parked, land_after), `landing` in the list's
order; `answers` is no list of its own any more but the `not` terms of the park's and the person's rows (`release`:
`not released_since_park`, `not released_since_wait`; `closed`: `not named_closed`); `same_check` holds a change no
person opened. A list left out stays out: the default pack's rows stand for it, as its list did, unless the file's own
`answers` changes the rows its waits read.
"""
from __future__ import annotations

import itertools

NOT = "not "
# Format 1's facts, each as the rows of terms that say it now: any one row of terms holds (each of its terms holding).
# The metadata words are the control plane's (cp/selection.py:44-190, the registry the operating team's rows were
# copied from).
TO_2: dict[str, tuple[tuple[str, ...], ...]] = {
    "human_task": (("metadata.ledger_kind in [ship, ask, accept]",), ("metadata.ship",)),
    "host_session": (("metadata.host_session is true",),),
    "host_lane": (("metadata.host_session is true",),),   # its lane was the issue's own metadata, as host_session
    "shipper_train": (("metadata.train_members",),),
    "parked": (("start_to_come",),),                      # it read the start date, never the `parked` mark
    "evaluate_title": (("holder.title starts evaluate:",),),
    "size_listed": (("metadata.size in params.auto_release.sizes",),),
    "recommends_expedite": (("metadata.recommended_class is expedite",),),
    "defect": (("mark.kind is defect",),),
    "routed_ready": (("metadata.ledger_kind", "not mark.parked", "not mark.waits_on"),),
    # the class sets became classes.yml attributes (STK-3333)
    "delegation_de": (("delegation_on",),), "impact_de": (("impact_alone",),), "impact_abc": (("impact_on_word",),),
}


def _term(t: str) -> tuple[str, bool]:
    return (t[len(NOT):].strip(), False) if t.startswith(NOT) else (t.strip(), True)


def _ways(t: object) -> list[tuple]:
    """The rows of terms one `when` term of format 1 reads as, any one of them holding: an old fact's rows, and `not`
    of it every row's terms' `not`s together, one row for each way through."""
    name, want = _term(t) if isinstance(t, str) else (None, True)
    if name not in TO_2:
        return [(t,)]
    neg = lambda x: x[len(NOT):] if x.startswith(NOT) else NOT + x
    return list(TO_2[name]) if want else list(itertools.product(*[[neg(x) for x in r] for r in TO_2[name]]))


def rows(table: list) -> list:
    """A table's rows of format 1, said in format 2: a row that names an old fact becomes a row for each way its
    terms read, in its place, with its verdict and why, so the first that holds decides as the one row did."""
    out = []
    for row in table:
        when = row.get("when") if isinstance(row, dict) and isinstance(row.get("when"), list) else []
        ways = [_ways(t) for t in when]
        out += [row] if all(w == [(t,)] for w, t in zip(ways, when)) else \
            [{**row, "when": list(dict.fromkeys(x for c in combo for x in c))} for combo in itertools.product(*ways)]
    return out


def to_2(name: str, doc: dict) -> list:
    """The step to format 2: selection.yml's tables, each row that names an old fact said with the operator."""
    return [((t,), rows(v)) for t, v in doc.items() if name == "selection.yml" and isinstance(v, list) and rows(v) != v]


def named(doc: dict) -> str | None:
    """The first row of a selection.yml in the newest format that names a fact of format 1, as a mistake that names
    what replaces it; None when there is none."""
    for table, i, name in ((t, i, _term(x)[0]) for t, v in doc.items() if isinstance(v, list) for i, r in enumerate(v)
                           if isinstance(r, dict) and isinstance(r.get("when"), list) for x in r["when"]
                           if isinstance(x, str)):
        if name in TO_2:
            alt = " or, in a row of its own, ".join(", ".join(f"`{x}`" for x in r) for r in TO_2[name])
            return f"{table}[{i}]: `{name}` is no longer a fact: say {alt} (`mand upgrade --apply` writes the rows)"
    return None


LIFECYCLE = "lifecycle.yml"
NONE = "none"                   # the catch-all row's verdict in format 3's tables: nothing holds
# Format 2's names, each as the row of format 3 it stood for, by table (`answers` given apart: `rows_3`).
TO_3: dict[str, dict[str, dict]] = {
    "waits": {
        "after": {"when": ["after_open"], "then": "after",
                  "why": "an issue its after mark names is still open"},
        "date": {"when": ["day_to_come"], "then": "date", "why": "its day is still to come"},
        "parked": {"when": ["parked_mark", "not released_since_park"], "then": "parked",
                   "why": "it is parked"},
        "person": {"when": ["person_wait", "not released_since_wait", "not named_closed"], "then": "person",
                   "why": "it waits on someone"},
        "above": {"when": ["above_waits"], "then": "above", "why": "open work above it waits"}},
    "merge": {
        "cancelled": {"when": ["ended_undone"], "then": "cancelled",
                      "why": "its issue ended undone: it does not merge"},
        "parked": {"when": ["parked_mark", "not released_since_park"], "then": "parked",
                   "why": "its issue is parked: it merges once that ends"},
        "land_after": {"when": ["land_after_to_come"], "then": "land_after",
                       "why": "its land_after mark's day is still to come"},
        "trial": {"when": ["mark.public_pr"], "then": "trial",
                  "why": "a trial of an outside pull request: the import brings it in after the public merge"}},
    "landing.holds": {
        "change": {"when": ["change_open"], "then": "change", "why": "a change that names it is still open"},
        "pass": {"when": ["pass_owed"], "then": "pass", "why": "a commit the Reviewer passed no change carries yet"},
        "more_lands": {"when": ["more_lands"], "then": "more_lands",
                       "why": "its more_lands mark: another change lands"},
        "sub_issue": {"when": ["sub_issue_open"], "then": "sub_issue", "why": "a sub-issue of it is open"},
        "step": {"when": ["step_open"], "then": "step", "why": "a person's step on it is open"},
        "action": {"when": ["action_unstepped"], "then": "action",
                   "why": "its consent names an action, and no person's step that carries it out is done"},
        "ask": {"when": ["ask_open"], "then": "ask", "why": "an ask on a request with sub-issues is open"},
        "run": {"when": ["run_live"], "then": "run", "why": "an agent's run on work that closes by its items is live"},
        "quiet": {"when": ["quiet_time"], "then": "quiet",
                  "why": "a sub-issue of it closed, an ask on it was answered or its own change merged less than "
                         "quiet_min ago"},
        "exit_check": {"when": ["exit_waits"], "then": "exit_check", "why": "a phase's exit rows say it waits"}},
    "landing.leaves": {
        "host": {"when": ["host_work"], "then": "host", "why": "host-session work: its session closes it"},
        "parked": {"when": ["parked_stands"], "then": "parked", "why": "parked work: a person unparks or closes it"},
        "planned": {"when": ["planned"], "then": "planned", "why": "a request with a plan closes by its items"},
        "epic": {"when": ["epic"], "then": "epic", "why": "an epic closes by its builds"},
        "unreleased": {"when": ["not released"], "then": "unreleased",
                       "why": "not released before the change merged: the change is another's"}},
    "main.holds": {
        "same_check": {"when": ["not own_change"], "then": "same_check",
                       "why": "an agent's change red only where main is red"}},
}
CATCH_3 = {"waits": "nothing holds it", "box": "nothing keeps its test box", "merge": "nothing keeps it from merging",
           "landing.holds": "nothing holds its close", "landing.leaves": "a merge moves and closes it",
           "main.holds": "a red main holds nothing"}
ANSWERS = ("release", "closed")         # format 2's `waits.answers` where a file left it out
UNANSWERED = {"release": ("not released_since_park", "not released_since_wait"), "closed": ("not named_closed",)}


# Format 2's lists of names, each with its table in TO_3 and, for a file whose `answers` changes their rows, the list it
# reads when it has none (the default pack's)
LISTS_3 = ((("waits", "holds"), "waits", tuple(TO_3["waits"])), (("waits", "box"), "box", ("after",)),
           (("waits", "merge"), "merge", tuple(TO_3["merge"])), (("landing", "holds"), "landing.holds", ()),
           (("landing", "leaves"), "landing.leaves", ()), (("main", "holds"), "main.holds", ()))


def at_path(doc, path: tuple[str, ...]):
    """The value at `path` in a rules file's mapping, None where a key or a mapping is missing."""
    for key in path:
        doc = doc.get(key) if isinstance(doc, dict) else None
    return doc


def _names(v) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def rows_3(table: str, names, answers=ANSWERS) -> list[dict]:
    """Format 2's list of `names` for `table` (`waits` for holds and box, `merge`, `landing.holds`, `landing.leaves`,
    `main.holds`) as format 3's rows, the catch-all last; `answers`, format 2's, drops the `not` terms of what it did
    not list (UNANSWERED)."""
    named, gone = TO_3["waits" if table == "box" else table], {t for a, ts in UNANSWERED.items() if a not in answers
                                                                 for t in ts}
    order = list(named) if table in ("waits", "box", "merge") else list(dict.fromkeys(names))
    return [*({**named[n], "when": [t for t in named[n]["when"] if t not in gone]} for n in order
              if n in names and n in named), {"when": [], "then": NONE, "why": CATCH_3[table]}]


def to_3(name: str, doc: dict) -> list:
    """The step to format 3: lifecycle.yml's lists of names as rows, `waits.answers` taken out (None)."""
    if name != LIFECYCLE:
        return []
    answers = at_path(doc, ("waits", "answers"))
    given = _names(answers)
    return [*((path, rows_3(table, v if _names(v) else default, answers if given else ANSWERS))
              for path, table, default in LISTS_3 if _names(v := at_path(doc, path)) or (given and default and v is None)),
            *([(("waits", "answers"), None)] if "answers" in (at_path(doc, ("waits",)) or {}) else [])]


# Format 4 (STK-3630): routing.yml's routes as rows read by core.selection `decide`, each fact `<fact> is <value>`, or
# `<fact> in [a, b]` for a list of values (any one holds).
ROUTE_FACTS = ("role", "kind", "lane", "repository")


def _route_rows(routes: list) -> list:
    out = []
    for r in routes:
        vals = {f: r[f] if isinstance(r[f], list) else [r[f]] for f in ROUTE_FACTS
                if isinstance(r, dict) and r.get(f) is not None}
        if not isinstance(r, dict) or "when" in r or not all(vals.values()):
            out.append(r)                       # a row the schema then names the mistake of
            continue
        rest = {k: v for k, v in r.items() if k not in (*ROUTE_FACTS, "agent")}
        out.append({"when": [f"{f} is {v[0]}" if len(v) == 1 else f"{f} in [{', '.join(map(str, v))}]"
                             for f, v in vals.items()], "then": r.get("agent"),
                    "why": ", ".join(f"{f} {' or '.join(map(str, v))}" for f, v in vals.items()), **rest})
    return out


# What core.selection `row_wait` read by name before format 4: a person's task and a host session's work wait on no
# agent.
NO_AGENT = [{"when": ["metadata.ledger_kind in [ship, ask, accept]"], "then": "wait", "why": "a task for a person"},
            {"when": ["metadata.ship"], "then": "wait", "why": "a task for a person"},
            {"when": ["metadata.host_session is true"], "then": "wait", "why": "host-session work: a session's"}]


def to_4(name: str, doc: dict) -> list:
    """The step to format 4: routing.yml's routes as `when / then / why` rows; a selection.yml with the control plane's
    tables names what waits on no agent by its metadata as rows (`params.waits_on_no_agent.rows`)."""
    routes = doc.get("routes") if name == "routing.yml" else None
    if isinstance(routes, list) and _route_rows(routes) != routes:
        return [(("routes",), _route_rows(routes))]
    spec = (doc.get("params") or {}).get("waits_on_no_agent") or {}
    if name == "selection.yml" and "admission" in doc and "rows" not in spec:
        return [(("params", "waits_on_no_agent"), {**spec, "rows": NO_AGENT})]
    return []


# Format 5 (STK-3635): a reaction row (lifecycle.yml `reactions`, `run.wakes`, a state's `limits`) is rows of `when /
# then / why` read by core.selection `decide`, where format 4 named its fact (`on`), its filters (`kinds`, `states`,
# `work`, `routes`, `held`, and change.waits' reasons in `why`), its holds (`unless`) and its acts as keys. A filter is
# a term of the one operator over the fact's field (`state in [built]`), a hold `not <hold>`, the acts `then`; `run_since`
# is the first of two rows, `then: nobody` (the act recorded, nobody reached), before the act's. The timing keys stay.
# As formats 2 to 4, it is the operating team's: the first release after 0.1.0 reads formats 1 to 4 no more, and steps
# 2 to 5 go with them.
FIELDS_5 = (("kinds", "kind"), ("states", "state"), ("work", "work"), ("routes", "route"), ("held", "held"),
            ("why", "waits"))
ACTS_5 = ("move", "wake", "ask", "assign", "stop", "restore", "adopt")
RUN_HOLDS_5 = ("paused", "usage_stopped", "control_cancelled", "on_hold", "run_going")   # format 4's `run.wakes` holds
NOBODY, SINCE = "nobody", "a run of whom it would reach started on it since"


def _field(field: str, values) -> str:
    return f"{field} is {values[0]}" if len(values) == 1 else f"{field} in [{', '.join(map(str, values))}]"


def reaction_rows(spec: dict, why: str) -> list[dict]:
    """A reaction of format 4 (`on`, its filters, `unless`, its acts) as format 5's rows: with `run_since`, the row
    that records its act reaching nobody first (any other act stays: a move still moves), then the act's own."""
    when = [*([spec["on"].replace(".", "_")] if spec.get("on") else []),
            *(_field(f, spec[k]) for k, f in FIELDS_5 if spec.get(k)),
            *([f"held only [{', '.join(map(str, spec['held_only']))}]"] if spec.get("held_only") else [])]
    holds = [h for h in spec.get("unless") or () if h != "run_since"]
    acts = [f"{a} {spec[a]}" for a in ACTS_5 if spec.get(a)]
    act = {"when": [*when, *(f"not {h}" for h in holds)], "then": acts[0] if len(acts) == 1 else acts, "why": why}
    if "run_since" not in (spec.get("unless") or ()):
        return [act]
    kept = [a for a in acts if not a.startswith(("wake ", "assign "))]
    return [{"when": [*when, "run_since", *(f"not {h}" for h in holds if h != "run_going")],
             "then": [*kept, NOBODY] if kept else NOBODY, "why": SINCE}, act]


SAID_5 = ("on", "unless", "role", "empty", "held_only", *(k for k, _ in FIELDS_5), *ACTS_5)     # what format 5's rows say


def _row_5(spec: dict, why: str) -> dict:
    """A row of format 4 as format 5's: its rows, its timing keys, and any other key as it is, which the schema then
    names as one a row does not take."""
    rows = reaction_rows(spec, why)
    keep = {k: v for k, v in spec.items() if k not in SAID_5 and v is not None}
    return {**rows[0], **keep} if len(rows) == 1 else {"rows": rows, **keep}


def to_5(name: str, doc: dict) -> list:
    """The step to format 5: lifecycle.yml's reactions, `run.wakes` and each state's `limits` as rows (a row's `why`
    says what it does; edit it to say why)."""
    if name != LIFECYCLE:
        return []
    ons = {n: {("on" if k is True else k): v for k, v in s.items()} for n, s in (doc.get("reactions") or {}).items()
           if isinstance(s, dict) and ("on" in s or True in s)}       # a bare `on`, which YAML 1.1 reads as true
    out, wakes = [(("reactions", n), _row_5(s, f"{n}: {s['on']}")) for n, s in ons.items()], at_path(doc, ("run", "wakes"))
    out += [(("run", "wakes", n), _row_5({**s, "on": "run.ended", "wake": s["role"], "within_h": 24,
                                          "unless": list(dict.fromkeys([*RUN_HOLDS_5, *(["left_something"] if s.get(
                                              "empty") else []), *(s.get("unless") or ())]))}, f"{n}: run.ended"))
            for n, s in (wakes if isinstance(wakes, dict) else {}).items() if isinstance(s, dict) and "role" in s]
    for block, spec in doc.items():
        for state, s in ((spec or {}).get("states") or {}).items() if isinstance(spec, dict) else ():
            rows = (s or {}).get("limits") if isinstance(s, dict) else None
            if rows and any(isinstance(r, dict) and "wake" in r for r in rows):     # the state whole: a state is often
                out.append(((block, "states", state), {**s, "limits": [     # one mapping on its lines, its keys in it
                    _row_5(r, f"{block} in {state}") if "wake" in r else r for r in rows]}))
    return out

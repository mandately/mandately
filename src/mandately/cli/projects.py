# SPDX-License-Identifier: BUSL-1.1
"""Now > Projects on the stack's page (STK-3716; UI6, UI7 and UI25 in the operating company's
docs/operating-company-runbook/11_ui_gaps.md, the canvas's AppProjects): each project the watch has read, from the
ledger it writes, never counted here.

`data(...)` reads, over the snapshot (core.reads), for the signed-in person:

- projects: each project as core.projects `read` gives it (its stage and moves, its outcome list with each item's path
  and state, true, in work, waiting, dropped or no path, the checks' findings, the asks on its list, its zoom and
  changes), with
  - block: its `## Outcomes` block as the watch last read it from the board (core.checks `note`, read by core.playbooks
    `block`): the stage it says, which a move the board's writes have not written yet leaves behind the project's, and
    whether it is still headed `## Initiative`, the heading before STK-3055, which reads the same (STK-4503);
  - move: what moves it on from its stage and whether the person may say it (core.projects `mover`), with the people
    who may (`holders`), so the page says "<stage> ends when <who> says <word>";
  - burnup: outcome items over time, per week the items done of the list (`burnup`);
  - matrices: the matrix of each epic as a grid (`matrices`): rows its project's inventory lines for its outcome item,
    columns its playbook's definition of done with its project's own (core.phases `columns`), each cell as the `plan`
    tool posted it (core.plans `mapped`, `data.matrix`), and what keeps it from being full (core.phases `matrix_gaps`);
  - milestones: its named checkpoints as its block last said, each with its requests and where each stands, and when
    it was reached (core.projects `milestones`, UI25);
  - graph: the project as one picture (`graph`): each request with the outcome item it serves, its plan's items and
    where each stands, and what waits on what (the pack's `after` mark, and each plan item's own);
  - week: this week so far, from Monday 00:00 UTC to now (`this_week`): the agent runs that finished on its work
    and their cost, the cost on its outcome items, and its asks answered and its rework as the By outcome report says
    them (core.outcomes `serves`, `ask_lines` and `rework`, said by cli/dashboards' one formatter), for the list's row;
- week: every agent run that finished this week so far and their cost, for the list's line (`week`);
- at_stage, evidence, stages: how many projects each stage holds, each stage's last 90 days (core.metrics `stages`) and
  the path (playbooks.yml `projects.stages`);
- change: whether the person may change a list or a zoom, with why not (core.projects `no_right`);
- rules: the rule each row names, with its file (UI31).

A word or a change the person gave on the page shows at once through core.projects `waiting_on` (`api_projects`).

Its calls (cli/page.py): `/api/projects` is Now > Projects (STK-3716): each project with its stage, its outcome list and
each item's path, the checks on its plan, outcome items over time and the matrix of each epic as a grid with its gaps.
Its Change the outcome list, Set the zoom and Move to the next stage post `/api/project` (STK-3106), kept on the ledger
as the person; the watch's next pass writes a list or a zoom in the project's `## Outcomes` block on the board
(core/projects.py, the board's `set_project_block`) and records a move on the project's ledger row whatever the writes
(`projects.moved`; a project's stages are a path in playbooks.yml `projects`, an old `stages` mapping read as it and
rewritten by `mand upgrade`, STK-3055).

For a change here: Now > Projects (core.projects' read with outcome items over time and each epic's matrix as a grid,
`matrix_gaps` its gaps) is held on `make_matrix` (tests/test_reads.py: an epic mapped by the Planner with one blank
cell; no other made ledger names an inventory), which the `projects_board` fixture serves in the canvas's four
AppProjects scenarios (tests/screens/test_projects.py). A person's own word or change shows on the stored screen through
core.projects `waiting_on`. Its stage helpers in admin/projects.js are Flows > Projects' (admin/stages.js) and Flows >
Issues' too.
"""
from __future__ import annotations

import functools
import json
from datetime import datetime, timedelta
from http import HTTPStatus

from mandately.cli import dashboards, page
from mandately.cli.common import agent_roles, renamed_in
from mandately.core import checks, intake, outcomes, phases, plans
from mandately.core import metrics as core_metrics
from mandately.core import projects as core_projects
from mandately.core.ledger import Ledger
from mandately.core.playbooks import stage_name
from mandately.core.policy import PolicySet
from mandately.core.roles import Role



rule = page.rule


RULES = {"block": rule("core/playbooks.py", "block"), "stages": rule("playbooks.yml", "projects.stages"), "moved": rule("core/projects.py", "projects.moved"),
         "checks": {c: rule("playbooks.yml", f"checks.{c}") for c in checks.CHECKS},
         "item": rule("playbooks.yml", f"checks.{checks.LIVE}"),
         "matrix": core_projects.MATRIX_RULE,
         "burnup": core_projects.BURNUP_RULE,
         "change": rule("people.yml", f"roles.{core_projects.RIGHT}"),
         "list": rule("core/projects.py", "outcomes.changed"), "zoom": rule("core/projects.py", "zoom.set"),
         "week": rule("core/outcomes.py", "serves"),
         "milestone": rule("core/playbooks.py", "block.milestone"),
         "after": rule("playbooks.yml", "marks.after"), "serves": rule("playbooks.yml", "marks.serves"),
         "plan": rule("core/plans.py", "items")}


def monday(now: datetime) -> datetime:
    """The start of this ISO week, Monday 00:00 in `now`'s zone (UTC on the stack), as core.projects `burnup` counts it."""
    return (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)


def this_week(policy: PolicySet, ledger: Ledger, now: datetime, project: dict,
              register: list[Role] | None = None) -> dict:
    """One project's week so far, as the By outcome report reads it for the project (core.outcomes, over [Monday,
    now)): its priced agent runs and their cost (`serves`: a run counts to the project of the issue it ran for), the
    cost of those on its outcome items, the runs with usage but no price, and its asks answered and its rework, each
    as the report's first sentence says it (cli/dashboards `_outcome_line`, the one formatter)."""
    since = monday(now)
    scope = outcomes.Scope(project["name"], bool(project["listed"]))
    served = outcomes.serves(policy, ledger, since, now, scope, register)
    v = served["value"] or {}

    def said(line: dict) -> str:
        return dashboards._outcome_line(line, False)[0]
    return {"runs": v.get("runs", 0), "cost": v.get("total", 0.0),
            "outcome": (v.get("cost") or {}).get(checks.SERVES_OUTCOME, 0.0),
            "unpriced": v.get("unpriced_runs", 0),
            "asks": said(outcomes.ask_lines(ledger, since, now, scope)),
            "rework": said(outcomes.rework(policy, ledger, since, now, scope))}


def week(policy: PolicySet, ledger: Ledger, now: datetime) -> dict:
    """Every agent run that finished this week so far, whatever its project: how many have a price, their cost, and
    how many have usage but no price (core.outcomes `serves` counts the same runs, project by project)."""
    since = monday(now)
    ran = [r for r in ledger.rows(kind="run") if r.closed is not None and since <= r.closed < now]
    priced = [r.cost for r in ran if r.cost is not None]
    return {"since": since.isoformat(), "until": now.isoformat(), "runs": len(priced), "cost": round(sum(priced), 6),
            "unpriced": sum(1 for r in ran if r.cost is None and r.data.get("usage")), "currency": policy.currency,
            "rule": RULES["week"]}


def graph(project: dict, policy: PolicySet, ledger: Ledger) -> list[dict]:
    """The project as one picture: each of its requests, in key order, with the outcome item it serves (the pack's
    `serves` mark, read against its list), where it stands, what it waits on (the pack's `after` mark) and its plan's
    items (core.plans `items`), each with where it stands, what it waits on (its plan line's `after` and its own mark)
    and its column (`level`: 0 for one that waits on no item of the same plan, else one more than the latest it waits
    on). A key the ledger has no row for yet stands as `planned`."""
    serves = intake._serves_mark(policy)

    def node(key: str, title: str, after: tuple = ()) -> dict:
        row = ledger.get(f"board:{key}")
        own = checks.ISSUE.findall(checks.after_of(row, policy)) if row is not None else []
        return {"key": key, "title": title.removeprefix(f"{key}:").strip() or key,
                "state": "planned" if row is None else "open" if row.closed is None else
                "done" if row.state == policy.done_state else "cancelled",
                "after": list(dict.fromkeys(k.upper() for k in (*after, *own) if k.upper() != key))}
    out = []
    for req in sorted((r for r in ledger.rows(kind="request")
                       if r.data.get("project") == project["name"] and not intake.sub_issue(r)),
                      key=lambda r: (len(r.id), r.id)):     # WX-9 before WX-10
        key, n = req.id.removeprefix("board:"), str((req.data.get("metadata") or {}).get(serves) or "")
        items = [node(i.key, i.title, i.after) for i in plans.items(req) if i.key]
        for i, it in enumerate(items):          # in plan order: an item waits on items before it
            it["level"] = 1 + max((x["level"] for x in items[:i] if x["key"] in it["after"]), default=-1)
        out.append({**node(key, str(req.data.get("title") or key)), "items": items,
                    "serves": int(n) if n.isdigit() else None, "outcome": project["listed"][int(n) - 1]
                    if n.isdigit() and 0 < int(n) <= len(project["listed"]) else None})
    return out


def data(policy: PolicySet, ledger: Ledger, now: datetime, register: list[Role] | None, actor: str) -> dict:
    """Everything Projects shows (above), from the snapshot `ledger`, for `actor` (their id on the board): everyone's
    part once for every person on a snapshot (cli/page.py `team`), with what moves each project on and whether they may
    change a list on top."""
    found = page.team(ledger, ("projects", policy.version), now, lambda: _everyones(policy, ledger, now, register))
    why = core_projects.no_right(policy, actor)
    projects = [{**p, "move": _move(policy, ledger, actor, p["name"])} for p in found["projects"]]
    return {**found, "projects": projects, "change": {"may": not why, "why": why}}


def _move(policy: PolicySet, ledger: Ledger, actor: str, name: str) -> dict | None:
    move = core_projects.mover(policy, ledger, actor, name)
    return None if move is None else {**move, "holders": core_projects._people(policy, move["who"])[1]}


def _everyones(policy: PolicySet, ledger: Ledger, now: datetime, register: list[Role] | None) -> dict:
    """What Projects shows everyone alike. The agent that mapped a matrix is named by its role (cli/common.py
    `agent_roles`)."""
    found = core_projects.read(policy, ledger, now, register)
    s = phases.seen(ledger)
    roles = agent_roles(policy, register, ledger.rows(kind="request"))
    old = set(checks.old_heading(ledger))
    for p in found:
        said = ledger.marks(f"{checks.STAGE_MARK}{p['name']}").get(f"{checks.STAGE_MARK}{p['name']}")
        p["block"] = {"stage": said, "stage_name": stage_name(said), "old": p["name"] in old, "rule": RULES["block"]}
        p["burnup"] = core_projects.burnup(p, policy, ledger, now)
        p["matrices"] = [{**m, "by": roles.get(policy.person(str(m["by"]))) or m["by"]} if m["by"] else m
                         for m in core_projects.matrices(p["name"], policy, ledger, s)]
        p["week"] = this_week(policy, ledger, now, p, register)
        p["graph"] = graph(p, policy, ledger)
    return {"read": True, "projects": found, "week": week(policy, ledger, now),
            "at_stage": core_projects.at_stage(found, policy),
            "evidence": core_metrics.stages(policy, ledger, now - core_projects.WINDOW, now),
            "stages": core_projects.stages(policy), "rules": RULES}


# Projects as stored, with each person by name where the board gives one (cli/common.py `renamed_in`): who may say a
# move, who moved it, mapped a matrix or changed a list, and each person a sentence of why not names.
renamed = functools.partial(renamed_in, keys=("by",), texts=("why",), lists=("holders",))





# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
# Now > Projects as the page keeps it for each person (core.reads), with the rules' version alone.
KEPT = page.Kept(route="/api/projects", key="projects", people=True,
                 compute=lambda pg, policy, snap, now, actor: data(policy, snap, now, pg.roles(), actor),
                 reads=("*", "mark:initiative:", "mark:matrix:", "mark:project:", "mark:projects:", "mark:ui:word:",
                        "mark:zoom:"))


# A project's sections, each its own read of the projects' one stored read (STK-5472): the list without each project's
# matrices and changes (one project's matrices were 1,721 KB of 1,818 on the stack), a project's own page
# (`/api/project?name=`, its fields at the top, so the page fills from the list's row at once) without its matrices, and
# each section's part of it.
SECTIONS = {"/api/project-progress": ("burnup", "findings", "items", "flagged", "matrices", "listed", "milestones",
                                      "graph", "stage", "stage_name"),
            "/api/project-changes": ("changes", "listed")}


def _part(found: dict, route: str, name: str) -> dict:
    """The part of Projects' read `route` serves: the list, or the project `name`'s page or one of its sections; for a
    name no project has (a link from before the ledger read it), only why there is none (`missing`)."""
    if route == "/api/projects":
        return {**found, "projects": [{k: v for k, v in p.items() if k not in ("matrices", "changes", "graph")}
                                      for p in found["projects"]]}
    p = next((p for p in found["projects"] if p["name"] == name), None) or {
        "missing": f"Mandately reads no project named {name or 'that'} on your board yet. Open Projects to choose one."}
    return {**{k: v for k, v in found.items() if k not in ("projects", "week")}, "name": name,
            "currency": (found.get("week") or {}).get("currency"),
            **{k: v for k, v in p.items() if (k in SECTIONS[route] if route in SECTIONS else k not in ("matrices", "graph"))}}


def api_projects(call, route: str = "/api/projects") -> dict:
    """GET /api/projects: Now > Projects (`data`): each project the watch has read, with its stage and its moves between
    stages, its outcome items and where each stands, the checks' open findings and the asks on its list
    (core.projects), outcome items over time (`burnup`) and the matrix of each epic as a grid with its gaps
    (`matrices`), this week so far: each project's agent runs and their cost, its asks and its rework (`week`), and
    every run's cost (the read's own `week`); how many projects each stage holds now; each stage's evidence over the last 90 days
    (`evidence`, core.metrics `stages`); the pack's stages in order (`stages`, core.projects `stages`); whether the
    signed-in person may change a list or a zoom, with why not (`change`); for each project what moves it on, whether
    they may say it and who may (`move`, core.projects `mover`); and the rule each row names, with its file (`rules`).
    `mand admin` on a laptop reads no ledger: it says so, and the page draws the stages from the rules alone. A project
    and its sections are their own routes (`SECTIONS`, `_part`)."""
    from mandately.core import policy as core_policy
    pg = call.page
    if pg.team is None and route != "/api/projects":
        raise page.Refused(page.on_stack("A project's page"), HTTPStatus.NOT_FOUND)
    if pg.team is None:
        try:
            here = core_projects.stages(core_policy.load(pg.folder))
        except (core_policy.PolicyError, OSError):
            here = core_projects.stages(core_policy.load(core_policy.DEFAULT_PACK))
        return {"read": False, "projects": [], "at_stage": {}, "evidence": {}, "stages": here,
                "change": {"may": False, "why": ""}}
    pol = pg.team.rules()
    mine = KEPT.of(pg, pol, call.who(pol))                        # by people.yml's id
    with pg.opened() as led:
        out, at = call.screen(led, mine, pol.version, said=lambda v, led_, _: {
            **v, "projects": core_projects.waiting_on(v["projects"], led_)})
        out = renamed(out, pg.known(pol, led))
    return {**_part(out, route, call.query.get("name", "")), "as_of": at, "reading": call.reading(mine[0])}


def api_project(call, body: dict) -> dict:
    """POST /api/project {project, outcomes, zoom, milestones}: the signed-in person's change to a project's outcome list
    (the items in order), its zoom (one class, or phases; "" for none), its milestones (each a line as the
    block writes it, in order), or more than one, kept on the ledger as them; the watch's next pass
    writes it in the project's block on the board (core.projects). {project, word}: their exit word, which moves the
    project on to its next stage, kept the same way and recorded on the next pass (STK-3055). The right is checked
    first, and a refusal names who holds it."""
    from mandately.core import words as core_words
    pg = call.stack("A project's outcome list, zoom and stage are changed on your stack's page, where you sign in "
                    "with Multica. Here, mand admin shows your rules only.", HTTPStatus.FORBIDDEN)
    actor = call.actor
    with pg.opened() as led:
        try:
            if body.get("word") is not None:
                project, word, move = core_projects.check_move(pg.team.rules(), led, actor, body.get("project"),
                                                               body.get("word"))
                c = core_projects.say(led, actor, call.session.name, project, None, None, word=word, move=move)
                return {"project": c.project, **c.view()}
            project, items, zoomed, marked = core_projects.check(pg.team.rules(), led, actor, body.get("project"),
                                                                 body.get("outcomes"), body.get("zoom"),
                                                                 body.get("milestones"))
        except core_words.NoRight as e:
            raise page.Refused(str(e), HTTPStatus.FORBIDDEN) from e
        except core_words.Refused as e:
            raise page.Refused(str(e)) from e
        c = core_projects.say(led, actor, call.session.name, project, items, zoomed, marked=marked)
    return {"project": c.project, **c.view()}


def counted(call, ledger) -> dict:
    """The number beside Projects in the menu (/api/counts, cli/page.py `Screen.counted`): the projects with an outcome
    list, the ones Projects lists first (core.projects `read`'s `listed`), from the mark that keeps each list (core.checks
    `outcome_list`), in one read. Never the whole stored read: Projects' is 1.5 MB on the stack, decoded only to be
    counted on every call (STK-4288)."""
    if call.page.team is None or ledger is None:    # no stack: no ledger, no project read
        return {"area:projects": None}
    return {"area:projects": sum(1 for raw in ledger.marks(checks.MARK).values() if json.loads(raw)) or None}


# a project picked opens its own page (/projects/<name>), a screen's worth of detail under Projects
SCREEN = page.Screen("projects", counted=counted, paths={"area:projects": "/projects", "area:projects:<name>": "/projects/<name>"},
                     views=("area:projects",),
                     get={r: functools.partial(api_projects, route=r)
                          for r in ("/api/projects", "/api/project", *SECTIONS)},
                     reads={r: KEPT.reads for r in ("/api/project", *SECTIONS)},
                     post={"/api/project": api_project},
                     kept=(KEPT,))

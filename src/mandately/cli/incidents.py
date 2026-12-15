# SPDX-License-Identifier: BUSL-1.1
"""Work > Incidents on the stack's page (STK-3719; UI31 in the operating company's
docs/operating-company-runbook/11_ui_gaps.md, the canvas's AppIncidents): each incident open now, read from the ledger
the watch writes, never counted here.

`data(...)` reads, over the snapshot (core.reads), as core.incident_reads decides it:

- shift: the shift on the control issue when one stands (core.shift `standing`): what raised it (an incident by its
  issue and severity, or a person's `shift`) and when, the kinds of work that start first, the classes that keep their
  place, and when it ends (shift.yml `triggers.<name>.exit`); None when none stands;
- incidents: each open incident, the most severe first: an alert's (core.incidents), a red main's (core.mainline) and
  an issue a person filed on the board under the `incident` playbook. Each with its severity, issue and name, its state
  on the path (lifecycle.yml `incident.states`) with the time it entered each, who holds it (the Ops agent, `data.ops`),
  its source (connections.yml `alerts`, `main.incident`, the board) and what to say of it now: its fix (a change or
  issue whose `fixes_incident` names it, core.incidents `named`; lifecycle.yml `fixes` marks a failed deploy for dora
  and links no fix here), "untriaged" while no triage note is on its issue (core.health `untriaged`), or the quiet
  passes it was watched since it stopped firing;
- closed: each of the same incidents that closed in the last CLOSED_DAYS days, the newest first, as its open row with
  when it closed, how long it was open (`open_min`) and its outcome (done or cancelled as its issue closed, green for a
  red main), and its fix (`fix`, the same `fixes` read, None for one with none);
- fail_rate: the change fail rate this ISO week (core.metrics `dora`);
- sources: the alerts sources the rules name (connections.yml `alerts`), in the file's order;
- acts: what a person may do here (STK-5767): each incident's own words (`acts`, core.incidents `offered`: a note,
  triaged, resolved, closed, a fix), and opening one on the control issue (`incident <severity>: <name>`, the severities
  core.incidents SEVERITIES_OPENED offers), each kept as their word through `/api/word` as a board comment would be
  (core.words, core.incidents `heard`), with the right they need (`prod`).

Every row names the rule that decides it, with its file (`rule`, UI31). A person is named as the ledger and the rules
know them (core.names `names`), else by their people.yml id, and `renamed` names them again by the names Multica gave at
a sign-in, as the Inbox does. `said_on` reads a `shift end` the person gave on the page on top of the stored screen, so
it shows at once (core.words `waiting`).

Its calls (cli/page.py): `/api/incidents` is Work > Incidents (STK-3719): each incident open now by state, severity,
source, triage and fix, those closed in the last 30 days, the shift that stands and the change fail rate this week; End the shift says `shift end` on the
control issue through `/api/word`, and each act on an incident its word on the incident's issue, or on the control issue
to open one, the same way.

For a change here: Work > Incidents is held on `make_incidents` (tests/test_reads.py), which drives the watch with two
alerts sources and a board that files each incident for Ops to the canvas's AppIncidents scenarios (a `sev1` shift, an
untriaged incident, a fix in review, one resolved; then none open, with the fix shipped; then two open again, the
three closed under them); the `incidents_srv` fixture
(tests/screens/test_incidents.py) serves it at the replay's clock (tests/stack_page.py `pinned`). Its End the shift
is switched off by the right the read names (core.control `RIGHT`): Go to's words, which `rightOf` reads, hold no lever
word, so a lever's button on another screen needs the same. It names who said `shift` and a person who holds a
board-filed incident by the names Multica gave (`renamed`, STK-3719's review: they read as an email and a board id), and
a person's own `shift end` shows through `said_on`.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from mandately.cli import page
from mandately.core import incident_reads, incidents
from mandately.core import names as core_names
from mandately.core import words as core_words
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet

END_SHIFT = "shift end"
CLOSED_DAYS = 30            # the days back the closed incidents reach, Mandately's own default
rule = page.rule


def data(policy: PolicySet, ledger: Ledger, conns: dict, now: datetime, control_issue: str | None = None) -> dict:
    """Everything Work > Incidents shows (above), from the snapshot `ledger` (core.incident_reads); `conns` the rules'
    connections.yml, and `control_issue` the control issue, where a shift stands and `shift end` is said."""
    fixes = incident_reads._fixes(ledger)
    names = core_names.names(policy, ledger)
    wheres = incident_reads._wheres(conns)
    rows = incident_reads.opened(policy, ledger, now, fixes, wheres, names)
    closed = incident_reads.closed_since(policy, ledger, now, now - timedelta(days=CLOSED_DAYS), fixes, wheres, names)
    return {"read": True, "shift": incident_reads.standing(policy, ledger, control_issue, names), "incidents": rows,
            "closed": closed, "closed_days": CLOSED_DAYS,
            "fail_rate": incident_reads.fail_rate(policy, ledger, now), "sources": incident_reads.sources(conns),
            "control": control_issue, "acts": {"right": incidents.PROD, "severities": list(incidents.SEVERITIES_OPENED),
                                               "rule": rule("core/incidents.py", "said"),
                                               "right_rule": rule("people.yml", f"roles.{incidents.PROD}")},
            "rules": {"states": rule("lifecycle.yml", "incident.states"), "fixes": rule("core/incidents.py", incidents.MARK),
                      "untriaged": rule("core/health.py", "health.untriaged"),
                      "sources": rule("connections.yml", "alerts"), "closed": rule("cli/incidents.py", "CLOSED_DAYS")}}


def renamed(found: dict, names: dict[str, str]) -> dict:
    """Incidents as stored, with each person named as Multica names them where `names` (people.yml's id -> the name the
    board gives, at a sign-in) has them: who said `shift`, and a person who holds an incident, open or closed."""
    out = {**found, **{k: [{**i, "holder": {**i["holder"], "name": names.get(i["holder"]["id"]) or i["holder"]["name"]}}
                           if i.get("holder") and i["holder"].get("kind") == "person" else i
                           for i in found.get(k) or []] for k in ("incidents", "closed")}}
    word = (found.get("shift") or {}).get("word")
    if word:
        out["shift"] = {**found["shift"], "word": {**word, "by": names.get(word["id"]) or word["by"]}}
    return out


def said_on(found: dict, policy: PolicySet, ledger: Ledger, person: str) -> dict:
    """Incidents as stored (`data`), with the person's `shift end` on the control issue that waits for the next pass
    (`said_at`), so the shift's card shows it given, never as a button to give again (core.words `waiting`)."""
    if not found.get("shift"):
        return found
    given = [s.at.isoformat() for _, s in core_words.waiting(ledger) if policy.person(s.actor) == person
             and s.ref == found.get("control") and " ".join(s.text.lower().split()) == END_SHIFT]
    return {**found, "shift": {**found["shift"], "said_at": given[-1]}} if given else found


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
def counted(call, ledger) -> dict:
    """The number beside Incidents in the menu (/api/counts, cli/page.py `Screen.counted`): the incidents open now that
    are not resolved, through `opened` alone, never the closed ones, the change fail rate or the shift (STK-4782)."""
    found = incident_reads.opened(page.count_on(call, ledger), ledger, call.page.keeper.clock())
    return {"area:incidents": sum(1 for i in found if i["state"] != "resolved") or None}


# /api/incidents: Work > Incidents (`data`), with the control issue, the person's own `shift end` that waits for the
# next pass read on top (`said_on`) and each person by name (`renamed`).
SCREEN = page.Screen("incidents", counted=counted, paths={"area:incidents": "/work/incidents"},
                     views=("area:incidents",),
                     kept=(page.Kept(route="/api/incidents", key="incidents", control=True, said=said_on,
                                     renamed=renamed, refused=page.on_stack("Incidents"),
                                     compute=lambda pg, policy, snap, now: data(policy, snap, pg.connections(), now,
                                                                                pg.control(snap)),
                                     reads=("*", "mark:ui:word:")),),
                     words={"shift end": "area:incidents", **dict.fromkeys(incidents.ACTS, "area:incidents"),
                            incidents.OPENS: "area:incidents"})

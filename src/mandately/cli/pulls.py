# SPDX-License-Identifier: BUSL-1.1
"""Work > Pull requests on the stack's page (STK-3718; UI31 in the operating company's
docs/operating-company-runbook/11_ui_gaps.md, the canvas's AppPullRequests): each open change, the merge check's verdict
and why, and whose word or which check clears it, read from the ledger the watch writes, never judged again here.

`data(...)` reads, over the snapshot (core.reads), what the watch's pass keeps on each change's land row and its marks,
as core.open_changes decides it (`read`):

- changes: each open pull request (a `land` row with a number that is not closed and did not merge): its issue and
  title, its class by name, the merge check's verdict at its head and why, by name (`judged`, core.watch `_judged`:
  core.gate `Check.why`), with since when; the check as three marks, CI, Review and Go (`marks`); why in one sentence
  (`says`); who or what clears it (`clears`: the people of its open ask, the review state's agent, its builder, or none
  when a check or a rule does) and whom it waits on (`waits_on`: a person, an agent or a rule, for the filters); the
  word a person may give here (`word`: `go` or `widen` on its issue, which counts as on the pull request, core.gate
  `go_from`); and the rule that decides it, with its file (`rule`, UI31);
- counts: the changes held for a person's word with the oldest's age, those whose checks run, those sent back with
  their round, and the merges today, alone or on a go;
- known_red: each check sensitive.yml `known_red` lists in a repository a change is open in: it holds none of them
  (core.integrator `_less_known`), and the merge check's summary names it while main is red there;
- unstarted: each change whose required checks never started at the head it was asked about for (core.integrator
  `unstarted:`), with what was done once: brought up to date, or its builder woken for a conflict;
- proposals: a rule proposal Mandately opened (core.proposals, its row `open`) names its pull request's change on the
  list (`proposal`, joined by its branch or its pull request), with the issues and counts behind it, so its `go` is
  given there; one whose pull request the watch has not read as a change is listed on its own (`proposals`);
- records: what the Integrator recorded on each change in the last `RECORDS_DAYS` days, newest first (STK-4502): each
  merge, with whether it merged alone, on a person's `go` or on the Steward's pass, each update to its base, each
  merge the forge refused with the forge's reason, and each red, fresh run, recovery and land set it told, every one
  in the words it was recorded with, its rule by name (core/integrator.py `RULE`, `REFUSED`, ...).

A change whose merge check passed and that the forge would not merge says so in the forge's words, as the Integrator
kept them (`data.judged.waits`, core.integrator `_wait`), never "CI running". A change the Steward passed at its head
says so, and one it sent back says the Steward asked for changes (core.steward `passed`), its rule sensitive.yml
`steward`; the land row keeps no verdict's rule, so the Steward's pass is read from its review on the issue's row.

CI is read by the Integrator only once the merge check passes (core.integrator `run`), so before that the CI mark says
it was not read. `said_on` reads a word the person gave on the page on top of the stored screen, so it shows at once
(core.words `waiting`).

Its calls (cli/page.py): `/api/pull-requests` is Work > Pull requests (STK-3718): each open change, the merge check's
verdict at its head and why, and who or what clears it; a `go` or `widen` given there goes through `/api/word` on the
change's issue.

For a change here: neither the recorded week nor the made history holds a judged open change (the made history's git
connection posts no merge check), so Work > Pull requests is held on `make_changes` (tests/test_reads.py), which drives
the merge check and the Integrator through `watch.run_once` to the canvas's three AppPullRequests scenarios
(`changes_rules` are their rules files); the `pulls` fixture (tests/screens/test_pulls.py) serves it. It reads each
change's verdict as the pass kept it (`judged`) and never calls `gate.merge_check`: the land row keeps no paths or
files, so a check judged again there can differ from the one posted, and the Integrator reads a change's required checks
only once its merge check passes, so its CI mark before then says it was not read. A person's own `go` shows through
`said_on`.
"""
from __future__ import annotations

from datetime import datetime
from http import HTTPStatus

from mandately.cli import page
from mandately.cli.common import agent_roles, renamed_in
from mandately.core import open_changes
from mandately.core import words as core_words
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet

def data(policy: PolicySet, ledger: Ledger, now: datetime, register: list | None = None) -> dict:
    """Everything Work > Pull requests shows (above), from the snapshot `ledger` (core.open_changes `read`); `register`
    the role register, by whose roles an agent that clears a change is named (cli/common.py `agent_roles`)."""
    return open_changes.read(policy, ledger, now, agent_roles(policy, register, ledger.rows(kind="request")))


def said_on(found: dict, policy: PolicySet, ledger: Ledger, person: str) -> dict:
    """Pull requests as stored (`data`), with each word the person gave here that waits for the next pass (`said_at`),
    so it shows given, never as a button to give again (core.words `waiting`)."""
    given = {(s.ref, s.text): s.at.isoformat() for _, s in core_words.waiting(ledger) if policy.person(s.actor) == person}
    if not given:
        return found
    mark = lambda c: {**c, "word": {**c["word"], "said_at": given[c["word"]["issue"], c["word"]["text"]]}}  # noqa: E731
    return {**found, "changes": [mark(c) if c["word"] and (c["word"]["issue"], c["word"]["text"]) in given else c
                                 for c in found["changes"]]}


def renamed(found: dict, names: dict[str, str]) -> dict:
    """Pull requests as stored, with each person by name where `names` (people.yml's id or an email -> the name the
    board gives, cli/common.py `renamed_in`) has one: each person who clears a change, their id kept beside the name
    (`id`), and each person its sentence names."""
    out = renamed_in(found, names, texts=("says",))
    person = lambda x: {**x, "id": x["name"], "name": names.get(x["name"]) or x["name"]}     # noqa: E731
    out["changes"] = [{**c, "clears": [person(x) if x["kind"] == "person" else x for x in c["clears"]]}
                      for c in out.get("changes") or []]
    return out


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
def kept(pg, policy: PolicySet):
    """Work > Pull requests as the page keeps it (core.reads), with the rules' version alone."""
    return "pull-requests", lambda snap, now: data(policy, snap, now, pg.register())


def api_pull_requests(call) -> dict:
    """GET /api/pull-requests: Work > Pull requests, each open change with the merge check's verdict and who or what
    clears it (`data`), with the signed-in person's own words that wait for the next pass read on top (`said_on`), and
    the address of a pull request on the rules' git connection (`pr_link`, cli/page.py `forge_link`), so a row opens its
    pull request."""
    pg = call.page
    if pg.team is None:
        raise page.Refused("Pull requests reads your ledger, on your stack's page, where you sign in with Multica. "
                           "Here, mand admin shows your rules only.", HTTPStatus.NOT_FOUND)
    policy = pg.team.rules()
    person = call.who(policy)
    mine = kept(pg, policy)
    with pg.opened() as led:
        out, at = call.screen(led, mine, policy.version, said=lambda v, led_, _: said_on(v, policy, led_, person))
        out = renamed(out, pg.known(policy, led))
    return {**out, "as_of": at, "reading": pg.keeper.reading(mine[0]), "pr_link": page.forge_link(pg.folder)}


def counted(call, ledger) -> dict:
    """The number beside Pull requests in the menu (/api/counts, cli/page.py `Screen.counted`): the open changes held
    for a person's word, as `counts` says them, through `opened` alone, never the Integrator's records, the proposals
    or a read of every request for names (STK-4782)."""
    held = sum(c["waits_on"] == "person" for c in open_changes.opened(page.count_on(call, ledger), ledger,
                                                                           open_changes.marks_of(ledger)))
    return {"area:pull-requests": held or None}


SCREEN = page.Screen("pulls", counted=counted, paths={"area:pull-requests": "/work/pull-requests"},
                     views=("area:pull-requests",), get={"/api/pull-requests": api_pull_requests},
                     kept=(page.Kept(kept, "/api/pull-requests"),),
                     words={w: "area:pull-requests" for w in ("go", "widen")})

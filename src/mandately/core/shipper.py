# SPDX-License-Identifier: BUSL-1.1
"""The Shipper (STK-2689): a person's `ship` runs the team's own deploy, and the deploy that comes back is one `ship`
row that names what it carried.

It runs in the watch's pass when both connections write: the board's writes on, and a forge whose writes are on and
that deploys (`Forge.deploy`: GitHub runs the workflow `deploy_workflows` names, where the deploy's credentials stay).
With either off, nothing is noted, dispatched, posted or recorded.

The word. As the pass records each event, a `ship` the engine allowed (`command.ship`, proceed: from a person who holds
`ship`, never an agent's or a non-holder's, which it refused) is noted once, as a mark `ship:<the comment's event>`. A
word names its requests (`ship STK-1 STK-2`, or a change by its ref); `ship all` names every request that waits for
one when it is said (`_ready_at`: merged by then, not shipped, in a repository the git connection deploys, no `hold`
standing), and is copied to each of their rows as a word that names them is (the control plane's `ship all`, its
cp/grammar.py:93); else it is for the issue it was said on, or, on an ask issue, for that issue's parent. A word said
on an ask issue is the parent's in every other way too (`_work_issue`): its train, replies and asks go there. After
the merges, each pass works through the noted words:

- The requests' changes that merged before the word was said and are not shipped give the repositories to deploy. A
  change is shipped once it merged before its repository's last successful deploy began, or its merge commit is among
  that deploy's commits (where the repository has several deploy workflows, each one's: below). Where the ledger holds
  when the commit that deploy built merged, it shipped only what merged by then (`_cuts`), so a rollback ships nothing
  it took out. Nothing merged and unshipped: one comment on the issue says so, and nothing is dispatched.
- Only a repository the git connection deploys (`deploys`, the one reading of it, as the departure's) is asked about,
  rides the train, is checked and is started. One the connection names no deploy workflow for gets one line on the
  word's issue and its train (`shipper.undeployed`), and nothing else: a word whose changes merged only there gets
  that line alone, not `Nothing to ship`. An open ask for a `ship` there closes as moved (`_settle_asks`). The
  control plane this was ported from never asked about a repository it did not deploy either (its `tools/shipper.py`
  shipped only the kinds it deployed); STK-3359.
- A change's request is the issue its title or branch names (`issue` on its land row). A key only its description
  names carries no class and no approval, as at the merge check (core.gate): anyone can write one there. Such a change,
  or one that names no issue, is its own request, at its land row's class, and a word names it by its ref
  (`ship acme/api#7`).
- Per repository, the deploy carries every change merged there and not shipped, and their requests. Each request
  whose class needs a person's `ship` (classes.yml `ship`, a role of people.yml), or that the control issue's
  `autoship` does not cover (core.control: then as if its row said `ship: ship`), must have that word from a holder,
  given after its last change merged. Otherwise nothing is dispatched for that repository, and one ask (kind `ship`)
  goes to the holders about the issue, through the watch's poster like every ask (its own sub-issue, assigned to one
  person), naming the requests that wait; its reply is `ship all` (`EVERY`), a new word, and `ship` naming some is the
  narrower one. A request a `hold` keeps out of `ship all` is named with its hold (who, where, when), and the ask
  offers the word that lifts it beside `ship all`, which alone could never start that deploy (`_holds_line`,
  STK-5335). While such an ask is open on the issue, no second one is posted. It is one ask per range: the ask keeps
  its range's key (`ask_key`: each deploy stream's last successful commit and the carried changes that are code,
  `never_deploys` in ship.yml naming those that are not), and stands while requests wait though the key moves, since
  `ship all` ships what waits when it is said; it closes in one line once none does (`_settle_asks`, STK-3042 B41,
  STK-3326). It never starts a deploy: a person's next `ship` does.
- Else the deploy is dispatched at the commit the Shipper judged: the newest merge commit the ledger holds for the
  repository, which the default branch's head must still be (`Forge.deploy` refuses before any write otherwise). A
  head elsewhere holds a merge the ledger has not read yet, which nobody judged for `ship` (the Integrator's merge in
  this same pass, a merge on the forge after the pass read its events): the word waits for the next pass, which reads
  it. The dispatch is recorded on the word's issue (`shipper.dispatched`). A repository whose deploy the git connection
  turns away as having none (one with no `workflows` to read it by: `deploys` says yes) gets one comment saying so.
- More than one deploy workflow (STK-3033). Where the forge names several for a repository (`Forge.workflows`, GitHub's
  `deploy_workflows` list), the carried changes' paths choose which start (a change whose paths Mandately did not see
  starts every one), each a deploy of its own with its own inputs (`Forge.deploy(repo, sha, workflow, paths)`),
  started with the changes it carries (`_carries`), their requests and their paths, while the `ship` each request
  needs is read across the repository first. Each
  rides the train as `<repo> (<workflow>)`, is started, marked and linked on its own, and a crash or an unclear answer
  leaves only that one `shipper.unknown`. A repository whose workflows cover none of the paths gets one comment, and
  nothing starts there. What is shipped is counted per workflow (`owed`): a change is shipped once every workflow its
  paths choose has a success of its own that shipped it (as above), a deploy that came back to that workflow's
  environment (`Forge.environment`, which GitHub requires of each, each its own) or was linked to it. So one workflow's
  success never ships what another still owes: a `ship` after a failed or turned-away deploy carries those changes
  again and starts only the workflows that owe them. A change no workflow chooses ships with any success there, and a
  repository with one deploy counts as it always did. A workflow that a turned-away dispatch was to start and that
  owes nothing by the next pass (a deploy by hand shipped it) leaves its place on the train `stopped`, as `gone`.

A dispatch is marked before the forge is asked, so a rerun of the pass, or a crash after the call, never dispatches
the word twice: the next pass finds the mark still `dispatching` and records that the deploy may not have started
(`shipper.unknown`), so a person may say `ship` again. A dispatch that failed with no answer or a server error (a 5xx)
may have started too, and is left the same way. Only a dispatch the forge says did not start (`NotStarted`: a failed
read before its write, or the write turned away with a 4xx) is tried again on the next pass, and so is a comment the
board refused.

The deploy that comes back. Each pass links each deploy it started to the `ship` row (`deploy.finished`) of that
repository at the commit it was started at, that began at or after the dispatch and that no dispatch has claimed: a
deploy at another commit, a later one started by hand among them, is never taken for it. The row keeps what it carried
under `shipped`: the requests, each with its class and whose `ship` let it go, the changes, who said `ship`, on which
issue and when, the commit it was started at and the workflow; one `shipper.recorded` transition says the same, naming
the commit it built (`built`) and, where the forge reports the deploy at another (a pinned deploy at main's head at the
dispatch), the branch and commit it ran from. Its state, sha and outcome stay the forge's, and so do DORA's numbers
(core.metrics). The forge reports a deploy only as `deploys` reads them: a workflow that deploys to one of
`environments` (on GitHub, a job with `environment:`) comes back, or with `deploys: workflow` the workflow's run
itself, at the environment its entry names (STK-3104). Every other ask that waits for a `ship` on what a train's place
shipped (an agent's of kind `ship`, the departure's) closes as answered by that train once nothing of its work waits
for a deploy, with one line saying which (`_shipped_asks`, STK-3458).

The train (STK-2967). The first pass that works through a word puts every request its deploys carry, in every
repository, on one train: a `ship` row of Mandately's own (`mandately:train/<the word's event>`, `data.via` `train`),
in the shape the selection rows read a train in (`metadata.train_members`, core.selection), which no deploy row is.
Who rides is what the deploys carry (above): a deploy is the default branch's head, so a request cannot step off it.
Its state is `riding` until each repository is settled, then the worst of them: `failed`, else `stopped`, else
`shipped`; each step is one transition on it. It has no `state`, `repo` or `sha` in its data, so DORA counts no train
as a deploy. The ledger shows it among the `ship` rows.

Around each repository's deploy, as the team's optional ship.yml says (core.policy `ship`). Every decision here is a
row there, which the Shipper only carries out, and each check's result is kept on the train's place (`checks`:
{check, result, detail}, `_checked`), so the train's row shows what was checked around each deploy (STK-3458):
- Planes. A carried change is on each data plane (`planes`: images, migrations, config, media, a mobile binary or an
  over-the-air update, as the team names them) one of its paths matches and none of its `unless` does; a change whose
  paths Mandately did not see merge (it noted none while the Shipper was off) counts as on every plane. A plane that
  `needs` a right holds the deploy until a person who holds it says `go` or `ship` on a request the plane carries, or
  on the word's issue, after the plane's last change merged; with `word: go` only a `go`, which the `ship` that started
  the train never is. A plane that names its `deploy` workflow is carried only by the changes that workflow still
  owes, so a change it shipped already asks for nothing again while another workflow still owes it. Meanwhile the repository is `stopped` and one ask goes to the holders, with the plane's `note`;
  their word starts the deploy on the next pass, and a `hold` ends the word. Where the repository rides as several
  deploy workflows, each one's place lists only the planes of the changes it carries (`_carries`), in its `planes`
  and its `plane:` checks.
- Preflight. With `preflight.checks: required`, the default branch's required checks must be green at the commit the
  Shipper judged (`Forge.unmet`). A red one, or requirements the forge will not show, fails the repository before any
  dispatch and asks the holders of `ship`; a `ship` again is a new word. With `preflight.in_flight: wait`, a deploy
  does not start while a run of its deploy workflow is in flight (`Forge.in_flight`): the wait is said once and read
  again each pass, and after `preflight.wait_min` the place is `stopped` and the holders are asked (`_in_flight`).
  With `preflight.runs`, once nothing is in flight, each command the team's own machine runs before the deploy is
  asked for by a ledger mark (`preflight:<row>:<unit>:<word>`), once per word and deploy, and the schedule's
  `mand preflight` job there runs it and writes the answer on the mark (cli/preflight.py), since the watch reaches
  neither the team's stack nor its cloud. An exit of 0 passes it; another exit fails the place and no answer within the
  row's `wait_min` stops it, each asking the holders of `ship` once (`_preflights`). Each of these asks, and every ask
  about a train (`_raise`), opens with "Asked again:" where a person answered the same ask on the issue for an earlier
  word: their answer, its time and the train since (`_asked_before`, STK-5112). A row's `when` is read by whether
  the deploy rolls nothing, from the inputs the forge would send (its `inputs` capability). The control plane refreshed a
  stale path smoke itself right before the dispatch (its tools/shipper.py:2896-2920), not for a range that rolled
  nothing (:2866-2872).
- The release candidate (STK-3459). With a `candidate` row for the deploy, the commit judged is checked on a test box
  before the dispatch (`candidate`, `_candidate`): the carried requests' parts (core.minter `parts_of`: each one's own
  `fixture` and `verify`, and those its `verify_with` names), each once by name, and their `shots`, then the row's
  `verify`, one after another, so the check may run the sum of their seconds (up to `minter.MAX_CANDIDATE_TIMEOUT`,
  STK-4098). The Shipper asks the Minter by a mark and reads its verdict each pass: the
  word stands and the deploy follows the pass; a FAIL, or no verdict within the row's `wait_min` (and the time the chain
  may run past one check's limit, `_wait_min`), stops the place and asks the holders of `ship`. A pass carries over
  while the deploy carries the same code changes (core.minter `_clean`), and the departure asks for the check ahead of
  the word (`_ahead`). With `pin`, a FAIL asks nobody and ends nothing: the place waits, and the row's `wake` role is
  told on the train's issue (`_failed`, `_Teller`), as is a check with no verdict `stall_min` past its start and its
  `timeout`; the wait ends on a `hold`, a `repin` or the next departure. A re-run a check owes runs while its train
  waits, and is dropped with one line once it no longer does (`_unmark`).
- A real conclusion. The deploy that comes back must end in one of `deploy.conclusions` (success, failure, error),
  else it was skipped or cancelled: the repository is `stopped` and the holders are asked. With `deploy.within_min`, a
  deploy that has not come back by then is `stopped` the same way, once; one that comes back later is still linked.
  With `deploy.steps`, a run that ended with no deploy coming back (a job before the deploy failed) is judged by its
  rows on the pass after, not at the deadline (`_unreturned`).
- The run. With `deploy.steps`, the deploy's run (`Forge.run_jobs`) must show each job and step the rows name once
  the run and every job of it ended (`_verdict`): rows are read in order, and a job's first row that misses says what
  the miss means. `failed`: the commit is live, and the holders are asked to roll back or forward. `not live`: it was
  never rolled, or the workflow rolled it back, so they are asked for a `ship` again; a deploy that came back failed
  is read the same way. `owed`: the train ships, and the job is run again (`Forge.rerun`) as `deploy.owed` says, then
  asked about once (`_owed`). A run not ended within `deploy.within_min` fails the repository.
- Smoke. A deploy that came back a success runs the `smoke` checks for its repository (and, when a check names one,
  its deploy workflow): each URL must answer its status and, with `json`, hold each value in its answer (`{sha}` is
  the deployed commit), within its `tries`, one a pass. A red one fails the repository. Then each check that names a
  `workflow` is started on the forge (`Forge.run_workflow`, its repository the deploy's unless it names one) and read on
  each pass (`Forge.workflow_run`, a mark `live:`) until it concludes. The first run read is the check's own (its `run`,
  kept on the mark), and a run another check claimed is never read for it, so two checks of one workflow started
  together each read their own: the repository has shipped only once every one
  concluded `success`; another conclusion, or none within `deploy.within_min`, fails it (STK-3033). A forge that runs
  no workflow fails such a check. A deploy that failed, or whose smoke failed, asks the holders of `ship`, offering
  `rollback` and `rollforward`, the one `deploy.recommend` names recommended (`rollback` without the row); a deploy
  that carried a plane with `rollback: never` is offered no rollback. Nothing rolls back on its own.
- A deploy that rolls nothing on purpose. With `deploy.nothing`, a deploy started with that input at that value (the
  forge's `values`, of which the Shipper keeps only this answer, `nothing` on the deploy's marks, never a value) rolls
  nothing: a range that changes only what a later job installs by state, which the control plane sent as
  `services=none` (its tools/shipper.py:2857-2858, :2866-2872, STK-1554) and judged apart (:2296-2310 alerts_verdict,
  no live check: :1997 alerts_close). A `deploy.steps` row, a `smoke` check or a `preflight.runs` row whose `when`
  names `rolled` is read only for a deploy that is not such a deploy, one naming `nothing` only for one that is, one
  without `when` for every deploy (`read_rows`); its line on the train says it rolled nothing, as its input said.

The pin (ship.yml `pin`). The departure fixes each repository's commit, the newest merge then, on its ask's row
(`pin`): the box checks exactly it and a `ship` that answers the ask, or is said while it stands, deploys exactly it
(`_asked_pins`); a `ship` with none standing pins the newest merge it was said after. Everything the word does reads
the pin, never `newest`: what rides (`_carried`, `_pin_found`: a change merged at or before the pin's merge, by the
ledger's times), the requests asked about, the release candidate, the preflight and the dispatch, which starts the pin
behind main through the forge's `pinned` and counts what shipped to it (`cut`); the deploy that comes back at main's
head at the dispatch is linked by it (`head`). A pinned commit the forge cannot start stops its place and asks for a
`repin` (`_moved`). `repin`, a person's word from a holder of `ship`, moves the pin of a word none of whose deploys
started to main as it is now and asks again (`_repin`); said for a departure's posted ask, its trains wait again at
main for their pass, as a departure that waits does (`_repin_asked`). The control plane's pinned candidate (its
tools/shipper.py: 534-546, :4194-4216 form_trains, :2934-2937 the dispatch, :2668 the run, :601-657 `repin`;
policy/pickup.yml:241).

Reverts (STK-5251). A change reverted before it shipped and the revert that undid it leave what a deploy owes together,
both in the commit read (`_owing`): no deploy carries either. A revert of a change that shipped stays. A pinned train
holding a change main reverted after its pin (`_stale`), or whose deploy's inputs could not be read, cannot deploy its
list as it stands (`_stuck`): its ask offers `repin` and `hold`, never `ship all`, and each pass reads the departure's
open asks again against main (`_reread`), asking for that `repin` in place of a `ship all`, and ending a train left with
nothing that waits for a `ship` (`nothing_left`).

Roll forward or back. `rollback` and `rollforward` are a person's words, from a holder of `ship` (core.commands): said
on the issue the ask is on, or naming a request (`rollback WX-21`). Each is noted once, as a mark `back:<event>`, and
works on the newest train for that issue that deployed something: its failed repositories, else every one it
deployed. Both close the train's open asks on the issue and are recorded on the train (`data.rollback`,
`data.rollforward`). `rollforward` keeps the deploy; the fix ships with the next `ship`. `rollback` puts back the
commit of the deploy before the train's (the forge's `previous_sha`, else the last success the ledger holds there),
through the forge's `rollback` capability, `rollback(repo, sha)`, which starts the team's own rollback and answers as
`deploy` does. A forge without it gets one comment naming the commit to roll back to by hand.

The departure (STK-3227). At the team's cadence (the schedule's `departure` job, `mand departure`), `depart` names the
requests whose class waits for a `ship` from a person who holds it, merged and not shipped (`waiting`): in each
repository the git connection deploys, with no `ship` given after its last change merged and no `hold` standing. It
posts one ask (kind `ship`) about the control issue, on its own sub-issue assigned to one holder as any ask (the
watch's `_post`: the control issue is nobody's work), whose reply `ship all` is a word as above, and offers no `hold`,
which is a lever there (core.control). Nothing waits: no ask. While a departure's ask is open, posted or still to post,
and anything waits, no second one is posted, though what waits changed: its `ship all` ships what waits when it is
said. Once nothing waits, the open ask closes as moved (`asks.moot`). Once a reply closes it, the next departure names
what still waits. With `pin` and a `candidate` row, the departure asks about no train until its release candidate at its
pins passed, and keeps why it waits (`ASKING`, `_hold_for_pass`); each pass reads it again and posts the ask after the
pass (`_waiting_asks`). Each train's `ship` is asked once its own candidate passed, whatever the other trains' checks
are doing (running, FAILED or given up): the trains whose own passed are asked about alone (`units` on the ask's row),
and a `ship` that answers that ask starts those alone; the others wait on for their own pass (a running check's
verdict, or a fix and a `repin`), and are asked about on their own once it came (STK-3765 item 12, STK-4123). A train
that goes after another (the forge's `after`) waits with it while that one has no pass, and while it was asked about
and has not shipped. The control plane is the spec: one ship task per train, each held only by its own candidate (its
tools/shipper.py:2101-2139 candidate_state: not ready while its own box or check has no pass; :3503-3519: the task's
ask waits on that state alone, never another task's), so neither a FAILED nor a still running app check held the web's
ask (the departure of 2026-11-23: the web passed at 21:04 and waited for the app's re-run). Its app train went after
the web train (:700-705: it asked nothing of its own, took its word from a `ship` on either train and dispatched only
once the web train was live; :715-727 `web_leg`: it waited while the web train had not shipped, and stopped if that one
failed or was cancelled). Here the app is asked on its own once the web shipped, where the control plane's rode the
web's `ship`. A web whose deploy fails or stops after its `ship` still has work at the pins, so the app waits on until
a `repin` or the next departure, and its phrase says so, naming the web's issue, as `web_leg` stopped there; the ask's
record keeps it (`behind`), which core.health names (`after_failed`, STK-4180).

Work that ships alone (its class's `ship: alone`) needs no word, but rides only a deploy a `ship` for other work
starts. The departure names each such request whose merged code no deploy carried (`alone`): in its ask's text when
it asks, and in one transition on the control issue at every departure (`shipper.alone`). The Shipper's pass and the
departure keep that list on the ledger (`keep_alone`), which core.health names once its oldest change waited past
ship.yml `alone_wait_h` (`alone_unshipped`). From 2026-11-15 to 11-19 every class but A shipped alone, the departure
named nothing, and nothing shipped (STK-4180). The control plane had no class that shipped alone: every range of
code got an ask, answered by the Steward in the owner's place under `autoship` (its tools/shipper.py:3580-3593).

The train's issue (`_train_issue`): where its notes, its release candidates' verdicts, its wakes and its asks go.
Without selection.yml's train tables, the issue its word was said on, or, for a word said on an ask issue under the
control issue, that ask's issue (`_word_issue`). With them, each place (a repository, or one of its deploy workflows)
that has work at the departure's commit gets an issue of its own (the control plane's train issue, its
tools/shipper.py:520, :1363-1379, :4194-4222), each choice a row read by core.selection `decide` with the facts the
Shipper supplies (AGENTS.md rule 7): `train_file` says where it is filed (a board project, or `control`: none, as
before), by the Shipper at the departure when it fixes the pin, or at a word said without one; no parent, marked as an
ask issue (`asks.filed_with`) and a train (`train_members`), titled `Train <day> <kind>: <keys>` (ship.yml `train.kinds`
the label; a change with no issue counted in words). It is found again on the ledger (a mark `train-issue:<key>`, never
a board search); `train_reuse` says whether a place's open one is taken again, superseded with one line, or left beside
a new one. Its description lists the range, the inputs its deploy would send, its release candidate's check, and every
change at its commit with its class, review and box verdicts, the look of a visual one (gate `look_of`), and whether its
request boards (`train_board`) or rides along, written again when it changes (`_tell_tickets`); each looked change's
frames are posted there once (`_frames`). The departure's ask goes on the issue of the place whose
`train_ask` row says `ask`; one that `follows` names that issue and carries none. `ship`, `ship all`, `repin`, `hold`,
`go`, `rollback` and `rollforward` said there are for that train. Every note about the train goes there (heard,
started, run, stopped or failed with why, shipped with its proof), each with the facts `train_close` reads to say
whether the issue closes (shipped, superseded, held, nothing left, shipped another way) or stays open (failed, stopped,
waiting: the ask for a `ship` again goes there, and the next word's train takes it). The control issue then gets no
ship ask.

Each train's record (core.trains, STK-4960): the Shipper records, on a row of its own beside the train's, each fact it
read at a place (a release candidate's verdict or stall, `_verdict_fact`; the word that formed it, `_form`; a `repin`;
a failed deploy or smoke check and the end of the place another starts after, from `_set`), each decision once each
time it changes (a move, `_set`; an ask, `_raise`; a wake, `_Teller._wake`), and the outcome once the train closes. An
ask that waits for its pass keeps its record as a row from its start to its end (`_asking`), beside its mark. Who is
asked or woken about a fact is a lifecycle.yml row (core.reactions' `train.*` facts); the steps above stay code.
"""
from __future__ import annotations

import fnmatch
import hashlib
import inspect
import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Callable, Sequence

from mandately.adapters.base import NotStarted, PartlyFiled, Refused, WritesOff, offers
from mandately.core import asks, commands, control, engine, gate, minter, reads, ship_summary
from mandately.core import trains as records    # each train's facts, decisions and outcome (STK-4960)
from mandately.core.boxes import pages
from mandately.core.events import Actor, Event
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.lines import and_list
from mandately.core.policy import ALONE, CONCLUSIONS, SHIP_DEPLOY, SHIP_FACTS, SHIP_REPO, PolicySet, lifts_hold

BOT = Actor("mandately", "Mandately", "bot")
WORD, DEPLOY = "ship:", "deploy:"      # the marks: a word still to work through, a deploy still to come back
LIVE = "live:"                         # the mark of a deploy's workflow checks still to conclude
BACK = "back:"                         # the mark of a `rollback` or `rollforward` still to work through
OWED = "owed:"                         # the mark of a shipped deploy's owed jobs still to run again
PREFLIGHT = "preflight:"               # the mark of a preflight run asked of the team's machine (ship.yml `preflight.runs`)
TRAIN = "mandately:train/"             # a train's row: Mandately's own `ship` row, never a deploy
SLACK = timedelta(minutes=1)           # how far the forge's clock may run behind this machine's for a deploy's start
RIDING, SHIPPED, FAILED, STOPPED = "riding", "shipped", "failed", "stopped"
AFTER = "after"                        # a deploy workflow's state while it waits for the one it starts after
MOVED = "moved"                        # a pinned deploy's state once main moved past its pin: it waits for a `repin`
SMOKE_TIMEOUT = 10                     # seconds a smoke check waits for its answer, unless its row says (`timeout`)
SMOKE_BYTES = 1 << 20                  # how much of a smoke check's answer is read
ROLL = ("command.rollback", "command.rollforward")
REPIN = "repin:"                       # the mark of a `repin` still to work through (ship.yml `pin`)
ASKING = "asking:"                     # the mark of a `ship` ask that waits for its release candidates' pass (`pin`)
SUPERSEDED = "superseded:"             # the mark of a pinned word a later departure superseded (`_supersede`)
DEPLOYMENT = re.compile(r"^git:(?P<repo>[^/]+/[^/]+)/deployments/(?P<id>\d+)$")    # a GitHub deployment's row
# An ask's row keeps what it is about (STK-3335): `departure` on a departure's, `ship` (repo and role) on the Shipper's
# ask per range, and `base`, the word it was raised under, on each raised under a word's id (core.asks `raised_by`).


@dataclass
class Result:
    dispatched: int = 0     # deploys started
    recorded: int = 0       # deploys that came back, linked to their word
    asked: int = 0          # asks: for a missing `ship`, a plane's word, or what to do after a deploy
    failed: list[str] = field(default_factory=list)     # "<what>: <why>": tried again on the next pass


def may_ship(forge) -> bool:
    """Does the forge write, and deploy? The board's `shipping` writes are the gate's (core.writing)."""
    return offers(forge, "deploy") and forge.writes is not False


def heard(e: Event, t: Transition | None, policy: PolicySet, ledger: Ledger, forge=None) -> None:
    """Note a `ship`, `rollback` or `rollforward` the engine allowed on a board issue, once (a merged change's paths,
    for the planes it is on, the engine keeps as it records the merge: core.engine `_learn`). A word said on an ask's
    own issue is the work's: its issue is the one the ask is about (`_work_issue`), where its train, its replies and
    its asks go. `ship all` is a `ship` for every
    request that waits for one when it is said (`_waiting_at`, in the repositories `forge` deploys): it is copied to
    each of their rows, as a word that names them is (core.engine `_forward`)."""
    if t is None:
        return
    if e.kind != "issue.comment" or t.rule not in ("command.ship", "command.repin", *ROLL) or t.verdict != "proceed" \
            or t.actor_type != "person" or policy.is_agent(t.actor):
        return
    cmd = commands.parse(str(e.data.get("text") or ""), policy.words)
    issue = _work_issue(e.ref, policy, ledger)
    if t.rule == "command.repin":
        if _pinned(policy) and REPIN + e.id not in ledger.marks(REPIN):
            ledger.set_mark(REPIN + e.id, json.dumps({"issue": issue, "by": t.actor, "at": e.at.isoformat(),
                                                      "event": e.id, **({"issues": list(cmd.targets)}
                                                                        if cmd and cmd.targets else {})}))
        return
    if t.rule in ROLL:
        name = BACK + e.id
        if name not in ledger.marks(BACK):
            ledger.set_mark(name, json.dumps({"issue": issue, "word": t.rule.split(".", 1)[1], "by": t.actor,
                                              "requests": list(cmd.targets) if cmd else [], "at": e.at.isoformat(),
                                              "event": e.id, "repos": {}}))
        return
    name = WORD + e.id
    if name in ledger.marks(WORD):
        return
    named = [*cmd.targets, *cmd.changes] if cmd else []
    pins, units = _asked(e, ledger, forge) if _pinned(policy) else ({}, None)
    only = {"units": units} if units is not None else {}    # an ask about some trains: the word starts those alone
    ticket = _ticket(issue, ledger) if not named else None
    if ticket is not None and not ticket.get("closed"):
        # `ship` or `ship all` on a train's own issue starts that train, and the trains that follow it: what their
        # lists hold, at their commits, as `ship all` there (the train tables); never a train of its departure that
        # is asked about on its own issue (`_ticket_units`)
        units = _ticket_units(ticket, units, ledger)
        only = {"units": units} if units is not None else {}
        at: dict[str, str] = {}
        for x in _same_train(ticket, ledger):
            if units is None or x["unit"] in units:
                at.update(x["pins"])
        due = _ready_at(e.at, policy, ledger, forge, at if _pinned(policy) else None, only=set(at), units=units)
        engine._forward(e, t, [r["row"] for r in due], ledger)
        ledger.set_mark(name, json.dumps({"issue": issue, "requests": [r["key"] for r in due] or [issue],
                                          "by": t.actor, "at": e.at.isoformat(), "event": e.id, "repos": {},
                                          "every": True, **({"pin": at} if _pinned(policy) else {}), **only}))
        return
    if cmd is not None and cmd.every:
        due = _ready_at(e.at, policy, ledger, forge, pins, units=units)
        engine._forward(e, t, [r["row"] for r in due], ledger)
        named = [r["key"] for r in due] or [issue]
    ledger.set_mark(name, json.dumps({"issue": issue, "requests": named or [_work_issue(e.ref, policy, ledger)],
                                      "by": t.actor, "at": e.at.isoformat(), "event": e.id, "repos": {}, **only,
                                      **({"every": True} if cmd is not None and cmd.every else {}),
                                      **({"pin": pins} if pins else {}),
                                      **({"on": e.ref} if e.ref != issue else {})}))


def _work_issue(ref: str, policy: PolicySet, ledger: Ledger) -> str:
    """The issue a word said on `ref` is about: an ask issue's parent, the work it asks about; else `ref`."""
    row = ledger.get(f"board:{ref}")
    parent = row.data.get("parent") if row else None
    return str(parent) if row is not None and parent and policy.is_ask(row.data) else ref


def _ready_at(said: datetime, policy: PolicySet, ledger: Ledger, forge=None,
              pins: dict[str, str] | None = None, only: set[str] | None = None,
              units: list[str] | None = None) -> list[dict]:
    """What a `ship all` said at `said` is for: each request with a change merged by then and not shipped, in a
    repository the git connection deploys (`deploys`), with no `hold` standing, as `_requests` gives it. What merged
    after the word waits for a word of its own, as a `ship` naming requests reads them (`_repos`); with `pins` (ship.yml
    `pin`), what merged after a repository's pin too. `only`: those repositories alone (a train issue's); `units`, the
    changes those places carry alone (`_owns`)."""
    out: dict[str, dict] = {}
    for repo in sorted({str(r.data["repo"]) for r in ledger.rows(kind="land")
                        if r.data.get("merged_sha") and r.data.get("repo")}):
        if not deploys(repo, forge) or (only is not None and repo not in only):
            continue
        carried = _owns(units, repo, [c for c in unshipped(repo, ledger, forge, (pins or {}).get(repo))
                                      if _merged_at(c) <= said], forge, ledger)
        for r in _requests(carried, policy, ledger):
            if engine.held([r["row"]], ledger, policy, for_word="ship") is None:
                out.setdefault(r["key"], r)
    return [out[k] for k in sorted(out)]


# --- the pin (ship.yml `pin`): one commit per repository, fixed at the departure ------------------------------------
# The control plane's pinned release candidate (its tools/shipper.py:534-546, form_trains :4194-4216, policy/pickup.yml
# :241 `train: {..., pin: true}`): one commit fixed at the departure, which the box checks and `ship` deploys; later
# landings ride the next train; a fix is an explicit `repin` (:601-657).
def _pinned(policy: PolicySet) -> bool:
    return bool((policy.ship or {}).get("pin"))


def _at_pin(change: Row, repo: str, pin: str, ledger: Ledger) -> bool:
    """Is the merged `change` in `repo`'s pinned commit `pin`: merged at or before the pin's own merge, by the times the
    ledger holds (it reads no git history), so a merge that landed after the pin, between the departure and the
    dispatch, rides the next train. A pin the ledger holds no merge of keeps every change."""
    cut = _merged_time(repo, pin, ledger)
    return cut is None or _merged_at(change) <= cut


def _newest_by(repo: str, said: datetime, ledger: Ledger) -> str | None:
    """The newest merge commit the ledger holds for `repo` that merged at or before `said`; None when none did."""
    best = max((r for r in ledger.rows(kind="land") if r.data.get("repo") == repo and r.data.get("merged_sha")
                and _merged_at(r) <= said), key=lambda r: (_merged_at(r), r.id), default=None)
    return best.data["merged_sha"] if best is not None else None


def _asked(e: Event, ledger: Ledger, forge=None) -> tuple[dict[str, str], list[str] | None]:
    """The pins a `ship` said at `e` takes, and the places it starts (None: each place with work there): those of the
    newest ask for a `ship` that keeps pins (the departure's, a re-pin's: its row's `pin`, and `units` on one about some
    of its trains, `_waiting_asks`; or a train's that stopped before its deploy, `_ask_pin`), the one this word answered
    first, then one on the issue the word was said on, open when the word was said or answered by this word; else those
    of the newest ask that still waits for its release candidates' pass (`ASKING`), said before the word, and its places
    not asked about yet: a word said before the pass stands, at the commit the departure fixed. None stands: ({}, None).
    """
    best, here = None, f"board:{e.ref}"
    for r in ledger.rows(kind="ask"):
        if r.opened > e.at or (r.closed is not None and r.data.get("reply_base") != e.id):
            continue
        got = _ask_pin(r, e, ledger)
        key = (r.data.get("reply_base") == e.id, here in r.refs, r.opened, r.id)
        if got[0] and (best is None or key > best[0]):
            best = (key, got)
    if best is not None:
        return best[1]
    waits = [p for p in _pending(ledger) if p["pins"] and datetime.fromisoformat(p["at"]) <= e.at]
    if not waits:
        return {}, None
    p = max(waits, key=lambda p: p["at"])
    return dict(p["pins"]), [u for u, *_ in _places_at(p["pins"], forge, ledger) if u not in p["asked"]] \
        if p.get("asked") else None


def _ask_pin(r: Row, e: Event, ledger: Ledger) -> tuple[dict[str, str], list[str] | None]:
    """The pins and places the ask `r` gives a `ship` said at `e`: its own `pin`, and its `units`; else, for an ask
    about a train that stopped before its deploy (its preflight failed, its deploy is to start again: the ask's `base`
    is that train's word, `_raise`) that this word answers (open on the issue it was said on, or answered by it), that
    train's pin and its places that did not ship, so the word starts those again and nothing else (STK-3765 item 12:
    a `ship all` that answered the web's preflight ask on 2026-11-21 took the departure's waiting app instead).
    ({}, None) for neither."""
    if isinstance(r.data.get("pin"), dict) and r.data["pin"]:
        return dict(r.data["pin"]), r.data.get("units")
    answers = r.data.get("reply_base") == e.id or (r.closed is None and f"board:{e.ref}" in r.refs)
    base = r.data.get("base") if answers else None
    train = ledger.get(TRAIN + str(base)) if base else None
    if train is None or not isinstance(train.data.get("pin"), dict) or not train.data["pin"]:
        return {}, None
    return dict(train.data["pin"]), [u for u, d in (train.data.get("repos") or {}).items()
                                     if not isinstance(d, dict) or d.get("state") != SHIPPED]


def _pin_found(name: str, word: dict, found: dict[str, list[Row]], ledger: Ledger) -> dict[str, list[Row]]:
    """With ship.yml `pin`: each repository of the word pinned once (the pin its ask gave, else the newest merge it was
    said after), and only the changes in the pin left (`_at_pin`)."""
    pins = word.setdefault("pin", {})
    said = datetime.fromisoformat(word["at"])
    for repo in found:
        if repo not in pins:
            pins[repo] = _newest_by(repo, said, ledger) or newest(repo, ledger)
            _save(name, word, ledger)
    kept = {repo: [c for c in mine if _at_pin(c, repo, pins[repo], ledger)] for repo, mine in found.items()}
    return {repo: mine for repo, mine in kept.items() if mine}


def _carried(word: dict, repo: str, changes: list[Row], ledger: Ledger) -> list[Row]:
    """The changes of `changes` the word's deploy of `repo` carries: those in its pin, when it is pinned; else all."""
    pin = (word.get("pin") or {}).get(repo)
    return [c for c in changes if _at_pin(c, repo, pin, ledger)] if pin else list(changes)


def run(board, forge, policy: PolicySet, ledger: Ledger, now: datetime,
        post: Callable[[str, str, list], tuple], register: list | None = None) -> Result:
    """One pass: link the deploys that came back and judge them, then the asks that wait for their release candidates'
    pass (`_waiting_asks`), then work through the noted words, oldest first, then the `rollback` and `rollforward`
    words. `post(ref, text, who)` posts an ask mentioning `who`: (the comment's id, None) or (None, why it was not
    posted). `register`: the role register, which names the agent a candidate row's `wake` reaches."""
    res = Result()
    tell = _Teller(board, policy, ledger, register, now, res)
    _link(forge, policy, ledger, now, post, res)
    _same_run(ledger, now, forge)               # a deployment its run created beside a linked one is that deploy
    _checks(forge, policy, ledger, now, post, res)
    _owed(forge, policy, ledger, now, post, res)
    keep_alone(policy, ledger, forge)           # for Health: merged code that ships alone and waits
    words = sorted(((n, json.loads(raw)) for n, raw in ledger.marks(WORD).items()), key=lambda w: w[1]["at"])
    backs = sorted(((n, json.loads(raw)) for n, raw in ledger.marks(BACK).items()), key=lambda w: w[1]["at"])
    repins = sorted(((n, json.loads(raw)) for n, raw in ledger.marks(REPIN).items()), key=lambda w: w[1]["at"])
    try:
        _shipped_asks(forge, policy, ledger, now)       # the other asks for a `ship` whose work a train shipped
        _settle_asks(board, forge, policy, ledger, now, post, res)
        _reread(forge, policy, ledger, now, post, res)    # the open departure asks, against main
        for name, rp in repins:                 # before the words: a word it uses up starts nothing this pass
            _repin(name, rp, board, forge, policy, ledger, now, post, res)
        _waiting_asks(forge, policy, ledger, now, post, tell, res)
        for name, word in words:
            if name in ledger.marks(WORD):      # a `repin` may have used it up
                _work(name, json.loads(ledger.marks(WORD)[name]), board, forge, policy, ledger, now, post, res, tell)
        for name, back in backs:
            _back(name, back, board, forge, policy, ledger, now, res)
        _unmark(board, ledger, now, res)
        _tell_tickets(board, forge, policy, ledger, now, res)     # each train's own issue (the train tables)
    except (WritesOff, NotImplementedError):
        return res                              # writes turned off: the words wait
    _unmark_preflights(ledger)
    return res


def _work(name: str, word: dict, board, forge, policy: PolicySet, ledger: Ledger, now: datetime,
          post: Callable[[str, str, list], tuple], res: Result, tell: "_Teller | None" = None) -> None:
    """Work through one noted word: in each repository its requests' changes merged in and the git connection deploys
    (`deploys`), ask, check and start the deploy. A repository it does not deploy gets no ask, no place on the train, no
    preflight and no dispatch, only one line on the train's issue (`_undeployed`); a word whose changes are all there
    gets that line alone, never `Nothing to ship`. A word a later departure superseded ends there (`_superseded`)."""
    issue, done = _word_issue(word, ledger), word["repos"]
    for repo, state in list(done.items()):
        if state == "dispatching":              # a pass stopped, or got no clear answer, while it started this deploy
            text = (f"The deploy of {repo} for {word['by']}'s `ship` may not have started: Mandately stopped, or got "
                    "no clear answer, while it was starting it. Say `ship` again if no deploy comes.")
            _note(word, repo, "shipper.unknown", text, now, ledger)
            done[repo] = "unknown"
            _set(word, repo, STOPPED, "shipper.unknown", text, now, ledger)
            _save(name, word, ledger)
    sup = ledger.marks(SUPERSEDED).get(SUPERSEDED + word["event"])
    if sup is not None:
        _superseded(name, word, json.loads(sup), board, ledger, now, res)
        return
    for unit, leg in list((word.get("after") or {}).items()):
        if done.get(unit) == AFTER:
            _after_leg(name, word, unit, leg, board, forge, policy, ledger, now, post, res, tell)
    found = _repos(word["requests"], datetime.fromisoformat(word["at"]), ledger, forge)
    if _pinned(policy):
        found = _pin_found(name, word, found, ledger)
    todo = {repo: mine for repo, mine in found.items() if deploys(repo, forge)}
    for unit, f in list((word.get("flying") or {}).items()):
        if f["repo"] not in found:              # another deploy shipped it while it waited for a run in flight
            del word["flying"][unit]
            done[unit] = "gone"
            _set(word, unit, STOPPED, "shipper.gone", f"Another deploy shipped {unit}'s changes while it waited for a "
                 "run in flight, so this train starts nothing there.", now, ledger,
                 **({"repo": f["repo"]} if unit != f["repo"] else {}))
            _save(name, word, ledger)
    for unit, c in list((word.get("candidates") or {}).items()):
        if c["repo"] not in found:              # another deploy shipped it while its release candidate was checked
            del word["candidates"][unit]
            done[unit] = "gone"
            _unask(unit, board, ledger, now, res)
            _set(word, unit, STOPPED, "shipper.gone", f"Another deploy shipped {unit}'s changes while its release "
                 "candidate was checked, so this train starts nothing there.", now, ledger,
                 **({"repo": c["repo"]} if unit != c["repo"] else {}))
            _save(name, word, ledger)
    for unit, p in list((word.get("preflights") or {}).items()):
        if p["repo"] not in found and done.get(unit) in (None, AFTER) and not all(
                r.get("passed") for r in p["runs"].values()):   # another deploy shipped it while its preflight ran
            done[unit] = "gone"
            _set(word, unit, STOPPED, "shipper.gone", f"Another deploy shipped {unit}'s changes while its preflight "
                 "waited for its answer, so this train starts nothing there.", now, ledger,
                 **({"repo": p["repo"]} if unit != p["repo"] else {}))
            _save(name, word, ledger)
    if not found and not done:
        keys = and_list(word["requests"])
        their = "its" if len(word["requests"]) == 1 else "their"
        text = (f"Nothing to ship for {keys}: none of {their} changes merged since the last deploy, so no deploy "
                "started.") if not word.get("every") else \
            "Nothing to ship: no merged work waits for a deploy, so no deploy started."
        if _comment(board, issue, text, f"{issue}: the reply to {word['by']}'s `ship`", res):
            _note(word, "", "shipper.nothing", text, now, ledger)
            ledger.set_mark(name, None)
        return
    if todo and "train" not in word:
        _form(word, todo, forge, policy, ledger, now, board, res)
        _save(name, word, ledger)
    for repo in sorted(set(found) - set(todo)):
        if done.get(repo) in (None, "waits"):
            _undeployed(name, word, repo, board, ledger, now, res)
    for unit, state in list(done.items()):
        if state == MOVED and unit.split(" (", 1)[0] not in found:     # shipped elsewhere while it waited for a repin
            done[unit] = "gone"
            _set(word, unit, STOPPED, "shipper.gone", f"Another deploy shipped {unit}'s changes while it waited for a "
                 "`repin`, so this train starts nothing there.", now, ledger)
            _save(name, word, ledger)
    for repo, state in list(done.items()):
        if state == "waits" and repo not in found:  # another deploy shipped it while its planes waited
            done[repo] = "gone"
            _set_repo(word, repo, STOPPED, "shipper.gone", f"Another deploy shipped {repo}'s changes while its "
                      "planes waited for a word, so this train starts nothing there.", now, ledger)
            _save(name, word, ledger)
    for repo in sorted(todo):
        if repo in done and done[repo] != "waits":
            continue
        mine = unshipped(repo, ledger, forge, (word.get("pin") or {}).get(repo))    # a revert in its pin takes out both
        carried = _owns(word.get("units"), repo, _carried(word, repo, mine, ledger), forge,
                        ledger)                 # a word that answered an ask about some trains: theirs alone
        requests = _requests(carried, policy, ledger)
        waiting = [r for r in requests if r["waits"]]
        if waiting:
            if _ask(word, repo, waiting, forge, policy, ledger, now, post, res):
                done[repo] = "asked"
                _set_repo(word, repo, STOPPED, "shipper.waits", f"The deploy of {repo} waits for a `ship` on "
                          f"{and_list([r['key'] for r in waiting])}.", now, ledger)
                _save(name, word, ledger)
            continue
        if not _planes_pass(name, word, repo, carried, forge, policy, ledger, now, post, res):
            continue
        judged = (word.get("pin") or {}).get(repo) or newest(repo, ledger)    # pinned: never main's newest
        red = _preflight(forge, repo, judged, policy, res)
        if red is None:
            continue                            # the checks could not be read this pass: tried again on the next
        if (policy.ship or {}).get("checks") == "required":
            _checked(word, repo, [{"check": "preflight: required checks", "result": "failed" if red else "passed",
                                   "detail": red or f"green at {judged[:7]}"}], ledger)
        if red:
            done[repo] = "failed"
            _set_repo(word, repo, FAILED, "shipper.preflight", f"The preflight of {repo} at {judged[:7]} failed. "
                      f"{red}.", now, ledger)
            _save(name, word, ledger)
            keys = _keys(requests)
            rule = policy.rule("ship.preflight.checks")
            _raise(word, repo, "preflight", "ship", rule,
                   f"The deploy of {repo} did not start: its preflight failed.", f"{red}. ({rule})",
                   [(_reply(word, keys), "Mandately runs the preflight again and starts the deploy once it "
                                         "passes"),
                    ("hold", "nothing is deployed until someone says otherwise")],
                   _reply(word, keys), f"nothing is deployed to {repo}; the merged changes wait.",
                   policy, ledger, now, post, res)
            continue
        flows = [(u, f) for u, f in _flows(forge, repo, carried, ledger) if "units" not in word or u in word["units"]]
        _gone(name, word, repo, [u for u, _ in flows], now, ledger)
        if not flows and any(s.get("repo") == repo for s in _places(word, ledger).values()):
            done[repo] = "dispatched"           # split on an earlier pass: each of its workflows is settled
            _save(name, word, ledger)
            continue
        if not flows:                           # its workflows are for other paths
            text = f"{repo} was not deployed: none of its deploy workflows is for the paths its changes touch."
            if _comment(board, issue, text, f"{issue}: the reply to {word['by']}'s `ship`", res):
                done[repo] = "none"
                _note(word, repo, "shipper.none", text, now, ledger)
                _set(word, repo, STOPPED, "shipper.none", text, now, ledger)
            _save(name, word, ledger)
            continue
        lasts = _lasts(repo, ledger, forge)
        own = {u: _carries(carried, f, forge, lasts) for u, f in flows}      # each deploy's own changes and planes
        on = {u: _on(own[u], policy, f) for u, f in flows}
        _split(word, repo, [u for u, _ in flows], ledger, on)
        units = {u for u, _ in flows}
        for unit, flow in flows:
            if unit != repo and unit in done:
                continue                        # started, or answered, on an earlier pass
            held = _candidate(name, word, repo, unit, flow, judged, carried, requests, forge, policy, ledger, now,
                              post, res, tell)  # asked for at the word, so its box runs beside the others'
            if unit in done:
                continue                        # its release candidate failed, or could not be checked: it ended there
            first = _first(forge, repo, flow)
            if first is not None and f"{repo} ({first})" in units:
                # After `first` whatever its own candidate says yet: it starts at the commit `first` shipped, and
                # `_after_leg` reads its candidate there. Held here instead, it started on its own at main's head once
                # `first` had shipped (the train of 13 November 2026: the app's candidate passed 35 minutes after
                # cd-prod shipped; main had not moved, so the commit was the same).
                done[unit] = AFTER              # once `first` shipped, at its commit (`_after_leg`)
                word.setdefault("after", {})[unit] = {"repo": repo, "flow": flow, "first": first}
                _set(word, unit, RIDING, "shipper.after", f"Starts after {first} has shipped, at its commit.", now,
                     ledger, repo=repo, after=f"{repo} ({first})")     # the place whose end is its fact (core.trains)
                _save(name, word, ledger)
                continue
            if held:
                continue                        # its release candidate has no pass yet: read again on the next pass
            if _in_flight(name, word, repo, unit, flow, requests, forge, policy, ledger, now, post, res):
                continue                        # a run of that workflow is in flight: tried again on the next pass
            keys = {request(c)[0] for c in own[unit]}  # its requests, each as the repository-wide word check read it
            mine = [r for r in requests if r["key"] in keys]
            if _preflights(name, word, repo, unit, flow, judged, own[unit], mine, _keys(requests), board, forge,
                           policy, ledger, now, post, res):
                continue                        # a run on the team's machine has no pass yet: read on the next pass
            _start(name, word, repo, unit, flow, _paths(own[unit]), judged, own[unit], mine, board, forge, ledger,
                   now, res, on=on[unit], policy=policy, post=post)
        if flows[0][0] != repo and all(done.get(u) not in (None, "dispatching") for u, _ in flows):
            done[repo] = "dispatched"           # each of its workflows started, or answered
            _save(name, word, ledger)
    if all(r in done for r in found) and not {"dispatching", "waits", AFTER, MOVED} & set(done.values()):
        ledger.set_mark(name, None)             # every repository started, asked about or answered: done


def _undeployed(name: str, word: dict, repo: str, board, ledger: Ledger, now: datetime, res: Result) -> None:
    """A repository the word's requests merged in that the git connection does not deploy (`deploys`): one line on the
    train's issue, its row and its train says so, and nothing is asked or started there. A place it took on the train
    while the connection deployed it stops; else the train keeps its state."""
    text = f"{repo} has no deploy workflow in the rules, so this `ship` starts nothing there."
    issue = _word_issue(word, ledger)
    if not _comment(board, issue, text, f"{issue}: the reply to {word['by']}'s `ship`", res):
        return                                  # tried again on the next pass
    word["repos"][repo] = "undeployed"
    _note(word, repo, "shipper.undeployed", text, now, ledger)
    train = ledger.get(word.get("train") or "")
    if train is not None and repo in train.data["repos"]:
        _set(word, repo, STOPPED, "shipper.undeployed", text, now, ledger)
    elif train is not None:
        ledger.record(Transition(train.id, now, train.state, BOT.id, BOT.type, from_state=train.state,
                                 event=f"{word['event']}#train:{repo}:shipper.undeployed", verdict="record",
                                 rule="shipper.undeployed", reason=text, data={"place": repo}))
    _save(name, word, ledger)


def _start(name: str, word: dict, repo: str, unit: str, flow: str | None, paths: list[str] | None, judged: str,
           carried: list[Row], requests: list[dict], board, forge, ledger: Ledger, now: datetime, res: Result,
           behind: bool = False, on: list[str] | None = None, policy: PolicySet | None = None,
           post: Callable[[str, str, list], tuple] | None = None) -> None:
    """Start one deploy of `repo` at the commit judged: its workflow `flow` (the forge's only one when None), named
    `unit` on the train and in the word's state, with the changes it carries (`carried`), their `requests` and their
    `paths`, which its mark and its line name. `behind`: a workflow that starts after another, at the commit that
    one shipped, which main may have moved past; what it ships is counted to that commit (`cut`, `_covers`). A
    pinned word (ship.yml `pin`) starts its pin the same way, whatever main is now (the forge's `pinned`; the control
    plane's tools/shipper.py:2934-2937), counted to the pin, and keeps main's head at the dispatch (`head`), where the
    forge's deploy comes back (:2668). A pinned commit the forge turns away stops the place and asks for a `repin`.
    `on`: the planes its changes are on, kept for the ask after a failure (a plane's `rollback: never`). Whether it
    rolls nothing (`_nothing`, by the input values the forge sent) is kept as `nothing`, never a value."""
    done, issue = word["repos"], word["issue"]
    pinned = (word.get("pin") or {}).get(repo) == judged and not behind
    done[unit] = "dispatching"                  # first: a crash after the call never starts it twice
    _save(name, word, ledger)
    try:
        got = forge.deploy(repo, judged, **({"workflow": flow, "paths": paths} if flow else {}),
                           **({"behind": True} if behind else {}),
                           **({"pinned": True} if pinned and _takes(forge.deploy, "pinned") else {}),
                           **_range(forge, repo, flow, requests, ledger))
    except (WritesOff, NotImplementedError):
        del done[unit]
        _save(name, word, ledger)
        raise
    except Refused as r:                        # before any write: main holds a merge the ledger has not read yet
        del done[unit]
        _save(name, word, ledger)
        if pinned and policy is not None and post is not None:
            _moved(name, word, repo, unit, judged, r.why, requests, policy, ledger, now, post, res)
            return
        res.failed.append(f"{unit}: the deploy for {word['by']}'s `ship` on {issue} waits for the next pass: {r.why}")
        return
    except ValueError as err:                   # before any write: the connection names no deploy for it
        del done[unit]
        _none(name, word, repo, unit, err, board, ledger, now, res)
        return
    except NotStarted as err:                   # it did not start, for certain: tried again on the next pass
        del done[unit]
        _save(name, word, ledger)
        res.failed.append(f"{unit}: the deploy for {word['by']}'s `ship` on {issue}: {err}")
        return
    except Exception as err:  # noqa: BLE001 - no answer or a 5xx: it may have started, so never again
        res.failed.append(f"{unit}: the deploy for {word['by']}'s `ship` on {issue} may have started: {err}")
        return                                  # still `dispatching`: the next pass records `shipper.unknown`
    done[unit] = "dispatched"
    _save(name, word, ledger)
    res.dispatched += 1
    record = {"repo": repo, "unit": unit, "sha": got.get("sha") or judged, "workflow": got.get("workflow"),
              "environment": got.get("environment"), "inputs": list(got.get("inputs") or []),
              "dispatched": now.isoformat(),
              "word": {"by": word["by"], "at": word["at"], "issue": issue, "event": word["event"],
                       **({"every": True} if word.get("every") else {})},     # `ship all`: its asks offer it again
              "requests": [{k: r[k] for k in ("key", "class", "ship_by")} for r in requests],
              "changes": sorted(r.id.removeprefix("git:") for r in carried), "train": word.get("train"),
              "planes": list(on or [])}
    if _nothing(policy, repo, got.get("workflow"), got.get("values")):
        record["nothing"] = True
    if got.get("head") and got["head"] != record["sha"]:
        record["head"] = got["head"]            # main at the dispatch: where the forge's deploy comes back
        if got.get("branch"):
            record["branch"] = got["branch"]    # the branch it ran from, which `shipper.recorded` names
    cut = _merged_time(repo, record["sha"], ledger) if behind or pinned else None
    if cut is not None:
        record["cut"] = cut.isoformat()
    ledger.set_mark(f"{DEPLOY}{unit}:{word['event']}", json.dumps(record))
    how = "" if unit != repo else f" ({got.get('workflow')})"
    inputs = f", with the inputs {and_list(record['inputs'])}," if record["inputs"] else ""
    text = (f"Started the deploy of {unit} at {record['sha'][:7]}{how}{inputs} for {word['by']}'s `ship`: "
            f"{_count(len(requests), 'request')} and {_count(len(carried), 'change')}.")
    _note(word, unit, "shipper.dispatched", text, now, ledger)
    _set(word, unit, RIDING, "shipper.dispatched", text, now, ledger, sha=record["sha"], workflow=got.get("workflow"),
         **({"repo": repo} if unit != repo else {}), **({"planes": list(on)} if on else {}))


def _takes(call, name: str) -> bool:
    """Does `call` take the keyword `name`, by name or as any keyword?"""
    params = inspect.signature(call).parameters
    return name in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())


def _moved(name: str, word: dict, repo: str, unit: str, pin: str, why: str, requests: list[dict], policy: PolicySet,
           ledger: Ledger, now: datetime, post: Callable[[str, str, list], tuple], res: Result) -> None:
    """A pinned deploy the forge turned away (main moved past the pin, and the workflow builds only main's head): the
    place stops and waits for a `repin`, and the holders of `ship` are asked once. The word stays for it (`MOVED`)."""
    word["repos"][unit] = MOVED
    text = f"The deploy of {unit} did not start: main moved past its pinned commit {pin[:7]}. {why}."
    _set(word, unit, STOPPED, "shipper.pin", text, now, ledger, waits=True, **({"repo": repo} if unit != repo else {}))
    _save(name, word, ledger)
    rule = policy.rule("ship.pin")
    _raise(word, unit, "pin", "ship", rule, text, "A pinned deploy ships its pinned commit only. `repin` makes main as "
           f"it is now the pin, and asks for a `ship` on it. ({rule})",
           [("repin", "Mandately pins main as it is now, checks it, and asks for a `ship` on it"),
            ("hold", "nothing is deployed until someone says otherwise")],
           "repin", f"nothing is deployed to {unit}; the merged changes wait.", policy, ledger, now, post, res)


def _none(name: str, word: dict, repo: str, unit: str, err: Exception, board, ledger: Ledger, now: datetime,
          res: Result) -> None:
    """A deploy the connection turned away before any write (it names no deploy for it, or an input has no value):
    one comment on the train's issue says why, and its place stops; a comment the board refused is tried again on the
    next pass, which asks the forge again."""
    issue = _train_issue(word, ledger, unit)
    text = f"{unit} was not deployed: {err}."
    if _noting(issue, ledger) or _comment(board, issue, text, f"{issue}: the reply to {word['by']}'s `ship`", res):
        word["repos"][unit] = "none"
        _note(word, unit, "shipper.none", text, now, ledger)
        _set(word, unit, STOPPED, "shipper.none", text, now, ledger, **({"repo": repo} if unit != repo else {}))
    _save(name, word, ledger)


def _range(forge, repo: str, flow: str | None, requests: list[dict], ledger: Ledger, call=None) -> dict:
    """What a deploy's run inputs read of its range (STK-3042 B20), for a forge whose `deploy` (or `call`, its
    `inputs`) takes it: `base`, the commit the workflow's last successful deploy shipped (none before the first), and
    `requests`, those the deploy carries, each with its metadata as the board gave it ([{issue, metadata}]): a team
    script reads `rides: binary` there, as the control plane's shipper did (rides_binary), and diffs the range from the
    base (last_shipped)."""
    takes = inspect.signature(call or forge.deploy).parameters
    anything = any(str(t).startswith("**") for t in takes.values())      # a deploy that takes any keyword
    out: dict = {}
    if "base" in takes or anything:
        lasts = _lasts(repo, ledger, forge)
        last = lasts.get(flow) if flow in lasts else lasts.get(None)
        base = built(last) if last is not None else None
        if base:                                # the commit it built: a pinned deploy's, not main's at its dispatch
            out["base"] = base
    if "requests" in takes or anything:
        out["requests"] = []
        for r in requests:
            row = ledger.get(r["row"])
            out["requests"].append({"issue": r["key"], "metadata": dict((row.data.get("metadata") if row else None)
                                                                        or {})})
    return out


def _first(forge, repo: str, flow: str | None) -> str | None:
    """The deploy workflow `flow` starts after (the forge's `workflows` capability, `after`), else None."""
    return forge.after(repo, flow) if flow and offers(forge, "workflows") else None


def _after_leg(name: str, word: dict, unit: str, leg: dict, board, forge, policy: PolicySet, ledger: Ledger,
               now: datetime, post: Callable[[str, str, list], tuple], res: Result,
               tell: "_Teller | None" = None) -> None:
    """A deploy workflow that starts after another on the same word: it waits while that one rides, starts once that
    one shipped, at the commit it shipped, with the changes it owes up to that commit, and stops with one note on the
    train's issue when that one failed, stopped, did not start, or waits for a `ship`. That one's state is its own, or,
    where the word ended at the whole repository before it split into its workflows (an ask for a `ship`, a red
    preflight, a plane's `hold`), the repository's: on 14 November 2026 the ask kept `asked` under the repository's
    name, this leg read only cd-prod.yml's, and the word never ended."""
    done, repo, first = word["repos"], leg["repo"], leg["first"]
    spot = _places(word, ledger).get(f"{repo} ({first})") or {}
    state = done.get(f"{repo} ({first})")
    if state is None and done.get(repo) not in (None, "waits", "dispatched"):
        state = done[repo]                      # the word ended there for the whole repository
    if state in (None, "dispatching") or (state == "dispatched" and spot.get("state") == RIDING):
        return                                  # it has not shipped yet
    if state == "dispatched" and spot.get("state") == SHIPPED and spot.get("sha"):
        cut, lasts = _merged_time(repo, spot["sha"], ledger), _lasts(repo, ledger, forge)
        carried = [c for c in unshipped(repo, ledger, forge) if leg["flow"] in owed(c, forge, lasts)
                   and (cut is None or _merged_at(c) <= cut)]
        if not carried:                         # another deploy shipped its changes meanwhile
            done[unit] = "gone"
            _set(word, unit, STOPPED, "shipper.gone", f"Another deploy shipped {unit}'s changes before this train "
                 "started it, so it starts nothing there.", now, ledger, repo=repo)
            _save(name, word, ledger)
            return
        requests = _requests(carried, policy, ledger)
        if _candidate(name, word, repo, unit, leg["flow"], spot["sha"], carried, requests, forge, policy, ledger, now,
                      post, res, tell):
            return                              # no pass at the commit it starts at: checked there, and read again
        if _in_flight(name, word, repo, unit, leg["flow"], requests, forge, policy, ledger, now, post, res):
            return                              # still `after` while it waits; `late` once the wait ran out
        if _preflights(name, word, repo, unit, leg["flow"], spot["sha"], carried, requests, _keys(requests), board,
                       forge, policy, ledger, now, post, res):
            return                              # a run on the team's machine has no pass yet: read on the next pass
        _start(name, word, repo, unit, leg["flow"], _paths(carried), spot["sha"], carried, requests, board, forge,
               ledger, now, res, behind=True, on=_on(carried, policy, leg["flow"]), policy=policy)
        return
    how = ("which waits for a `ship`" if state == "asked" else
           "whose deploy failed" if spot.get("state") == FAILED or state == "failed" else
           "whose deploy stopped" if spot.get("state") == STOPPED else "whose deploy did not start")
    text = f"{unit} did not start: it goes after {first}, {how}. Say `ship` again once {first} has shipped."
    issue = _train_issue(word, ledger, unit)
    if _noting(issue, ledger) or _comment(board, issue, text, f"{issue}: the reply to {word['by']}'s `ship`", res):
        done[unit] = STOPPED
        _note(word, unit, "shipper.after", text, now, ledger)
        _set(word, unit, STOPPED, "shipper.after", text, now, ledger, repo=repo)
        _save(name, word, ledger)


def _merged_time(repo: str, sha: str, ledger: Ledger) -> datetime | None:
    """When the merge commit `sha` reached `repo`'s default branch, as the ledger holds it; None when it holds none.
    From an index kept once a snapshot (core.reads `index`), not a read of every change on each call (STK-4742)."""
    return reads.index(ledger, "shipper.merged", lambda: _merged_times(ledger)).get((repo, sha))


def _merged_times(ledger: Ledger) -> dict:
    out: dict = {}
    for r in reads.peek(ledger, "land"):
        if r.data.get("merged_sha"):
            key, at = (r.data.get("repo"), r.data["merged_sha"]), _merged_at(r)
            out[key] = min(out[key], at) if key in out else at
    return out


def _paths(carried: list[Row]) -> list[str] | None:
    """The paths the changes `carried` touch, or None when Mandately did not see one change's."""
    if any(not isinstance(c.data.get("paths"), list) for c in carried):
        return None
    return sorted({str(x) for c in carried for x in c.data["paths"]})


def _flows(forge, repo: str, carried: list[Row], ledger: Ledger) -> list[tuple[str, str | None]]:
    """The deploys a `ship` starts in `repo`, each (its name on the train, its workflow): where the forge names more
    than one there, one per workflow that still owes one of the changes `carried` (`owed`), in the connection's order,
    else the repository's one deploy, named by the repository (its workflow None when the forge chooses none)."""
    every = _every(forge, repo)
    if len(every) <= 1:
        return [(repo, every[0] if every else None)]
    lasts = _lasts(repo, ledger, forge)
    due = {w for c in carried for w in owed(c, forge, lasts)}
    return [(f"{repo} ({w})", w) for w in every if w in due]


def _every(forge, repo: str) -> list[str]:
    """Every deploy workflow the forge names for `repo`; [] when it chooses none."""
    return list(forge.workflows(repo, None)) if offers(forge, "workflows") else []


def _places(word: dict, ledger: Ledger) -> dict[str, dict]:
    row = ledger.get(word.get("train") or "")
    return row.data["repos"] if row is not None else {}


def _gone(name: str, word: dict, repo: str, units: list[str], now: datetime, ledger: Ledger) -> None:
    """A workflow of `repo` the train was to start that owes nothing any more (a deploy by hand shipped its changes
    before a retry started it): its place stops, and nothing starts there."""
    done = word["repos"]
    for unit, spot in _places(word, ledger).items():
        if spot.get("repo") == repo and unit not in done and unit not in units:
            done[unit] = "gone"
            _set(word, unit, STOPPED, "shipper.gone", f"Another deploy shipped {unit}'s changes before this train "
                 "started it, so it starts nothing there.", now, ledger, repo=repo)
            _save(name, word, ledger)


def _split(word: dict, repo: str, units: list[str], ledger: Ledger,
           carries: dict[str, list[str]] | None = None) -> None:
    """A repository whose deploy is several workflows rides the train as one place for each. Each takes the checks
    made for the repository, a plane's check only where `carries` (a place's name to the planes its deploy carries)
    has that plane (`_kept`)."""
    row = ledger.get(word.get("train") or "")
    if row is None or units == [repo] or repo not in row.data["repos"]:
        return
    made = row.data["repos"].pop(repo).get("checks") or []
    for u in units:
        mine = _kept(made, (carries or {}).get(u))
        row.data["repos"].setdefault(u, {"state": RIDING, "repo": repo, **({"checks": mine} if mine else {})})
    ledger.put(row)


def unshipped(repo: str, ledger: Ledger, forge=None, pin: str | None = None) -> list[Row]:
    """The changes that reached `repo`'s default branch and a deploy still owes (`owed`); with `pin`, those in that
    commit (`_at_pin`). A change reverted before it shipped leaves with the revert that undid it (`_owing`)."""
    return _owing(repo, ledger, forge, pin)[0]


def _owing(repo: str, ledger: Ledger, forge=None, pin: str | None = None) -> tuple[list[Row], dict[str, str]]:
    """(`unshipped`, each change that left: {its row id: the change that undid it or that it undid}). A change whose
    revert merged (core.engine `_learn` keeps `reverted_by` from `change.reverted`) and the revert, both owed and both
    in what is read, leave together: neither one's code is in that commit, so no deploy carries it, and a revert of a
    change that shipped stays, as it undoes what runs. A revert past the pin leaves the change in it (`_stale`)."""
    lasts = _lasts(repo, ledger, forge)
    rows = [r for r in ledger.rows(kind="land") if r.data.get("repo") == repo and r.data.get("merged_sha")]
    owing = {r.id: r for r in rows if owed(r, forge, lasts) and (pin is None or _at_pin(r, repo, pin, ledger))}
    undid: dict[str, list[str]] = {}            # a revert's row id -> the changes it undid
    for r in rows:
        if r.data.get("reverted_by"):
            undid.setdefault(f"git:{r.data['reverted_by']}", []).append(r.id)
    gone: dict[str, str] = {}
    for by, ids in undid.items():
        if by in owing and all(i in owing for i in ids):
            gone[by] = ", ".join(sorted(i.removeprefix("git:") for i in ids))
            gone.update({i: by.removeprefix("git:") for i in ids})
    return sorted((r for r in owing.values() if r.id not in gone), key=lambda r: (_merged_at(r), r.id)), gone


def _stale(repo: str, pin: str, ledger: Ledger, forge=None) -> list[tuple[Row, str]]:
    """The changes in `repo`'s pin that a revert merged after it undid, neither shipped: (the change, its revert's
    ref). A `ship` there deploys their code, which main no longer carries."""
    out = []
    for c in unshipped(repo, ledger, forge, pin):
        by = ledger.get(f"git:{c.data.get('reverted_by')}") if c.data.get("reverted_by") else None
        if by is not None and by.data.get("merged_sha") and not _at_pin(by, repo, pin, ledger):
            out.append((c, by.id.removeprefix("git:")))
    return out


def owed(change: Row, forge, lasts: dict[str | None, Row | None]) -> list[str | None]:
    """The deploys that still owe a merged `change`, by `lasts` (`_lasts`): none once it shipped. A repository with one
    deploy owes it ([None]) until a success there shipped it. With several deploy workflows, each workflow its paths
    choose (`Forge.workflows`; every one when Mandately did not see them) owes it until a success of its own shipped
    it; a change none chooses is owed ([None]) until any success there shipped it."""
    if len(lasts) == 1:
        return [] if _covers(lasts[None], change) else [None]
    paths = change.data.get("paths") if isinstance(change.data.get("paths"), list) else None
    chosen = [w for w in forge.workflows(change.data["repo"], paths) if w in lasts]
    if not chosen:
        return [] if _covers(lasts[None], change) else [None]
    return [w for w in chosen if not _covers(lasts[w], change)]


def _lasts(repo: str, ledger: Ledger, forge) -> dict[str | None, Row | None]:
    """The last successful deploy of `repo` (keyed None) and, where the forge names more than one deploy workflow
    there, each one's: the last success that came back to its environment (`Forge.environment`), or was linked to it.
    Each reads with the cut of the commit it built (`_cuts`)."""
    wins = _wins(repo, ledger)
    out: dict[str | None, Row | None] = {None: max(wins, key=lambda r: r.opened, default=None)}
    every = _every(forge, repo)
    if len(every) <= 1:
        return out
    for w in every:                             # several: the forge has `workflows`, so `environment` too
        env = str(forge.environment(repo, w) or "").lower()
        out[w] = max((r for r in wins if (env and str(r.data.get("environment") or "").lower() == env)
                      or (r.data.get("shipped") or {}).get("workflow") == w), key=lambda r: r.opened, default=None)
    return out


def _wins(repo: str, ledger: Ledger) -> list[Row]:
    """The successful deploys of `repo`, each read with the cut of the commit it built (`_cuts`). From an index kept
    once a snapshot (core.reads `index`), as `_merged_time`'s, not a read of every deploy on each call (STK-4742)."""
    return reads.index(ledger, "shipper.wins", lambda: _all_wins(ledger)).get(repo, [])


def _all_wins(ledger: Ledger) -> dict:
    out: dict = {}
    for r in reads.peek(ledger, "ship"):
        if r.data.get("state") == "success":
            out.setdefault(r.data.get("repo"), []).append(r)
    return {repo: _cuts(ds, ledger) for repo, ds in out.items()}


def _cuts(wins: list[Row], ledger: Ledger) -> list[Row]:
    """The successful deploys `wins` of one repository, each that keeps no cut read with the cut of the commit it
    built (`built`, `_covers`): when that commit merged, as the ledger holds it, else the cut, or the start, of the
    first of them that built it. A deploy of an earlier commit (a rollback, or a deploy of it again) begins after
    merges that commit does not hold, and ships none of them. A commit the ledger holds neither way keeps its start."""
    out: list[Row] = []
    first: dict[str, str] = {}                  # each commit built: the cut of the first success that built it
    for r in sorted(wins, key=lambda r: r.opened):
        sha, cut = built(r), (r.data.get("shipped") or {}).get("cut")
        if sha and not cut:
            at = _merged_time(str(r.data.get("repo")), sha, ledger)
            cut = at.isoformat() if at is not None else first.get(sha)
            if cut:
                r = replace(r, data={**r.data, "shipped": {**(r.data.get("shipped") or {}), "cut": cut}})
        if sha:
            first.setdefault(sha, cut or r.opened.isoformat())
        out.append(r)
    return out


def _covers(last: Row | None, change: Row) -> bool:
    """Did the successful deploy `last` ship `change`: it merged before the deploy began, or its merge commit is among
    the deploy's commits?"""
    if last is None:
        return False
    shipped = {c.get("sha") for c in last.data.get("commits") or []} | {last.data.get("sha")}
    cut = (last.data.get("shipped") or {}).get("cut")    # started behind main, or pinned: up to the commit it built
    if cut:                                     # its deploy's own commits run to main at the dispatch, past the cut
        return _merged_at(change) <= datetime.fromisoformat(cut)
    return change.data["merged_sha"] in shipped or _merged_at(change) < last.opened


def built(deploy: Row) -> str | None:
    """The commit a deploy built: the one the Shipper started it at (`shipped.sha`: a pinned deploy's pin, or the commit
    a deploy that starts after another shipped), else the forge's own `sha` (a deploy Mandately did not start). The
    forge reports a pinned deploy at main's head at its dispatch, which it ran from, not at what it built."""
    return (deploy.data.get("shipped") or {}).get("sha") or deploy.data.get("sha")


def newest(repo: str, ledger: Ledger) -> str:
    """The commit the Shipper judged for `repo`: the newest merge commit the ledger holds there (a pull request's or a
    push's), so every change in it was weighed for `ship`."""
    return max((r for r in ledger.rows(kind="land") if r.data.get("repo") == repo and r.data.get("merged_sha")),
               key=lambda r: (_merged_at(r), r.id)).data["merged_sha"]


def request(change: Row) -> tuple[str, str]:
    """The request a change belongs to at `ship`, (its key, its row): the issue its title or branch names, else the
    change itself, at its own class. A key only its description names is no request: anyone can write one there."""
    issue = change.data.get("issue")
    return (str(issue), f"board:{issue}") if issue else (change.id.removeprefix("git:"), change.id)


def _named(change: Row, requests: list[str]) -> bool:
    """Is the change one of these requests', or named by its ref?"""
    key, _ = request(change)
    return key in requests or any(engine.names_change(change.id, k) for k in requests)


def _repos(requests: list[str], said: datetime, ledger: Ledger, forge=None) -> dict[str, list[Row]]:
    """The repositories where a change of these requests merged before the word was `said` and is not shipped, whether
    or not the git connection deploys them: `_work` asks and starts only in those `deploys` says yes to."""
    out: dict[str, list[Row]] = {}
    repos = {r.data.get("repo") for r in ledger.rows(kind="land") if r.data.get("merged_sha") and _named(r, requests)}
    for repo in sorted(str(x) for x in repos if x):
        mine = [r for r in unshipped(repo, ledger, forge) if _named(r, requests) and _merged_at(r) <= said]
        if mine:
            out[repo] = mine
    return out


def _requests(carried: list[Row], policy: PolicySet, ledger: Ledger) -> list[dict]:
    """The requests the changes `carried` belong to, each with its class, the role its `ship` needs, the holder whose
    word, given after its last change merged and after each successful deploy that left it out began (a rollback,
    `_cuts`), lets it go, and whether it waits for one. A class the control issue's `autoship` does not cover needs a
    `ship` as if its row said `ship: ship` (core.control); `rule` cites what asks."""
    lv = control.levers(control.at_issue(ledger), ledger)
    last: dict[tuple[str, str], datetime] = {}
    ids: dict[tuple[str, str], list[str]] = {}
    for r in carried:                           # a word before a success that left a change out counts for nothing
        key = request(r)
        at = max([_merged_at(r), *(d.opened for d in _wins(str(r.data.get("repo")), ledger) if not _covers(d, r))])
        last[key] = max(last.get(key, at), at)
        ids.setdefault(key, []).append(r.id)
    out = []
    for (key, rid), merged in sorted(last.items()):
        row = ledger.get(rid)
        klass = policy.classes.get(row.impact if row and row.impact in policy.classes else policy.default_class)
        lever = klass.ship == ALONE and not lv.ship_covers(klass.key, policy)
        needs = "ship" if lever else klass.ship
        by = None if needs == ALONE else engine.given([rid], ("ship",), needs, policy, ledger, since=merged)
        out.append({"key": key, "row": rid, "class": klass.key, "needs": needs, "ship_by": by,
                    "waits": needs != ALONE and by is None, "changes": ids[(key, rid)],
                    "rule": control.AUTOSHIP if lever else policy.rule(f"classes.{klass.key}.ship")})
    return out


# --- the departure (STK-3227) -----------------------------------------------------------------------------------------
DEPARTURE = "mandately:departure/"      # the event a departure's ask is raised by: this and the time it ran
EVERY = "ship all"                      # the reply a ship ask recommends: what waits when it is said (core.commands)


@dataclass
class Departure:
    named: list[str] = field(default_factory=list)      # the requests that wait for a `ship`; [] when none does
    asked: bool = False                 # one ask posted, or kept on the ledger for the watch's next pass to post
    stands: str | None = None           # the departure's ask still open while work waits: no second one
    moved: list[str] = field(default_factory=list)      # the requests the departure's earlier ask named, closed now
    failed: list[str] = field(default_factory=list)     # "<issue>: <why>": the ask the board did not take
    waits: str | None = None            # pinned: why nothing is asked yet (its release candidates have no pass)
    on: str | None = None               # the issue its ask is on: the control issue, or (the train tables) a train's
    trains: dict[str, str] = field(default_factory=dict)    # the train tables: each place's train issue, {place: key}
    alone: list[str] = field(default_factory=list)      # the requests that ship alone whose merged code waits (`alone`)


def deploys(repo: str, forge) -> bool:
    """Does the git connection deploy `repo`: it names a deploy workflow there, or it names none by repository (its
    `deploy` chooses, as `_flows` reads it)?"""
    return not offers(forge, "workflows") or bool(forge.workflows(repo, None))


def waiting(policy: PolicySet, ledger: Ledger, forge=None, pins: dict[str, str] | None = None) -> list[dict]:
    """The requests a departure names, by key: merged and not shipped in a repository the forge deploys (`deploys`),
    of a class whose `ship` is the role `ship` (`_requests`), with no `ship` from a holder since their last change merged
    and no `hold` standing. Each as `_requests` gives it, with the repositories it waits in (`repos`). With `pins` (a
    departure that waits for its release candidates' pass), only those repositories, and their changes in the pin."""
    out: dict[str, dict] = {}
    repos = {r.data.get("repo") for r in ledger.rows(kind="land") if r.data.get("merged_sha")}
    for repo in sorted(str(x) for x in repos if x):
        if not deploys(repo, forge) or (pins is not None and repo not in pins):
            continue
        carried = unshipped(repo, ledger, forge, pins[repo] if pins is not None else None)
        for r in _requests(carried, policy, ledger):
            if r["waits"] and r["needs"] == "ship" and \
                    engine.held([r["row"]], ledger, policy, for_word="ship") is None:
                got = out.setdefault(r["key"], {**r, "repos": [], "changes": []})
                got["repos"].append(repo)
                got["changes"] += r["changes"]
    return [out[k] for k in sorted(out)]


ALONE_WAITS = "alone-waits"             # the mark of the merged code of work that ships alone and waits (`keep_alone`)


def alone(policy: PolicySet, ledger: Ledger, forge=None) -> list[dict]:
    """The requests whose class ships alone (classes.yml `ship: alone`, under the control issue's `autoship`) with a
    change that is code (`_code`), merged and not shipped in a repository the forge deploys, and no `hold` standing,
    oldest first. Such work rides only a deploy that a word for other work starts, so with nothing else waiting no
    deploy ever carries it: from 2026-11-15 to 11-19 the departure named nothing and nothing shipped (STK-4180).
    Each as `_requests` gives it, with the repositories it waits in (`repos`) and when its oldest such change merged
    (`since`). The control plane had no class that shipped alone: every range of code got its ask, which the Steward
    answered in the owner's place under `autoship` (its tools/shipper.py:3580-3593 ship_ask)."""
    out: dict[str, dict] = {}
    repos = {r.data.get("repo") for r in ledger.rows(kind="land") if r.data.get("merged_sha")}
    for repo in sorted(str(x) for x in repos if x):
        if not deploys(repo, forge):
            continue
        code = [c for c in unshipped(repo, ledger, forge) if _code(c, policy)]
        for r in _requests(code, policy, ledger):
            if r["needs"] != ALONE or engine.held([r["row"]], ledger, policy, for_word="ship") is not None:
                continue
            first = min(_merged_at(c) for c in code if request(c)[0] == r["key"])
            got = out.setdefault(r["key"], {**r, "repos": [], "since": first})
            got["repos"].append(repo)
            got["since"] = min(got["since"], first)
    return sorted(out.values(), key=lambda r: (r["since"], r["key"]))


def keep_alone(policy: PolicySet, ledger: Ledger, forge=None) -> list[dict]:
    """`alone`, kept on the ledger for Health, which reads no forge (the mark `ALONE_WAITS`, core.health
    `alone_unshipped`): by the departure and by each pass of the Shipper, written only when it changes, and gone once
    nothing waits."""
    got = alone(policy, ledger, forge)
    kept = json.dumps([{"key": r["key"], "row": r["row"], "class": r["class"], "repos": r["repos"],
                        "since": r["since"].isoformat()} for r in got]) if got else None
    if ledger.marks(ALONE_WAITS).get(ALONE_WAITS) != kept:
        ledger.set_mark(ALONE_WAITS, kept)
    return got


def alone_waits(ledger: Ledger) -> list[dict]:
    """What `keep_alone` last kept: each request that ships alone whose merged code waits for a deploy, oldest first,
    as {key, row, class, repos, since}."""
    raw = ledger.marks(ALONE_WAITS).get(ALONE_WAITS)
    try:
        return list(json.loads(raw)) if raw else []
    except ValueError:
        return []


def _alone_line(keys: list[str], ledger: Ledger) -> str:
    """The departure's sentence naming the work that ships alone whose merged code waits (`alone_waits`), but for
    `keys`, which its ask names already; "" when none does."""
    rest = [w for w in alone_waits(ledger) if w["key"] not in keys]
    if not rest:
        return ""
    one = len(rest) == 1
    return (f" Merged code that ships alone waits for a deploy too: {and_list([w['key'] for w in rest])}, class "
            f"{' or '.join(sorted({w['class'] for w in rest}))} work, which {'rides' if one else 'ride'} the next "
            "deploy a `ship` starts.")


def depart(issue: str, forge, policy: PolicySet, ledger: Ledger, now: datetime,
           post: Callable[[str, str, list], tuple], board=None) -> Departure:
    """The departure: one ask to the holders of `ship` about the control issue `issue`, naming each request `waiting`,
    posted through `post(ref, text, who, ask)` (the watch's `_post`: on the control issue's own sub-issue, assigned to
    one person, as any ask). Its reply is `ship all` (`EVERY`), which ships what waits when it is said (`heard`), so
    the ask stays true as more merges: while a departure's ask is open, posted or still to post, and anything waits, it
    stands and nothing more is asked. With nothing waiting, nothing is asked and an open one closes as moved
    (`asks.moot`). A departure's ask from before `ship all`, whose reply was a list of keys, closes as moved too, and
    one with `ship all` takes its place. The control plane's train asked once per range, its reply `ship all`
    (tools/shipper.py:2149, STK-2938). Nothing is asked when the board's writes are off.
    With ship.yml `pin` and a `candidate` row for a deploy the departure fixes, the release candidates are checked at
    the pins first and each train's ask waits for its own pass (`_hold_for_pass`): the departure records why it asks
    nothing yet (`waits`), and the watch's pass posts the ask once they passed, or, while another's check still runs or
    did not pass, an ask of their own for the trains whose candidate passed (`_waiting_asks`). An ask that stands
    keeps the departure from asking again, one per train among them. The control plane asked no
    `ship` until the release candidate passed, and said what it waited on (its tools/shipper.py:3503-3519, `ask_why`;
    :2101-2139 candidate_state, "(FAILED; the Conductor has it)").
    With selection.yml's train tables and a `board`, the departure first files each place's train issue at its commit
    where `train_file` says (`_file_trains`), and the ask goes on the train issue `train_ask` names, assigned to the one
    person `asks.to` picks: the control issue gets no ship ask. Without `board`, the tables, or an issue filed, as
    before."""
    _same_run(ledger, now, forge)
    due = waiting(policy, ledger, forge)
    res = Departure(named=[r["key"] for r in due], alone=[r["key"] for r in keep_alone(policy, ledger, forge)])
    if res.alone:                               # named at every departure, an ask or none (STK-4180)
        _on_issue(issue, f"{DEPARTURE}{now.isoformat()}#alone", "shipper.alone",
                  f"Merged code that ships alone waits for a deploy to carry it: {and_list(res.alone)}. It rides the "
                  "next deploy a `ship` starts: `ship all`, or a `ship` naming it, starts one.", now, ledger)
    for a in [r for r in ledger.rows(kind="ask", open_only=True) if r.closed is None and not r.data.get("timeout")
              and not r.data.get("asked_by") and r.data.get("departure")]:
        if due and a.data.get("recommended") == EVERY:     # one per train once some were asked alone
            if res.stands is None:
                res.stands, res.on = a.id, a.refs[0].removeprefix("board:")
            continue
        res.moved = list(a.data.get("named") or str(a.data.get("recommended") or "").split()[1:])
        why = (f"It asked for a `repin` of {and_list(res.moved)}: this departure pins main as it is now, and a new ask "
               "takes its place." if due and a.data.get("recommended") == "repin" else
               f"It named {and_list(res.moved)}, and its reply was their keys: a new ask, whose reply is `ship all`, "
               "takes its place." if due else f"It named {and_list(res.moved)}, and nothing waits for a `ship` any more.")
        asks.moot(a, why, now, f"{DEPARTURE}{now.isoformat()}#moved", ledger)
        if not due:                             # its trains end there: nothing is left to ship
            _end_tickets({"issues": a.data.get("issues") or {}, "event": asks.raised_by(a), "kind": "departure"},
                         "Nothing waits for a `ship` at its commit any more.", ledger)
    if not due:
        for name, rec in _pending_marks(ledger):
            if rec["kind"] == "departure" and rec["issue"] == issue and not _left(rec, due, forge, ledger):
                _end_ask(name, rec, "Nothing waits for a `ship` any more, so it asks nothing.", now, ledger)
        _told(board, forge, policy, ledger, now, res)
        return res
    if res.stands is not None:
        return res
    event = f"{DEPARTURE}{now.isoformat()}"
    pins = {repo: newest(repo, ledger) for repo in sorted({x for r in due for x in r["repos"]})} \
        if _pinned(policy) else {}              # the departure's commit: the box checks it and `ship` deploys it
    standing = next((rec for _, rec in _pending_marks(ledger) if rec["kind"] == "departure" and rec["issue"] == issue
                     and pins and rec["pins"] == pins), None)    # its own ask still waits for the pass: it stands
    if _trains_on(board, policy):               # each place's train, at the commit a `ship` now would deploy
        at = pins or {repo: newest(repo, ledger) for repo in sorted({x for r in due for x in r["repos"]})}
        res.trains = dict(standing.get("issues") or {}) if standing else \
            _file_trains(board, forge, policy, ledger, now, at, res, event=event)
    if pins and (policy.ship or {}).get("candidate"):
        res.waits = _hold_for_pass(issue, event, [r["key"] for r in due], pins, forge, policy, ledger, now,
                                   res.trains)
        if res.waits is not None:
            _told(board, forge, policy, ledger, now, res)
            return res
    row, why = _departure_ask(issue, due, pins, event, policy, ledger, now, post, res.trains, forge=forge)
    res.asked = row is not None
    res.on = row.refs[0].removeprefix("board:") if row is not None else None
    if why is not None:
        res.failed.append(f"{res.on or issue}: the departure's ask: {why}")
    if res.asked:
        _ahead(issue, due, forge, policy, ledger, pins, res.trains)
    _told(board, forge, policy, ledger, now, res)
    return res


def _told(board, forge, policy: PolicySet, ledger: Ledger, now: datetime, res) -> None:
    """The departure's train issues brought up to date on the board as the watch's pass does (`_tell_tickets`): their
    notes, members and the ask's person. Nothing without a board; a board whose writes are off waits for the pass."""
    if board is None:
        return
    try:
        _tell_tickets(board, forge, policy, ledger, now, res)
    except (WritesOff, NotImplementedError):
        pass


def _departure_ask(issue: str, due: list[dict], pins: dict[str, str], event: str, policy: PolicySet, ledger: Ledger,
                   now: datetime, post: Callable[[str, str, list], tuple], trains: dict[str, str] | None = None,
                   units: list[str] | None = None, forge=None) -> tuple[Row | None, str | None]:
    """Post the departure's ask about the control issue `issue`, naming the requests `due`, with its `pins` on its row,
    raised by the departure's `event`: (its row, why it was not posted), as `asks.post` returns them. With train issues
    (`trains`, the train tables), on the train issue of the place that goes first instead (`_train_ask`). `units`: an
    ask about those places alone (`_waiting_asks`), kept on its row for the word that answers it (`_asked`), raised by
    an id of its own beside the departure's other asks (`base`, the departure's)."""
    more: dict = {}
    if units is not None:
        trains = {u: k for u, k in (trains or {}).items() if u in units}
        more, event = {"units": list(units), "base": event}, f"{event}#{_digest(','.join(units))}"
    keys = [r["key"] for r in due]
    classes = sorted({r["class"] for r in due})
    rules = list(dict.fromkeys(r["rule"] for r in due))
    one = len(keys) == 1
    if trains and any(_ticket(k, ledger) for k in trains.values()):
        return _train_ask(trains, due, pins, event, policy, ledger, now, post, more, forge)
    ask = asks.Ask(ref=issue, needs="ship", who=[p for p in asks.holders(policy, "ship") if not policy.is_agent(p)],
                   what=f"Merged work waits for a `ship`: {_count(len(keys), 'request')}.",
                   why=f"{'It is' if one else 'They are'} {and_list(keys)}, class {' or '.join(classes)} work, merged "
                       f"and not deployed. {'It ships' if one else 'Each ships'} on a `ship` from a person who holds "
                       f"`ship`, given after its last change merged{_autoship(rules, ledger)}."
                       f"{_alone_line(keys, ledger)} ({', '.join(rules)})",
                   options=[(EVERY, "Mandately deploys all the merged work that waits when you answer, these and any "
                                    "merged since")],
                   recommended=EVERY,
                   if_no_answer="nothing is deployed, and the merged work waits. This ask stays open until it is "
                                "answered or nothing waits.", details=ship_summary.text(said := _summary(due, policy,
                                                                                                    ledger, now)))
    raised = Event("board", "departure", now, issue, BOT, {}, id=event)
    return asks.post(ask, raised, rules[0], now, post, ledger,
                     {"named": keys, "departure": True, **({"pin": pins} if pins else {}), **more, "summary": said})


def _train_ask(trains: dict[str, str], due: list[dict], pins: dict[str, str], event: str, policy: PolicySet,
               ledger: Ledger, now: datetime, post: Callable[[str, str, list], tuple],
               more: dict | None = None, forge=None) -> tuple[Row | None, str | None]:
    """The departure's ask on the train issue of the first place whose `train_ask` row says `ask` (else the first),
    asked there alone (`on_issue`: one comment, and no sub-issue; the watch's pass gives the issue to the person asked,
    `_give`): its first line names the train and its members, its text counts the changes and requests the `ship`
    deploys and points at the list above it, and names the other trains it ships; its reply is `ship all`, as before.
    The control plane's ask on its train issue (tools/shipper.py:3580-3629: "ASK (ship): the {kind} train ({members}):
    ", assigned to the person asked; :2142-2180 the range and its count, "this is where you accept the request").
    Pinned, a train whose `ship` cannot deploy its pin as its list says (`_stuck`: a change in it that main reverted
    since, or inputs its deploy cannot be sent) is asked for a `repin` instead, recommended, and never `ship all`; with
    no answer the next departure pins main (core.trains REPIN). STK-5190: at 19:26 on 2026-12-07 the app train's ask
    offered `ship all` at 3d69c82, though #1938 had reverted #1780 at 18:52 and its `mode` input could not be read, so
    its one reply would have stopped at that read. The control plane asked no `ship` its deploy would refuse and said
    why once per range (tools/shipper.py:3567-3570), and re-pinned on a person's `repin` (:601-657); it read each range
    from git on every pass (:2708, :2770), so a revert took a change out with no rule of its own (`_owing` is new)."""
    keys = [r["key"] for r in due]
    classes = sorted({r["class"] for r in due})
    rules = list(dict.fromkeys(r["rule"] for r in due))
    found = [t for t in (_ticket(k, ledger) for k in trains.values()) if t is not None]
    lead = next((t for t in found if t.get("asks", True)), found[0])
    rest = [t for t in found if t is not lead]
    at = f", at {pin[:7]}" if (pin := (pins or {}).get(lead["repo"])) else ""
    follow = "".join(f" The {t['kind']} train ({t['key']}) "
                     + ("follows once this one has shipped" if t.get("follows") else "ships on the same `ship`")
                     + f", with {_count(t.get('changes') or 0, 'change')}." for t in rest)
    one = len(keys) == 1
    stuck = [f"The {t['kind']} train ({t['key']}): {why}." for t in found
             if pins and (why := _stuck(t, policy, ledger, forge))]
    if stuck:
        _, _, how, wait = records.REPIN
        rule = policy.rule("ship.pin")
        ask = asks.Ask(ref=lead["key"], needs="ship",
                       who=[p for p in asks.holders(policy, "ship") if not policy.is_agent(p)], on_issue=True,
                       what=f"the {lead['kind']} train ({lead.get('body') or _body(lead.get('members') or [])}): a "
                            "`repin` before its `ship`.",
                       why=f"Its `ship` cannot deploy the list above as it stands. {' '.join(stuck)} {how} ({rule})",
                       options=[("repin", "Mandately pins main as it is now, checks it, and asks for a `ship` on it"),
                                ("hold", "nothing is deployed until someone says otherwise")],
                       recommended="repin", if_no_answer=wait,
                       details=ship_summary.text(said := _summary(due, policy, ledger, now)))
        raised = Event("board", "departure", now, lead["key"], BOT, {}, id=event)
        return asks.post(ask, raised, rule, now, post, ledger,
                         {"named": keys, "issues": dict(trains), "departure": True, "pin": pins, "stuck": stuck,
                          **(more or {}), "summary": said})
    ask = asks.Ask(ref=lead["key"], needs="ship",
                   who=[p for p in asks.holders(policy, "ship") if not policy.is_agent(p)], on_issue=True,
                   what=f"the {lead['kind']} train ({lead.get('body') or _body(lead.get('members') or [])}): "
                        f"{_count(lead.get('changes') or 0, 'change')} of "
                        f"{_count(lead.get('requests') or 0, 'request')} wait for a `ship`.",
                   why=f"The list above is what it deploys{at}.{follow} Of them, {and_list(keys)} "
                       f"{'is' if one else 'are'} class {' or '.join(classes)} work, merged and not deployed, which "
                       f"ships only on a `ship` from a person who holds `ship`, given after its last change "
                       f"merged{_autoship(rules, ledger)}.{_alone_line(keys, ledger)} ({', '.join(rules)})",
                   options=[(EVERY, "Mandately deploys this train as its list says"
                                    + (", then each train after it in its turn" if rest else ""))],
                   recommended=EVERY,
                   if_no_answer="nothing is deployed, and the merged work waits. This ask stays open until it is "
                                "answered or nothing waits.", details=ship_summary.text(said := _summary(due, policy,
                                                                                                    ledger, now)))
    raised = Event("board", "departure", now, lead["key"], BOT, {}, id=event)
    return asks.post(ask, raised, rules[0], now, post, ledger,
                     {"named": keys, "issues": dict(trains), "departure": True, **({"pin": pins} if pins else {}),
                      **(more or {}), "summary": said})


def _summary(due: list[dict], policy: PolicySet, ledger: Ledger, now: datetime) -> dict:
    """The ship summary of the requests `due` (core.ship_summary, STK-4844): what each change did, beside the ask."""
    return ship_summary.summary(due, policy, ledger, now)


def summary_now(row: Row, policy: PolicySet, ledger: Ledger, now: datetime, forge=None) -> dict | None:
    """The ship summary of the open ship ask `row` as the ledger reads at `now`, since its reply, `ship all`, deploys
    what waits when it is said and `_settle_asks` keeps it open while its range grows: what a deploy of its repository
    carries for its role (the Shipper's ask per range, `ship`), what waits at its pin (a re-pin's, `pin`), or what waits
    for a `ship` (a departure's, `waiting`, within its pins). None for an ask with no summary. Without `forge` (the
    stack's page reads none), each repository is read as one deploy (`owed`)."""
    d = row.data
    if not isinstance(d.get("summary"), dict):
        return None
    if d.get("ship"):
        repo, role = d["ship"]["repo"], d["ship"]["role"]
        due = [r for r in _requests(unshipped(repo, ledger, forge), policy, ledger)
               if r["waits"] and r["needs"] == role]
    elif d.get("departure"):
        due = waiting(policy, ledger, forge, d.get("pin") or None)
    elif d.get("pin"):
        repo, pin = next(iter(d["pin"].items()))
        due = _requests(unshipped(repo, ledger, forge, pin), policy, ledger)
    else:
        return None
    return _summary(due, policy, ledger, now)


def _ahead(issue: str, due: list[dict], forge, policy: PolicySet, ledger: Ledger,
           pins: dict[str, str] | None = None, trains: dict[str, str] | None = None) -> None:
    """With ship.yml `candidate` rows: ask the Minter for the release candidate of each deploy the departure's requests
    wait in, at the commit a `ship` now would start it at, so the verdict is on the departure's issue before the word
    comes. A `ship` then starts at once where the deploy still carries the same changes (`candidate`, `own`), and
    waits for a check of its own where it does not. The control plane minted the train's box at its departure
    (tools/boxminter.py:282 candidates; tools/shipper.py:518 the train, one release-candidate box and one ask)."""
    if not (policy.ship or {}).get("candidate"):
        return
    for repo in sorted({repo for r in due for repo in r["repos"]}):
        judged = (pins or {}).get(repo) or newest(repo, ledger)    # pinned: the commit the departure fixed
        carried = unshipped(repo, ledger, forge, (pins or {}).get(repo))
        if not carried:
            continue
        for unit, flow in _flows(forge, repo, carried, ledger):
            got = candidate(repo, unit, flow, judged, carried, (trains or {}).get(unit) or issue, forge, policy, ledger)
            if got is not None and minter.verdict_for(got[0], ledger) is None:
                _mark(got[0], ledger)


def _mark(want: minter.Want, ledger: Ledger, word: str | None = None, keep: bool = False) -> None:
    """Ask the Minter for the check `want` is, by its mark, unless the mark asks for it already. `word`: the event of
    the `ship` that waits for it, or of the ask that waits for its pass, so the mark goes when that no longer waits
    (`_unmark`). `keep`: a mark that asks for the same check for another word stays as it is."""
    held = {"repo": want.repo, "sha": want.sha, "issue": want.issue, "verify": want.verify, "shots": want.shots,
            "recheck": want.recheck, "timeout": want.timeout, "own": want.own, "word": word,
            **({"parts": [[p.name, p.command, p.timeout] for p in want.parts]} if want.parts else {})}
    had = json.loads(ledger.marks(minter.CANDIDATE).get(want.ref) or "{}")
    if keep and had and {k: v for k, v in had.items() if k not in ("word", "issue")} == \
            {k: v for k, v in held.items() if k not in ("word", "issue")}:
        return
    if had != held:
        ledger.set_mark(want.ref, json.dumps(held))


def _unmark(board, ledger: Ledger, now: datetime, res: Result) -> None:
    """Take away each release candidate's mark that nothing waits for: one a `ship` asked for whose word no longer
    waits there (its place failed, stopped, was asked about or started), one an ask that waits for its pass asked for
    once it no longer waits for that check (`ASKING`, `units`), and one the departure asked for ahead once it has its
    verdict, or the Minter gave up on it. Its box then goes like any box, idle. A re-run the check still owes is dropped
    with it (`_drop_rerun`): while the train waits, an owed re-run runs at its time, as the control plane kept a train's
    box and its owed re-run while the train was open (its tools/boxminter.py:1025-1027, :1138-1145, :1245-1251)."""
    waits = {json.loads(raw)["event"]: json.loads(raw).get("candidates") or {} for raw in ledger.marks(WORD).values()}
    waits.update({rec["event"]: {u: True for u in rec.get("units") or []} for _, rec in _pending_marks(ledger)})
    for name, raw in ledger.marks(minter.CANDIDATE).items():
        try:
            held = json.loads(raw)
            want = minter.candidate_want(name, held)
        except (ValueError, KeyError, TypeError):
            continue
        if held.get("word") is not None:
            stale = name.removeprefix(minter.CANDIDATE) not in waits.get(held["word"], {})
        else:
            stale = minter.verdict_for(want, ledger) is not None or minter.gave_up(want, ledger)
        if stale:
            _drop_rerun(name, held, want, board, ledger, now, res)
            ledger.set_mark(name, None)


def _unask(unit: str, board, ledger: Ledger, now: datetime, res: Result) -> None:
    """Ask the Minter no longer for the release candidate of `unit` (its train ended there), dropping a re-run it owes
    with its line (`_drop_rerun`)."""
    name = f"{minter.CANDIDATE}{unit}"
    raw = ledger.marks(minter.CANDIDATE).get(name)
    if raw is None:
        return
    try:
        held = json.loads(raw)
        _drop_rerun(name, held, minter.candidate_want(name, held), board, ledger, now, res)
    except (ValueError, KeyError, TypeError):
        pass                                    # a mark this version cannot read owes nothing it can drop
    ledger.set_mark(name, None)


def _drop_rerun(name: str, held: dict, want: minter.Want, board, ledger: Ledger, now: datetime, res: Result) -> None:
    """A release candidate whose train no longer waits for it, while its box owes a re-run of its check (connections.yml
    `cloud.reruns`): the re-run is dropped, one line on the train's issue (the check's `issue`) says so, and the box
    goes when it has sat idle, not held to the re-run's time. On 14 November 2026 the app's re-run, due at 19:05:55Z,
    never ran once its word ended at 18:42:55Z, and its box idled until 20:05:55Z with no line anywhere."""
    rows = minter.rows_for(name, ledger)
    owed = next((r.data["rerun"] for r in reversed(rows) if r.closed is None and r.data.get("rerun")
                 and r.data["rerun"].get("key") == want.key), None)
    if owed is None:
        return
    minter._forget(rows, ledger)
    unit = name.removeprefix(minter.CANDIDATE)
    due = datetime.fromisoformat(owed["at"]).astimezone(timezone.utc)
    text = (f"The re-run of the release candidate check of {unit} at {want.sha[:7]}, due at {due:%H:%M} UTC, is "
            "dropped: its train no longer waits for it. Its box goes once it has sat idle.")
    _comment(board, want.issue, text, f"{want.issue}: the dropped re-run of {unit}", res)
    train = ledger.get(TRAIN + str(held.get("word") or ""))
    row = train if train is not None else ledger.get(f"board:{want.issue}")
    if row is not None:
        ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                                 event=f"{name}#rerun-dropped:{want.key}", verdict="record", rule="shipper.rerun",
                                 reason=text))


# --- an ask that waits for its release candidates' pass, and the role told of a FAIL (ship.yml `pin`) ------------------
# The control plane asked no `ship` until the release candidate passed, and said what it waited on: "not asking yet:
# <why>" (its tools/shipper.py:3503-3519 `ask_why`; :2101-2139 candidate_state: "(check running)", "(FAILED; the
# Conductor has it)"). A FAIL mentioned the Conductor on the train's own issue and named the failing train: "send it
# back or fix the check" (tools/boxminter.py:3150-3166, :3217-3229), and the owner was not asked while it was red
# (:3514-3519). A check with no verdict 45 minutes past its start and its `verify_timeout` woke the Conductor again
# (policy/lifecycle.yml:575 `state: candidate, fact: box, after: 45, fire: stall, to: conductor, plus: verify_timeout`).
def _train_issue(word: dict, ledger: Ledger, unit: str | None = None) -> str:
    """The issue a train's notes, its release candidates' checks (the Minter posts their verdicts there, and their box
    rows keep it), its wakes and its asks go on: with the train tables, the train issue of the place `unit` (a place,
    or a repository: its place that goes first; none named: the train that goes first, `_ticket_issue`); else the
    word's (`_word_issue`)."""
    return _ticket_issue(word, ledger, unit) or _word_issue(word, ledger)


def _word_issue(word: dict, ledger: Ledger) -> str:
    """The issue a word's own replies go on, and a train's when it has no issue of its own: the issue the word was said
    on, or, for a word said on an ask's own issue under the control issue (a departure's), that ask's issue, never the
    control issue then. An ask that waits for its pass (`ASKING`) is the word it asks for: a departure's, the issue it
    is about. What is not about one train ("X has no deploy workflow in the rules") stays here."""
    said = word.get("on")
    if said and said != word["issue"] and word["issue"] == control.at_issue(ledger):
        return str(said)
    return str(word["issue"])


def _pending_marks(ledger: Ledger) -> list[tuple[str, dict]]:
    """The asks that wait for their release candidates' pass (`ASKING`), oldest first: (the mark, its record)."""
    out = []
    for name, raw in ledger.marks(ASKING).items():
        try:
            out.append((name, json.loads(raw)))
        except ValueError:
            continue
    return sorted(out, key=lambda x: x[1]["at"])


def _pending(ledger: Ledger) -> list[dict]:
    return [rec for _, rec in _pending_marks(ledger)]


def not_asking(ledger: Ledger) -> str | None:
    """Why the departure asks for no `ship` yet (its release candidates have no pass), for the Overview; None when no
    departure waits."""
    waits = [rec for rec in _pending(ledger) if rec["kind"] == "departure" and rec.get("why")]
    return waits[-1]["why"] if waits else None


def failed(ledger: Ledger) -> list[tuple[Row, Row]]:
    """Each train that failed with no `rollback` or `rollforward` worked through yet, while an ask about its word stands
    on its issue, newest first: (the train's row, that ask's row). The ask's `shape` holds the replies `_after` (or
    `_again`) chose, which the Inbox and Overview offer as they are (STK-3765 step 3: they drew Roll back and Roll
    forward of their own, against ship.yml `recommend`, a `rollback: never` plane and `hold`)."""
    out = []
    for row in ledger.rows(kind="ship"):
        if row.data.get("via") != "train" or row.state != FAILED or row.data.get("rollback") \
                or row.data.get("rollforward"):
            continue
        word = row.data["word"]
        out += [(row, a) for a in asks.waiting(word["issue"], ledger) if a.data.get("base") == word["event"]][:1]
    return sorted(out, key=lambda pair: pair[0].updated, reverse=True)


def _needed(rec: dict, forge, policy: PolicySet, ledger: Ledger) -> list[tuple[str, minter.Want, dict]]:
    """The release candidates an ask that waits for its pass (`rec`) needs, at its pins: (each deploy's name on the
    train, its check, its ship.yml row)."""
    out = []
    for repo, pin in sorted((rec.get("pins") or {}).items()):
        carried = unshipped(repo, ledger, forge, pin)
        if not carried:
            continue
        for unit, flow in _flows(forge, repo, carried, ledger):
            got = candidate(repo, unit, flow, pin, carried, _train_issue(rec, ledger, unit), forge, policy, ledger)
            if got is not None:
                out.append((unit, *got))
    return out


def _read(needed: list[tuple[str, minter.Want, dict]], ledger: Ledger) -> tuple[list[str], list[str]]:
    """What the release candidates `needed` say now: (a phrase for each that has no pass, the deploys whose check still
    runs). No phrase: every one passed."""
    parts, running = [], []
    for unit, want, row in needed:
        v, sha = minter.verdict_for(want, ledger), want.sha[:7]
        if v is True:
            continue
        if v is False:
            parts.append(f"the release candidate check of {unit} at {sha} FAILED, and {_who_fixes(row)}")
        elif minter.gave_up(want, ledger):
            parts.append(f"no box could be readied for the release candidate check of {unit} at {sha}")
        else:
            running.append(unit)
            parts.append(f"waiting for the release candidate check of {unit} at {sha}")
    return parts, running


def _who_fixes(row: dict) -> str:
    return f"the {row['wake']} has it" if row.get("wake") else "a fix, then a `repin`, checks main again"


def _why(parts: list[str], asked: list[str] | None = None) -> str:
    head = f"Asked for the `ship` of {and_list(asked)}; not asking for the rest yet: " if asked else \
        "Not asking for a `ship` yet: "
    return head + "; ".join(parts) + "."


def _ready(rec: dict, needed: list[tuple[str, minter.Want, dict]], forge,
           ledger: Ledger) -> tuple[list[str], list[str], list[dict]]:
    """(The places at the pins of an ask that waits for its pass, not asked about yet, whose own release candidate
    passed or that need none; a phrase for each that waits for one asked about to ship; each of those whose leader's
    deploy failed or stopped, `_leader_end`, for Health): each train's ask waits on its own check alone, as the control
    plane's did (one ship task per train, each with its own candidate: its tools/shipper.py:2101-2139 candidate_state,
    :3503-3519), so a FAILED app check never holds the web's ask, nor does one still running. A place that starts after another (the forge's `after`) waits with it while that one has no
    pass, or was asked about alone and has not shipped (it still has work at the pins, a failed deploy's too), as the
    control plane's app train waited for the web train to be live (its tools/shipper.py:700-705, :715-727 `web_leg`);
    unlike there, it is then asked about on its own rather than riding the web's `ship`. Once the deploy of the one it
    goes after failed or stopped after its `ship`, its phrase says so, as `web_leg` stopped the app's leg there: it
    goes only once that one ships, after a fix there and a `repin` (or the next departure). Once the train of the one
    it goes after that this departure asked about shipped (`_leader`), it goes, though that one has work at the pins
    again: a `repin` moves the pins of every place of the repository, and the one asked about alone is never asked about
    again here, so it waited for a ship nothing would ask for (2026-12-04: the web shipped c8dddd6 at 23:09, the app's
    candidate passed at 7167fb3 after the owner's `repin`, and "goes after cd-prod.yml, which has not shipped yet" held
    its ask). The control plane's app leg waited for its web train to be live, not for main's web changes."""
    red = {unit for unit, want, _ in needed if minter.verdict_for(want, ledger) is not True}
    out, after, stuck, asked = [], [], [], rec.get("asked", ())
    for unit, _, _, follows in _places_at(rec["pins"], forge, ledger):     # the places that go first first
        if unit in red or follows in red:
            red.add(unit)
        elif follows in asked and unit not in asked:
            led = _leader(rec, follows, ledger)
            if led is not None and led[1].get("state") == SHIPPED:
                out.append(unit)                # its own train of `follows` is live, at the commit it was asked at
                continue
            red.add(unit)
            end = _leader_end(rec, follows, ledger)
            if end is None:
                after.append(f"{unit} goes after {follows}, which has not shipped yet")
                continue
            stuck.append({"unit": unit, **end})
            here = f" on {key}" if (key := (rec.get("issues") or {}).get(unit)) else ""
            after.append(f"{unit} goes after {follows}, whose deploy {end['how']} on {end['issue']}, so it does not "
                         f"go: a fix there first, then a `repin`{here} asks for it again")
        elif unit not in asked:
            out.append(unit)
    return out, after, stuck


def _leader_end(rec: dict, follows: str, ledger: Ledger) -> dict | None:
    """How the newest train since the ask `rec` that carried the place `follows` at its pin left it, once its deploy
    failed, or stopped with nothing more to wait for (a deploy cancelled or skipped, one that did not start): {follows,
    how, issue, at}, `issue` its train's issue. None while it rides, waits for a word, shipped, or never started. The
    control plane's `web_leg` (tools/shipper.py:715-727) stopped the app's leg on a web train that failed or was
    cancelled; `_after_leg` reads a train's place the same way."""
    best = _leader(rec, follows, ledger)
    if best is None or not (best[1].get("state") == FAILED or best[1].get("state") == STOPPED
                            and not best[1].get("waits")):
        return None
    row, spot = best
    return {"follows": follows, "how": "failed" if spot["state"] == FAILED else "stopped",
            "issue": (row.data.get("issues") or {}).get(follows) or row.data["word"]["issue"],
            "at": (row.closed or row.updated).isoformat()}


def _leader(rec: dict, follows: str, ledger: Ledger) -> tuple[Row, dict] | None:
    """The newest train since the ask `rec` that carried the place `follows`, at its pin or as that place's own train
    (its train issue the one `rec` keeps for it, `issues`): (its row, its place there). A `repin` moves `rec`'s pins,
    and the train it asked about alone keeps the commit it was asked at, so its issue finds it."""
    since, best = datetime.fromisoformat(rec["at"]), None
    own = (rec.get("issues") or {}).get(follows)
    for row in ledger.rows(kind="ship"):
        spot = (row.data.get("repos") or {}).get(follows) if row.data.get("via") == "train" else None
        repo = (spot or {}).get("repo") or follows
        if not isinstance(spot, dict) or row.opened < since:
            continue
        if (row.data.get("pin") or {}).get(repo) != (rec.get("pins") or {}).get(repo) and \
                not (own and (row.data.get("issues") or {}).get(follows) == own):
            continue
        if best is None or (row.opened, row.id) > (best[0].opened, best[0].id):
            best = (row, spot)
    return best


def behind(ledger: Ledger) -> list[dict]:
    """The trains a departure's ask waits on behind one whose deploy failed or stopped after its `ship` (`_ready`, kept
    on the ask's record as `behind`), for Health: each {unit, follows, how, issue, at}, oldest first."""
    return sorted((b for rec in _pending(ledger) for b in rec.get("behind") or ()), key=lambda b: (b["at"], b["unit"]))


def _left(rec: dict, due: list[dict], forge, ledger: Ledger) -> bool:
    """Does a departure's ask that waits for its pass still have work: requests wait for a `ship` at its pins (`due`),
    or, once some of its trains were asked about alone, a place not asked about still has work there."""
    if not rec.get("asked"):
        return bool(due)
    return any(unit not in rec["asked"] for unit, *_ in _places_at(rec["pins"], forge, ledger))


def _unit_due(pins: dict[str, str], units: list[str], forge, policy: PolicySet, ledger: Ledger) -> list[dict]:
    """What an ask about some of a departure's trains names: each request the places `units` carry at `pins` (`_owns`)
    whose class needs a person's `ship` and that no `hold` holds, as `waiting` gives it, whether or not a `ship` said
    for another train came since: a train starts only on a word said about it."""
    out: dict[str, dict] = {}
    for repo, pin in sorted(pins.items()):
        carried = unshipped(repo, ledger, forge, pin)
        for r in _requests(_owns(units, repo, carried, forge, ledger), policy, ledger):
            if r["needs"] == "ship" and engine.held([r["row"]], ledger, policy, for_word="ship") is None:
                got = out.setdefault(r["key"], {**r, "repos": [], "changes": []})
                got["repos"].append(repo)
                got["changes"] += r["changes"]
    return [out[k] for k in sorted(out)]


def _hold_for_pass(issue: str, event: str, named: list[str], pins: dict[str, str], forge, policy: PolicySet,
                   ledger: Ledger, now: datetime, trains: dict[str, str] | None = None) -> str | None:
    """With ship.yml `pin` and `candidate` rows: the departure checks its release candidates at its pins before it asks.
    None when every one passed already (or none is needed): it asks now. Else its ask waits (`ASKING`, read each pass
    by `_waiting_asks`), the checks still to run are asked for, and why it asks nothing yet is kept and returned. A
    departure that fixes new pins supersedes the trains waiting on a FAILED release candidate and an earlier departure
    that waits (`_supersede`); one at the same pins stands. `trains`: the train issues it filed (the train tables), kept
    on its record, where its checks' verdicts, its wakes and its ask go."""
    for _, rec in _pending_marks(ledger):
        if rec["kind"] == "departure" and rec["issue"] == issue and rec["pins"] == pins:
            return rec.get("why") or _why([])
    _supersede(pins, event, now, ledger)
    rec = {"kind": "departure", "issue": issue, "event": event, "at": now.isoformat(), "pins": pins, "named": named,
           **({"issues": dict(trains)} if trains else {})}
    needed = _needed(rec, forge, policy, ledger)
    parts, running = _read(needed, ledger)
    if not parts:
        return None
    for unit, want, _ in needed:
        if unit in running:
            _mark(want, ledger, event, keep=True)
    rec.update(units=running, why=_why(parts))
    _asking(ASKING + event, rec, now, ledger)
    _on_issue(_train_issue(rec, ledger), f"{event}#waits", "shipper.waiting", rec["why"], now, ledger)
    return rec["why"]


def _supersede(pins: dict[str, str], event: str, now: datetime, ledger: Ledger) -> None:
    """A departure that fixes new pins ends each pinned train that waits on a FAILED release candidate, once (a mark of
    its own, `SUPERSEDED`, never the word's, which the watch's pass may be writing: its next pass ends it with one line,
    `_superseded`), and each ask that still waits for its pass at older pins."""
    gone = ledger.marks(SUPERSEDED)
    for raw in ledger.marks(WORD).values():
        word = json.loads(raw)
        if word.get("pin") and SUPERSEDED + word["event"] not in gone and \
                any(c.get("failed") for c in (word.get("candidates") or {}).values()):
            ledger.set_mark(SUPERSEDED + word["event"], json.dumps({"at": now.isoformat(), "event": event,
                                                                     "pins": pins}))
    for name, rec in _pending_marks(ledger):
        if rec["pins"] != pins:
            _end_ask(name, rec, f"The departure of {ship_summary.at_time(now)} takes its place, at "
                                f"{and_list([sha[:7] for _, sha in sorted(pins.items())])}.", now, ledger,
                     ended="superseded")


def _superseded(name: str, word: dict, sup: dict, board, ledger: Ledger, now: datetime, res: Result) -> None:
    """A word a later departure superseded (`_supersede`, its mark `sup`): one line on the train's issue, its places that
    have not started stop, their checks are no longer asked for, and the word ends; a deploy it started goes on. Where
    its trains have issues of their own, each place's line is the note of its stop there (`_noted`), and the new
    departure closed those it found open (`_file_trains`)."""
    issue = _train_issue(word, ledger)
    ships = and_list([f"{sha[:7]}" if len(sup["pins"]) == 1 else f"{repo} at {sha[:7]}"
                    for repo, sha in sorted(sup["pins"].items())])
    text = (f"Superseded by the departure of {ship_summary.at_time(datetime.fromisoformat(sup['at']))}, "
            f"which ships {ships}.")
    if not sup.get("said"):
        if not _issues_of(word, ledger) and not _comment(board, issue, f"{text} This train starts nothing more.",
                                                         f"{issue}: the superseded train", res):
            return                              # tried again on the next pass
        sup["said"] = True
        ledger.set_mark(SUPERSEDED + word["event"], json.dumps(sup))
    done = word["repos"]
    for unit in sorted({*_places(word, ledger), *done}):
        if done.get(unit) not in (None, AFTER, MOVED, "waits"):
            continue
        done[unit] = "superseded"
        for kept in ("candidates", "flying", "preflights", "after"):
            (word.get(kept) or {}).pop(unit, None)
        if json.loads(ledger.marks(minter.CANDIDATE).get(f"{minter.CANDIDATE}{unit}") or "{}").get("word") == \
                word["event"]:
            _unask(unit, board, ledger, now, res)   # not the new departure's check of the same deploy
        spot = _places(word, ledger).get(unit) or {}
        _set(word, unit, STOPPED, "shipper.superseded", text, now, ledger,
             **({"repo": spot["repo"]} if spot.get("repo") else {}))
    _save(name, word, ledger)
    if "dispatching" not in done.values():
        ledger.set_mark(name, None)
        ledger.set_mark(SUPERSEDED + word["event"], None)


def _waiting_asks(forge, policy: PolicySet, ledger: Ledger, now: datetime, post: Callable[[str, str, list], tuple],
                  tell: "_Teller", res: Result) -> None:
    """Each ask that waits for its release candidates' pass (`ASKING`, a departure's or a re-pin's), once a pass: it
    ends when nothing waits at its pins any more, or on a person's `hold` on its issue (never the control issue's lever,
    `_held_since`); it is posted once every check passed. A departure's, while some check has no pass (running, FAILED
    or given up), is posted for the trains whose own passed alone (`_ready`, `units` on its row, `_unit_due` the
    requests they carry), and the others wait on (`asked`, the trains asked about already), each asked once its pass
    came, the ask ending with the last (`_left`). Else the checks still to run are asked for, the role a FAIL or a
    stall goes to is told (`_Teller`), and why it asks nothing yet is kept, one transition each time it changes. A
    departure's that a later one on the same issue took the place of ends too (the departure job runs beside the watch,
    so its end of the older one may be lost)."""
    pending = _pending_marks(ledger)
    for name, rec in pending:
        issue, kept = _train_issue(rec, ledger), json.dumps(rec)
        if records.row_of(rec, ledger, now) is None:
            records.departure(rec, now, ledger)     # one that waited before its record was kept (STK-4960)
        if rec["kind"] == "departure" and any(p["kind"] == "departure" and p["issue"] == rec["issue"]
                                              and p["at"] > rec["at"] for _, p in pending):
            _end_ask(name, rec, "A later departure takes its place.", now, ledger, ended="superseded")
            continue
        asked = rec.get("asked")                # the places asked about alone already (below)
        if rec["kind"] == "departure":
            due = waiting(policy, ledger, forge, rec["pins"])
            left = _left(rec, due, forge, ledger)
        else:
            repo, pin = rec["repo"], rec["pins"][rec["repo"]]
            carried = unshipped(repo, ledger, forge, pin)
            left = bool(carried)
        if not left:
            _end_ask(name, rec, "Nothing waits for a `ship` at its commit any more, so it asks nothing.", now, ledger)
            continue
        held = next(((w, i) for i in dict.fromkeys([issue, *_issues_of(rec, ledger).values()])
                     for w in [_held_since(i, datetime.fromisoformat(rec["at"]), policy, ledger)] if w), None)
        if held:
            _end_ask(name, rec, f"{held[0]} said `hold` on {held[1]}, so it asks nothing.", now, ledger,
                     ended="held")
            continue
        needed = [n for n in _needed(rec, forge, policy, ledger) if n[0] not in (asked or ())]
        for unit, want, _ in needed:
            _verdict_fact(rec, unit, want, minter.verdict_for(want, ledger), now, ledger)
        parts, running = _read(needed, ledger)
        units, after, stuck = _ready(rec, needed, forge, ledger) if rec["kind"] == "departure" and (asked or parts) \
            else ([], [], [])                   # some check has no pass: the trains whose own passed are asked alone
        parts += after                          # and one that goes after a train asked about waits for its ship
        if stuck or rec.get("behind"):          # one whose leader's deploy failed: kept for Health
            rec["behind"] = stuck
        if units:
            mine = _unit_due(rec["pins"], units, forge, policy, ledger)
            if mine:
                row, why = _departure_ask(rec["issue"], mine, rec["pins"], rec["event"], policy, ledger, now, post,
                                          _issues_of(rec, ledger), units, forge=forge)
                if row is None:
                    continue                    # the board does not write: the next pass asks
                if why is not None:
                    res.failed.append(f"{rec['issue']}: the ask for a `ship` of {and_list(units)}: {why}")
                res.asked += 1
            if not parts:                       # the last of its trains: nothing waits for a pass any more
                _asking(name, rec, now, ledger, "asked", POSTED)
                _on_issue(issue, f"{rec['event']}#asked", "shipper.waiting", POSTED, now, ledger)
                continue
            rec["asked"] = asked = [*(asked or []), *units]
            for key in _issues_of(rec, ledger).values():
                t = _ticket(key, ledger)        # a train that still waits is asked on its own issue once it passed
                if t is not None and not t.get("closed") and not t.get("asks", True):
                    t["asks"], t["follows"] = True, None
                    _keep(t, ledger)
            _on_issue(issue, f"{rec['event']}#asked:{_digest(','.join(units))}", "shipper.waiting",
                      f"The release candidate of {and_list(units)} passed at its commit, so its own ask for a `ship` is "
                      "posted; the rest waits for its own check.", now, ledger)
        elif not parts:
            if rec["kind"] == "departure":
                row, why = _departure_ask(rec["issue"], due, rec["pins"], rec["event"], policy, ledger, now, post,
                                          _issues_of(rec, ledger), forge=forge)
            else:
                row, why = _ask_again({"issue": rec["issue"], "issues": _issues_of(rec, ledger)},
                                      {"by": rec["by"], "at": rec["said"], "event": rec["repin"]},
                                      repo, pin, carried, policy, ledger, now, post, res)
            if row is None:
                continue                        # the board does not write: the next pass asks
            if why is not None:
                res.failed.append(f"{rec['issue']}: the ask for a `ship` once its release candidates passed: {why}")
            res.asked += 1
            _asking(name, rec, now, ledger, "asked", POSTED)
            _on_issue(issue, f"{rec['event']}#asked", "shipper.waiting", POSTED, now, ledger)
            continue
        _ask_times(rec, [want for _, want, _ in needed], now)
        for unit, want, row in needed:
            v = minter.verdict_for(want, ledger)
            if unit in running:
                _mark(want, ledger, rec["event"], keep=True)
                tell.stall(rec, unit, want, row, _asked_at(rec, want))
            elif v is False:
                tell.failed(rec, unit, want, row)
            elif v is None:
                tell.stall(rec, unit, want, row, _asked_at(rec, want), gave=True)
        rec["units"] = running
        if rec.get("why") != _why(parts, asked):
            rec["why"] = _why(parts, asked)
            records.decided(records.row_of(rec, ledger, now), "", "waited", rec["why"], now, ledger)
            _on_issue(issue, f"{rec['event']}#waits:{_digest(rec['why'])}", "shipper.waiting", rec["why"], now,
                      ledger)
        if json.dumps(rec) != kept:             # written only on a change, as the departure job may end it meanwhile
            _asking(name, rec, now, ledger)


def _ask_times(held: dict, wants: list[minter.Want], now: datetime, moved: dict | None = None) -> bool:
    """Keep, in `held` (a departure's or a re-pin's record, or a word's place), when each check it waits for was first
    asked for, by the check's key (`asked_at`): the start its stall counts from while no box has started it
    (`_asked_at`). A key it had keeps its time; a new one starts now, whatever made it new: a `repin` (`moved`, the
    repositories whose commit moved), a new `recheck` value on a request it carries, a new part. A key it no longer
    waits for goes, so one that comes back counts afresh. A record from before keeps the start it read then: the
    `repin`'s `stall_from`, else its own `at`. True when it changed.
    STK-4327 counted a re-pin's check from the `repin`, but only a `repin` moved the start: train STK-4902's departure
    asked at 17:30, a new `recheck` at 23:45 made a new check, and at 23:46 the Conductor was woken "376 minutes after
    Mandately asked for it", using up the wake the new check would have needed (STK-4947). The control plane re-ran a
    check whose `recheck` changed (tools/boxminter.py:1167-1169), which started its box clock again (cp/steps/box.py:118
    `restart`), and counted the stall from that pending fact's own time (cp/lifecycle.py:605-611)."""
    had, old = held.get("asked_at"), held.get("stall_from") or {}
    times = {w.key: now.isoformat() if w.repo in (moved or {}) else had.get(w.key, now.isoformat()) if had is not None
             else old.get(w.key) or held["at"] for w in wants}
    if times == had and "stall_from" not in held:
        return False
    held.pop("stall_from", None)
    held["asked_at"] = times
    return True


def _asked_at(held: dict, want: minter.Want) -> datetime:
    """When the check `want` was first asked for (`_ask_times`), the start its stall counts from while no box has
    started it. `at` itself stays the departure's: it orders departures and reads holds."""
    return datetime.fromisoformat((held.get("asked_at") or {}).get(want.key) or held["at"])


def _end_ask(name: str, rec: dict, why: str, now: datetime, ledger: Ledger, ended: str = "nothing_left") -> None:
    """An ask that waited for its release candidates' pass ends unasked: one transition on its issue says why, and its
    train issues that no word took close with that line (`_end_tickets`)."""
    _asking(name, rec, now, ledger, ended, why)
    _on_issue(_train_issue(rec, ledger), f"{rec['event']}#ended", "shipper.waiting", why, now, ledger)
    _end_tickets(rec, why, ledger, ended)


POSTED = "Every release candidate passed at its commit, so the ask for a `ship` is posted."


def _asking(name: str, rec: dict, now: datetime, ledger: Ledger, ended: str | None = None, why: str = "") -> None:
    """Keep an ask that waits for its release candidates' pass (`rec`): its mark (ASKING) while it waits, and its record
    on the ledger from its start to its end (core.trains `departure`), with how it ended (`asked`, `superseded`,
    `held`, `nothing_left`) and why. The mark alone was kept until STK-4960, and went when the ask ended."""
    ledger.set_mark(name, None if ended else json.dumps(rec))
    records.departure(rec, now, ledger, ended, why)


def _held_since(issue: str, since: datetime, policy: PolicySet, ledger: Ledger) -> str | None:
    """The person whose `hold` on the train's issue `issue` stood after `since`, if one did (a command the engine
    allowed); never on the control issue, where `hold` is the lever that stops agents getting new work (core.control):
    there a waiting train ends only by a `repin` or the next departure."""
    if issue == control.at_issue(ledger):
        return None
    for t in ledger.transitions(f"board:{issue}", since=since):
        if t.rule == "command.hold" and t.verdict == "proceed" and t.actor_type == "person" \
                and not policy.is_agent(t.actor):
            return t.actor
    return None


def _on_issue(issue: str, event: str, rule: str, reason: str, now: datetime, ledger: Ledger) -> None:
    """One transition on the issue's row, Mandately's own bookkeeping; nothing when the ledger has no such row."""
    row = ledger.get(f"board:{issue}")
    if row is not None:
        ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state, event=event,
                                 verdict="record", rule=rule, reason=reason))


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]


class _Teller:
    """Wakes the role a release candidate's row names (ship.yml `candidate` `wake`) on the train's issue, through the
    board's `wake`, which starts that role's agent's run: once for each FAIL, and once for each check that stalls
    (`stall_min` past its start and its `timeout`). Once per issue and check, a stall once per run of it (`_run`): a
    transition on the issue's row (or, when the ledger has none, on the train's) whose event names the check, read
    before each wake. A role no agent acts as, or a board that starts no run, wakes nobody, and that transition says
    so."""

    def __init__(self, board, policy: PolicySet, ledger: Ledger, register: list | None, now: datetime,
                 res: Result) -> None:
        self.board, self.policy, self.ledger, self.register, self.now, self.res = \
            board, policy, ledger, register, now, res

    def failed(self, rec: dict, unit: str, want: minter.Want, row: dict) -> None:
        if not row.get("wake"):
            return
        box = next((r for r in reversed(minter.rows_for(want.ref, self.ledger))
                    if (r.data.get("verdict") or {}).get("key") == want.key), None)
        v = (box.data.get("verdict") or {}) if box is not None else {}
        first = next((t.reason for t in self.ledger.transitions(box.id) if t.event == f"box:{want.key}#verdict"),
                     None) if box is not None else None
        issue, rule = _train_issue(rec, self.ledger, unit), self.policy.rule("ship.candidate")
        where = f" on box {box.data.get('name') or box.id}" if box is not None else ""
        lines = [x for x in [first, *(v.get("lines") or [])] if x]
        text = (f"The release candidate of {unit} at {want.sha[:7]} FAILED its box check{where}. Its deploy waits, and "
                "nobody is asked for a `ship` while it is red.\n" + "".join(f"> {ln}\n" for ln in lines)
                + f"Fix what failed and land it, then ask a person who holds `ship` for a `repin` on {issue}, which "
                  "checks main as it is then; or send the change that broke it back to its worker. The whole verdict "
                  f"is on {issue}. ({rule})")
        self._wake(rec, unit, "failed", want, row["wake"], issue, text,
                   f"the release candidate of {unit} at {want.sha[:7]} FAILED its box check")

    def stall(self, rec: dict, unit: str, want: minter.Want, row: dict, asked: datetime, gave: bool = False) -> None:
        if not row.get("wake") or not (row.get("stall_min") or gave):
            return
        rows = minter.rows_for(want.ref, self.ledger)
        started, due, again = self._run(rows, want)
        begun = started or due or asked
        late = timedelta(seconds=want.timeout) + timedelta(minutes=row.get("stall_min") or 0)
        if not gave and self.now < begun + late:
            return
        box = next((r for r in reversed(rows) if r.closed is None), None)
        issue, rule = _train_issue(rec, self.ledger, unit), self.policy.rule("ship.candidate")
        sha = want.sha[:7]
        if gave:
            what = f"the release candidate of {unit} at {sha} has no box verdict: no box could be readied for it"
            text = (f"The release candidate of {unit} at {sha} has no box verdict, and none will come: no box could be "
                    "readied for its check after 3 tries. Find out why: the box, its setup or the check itself. A "
                    f"`repin`, or a new `recheck` value on a request it carries, runs it again. Its deploy waits, and "
                    f"nobody is asked for a `ship` until a check passes. The box's lines are on {issue}. ({rule})")
        else:
            took = _minutes(round((self.now - begun).total_seconds() / 60))
            how = f"after its check started on box {box.data.get('name') or box.id}" if started and box is not None \
                else "after its check started" if started else "after Mandately asked for it, and no box has started it"
            what = f"the release candidate of {unit} at {sha} has no box verdict {took} {how}"
            text = (f"The release candidate of {unit} at {sha} has no box verdict {took} {how}: its check may run "
                    f"{_minutes(round(want.timeout / 60))}, and it is {_minutes(row['stall_min'])} past that. Find out "
                    "why: the box, its setup or the check itself. Its deploy waits, and nobody is asked for a `ship` "
                    f"until a check passes. ({rule})")
        run = f":rerun:{again}" if again else ""
        _verdict_fact(rec, unit, want, None, self.now, self.ledger, stalled=True, run=run)
        self._wake(rec, unit, "stall", want, row["wake"], issue, text, what, run)

    def _run(self, rows: list[Row], want: minter.Want) -> tuple[datetime | None, datetime | None, int]:
        """The newest run of the check `want`: when a box started it (its `minter.started`), else when it was due (a
        `minter.rerun` after the last start: the time it runs again, or the record's own on an older ledger), and
        which re-run it is (0: the first run). Each run counts its own `timeout` and `stall_min`, so a re-run is not
        called stalled on its first run's clock (STK-4361: train STK-4318's re-run, started 135 minutes after its first
        run, woke the Conductor 90 minutes in, at the first run's 226). The control plane's: a re-run stamps `checking`
        again (tools/boxminter.py:4084-4093), a new pending box fact (cp/steps/box.py:118-128 `restart`), and the
        stall counts from that fact's own time (cp/lifecycle.py:605-611)."""
        runs = sorted((t for r in rows for t in self.ledger.transitions(r.id)
                       if t.rule in ("minter.started", "minter.rerun") and t.data.get("key") == want.key),
                      key=lambda t: (t.at, t.rule == "minter.started"))
        if not runs:
            return None, None, 0
        last = runs[-1]
        if last.rule == "minter.started":
            return last.at, None, last.data.get("rerun") or 0
        due = last.data.get("at")
        return None, datetime.fromisoformat(due) if due else last.at, last.data.get("n") or 0

    def _wake(self, rec: dict, unit: str, kind: str, want: minter.Want, role: str, issue: str, text: str,
              what: str, run: str = "") -> None:
        event = f"told:{unit}:{kind}:{want.key}{run}"                 # a stall: once for each run (`_run`)
        on = self.ledger.get(f"board:{issue}") or self.ledger.get(rec.get("train") or "")
        if event in (rec.get("told") or []) or on is not None and any(t.event == event
                                                                      for t in self.ledger.transitions(on.id)):
            return                              # told already
        from mandately.core import roles as core_roles      # it reads core.policy, which this module reads
        agent = core_roles.agent_id(self.board, self.register, role)
        if agent is None or not offers(self.board, "runs"):
            why = f"no agent acts as {role}" if agent is None else "this board cannot start an agent's run"
            said = f"{what[0].upper()}{what[1:]}; {why}, so nobody was woken."
        else:
            try:
                self.board.wake(issue, agent, text)
            except NotImplementedError:
                raise
            except Exception as err:  # noqa: BLE001 - a wake the board refused is tried again on the next pass
                self.res.failed.append(f"{issue}: waking the {role} about {unit}'s release candidate: {err}")
                return
            said = f"Woke the {role} on {issue}: {what}."
            records.decided(records.row_of(rec, self.ledger, self.now), unit, "woke", kind, self.now, self.ledger,
                            why=said, role=role)
        if on is None:                          # the issue is not on the ledger: the record keeps it (saved by its caller)
            rec.setdefault("told", []).append(event)
            return
        self.ledger.record(Transition(on.id, self.now, on.state, BOT.id, BOT.type, from_state=on.state, event=event,
                                      verdict="record", rule="shipper.told", reason=said))


# --- the train --------------------------------------------------------------------------------------------------------
def _form(word: dict, todo: dict[str, list[Row]], forge, policy: PolicySet, ledger: Ledger, now: datetime,
          board=None, res: Result | None = None) -> None:
    """Put every request the word's deploys carry on one train: its row, and one transition naming who rides. With
    selection.yml's train tables, each place's train issue too, as their rows say (`_file_trains`: one its departure
    filed, or one a failed place kept open, else filed now, so the proof has a home), kept on the word and the row
    (`issues`), and one note on each that the word was heard."""
    rid = TRAIN + word["event"]
    members: dict[str, dict] = {}
    for repo in sorted(todo):
        mine = unshipped(repo, ledger, forge, (word.get("pin") or {}).get(repo))
        carried = _owns(word.get("units"), repo, _carried(word, repo, mine, ledger), forge, ledger)
        for r in _requests(carried, policy, ledger):
            m = members.setdefault(r["key"], {"key": r["key"], "class": r["class"], "row": r["row"], "repos": []})
            m["repos"].append(repo)
    keys = sorted(members)
    issue = word["issue"]
    pins = {repo: sha for repo, sha in (word.get("pin") or {}).items() if repo in todo}
    row = ledger.get(rid) or Row(
        id=rid, kind="ship", state=RIDING, opened=now, updated=now,
        refs=list(dict.fromkeys([f"board:{issue}", *(m["row"] for m in members.values())])),
        data={"via": "train", "metadata": {"train_members": keys},
              "word": {"by": word["by"], "at": word["at"], "issue": issue, "event": word["event"]},
              "requests": [members[k] for k in keys], "repos": {repo: {"state": RIDING} for repo in sorted(todo)},
              **({"pin": pins} if pins else {})})
    if _trains_on(board, policy) and "issues" not in row.data:
        at = {repo: pins.get(repo) or newest(repo, ledger) for repo in todo}
        issues = _file_trains(board, forge, policy, ledger, now, at, res if res is not None else Result(),
                              word=word["event"], only=word.get("units"))
        if issues:
            row.data["issues"] = word["issues"] = issues
            _heard(word, issues, ledger)
    ledger.put(row)
    pinned = f" It ships {and_list([f'{r} at {sha[:7]}' for r, sha in sorted(pins.items())])}." if pins else ""
    ledger.record(Transition(rid, now, RIDING, BOT.id, BOT.type, event=f"{word['event']}#train", verdict="record",
                             rule="shipper.train",
                             reason=f"{word['by']}'s `ship` on {issue} put {_count(len(keys), 'request')} on one train "
                                    f"to {and_list(sorted(todo))}: {and_list(keys)}.{pinned}"))
    word["train"] = rid
    for repo in sorted(todo):                   # the word that started it, a fact of each place (core.trains)
        records.fact(records.record_of(row, now, ledger), repo, "ship", _train_issue(word, ledger, repo), now, ledger,
                     key=word["event"], by=word["by"])


def _set(word: dict, place: str, state: str, rule: str, why: str, now: datetime, ledger: Ledger, waits: bool = False,
         **extra) -> None:
    """Move the word's train to `state` at its `place` (a repository, or one of its deploy workflows), with the
    reason, and the train to the worst of its places."""
    rid = word.get("train")
    row = ledger.get(rid) if rid else None
    if _move(row, place, state, rule, why, now, ledger, waits, **extra):     # its decision and facts (core.trains)
        records.moved(row, place, state, rule, waits, lambda u: _train_issue(word, ledger, u), now, ledger)


def _here(word: dict, repo: str, ledger: Ledger) -> list[str]:
    """The places on the word's train a state of the whole repository goes on: its own place, until it rides as its
    deploy workflows (`_split`); then each of those that has not started (no state in the word yet), which the state
    holds back. Never a place named by the bare repository once it split, which no deploy would settle: after a plane's
    `hold` on a later pass the train never closed."""
    places = _places(word, ledger)
    mine = [u for u, s in places.items() if s.get("repo") == repo]
    if repo in places or not mine:
        return [repo]
    return [u for u in mine if u not in word["repos"]]


def _set_repo(word: dict, repo: str, state: str, rule: str, why: str, now: datetime, ledger: Ledger,
              waits: bool = False) -> None:
    """`_set` for the whole repository `repo`, on each place `_here` names."""
    for place in _here(word, repo, ledger):
        _set(word, place, state, rule, why, now, ledger, waits, **({"repo": repo} if place != repo else {}))


def _move(row: Row | None, place: str, state: str, rule: str, why: str, now: datetime, ledger: Ledger,
          waits: bool = False, **extra) -> bool:
    """Move the train on `row` at `place`: True when that changed it."""
    if row is None:
        return False                            # a word noted before trains: nothing to move
    spot = row.data["repos"].setdefault(place, {})
    if spot.get("state") == state and spot.get("why") == why:
        return False
    spot.update({"state": state, "why": why, "waits": waits, **extra})
    if not waits:
        spot.pop("waits", None)
    states = [s.get("state") for s in row.data["repos"].values()]
    row.state = FAILED if FAILED in states else STOPPED if STOPPED in states else RIDING if RIDING in states \
        else SHIPPED
    settled = RIDING not in states and not any(s.get("waits") for s in row.data["repos"].values())
    row.updated = max(row.updated, now)
    if settled:
        row.closed, row.outcome = row.closed or now, row.state
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, event=f"{row.data['word']['event']}#train:"
                             f"{place}:{rule}", verdict="record", rule=rule, reason=why, data={"place": place}))
    _noted(row, place, state, rule, why, ledger)   # on the place's own train issue, with the train tables
    return True


def _keys(requests: list[dict]) -> list[str]:
    return [r["key"] for r in requests]


# --- the train's own issue (selection.yml's train tables) -------------------------------------------------------------
# The control plane filed each kind's train as an issue of its own in its Operations project at the departure ("trains
# are running prod", its tools/shipper.py:520 PROJECT; :4194-4222 form_trains), titled `Train {day} {kind}: STK-a,
# STK-b` and listing each member with its request (:1363-1379 make_train); each member got metadata `train` and one
# note, "Boarded the {kind} train {tid}: it asks and ships for this task." (:4217-4222). The ship ask went on it,
# assigned to the person asked, its first line naming the train and its members (:3580-3629 ship_ask, :2142-2180
# ask_text); its notes went there ("Got `ship`", :3942-3945; "Dispatched ...: <run>", :4025-4027), and it closed with
# the proof, "Shipped in train ..." (:4096-4126). Who boarded was the `train_board` rows (policy/selection.yml:117-129;
# tools/shipper.py:908-932 ready_for_train). One difference: the control plane unassigned a member (its ship task was
# the train's now); Mandately has no ship task, and a request's assignee is its builder, so nobody is unassigned.
# Every choice here is a row of selection.yml's train tables, read by core.selection `decide` with the facts this
# section supplies (`_decide`; AGENTS.md rule 7): where a place's issue is filed (`train_file`), whether an open one is
# taken again (`train_reuse`), which carries the ask (`train_ask`), and when one closes (`train_close`). Without them a
# train has no issue, and its ask goes under the control issue as before.
TICKET = "train-issue:"                 # the mark of a train's own issue: this and its key, kept on the ledger
KEEP_CLOSED = timedelta(days=14)        # how long a closed train issue's mark is kept, for the asks still on it
ENDS = ("shipped", "superseded", "held", "nothing_left", "shipped_elsewhere")   # a train's end: one line each


def _trains_on(board, policy: PolicySet) -> bool:
    """Has a train an issue of its own: the team's selection.yml holds the train tables (core.policy `trains`,
    core.selection OWN), and there is a board to file it on? Each place's `train_file` row then says where, or
    `control`."""
    return board is not None and bool(policy.trains)


def _decide(policy: PolicySet, table: str, facts: dict) -> tuple[str, str]:
    """The verdict and its why of selection.yml's train table `table`, read by core.selection with `facts`, every fact
    of the table supplied here."""
    from mandately.core import selection
    return selection.given(policy.trains[table], facts)


def _closes(policy: PolicySet, ended: dict) -> bool:
    """Does a train issue close where its place moved or its train ended as `ended` says (`train_close`'s facts, each
    False unless given)?"""
    from mandately.core import selection
    facts = {f: bool(ended.get(f)) for f in selection.OWN["train_close"]["facts"]}
    return _decide(policy, "train_close", facts)[0] == "close"


def _tickets(ledger: Ledger) -> dict[str, dict]:
    """Every train issue the ledger keeps, by its key."""
    out = {}
    for name, raw in ledger.marks(TICKET).items():
        try:
            out[name.removeprefix(TICKET)] = json.loads(raw)
        except ValueError:
            continue
    return out


def _ticket(key: str | None, ledger: Ledger) -> dict | None:
    """The train issue `key`, as the ledger keeps it; None for an issue that is no train's."""
    raw = ledger.marks(TICKET + str(key)).get(TICKET + str(key)) if key else None
    return json.loads(raw) if raw else None


def _keep(t: dict, ledger: Ledger) -> None:
    ledger.set_mark(TICKET + t["key"], json.dumps(t))


def _open_ticket(unit: str, ledger: Ledger, policy: PolicySet | None = None) -> dict | None:
    """The open train issue of the place `unit` (a repository, or one of its deploy workflows), found on the ledger,
    never by a search of the board: the newest that does not close, nor has a note waiting that closes it
    (`train_close`, with `policy`)."""
    mine = [t for t in _tickets(ledger).values() if t.get("unit") == unit and not t.get("closed")
            and not t.get("closing") and not (policy is not None and any(
                n.get("ended") and not n.get("posted") and _closes(policy, n["ended"]) for n in t["notes"]))]
    return max(mine, key=lambda t: t["at"], default=None)


def _issues_of(word: dict, ledger: Ledger) -> dict[str, str]:
    """The train issues of a word, or of an ask that waits for its pass: {place: key}, the place that goes first first;
    of such an ask, those of the trains it has not asked about alone yet (`asked`), which are no longer its. A word
    copied onto a deploy's mark keeps none: its train's row has them."""
    got = word.get("issues")
    if got is None and word.get("train"):
        row = ledger.get(word["train"])
        got = row.data.get("issues") if row is not None else None
    return {u: k for u, k in (got or {}).items() if u not in word.get("asked", ())}


def _ticket_issue(word: dict, ledger: Ledger, unit: str | None = None) -> str | None:
    """The train issue of `unit` (a place, or a repository: the issue of its place that carries the ask, `train_ask`,
    else its first), or of the train that carries the ask; None when the word's trains have no issue of their own."""
    issues = _issues_of(word, ledger)
    if unit in issues:
        return issues[unit]
    mine = [k for u, k in issues.items() if unit is None or u.split(" (", 1)[0] == unit]
    asking = [k for k in mine if (_ticket(k, ledger) or {}).get("asks", True)]
    return (asking or mine or [None])[0]


def _kind(policy: PolicySet, flow: str | None, repo: str) -> str:
    """What the train's title calls a deploy: ship.yml `train.kinds` for its workflow, else the workflow file."""
    kinds = (((policy.ship or {}).get("train") or {}).get("kinds")) or {}
    return kinds.get(flow or "") or flow or repo


def _day(policy: PolicySet, now: datetime) -> str:
    return now.astimezone(policy.tz or timezone.utc).date().isoformat()


def _places_at(pins: dict[str, str], forge, ledger: Ledger) -> list[tuple[str, str, str | None, str | None]]:
    """Each place that has work at `pins` ({repo: commit}), as (its name on the train, its repository, its deploy
    workflow, the place it starts after): the places that go first first."""
    out = []
    for repo, pin in sorted(pins.items()):
        if not deploys(repo, forge):
            continue
        carried = unshipped(repo, ledger, forge, pin)
        if not carried:
            continue
        flows = _flows(forge, repo, carried, ledger)
        units = {u for u, _ in flows}
        for unit, flow in flows:
            first = _first(forge, repo, flow)
            out.append((unit, repo, flow, f"{repo} ({first})" if first and f"{repo} ({first})" in units else None))
    return sorted(out, key=lambda p: p[3] is not None)


def _file_trains(board, forge, policy: PolicySet, ledger: Ledger, now: datetime, pins: dict[str, str], res,
                 event: str | None = None, word: str | None = None, only: list[str] | None = None) -> dict[str, str]:
    """The train issue of each place with work at `pins`, at a departure (`event`) or a word (`word`): {place: key}, the
    place that goes first first, each choice a row of selection.yml's train tables. `train_file` says where the place's
    issue is filed: a board project, or `control` (no issue: its ask goes under the control issue as before). Facts:
    `board_files`, the board files ask issues (`asks.files`); `has_work`, the place has work at its pin (`_places_at`).
    A place's open issue (`_open_ticket`) is what `train_reuse` says: `reuse`, taken again; `supersede`, a new one filed
    and the old one told in one line naming it, closing as `train_close` says (`superseded`); `new`, a new one beside
    it. Facts: `by_word`, a word forms the train, not a departure; `same_departure`, the open one is this departure's;
    `same_commit`, it is at the same commit. `train_ask` says whether the place's issue carries the ask, or names the
    one it follows. Fact: `goes_after`, the place starts after another place of the train (the forge's `after`). A
    filing the board refuses (an unknown project among the reasons) is told in `res.failed`, and its asks go where they
    went before. `only`: those places alone (a word that answered an ask about some trains)."""
    issues: dict[str, str] = {}
    for unit, repo, flow, follows in _places_at(pins, forge, ledger):
        if only is not None and unit not in only:
            continue
        project, _ = _decide(policy, "train_file", {"board_files": asks.files(board, policy), "has_work": True})
        if project == "control":
            continue
        asking = _decide(policy, "train_ask", {"goes_after": follows is not None})[0] == "ask"
        old = _open_ticket(unit, ledger, policy)
        how = _decide(policy, "train_reuse", {
            "by_word": word is not None, "same_departure": old is not None and event is not None
            and old.get("departure") == event, "same_commit": old is not None
            and old["pins"].get(repo) == pins[repo]})[0] if old is not None else "new"
        if old is not None and how == "reuse":
            old["pins"][repo], old["follows"], old["asks"] = pins[repo], follows, asking
            if event is not None and old.get("departure") != event:
                old["departure"], old["word"] = event, None     # the new departure's now: an old word's notes stay out
            if word is not None:
                old["word"] = word
            _counted(old, _describe(old, policy, ledger, forge, now))
            _keep(old, ledger)
            issues[unit] = old["key"]
            continue
        new = _file_ticket(board, forge, policy, ledger, now, unit, repo, flow, pins[repo], follows, event, word, res,
                           project, asking)
        if new is None:
            continue
        if old is not None and how == "supersede":
            _say(old["key"], f"Superseded by the {'departure' if event else 'word'} of {ship_summary.at_time(now)}, "
                             "which ships "
                             f"{pins[repo][:7]}: this train starts nothing more, and {new['key']} is the next.", ledger,
                 f"{event or word}#superseded", ended={"superseded": True})
        issues[unit] = new["key"]
    return issues


def _file_ticket(board, forge, policy: PolicySet, ledger: Ledger, now: datetime, unit: str, repo: str,
                 flow: str | None, pin: str, follows: str | None, event: str | None, word: str | None,
                 res, project: str, asking: bool) -> dict | None:
    """File one train issue in the board project `project` (`train_file`'s verdict), unassigned, marked as an ask issue
    for the person the `ship` ask would go to (`asks.filed_with`) and as a train (`train_members`, which the admission
    rows skip), titled and described as `_describe` says; `asking`, whether it carries the ask (`train_ask`). Its record
    on the ledger, or None when the board refused it."""
    t = {"key": "", "unit": unit, "repo": repo, "flow": flow, "kind": _kind(policy, flow, repo),
         "day": _day(policy, now), "pins": {repo: pin}, "follows": follows, "departure": event, "word": word,
         "at": now.isoformat(), "asks": asking, "noted": [], "notes": []}
    made = _describe(t, policy, ledger, forge, now)
    title, text = (made["title"], made["text"]) if made else (_title(t, []), "")
    person = asks.to(policy, "ship", [p for p in asks.holders(policy, "ship") if not policy.is_agent(p)]) or ""
    meta = {**asks.filed_with(policy, person), "train_members": ",".join(made["members"] if made else [])}
    try:
        key = board.file_issue(title, text, project=project, metadata=meta)
    except PartlyFiled as err:                  # the issue exists: its key must not be lost
        key = err.key
    except NotImplementedError:
        raise
    except Exception as err:  # noqa: BLE001 - the asks go where they went before; the next departure files again
        res.failed.append(f"{unit}: its train's issue was not filed: {err}")
        return None
    t.update(key=str(key), title=title, digest=_digest(f"{title}\n{text}"), written=meta["train_members"])
    _counted(t, made)
    _keep(t, ledger)
    return t


def _counted(t: dict, made: dict | None) -> None:
    """Keep on the train issue's record what its ask counts: its members, as its title names them, and how many changes
    and requests it carries."""
    if made is not None:
        t.update(members=made["members"], body=made["body"], changes=made["changes"], requests=made["requests"])


def _bare(key: str) -> bool:
    """Is a request's key a change's ref (`owner/repo#7`), for a change whose title and branch name no issue?"""
    return "#" in key or "@" in key


def _body(members: list[str]) -> str:
    """The train's members as its title and ask name them: the board issue keys, and a change with no issue counted in
    words, so no change's ref is in a title (core.engine carries a word said on an ask issue to the changes its title
    names)."""
    keys = [m for m in members if not _bare(m)]
    bare = len(members) - len(keys)
    more = f"{bare} change{'' if bare == 1 else 's'} without an issue"
    return f"{', '.join(keys)} and {more}" if keys and bare else ", ".join(keys) if keys else more if bare \
        else "no request boards"


def _title(t: dict, members: list[str]) -> str:
    return f"Train {t['day']} {t['kind']}: {_body(members)}"


def _describe(t: dict, policy: PolicySet, ledger: Ledger, forge, now: datetime) -> dict | None:
    """The train issue's title and description as the ledger has its train now, always in one form: the range (the
    last shipped commit to the train's, and how many changes merged), the inputs its deploy would send (read from the
    git connection's `inputs`, once per range), its release candidate's check and verdict, and one line for each change
    at its commit: issue, title, class, its review and box verdict as the ledger keeps them ("none on record" where it
    keeps none), a visual change's look (`look_of`) where its paths ask one (core.gate `visual`, sensitive.yml
    `look_paths`), and whether its request boards the train or rides along, and why
    (`train_board`, `_boarding`), then one line for each change a revert undid (`_reverts`). {title, text, members (the
    boarded requests' keys, a change with no issue left out), body, looks (each looked change, for `_frames`), reverted
    (each such line by its change, for its note)}; None once nothing at its commit is owed any more (it shipped), so a
    list is never written empty."""
    repo, flow, unit, pin = t["repo"], t["flow"], t["unit"], t["pins"][t["repo"]]
    lasts = _lasts(repo, ledger, forge)
    owing, gone = _owing(repo, ledger, forge, pin)
    carried = _carries(owing, flow, forge, lasts)
    if not carried:
        return None
    requests = _requests(carried, policy, ledger)
    boards = _boarding(t, requests, carried, policy, ledger, now)
    members = [r["key"] for r in requests if boards[r["key"]][0]]
    how = f" through {flow}" if flow else ""
    lead = _lead_of(t, ledger)
    checked = candidate(repo, unit, flow, pin, carried, t["key"], forge, policy, ledger)
    if t.get("asks", True) or lead is None:
        after = " Its `ship` is asked here" + (" once its release candidate passed." if checked else ".")
    elif t.get("follows"):
        after = f" It starts once the {lead['kind']} train has shipped, on the `ship` asked on {lead['key']}."
    else:
        after = f" It ships on the `ship` asked on {lead['key']}."
    lines = [f"The {t['kind']} train of {t['day']}: what a `ship` deploys of {repo}{how}, at {pin[:7]}.{after} "
             "Mandately keeps this list as it changes, posts the train's notes here, and closes this issue with the "
             "deploy's proof.", ""]
    last = lasts.get(flow) if flow in lasts else lasts.get(None)
    base = built(last) if last is not None else None
    lines.append(f"Range: {base[:7]}..{pin[:7]} on {repo}, {_count(len(carried), 'change')} merged since its last "
                 "deploy." if base else f"Range: up to {pin[:7]} on {repo}, {_count(len(carried), 'change')} merged, "
                 "its first deploy.")
    said = _services(t, carried, requests, forge, ledger)
    if said:
        lines.append(said)
    if checked is not None:
        lines.append(f"Release candidate: {_candidate_said(checked[0], t['key'], ledger)}")
    rides = len(requests) - len(members)
    lines += ["", f"Changes ({len(carried)}), of {_count(len(requests), 'request')}: {len(members)} accepted here"
                  + (f", {rides} riding along" if rides else "") + "."]
    klass = {r["key"]: r["class"] for r in requests}
    kept = [r for r in ledger.rows(kind="box") if isinstance(r.data.get("verdict"), dict)]   # read once
    tests, looks = [r for r in ledger.rows(kind="ask") if r.data.get("needs") == "test"], []
    for c in carried:
        key, rid = request(c)
        ref, title = c.id.removeprefix("git:"), " ".join(str(c.data.get("title") or "").split())
        on, why = boards[key]
        head = key if key == ref else f"{key} ({ref})"
        seen = gate.visual(rid, ledger, policy, c.data.get("paths"), c.data.get("repo"))
        look = gate.look_of(seen, tests) if seen else None
        if look is not None:
            looks.append({"change": c.id, "head": head, "ask": look.id, "rows": seen})
        lines.append(f"- {head}, class {klass[key]}: {title[:140] or 'no title'}. "
                     f"Review: {_review_of(c, rid, ledger)}. Box: {_box_of(c, t['key'], kept)}. "
                     + (f"Look: {_look_said(look) if look else 'none on record'}. " if seen else "")
                     + (f"Boards: {why}." if on else f"Rides along, not accepted here: {why}."))
    reverted = _reverts(t, gone, forge, lasts, ledger)
    if reverted:
        lines += ["", f"Reverted ({len(reverted)}):", *[line for _, line in reverted]]
    return {"title": _title(t, members), "text": "\n".join(lines).rstrip() + "\n", "members": members,
            "body": _body(members), "changes": len(carried), "requests": len(requests), "looks": looks,
            "reverted": reverted}


def _head(c: Row) -> str:
    """A change as a train issue's list names it: its request's key, with its ref where that is another."""
    key, ref = request(c)[0], c.id.removeprefix("git:")
    return key if key == ref else f"{key} ({ref})"


def _reverts(t: dict, gone: dict[str, str], forge, lasts: dict, ledger: Ledger) -> list[tuple[str, str]]:
    """One line for each change of the train's place that a revert undid, neither shipped (row id, line): one the
    revert in its pin undid left with it (`_owing` `gone`); one a revert merged after its pin undid stays in the list,
    which a `repin` past the revert takes out (`_stale`)."""
    repo, pin = t["repo"], t["pins"][t["repo"]]
    out = []
    for rid in sorted(gone):
        c = ledger.get(rid)
        if c is not None and c.data.get("reverted_by") and _carries([c], t["flow"], forge, lasts):
            out.append((rid, f"- Left the train: {_head(c)}, reverted by {gone[rid]} before either shipped, so no "
                             "deploy carries either."))
    for c, by in _stale(repo, pin, ledger, forge):
        if _carries([c], t["flow"], forge, lasts):
            out.append((c.id, f"- Reverted on main after {pin[:7]}: {_head(c)}, by {by}. A `ship` here deploys it, "
                              "though main no longer carries it; a `repin` moves the train past the revert, where both "
                              "leave."))
    return out


def _lead_of(t: dict, ledger: Ledger) -> dict | None:
    """The train issue that carries the ask for a train issue `t` that does not (`train_ask`): of the same departure or
    word (open or closed, so its list reads the same once that one shipped), the place it starts after first; None for
    one that carries its own."""
    if t.get("asks", True):
        return None
    mine = [x for x in _tickets(ledger).values() if x.get("asks", True) and x["key"] != t["key"]
            and ((t.get("departure") and x.get("departure") == t["departure"])
                 or (t.get("word") and x.get("word") == t["word"]))]
    return max(mine, key=lambda x: (x.get("unit") == t.get("follows"), x["at"]), default=None) \
        or (_open_ticket(t["follows"], ledger) if t.get("follows") else None)


def _services(t: dict, carried: list[Row], requests: list[dict], forge, ledger: Ledger) -> str | None:
    """The line naming what the train's deploy would be sent (the git connection's `inputs`, a team script's output
    among them, such as the services it builds), read once for each commit and set of changes; the commit's own input
    left out. A read that fails says why, and never stops the filing. None for a git connection that shows none."""
    if not offers(forge, "inputs"):
        return None
    repo, flow, pin = t["repo"], t["flow"], t["pins"][t["repo"]]
    at = _digest(json.dumps([pin, sorted(c.id for c in carried)]))
    held = t.get("services") or {}
    if held.get("at") == at:
        return held.get("line")
    try:
        values = forge.inputs(repo, pin, **({"workflow": flow, "paths": _paths(carried)} if flow else {}),
                              **_range(forge, repo, flow, requests, ledger, call=forge.inputs)) or {}
        sent = {k: " ".join(str(v).split())[:200] for k, v in values.items() if str(v) != pin}
        line = ("Services: " + "; ".join(f"`{k}` {v}" for k, v in sorted(sent.items()))
                + f", as {flow or 'its deploy'} would be sent them at {pin[:7]}.") if sent else None
    except Exception as err:  # noqa: BLE001 - what the inputs say is shown, never needed to file
        line = f"{UNREAD}{err}."
    t["services"] = {"at": at, "line": line}
    return line


UNREAD = "Services: could not be read: "     # the start of `_services`' line for a read that failed


def _stuck(t: dict, policy: PolicySet, ledger: Ledger, forge) -> str | None:
    """Why a `ship` on the train issue `t` cannot deploy its pin as its list says: a change in it that a revert merged
    since undid (`_stale`), or the inputs its deploy would be sent at its pin could not be read (`_services`, read
    again when its pin or changes moved since, and kept); None when neither."""
    repo, pin = t["repo"], t["pins"][t["repo"]]
    lasts = _lasts(repo, ledger, forge)
    stale = [(c, by) for c, by in _stale(repo, pin, ledger, forge) if _carries([c], t["flow"], forge, lasts)]
    if stale:
        return (f"{and_list([c.id.removeprefix('git:') for c, _ in stale])} {'was' if len(stale) == 1 else 'were'} "
                f"reverted on main by {and_list(sorted({by for _, by in stale}))} after {pin[:7]}, so a `ship` deploys "
                "what main no longer carries")
    carried = _carries(unshipped(repo, ledger, forge, pin), t["flow"], forge, lasts)
    line = str(_services(t, carried, _requests(carried, policy, ledger), forge, ledger) or "") if carried else ""
    if t.get("key"):
        _keep(t, ledger)
    if line.startswith(UNREAD):
        return (f"the inputs its deploy would be sent at {pin[:7]} could not be read "
                f"({line.removeprefix(UNREAD).rstrip('.')}), so its deploy cannot start")
    return None


def _candidate_said(want: minter.Want, key: str, ledger: Ledger) -> str:
    """The train's release candidate check as the ledger has it: its verdict, the box and when, and the issue whose
    comment the Minter's verdict is, with the files and pictures it attached; else that it runs or waits for a box."""
    rows = minter.rows_for(want.ref, ledger)
    v, sha = minter.verdict_for(want, ledger), want.sha[:7]
    box = next((r for r in reversed(rows) if (r.data.get("verdict") or {}).get("key") == want.key), None)
    if v is not None:
        at = ((box.data.get("verdict") or {}).get("at") if box is not None else None)
        where = str((box.data.get("issue") if box is not None else None) or key)
        return (f"{'passed' if v else 'FAILED'} its box check at {sha}"
                + (f" on box {box.data.get('name') or box.id}" if box is not None else "")
                + (f", {ship_summary.at_time(datetime.fromisoformat(at))}" if at else "")
                + ". Its verdict, with the files and "
                f"pictures it attached, is the Minter's comment on {'this issue' if where == key else where}.")
    if minter.gave_up(want, ledger):
        return f"no box could be readied for its check at {sha}."
    up = next((r for r in reversed(rows) if r.closed is None), None)
    return f"its check at {sha} runs on box {up.data.get('name') or up.id}." if up is not None else \
        f"its check at {sha} waits for a box."


def _review_of(change: Row, rid: str, ledger: Ledger) -> str:
    """The latest review the ledger keeps of `change` (the Reviewer's, on its issue's row, by the change it was of:
    core.engine `_take_review`), else "none on record"."""
    from mandately.core import review
    row = ledger.get(rid)
    kept = [r for r in ((row.data.get("reviews") if row is not None else None) or [])
            if isinstance(r, dict) and r.get("change") == change.id]
    last = max(kept, key=lambda r: str(r.get("at")), default=None)
    if last is None:
        return "none on record"
    word = "passed" if last.get("word") == review.PASS else "asks for changes"
    return f"{word} at {str(last.get('sha'))[:7]} ({last.get('name') or last.get('by')})"


def _box_of(change: Row, key: str, boxes: list[Row]) -> str:
    """The latest box verdict the Minter kept for `change` (its box rows among `boxes`, those with a verdict, oldest
    first, as core.minter `rows_for` finds them), with the issue whose comment holds its files and pictures, else "none
    on record"."""
    rows = [r for r in boxes if change.id in r.refs]
    if not rows:
        return "none on record"
    v, where = rows[-1].data["verdict"], rows[-1].data.get("issue")
    return (f"{'passed' if v.get('passed') else 'FAILED'} at {str(v.get('sha'))[:7]}"
            + (f", its verdict and pictures on {where}" if where and where != key else ""))


LOOKED = gate.LOOKED            # the reply to a visual change's `ASK (test)` that lets it merge (STK-4012)
LOOK_FRAME_BYTES = 3_000_000    # a frame's most bytes, and a look's most frames: control plane tools/shipper.py:1031
LOOK_MAX_FRAMES = 20


def _look_said(ask: Row) -> str:
    where = ask.data.get("child") or ask.refs[0].removeprefix("board:")
    when = datetime.fromisoformat(str(ask.data["said_at"])) if ask.data.get("said_at") else ask.closed
    return (f"`{LOOKED}` by {ask.data.get('by') or 'someone'} on {where}"
            + (f", {ship_summary.at_time(when)}" if when else ""))


def _frames(board, t: dict, looks: list[dict], ledger: Ledger, res) -> None:
    """Each looked change's frames on the train issue, once, under a line naming the change and its look: the images
    of the latest comment with images on its issue or its request posted before its look's ask (the board's
    `comment_images`, under the control plane's caps, tools/shipper.py:1064-1095), attached with `comment_files`. A
    frame the board cannot give is named as missing; a read or a post the board refused is tried again on the next
    pass. The train's list is written either way."""
    for look in [x for x in looks if x["change"] not in t.get("framed", [])] if offers(board, "issues") else []:
        ask = ledger.get(look["ask"])
        if ask is None:
            continue
        try:
            found = [f for r in look["rows"] if (f := board.comment_images(r.removeprefix("board:"), ask.opened,
                                                                           LOOK_MAX_FRAMES, LOOK_FRAME_BYTES))]
            files = max(found, key=lambda f: f[0])[1] if found else {}
            got, lost = {n: b for n, b in files.items() if b is not None}, [n for n, b in files.items() if b is None]
            text = (f"The look of {look['head']}: {_look_said(ask)}. "
                    + ("Its frames, as they were looked at, are attached." if got else
                       "No comment before its ask had frames." if not lost else "None of its frames could be read.")
                    + (f" Missing, as they could not be read: {', '.join(lost)}." if lost else ""))
            board.comment_files(t["key"], text, got) if got else board.comment(t["key"], text)
        except NotImplementedError:
            raise
        except Exception as err:  # noqa: BLE001 - the frames are posted on the next pass
            res.failed.append(f"{t['key']}: the frames of {look['head']}: {err}")
            continue
        t.setdefault("framed", []).append(look["change"])
        _keep(t, ledger)


def _boarding(t: dict, requests: list[dict], carried: list[Row], policy: PolicySet, ledger: Ledger,
              now: datetime) -> dict[str, tuple[bool, str]]:
    """Who boards the train (selection.yml `train_board`, read per request by core.selection `given`): {key: (boards,
    the deciding row's why)}. A request the rows skip still deploys, since its commit is in the train's: it rides along,
    not accepted here. Without the rows every request boards. The facts, each from what Mandately keeps:
    `closed` False (a change at the train's commit is not shipped; Mandately has no ship task to close); `train_member`
    another open train issue of the same place noted it (the ledger's train issues); `is_train` it is a train's own
    issue; `after` an open `after` holds its issue (core.waits); `expedite` its class of work, on it or above it (board
    metadata `class`, core.selection CLASS_KEY); `no_code` none of its changes at the commit is code (`_code`). Facts
    Mandately cannot know take the value that keeps their row from deciding: `rehearsal` False, `live_check` True (the
    `smoke` rows check every deploy), `builds_missing` and `builds_open` False (no builds are named on a request),
    `visual_unlooked` False (a visual change merges only on its look's `ok`, core.gate `_look`)."""
    rows = (policy.selection or {}).get("train_board")
    if not rows:
        return {r["key"]: (True, "every request at the train's commit boards, with no `train_board` rows")
                for r in requests}
    from mandately.core import selection, waits     # waits reads core.checks, which reads more of the core
    # a day in the policy's time zone, not an instant: `after` reads open issues, and a day in it holds nothing
    # (core.waits `after_open`), so no time of day changes what a train boards
    today = now.astimezone(policy.tz or timezone.utc).date().isoformat()
    others = [x for k, x in _tickets(ledger).items() if k != t.get("key") and x.get("unit") == t["unit"]
              and not x.get("closed")]
    out = {}
    for r in requests:
        row = ledger.get(r["row"])
        mine = [c for c in carried if request(c)[0] == r["key"]]
        facts = {"closed": False, "train_member": any(r["key"] in (x.get("noted") or []) for x in others),
                 "is_train": _ticket(r["key"], ledger) is not None, "rehearsal": False, "live_check": True,
                 "after": row is not None and bool(waits.held(row, policy, ledger, today, ("after",))),
                 "builds_missing": False, "builds_open": False, "expedite": _expedite(row, ledger),
                 "no_code": not any(_code(c, policy) for c in mine), "visual_unlooked": False}
        verdict, why = selection.given(rows, facts)
        out[r["key"]] = (verdict == "board", why)
    return out


def _expedite(row: Row | None, ledger: Ledger) -> bool:
    """Is the request's class of work expedite: board metadata `class` on its issue, else the nearest above it?"""
    from mandately.core import selection
    if row is None:
        return False
    for rid in engine.lineage(row.id, row.data.get("parent"), ledger):
        up = ledger.get(rid)
        c = ((up.data.get("metadata") if up is not None else None) or {}).get(selection.CLASS_KEY)
        if c in selection.CLASSES:
            return c == "expedite"
    return False


def _say(key: str | None, text: str, ledger: Ledger, event: str, ended: dict | None = None,
         members: list[str] | None = None, member_text: str | None = None) -> None:
    """Keep a note for the train issue `key`, posted on the board by the pass's end (`_tell_tickets`), once per `event`,
    and each of `members` gets `member_text`. `ended`: the `train_close` facts of the move or end it says, which decide
    there whether the issue closes once it is posted. Nothing for an issue that closes already, and one end for each
    issue: a second end said before the first is posted (a departure's supersede, then its ask's) is left out."""
    t = _ticket(key, ledger)
    if t is not None and _add_note(t, text, event, ended, members, member_text):
        _keep(t, ledger)


def _add_note(t: dict, text: str, event: str, ended: dict | None = None, members: list[str] | None = None,
              member_text: str | None = None) -> bool:
    """Add a note to the train issue's record `t` as `_say` keeps it, for its caller to keep: True when added."""
    if t.get("closed") or t.get("closing") or any(n.get("event") == event for n in t["notes"]):
        return False
    def ends(facts) -> bool:
        return any((facts or {}).get(f) for f in ENDS)
    if ends(ended) and any(ends(n.get("ended")) and not n.get("posted") for n in t["notes"]):
        return False
    t["notes"].append({"event": event, "text": text, **({"ended": ended} if ended else {}),
                       **({"members": members, "member_text": member_text} if members else {})})
    return True


def _noted(row: Row, place: str, state: str, rule: str, why: str, ledger: Ledger) -> None:
    """A train's place moved: on its own issue, a note for its deploy started, for a stop or a failure with why, and its
    proof once it shipped (`_proof`), each with the `train_close` facts of the move, whose rows say whether the issue
    closes (`_tell_tickets`): `shipped`; `superseded`, `held` and `shipped_elsewhere` (another deploy shipped its
    changes), by the rule that stopped it; `failed`, `stopped` and `waiting`, by its state. Nothing for an issue a later
    word or departure took."""
    issues = row.data.get("issues") or {}
    key = issues.get(place) or next((k for u, k in issues.items() if u.split(" (", 1)[0] == place), None)
    t = _ticket(key, ledger) if key else None
    if t is None or t.get("word") != row.data["word"]["event"]:
        return
    event = f"{row.id}#{place}#{rule}#{_digest(why)}"
    spot = row.data["repos"].get(place) or {}
    ended = {"shipped": state == SHIPPED, "superseded": rule == "shipper.superseded", "held": rule == "shipper.held",
             "shipped_elsewhere": rule == "shipper.gone", "failed": state == FAILED, "stopped": state == STOPPED,
             "waiting": bool(spot.get("waits"))}
    if state == SHIPPED:
        sha = str(spot.get("sha") or "")[:7]
        _say(key, _proof(row, place, why, ledger), ledger, event, ended, members=list(t.get("noted") or []),
             member_text=f"Shipped in the {t['kind']} train {key}" + (f" at {sha}" if sha else "")
             + f": its proof is on {key}.")
    elif state in (STOPPED, FAILED):
        _say(key, why, ledger, event, ended)
    elif rule == "shipper.dispatched":
        _say(key, why, ledger, event)


def _proof(row: Row, place: str, why: str, ledger: Ledger) -> str:
    """The train issue's last note once its deploy shipped: the commit and how it ended (`why`), its run, what it
    carried, and the checks that passed, as the train's row keeps them; a step check that passed because its step did
    not run (`_verdict`'s `skipped` or `not in the run`) says so, never reading as if the step happened (STK-5871)."""
    spot = row.data["repos"].get(place) or {}
    deploy = ledger.get(spot.get("deploy") or "")
    shipped = ((deploy.data.get("shipped") if deploy is not None else None) or {})
    run = spot.get("run") or (deploy.data.get("url") if deploy is not None else None)
    changes, reqs = shipped.get("changes") or [], [r["key"] for r in shipped.get("requests") or []]
    passed = [c["check"] + (" (did not run)" if c.get("detail") in ("skipped", "not in the run") else "")
              for c in spot.get("checks") or [] if c.get("result") == "passed"]
    return (f"Shipped. {why}" + (f" Its run: {run}." if run else "")
            + (f" It carried {_count(len(changes), 'change')} of {_count(len(reqs), 'request')}: {and_list(reqs)}."
               if reqs else "")
            + (f" Checks passed: {'; '.join(passed)}." if passed else "")
            + " Each request this train accepted has a note.")


def _end_tickets(rec: dict, why: str, ledger: Ledger, ended: str = "nothing_left") -> None:
    """A departure's ask, or a re-pin's, that ended unasked: each of its train issues that no word took gets one line
    saying why, with the `train_close` fact `ended` (`nothing_left`, `held` or `superseded`), whose rows say whether it
    closes. Not one another waiting ask, or a word that stands at its commit, still holds."""
    held = {k for _, p in _pending_marks(ledger) for k in _issues_of(p, ledger).values()}
    words = [json.loads(raw) for raw in ledger.marks(WORD).values()]
    for key in _issues_of(rec, ledger).values():
        t = _ticket(key, ledger)
        if t is None or t.get("word") or key in held or (t.get("departure") != rec.get("event")
                                                         and rec.get("kind") != "repin"):
            continue
        if any((w.get("pin") or {}).get(t["repo"]) == t["pins"].get(t["repo"]) or key in _issues_of(w, ledger).values()
               for w in words):
            continue                            # a word said while it waited stands, and takes it
        _say(key, f"{why} This train starts nothing more.", ledger, f"{rec.get('event')}#ended", {ended: True})


def _heard(word: dict, issues: dict[str, str], ledger: Ledger) -> None:
    """The word, heard at once on each train issue it took: what comes next there (the control plane's
    tools/shipper.py:3942-3945, "say it was heard at once: a silent minute reads as nothing happened")."""
    said = "ship all" if word.get("every") else "ship"
    where = word.get("on") or word["issue"]
    for unit, key in issues.items():
        t = _ticket(key, ledger) or {}
        lead = _ticket(issues.get(t.get("follows") or ""), ledger)
        nxt = (f"this train starts once the {lead['kind']} train ({lead['key']}) has shipped." if lead else
               "this train's deploy starts once its checks have passed, and its proof comes here.")
        _say(key, f"Heard {word['by']}'s `{said}` on {where}: {nxt}", ledger, f"{word['event']}#heard:{unit}")


def _repinned(issues: dict[str, str], repo: str, pin: str, ledger: Ledger) -> None:
    """A `repin` moved `repo`'s pin: each of its train issues lists the new commit (its next description), and the word
    it moved no longer owns it, so that word's last notes stay off it."""
    for key in issues.values():
        t = _ticket(key, ledger)
        if t is not None and t["repo"] == repo and not t.get("closed"):
            t["pins"][repo], t["word"] = pin, None
            _keep(t, ledger)


def _same_train(t: dict, ledger: Ledger) -> list[dict]:
    """The open train issues that ship on the `ship` said on train issue `t`: those of its departure, else of its word,
    else itself; the places that go first first."""
    def ours(x: dict) -> bool:
        if t.get("departure"):
            return x.get("departure") == t["departure"]
        return bool(t.get("word")) and x.get("word") == t["word"]
    found = [x for x in _tickets(ledger).values() if not x.get("closed") and (x["key"] == t["key"] or ours(x))]
    return sorted(found, key=lambda x: (x.get("follows") is not None, x["at"], x["key"]))


def _ticket_units(t: dict, units: list[str] | None, ledger: Ledger) -> list[str] | None:
    """The places a `ship` said on train issue `t` starts. While its departure waits for some trains' release
    candidates and asked for the others alone (its `ASKING` record's `asked`, `_waiting_asks`), the two sides never
    mix: on an asked train's issue, the asked trains of its departure; on a waiting train's issue, the waiting ones (a
    word said before their pass stands, held at the start by the check, `_candidate`). Else the trains whose issues
    are still open (`_same_train`), of those the ask names (`units`, `_asked`): a train whose issue closed (a `hold`
    there, its end) starts again only with a departure of its own. STK-3765 item 12: on 2026-11-21 a `ship all` on the
    web train's issue took the waiting app alone, since the departure's places not asked yet were what the word read
    once the web's own asks were answered; and after a `hold` on the app's issue, every place at the pin."""
    raw = ledger.marks(ASKING + str(t.get("departure"))).get(ASKING + str(t.get("departure"))) \
        if t.get("departure") else None
    asked = (json.loads(raw).get("asked") if raw else None) or []
    if not asked:
        return [x["unit"] for x in _same_train(t, ledger) if units is None or x.get("unit") in units]
    mine = t.get("unit") in asked
    return [x["unit"] for x in _same_train(t, ledger) if (x.get("unit") in asked) == mine]


def _tell_tickets(board, forge, policy: PolicySet, ledger: Ledger, now: datetime, res) -> None:
    """Bring each open train issue up to date on the board, once a pass: its notes posted in order, then closed when
    `train_close` says a note's move or end closes it (`close_issue`, the board's own close); else its title and
    description written again when they changed (`set_description`), each request it accepted given metadata `train` and
    one note, once, each looked change's frames posted once (`_frames`), and the person a ship ask on it asks given the
    issue (`reopen`, which gives an open issue to a member and leaves its status). A note or a write the board refused
    is tried again on the next pass. A closed one's record goes after KEEP_CLOSED."""
    every = _tickets(ledger)
    if not every:
        return
    asked = [r for r in ledger.rows(kind="ask", open_only=True) if r.closed is None and r.state == "open" and r.data.get("to")]
    for key, t in sorted(every.items(), key=lambda kv: kv[1]["at"]):
        if t.get("closed"):
            if now - datetime.fromisoformat(t["closed"]) > KEEP_CLOSED:
                ledger.set_mark(TICKET + key, None)
            continue
        for n in t["notes"]:                    # `train_close` decides each move's or end's note once
            if n.get("ended") and "close" not in n:
                n["close"] = _closes(policy, n["ended"])
                t["closing"] = t.get("closing") or n["close"]
                _keep(t, ledger)
        if not _post_notes(board, key, t, ledger, now, res):
            continue
        if t.get("closing"):
            try:
                board.close_issue(key)
            except NotImplementedError:
                raise
            except Exception as err:  # noqa: BLE001 - closed on the next pass
                res.failed.append(f"{key}: closing the train's issue: {err}")
                continue
            t["closed"] = now.isoformat()
            _keep(t, ledger)
            continue
        made = _rewrite(board, forge, policy, ledger, now, t, res)
        if made is not None:
            _board_members(board, t, made["members"], ledger, res)
            _frames(board, t, made["looks"], ledger, res)
        _give(board, policy, t, asked, ledger, res)


def _post_notes(board, key: str, t: dict, ledger: Ledger, now: datetime, res) -> bool:
    """Post the train issue's notes not posted yet, in order, and each closing note's line on its members: True once
    every one is posted."""
    for n in t["notes"]:
        if not n.get("posted"):
            if not _comment(board, key, n["text"], f"{key}: the train's note", res):
                return False
            n["posted"] = now.isoformat()
            _keep(t, ledger)
        for m in n.get("members") or []:
            if m in (n.get("told") or []):
                continue
            if not _comment(board, m, n["member_text"], f"{m}: the note of its train {key}", res):
                return False
            n.setdefault("told", []).append(m)
            _keep(t, ledger)
    return True


def _rewrite(board, forge, policy: PolicySet, ledger: Ledger, now: datetime, t: dict, res) -> dict | None:
    """Write the train issue's title and description again when what they say changed (a re-pin, a verdict, a change's
    review): what `_describe` says now. None once nothing at its commit is owed (it shipped), which writes nothing."""
    made = _describe(t, policy, ledger, forge, now)
    if made is None:
        return None
    for rid, line in made["reverted"]:          # one note for each, posted on the next pass
        _add_note(t, line.removeprefix("- "), f"{t['key']}#reverted:{rid}:{_digest(line)}")
    digest = _digest(f"{made['title']}\n{made['text']}")
    if digest != t.get("digest") and offers(board, "issues"):
        try:
            board.set_description(t["key"], made["text"], title=made["title"])
            if ",".join(made["members"]) != t.get("written"):
                board.set_metadata(t["key"], {"train_members": ",".join(made["members"])})
                t["written"] = ",".join(made["members"])
        except NotImplementedError:
            raise
        except Exception as err:  # noqa: BLE001 - written on the next pass
            res.failed.append(f"{t['key']}: writing the train's list: {err}")
            _keep(t, ledger)
            return made
        t.update(digest=digest, title=made["title"])
    _counted(t, made)
    _keep(t, ledger)
    return made


def _board_members(board, t: dict, members: list[str], ledger: Ledger, res) -> None:
    """Each request the train accepts, once: metadata `train`, the train issues it rides on (so a request on two
    trains names both), and one note, "Boarded the <kind> train <key>: it asks and ships for this request." (the
    control plane's form_trains, tools/shipper.py:4217-4222). A change with no issue has nowhere to keep either."""
    key = t["key"]
    for m in [m for m in members if not _bare(m) and m not in t["noted"]]:
        keys = [k for k, x in _tickets(ledger).items() if k != key and not x.get("closed")
                and m in (x.get("noted") or [])]
        try:
            if offers(board, "issues"):
                board.set_metadata(m, {"train": ", ".join([*keys, key])})
            board.comment(m, f"Boarded the {t['kind']} train {key}: it asks and ships for this request.")
        except NotImplementedError:
            raise
        except Exception as err:  # noqa: BLE001 - noted on the next pass
            res.failed.append(f"{m}: noting it boarded the train {key}: {err}")
            return
        t["noted"].append(m)
        _keep(t, ledger)


def _give(board, policy: PolicySet, t: dict, asked: list[Row], ledger: Ledger, res) -> None:
    """The newest open ask on the train issue goes to its person: the issue is given to them (`reopen`), once per ask,
    so a later ask on the same issue gives it again after core.inboxes took it back once an earlier one closed."""
    mine = [r for r in asked if f"board:{t['key']}" in r.refs]
    last = max(mine, key=lambda r: (r.opened, r.id), default=None)
    if last is None or t.get("given") == last.id or not offers(board, "issues"):
        return
    try:
        ids = asks.board_ids(board, policy, [str(last.data["to"])])
        if ids:
            board.reopen(t["key"], ids[0])
    except NotImplementedError:
        raise
    except Exception as err:  # noqa: BLE001 - given on the next pass
        res.failed.append(f"{t['key']}: giving the train's issue to {last.data['to']}: {err}")
        return
    t["given"] = last.id
    _keep(t, ledger)


# --- planes, the preflight --------------------------------------------------------------------------------------------
def planes(change: Row, policy: PolicySet) -> list[str]:
    """The ship.yml planes a merged change is on: those one of its paths matches; every plane when Mandately did not
    see the paths its merge brought."""
    spec = (policy.ship or {}).get("planes") or {}
    paths = change.data.get("paths")
    if not isinstance(paths, list):
        return sorted(spec)

    def on(path: str, p: dict) -> bool:
        return any(fnmatch.fnmatch(path, g) for g in p["paths"]) and \
            not any(fnmatch.fnmatch(path, g) for g in p.get("unless") or [])
    return sorted(n for n, p in spec.items() if any(on(x, p) for x in paths))


def _on(carried: list[Row], policy: PolicySet, flow: str | None = None) -> list[str]:
    """The planes the changes `carried` are on, for the deploy workflow `flow` (None: the repository's one deploy): a
    plane whose row names another `deploy` workflow is not this one's."""
    spec = (policy.ship or {}).get("planes") or {}
    return sorted({p for c in carried for p in planes(c, policy)
                   if flow is None or spec[p].get("deploy") in (None, flow)})


def _carries(carried: list[Row], flow: str | None, forge, lasts: dict[str | None, Row | None]) -> list[Row]:
    """The changes of `carried` the deploy workflow `flow` carries, by `lasts` (`_lasts`): with several deploy
    workflows, those it still owes (`owed`) and one no workflow chooses, which ships with any of them, as a release
    candidate counts them (`candidate`); with one deploy, all of them. So a deploy's place lists only its own planes:
    on 13 November 2026 the web deploy's place listed the planes of two changes owed to the app's deploy alone."""
    if flow is None or len(lasts) == 1:
        return list(carried)
    return [c for c in carried if any(w in (None, flow) for w in owed(c, forge, lasts))]


def _owns(units: list[str] | None, repo: str, carried: list[Row], forge, ledger: Ledger) -> list[Row]:
    """The changes of `carried` in `repo` that the places `units` carry (`_carries`), in their order; all of them when
    `units` is None: a word, or an ask, about every place."""
    if units is None:
        return list(carried)
    lasts = _lasts(repo, ledger, forge)
    mine = {c.id for u, f in _flows(forge, repo, carried, ledger) if u in units for c in _carries(carried, f, forge, lasts)}
    return [c for c in carried if c.id in mine]


PLANE = "plane: "                      # a plane's check on the train's place: this and the plane's name


def _kept(checks: list[dict], planes: list[str] | None) -> list[dict]:
    """The checks a place whose deploy carries `planes` keeps: every check, a plane's (PLANE) only for one of
    `planes`; all of them when None (the repository's own place, or its one deploy)."""
    return [c for c in checks if planes is None or not c["check"].startswith(PLANE)
            or c["check"].removeprefix(PLANE) in planes]


def _planes_pass(name: str, word: dict, repo: str, carried: list[Row], forge, policy: PolicySet, ledger: Ledger,
                 now: datetime, post: Callable[[str, str, list], tuple], res: Result) -> bool:
    """Has each plane the deploy of `repo` carries the word it needs? Else the repository waits, its holders are asked
    once, and a `hold` ends the word there. A plane whose row says `word: go` takes only a `go`: the `ship` that
    started the train is not its word. A plane whose row names its `deploy` workflow is carried only by the changes
    that workflow still owes (`owed`): one that workflow shipped already, and another workflow of the repository still
    owes, asks for nothing again. Each plane's result is kept on the train's place (`_checked`); once the repository
    rides as its deploy workflows, only on the places whose deploy carries the plane (`_carries`)."""
    done = word["repos"]
    spec = (policy.ship or {}).get("planes") or {}
    lasts = _lasts(repo, ledger, forge)
    on: dict[str, list[Row]] = {}
    for c in carried:
        owes = owed(c, forge, lasts) if len(lasts) > 1 else None      # one deploy: it carries every plane
        for p in planes(c, policy):
            if owes is None or spec[p].get("deploy") in (None, *owes):
                on.setdefault(p, []).append(c)
    missing: list[tuple[str, str, list[str]]] = []
    made: list[dict] = []
    for plane in sorted(on):
        needs = spec[plane]["needs"]
        if needs == ALONE:
            made.append({"check": PLANE + plane, "result": "passed", "detail": "needs no word"})
            continue
        rows = sorted({request(c)[1] for c in on[plane]} | {f"board:{word['issue']}"}
                      | {f"board:{k}" for k in _issues_of(word, ledger).values()})   # its train's own issues too
        merged = max(_merged_at(c) for c in on[plane])
        own = spec[plane].get("word") == "go"
        by = engine.given(rows, ("go",) if own else ("go", "ship"), needs, policy, ledger, since=merged)
        if by is not None:
            made.append({"check": PLANE + plane, "result": "passed",
                         "detail": f"{by}'s `go`" if own else f"{by}'s word"})
            continue
        if engine.held(rows, ledger, policy, for_word="ship" if needs == "ship" else "go"):    # its ask's word, below
            done[repo] = "held"
            _set_repo(word, repo, STOPPED, "shipper.held", f"The deploy of {repo} is held: its {plane} plane waited "
                      "for a word, and a person said `hold`.", now, ledger)
            _save(name, word, ledger)
            return False
        missing.append((plane, needs, sorted({request(c)[0] for c in on[plane]})))
    if not missing:
        if done.get(repo) == "waits":
            del done[repo]
            _set_repo(word, repo, RIDING, "shipper.planes", f"Each plane {repo}'s deploy carries has its word.", now,
                      ledger)
            _save(name, word, ledger)
        _checked(word, repo, made, ledger, {f"{repo} ({w})": _on(_carries(carried, w, forge, lasts), policy, w)
                                            for w in lasts if w is not None} if len(lasts) > 1 else None)
        return True
    if done.get(repo) != "waits":
        for needs in dict.fromkeys(n for _, n, _ in missing):
            mine = [(p, k) for p, n, k in missing if n == needs]
            keys = sorted({k for _, ks in mine for k in ks})
            if needs != "ship":                 # `go` names issues alone (core.commands): a change no issue names is
                keys = [k for k in keys if re.fullmatch(commands.KEY, k)]   # carried by the `go` on this issue too
            reply = f"{'ship' if needs == 'ship' else 'go'}{''.join(' ' + k for k in keys)}"
            names = and_list([p for p, _ in mine])
            holder = "the owner" if needs == "owner" else f"a person who holds `{needs}`"
            plane = "plane" if len(mine) == 1 else "planes"
            rules = [policy.rule(f"ship.planes.{p}.needs") for p, _ in mine]
            said = reply.split(" ", 1)[0]
            says = "`go`" if all(spec[p].get("word") == "go" for p, _ in mine) else "`go` or `ship`"
            notes = "".join(f"{spec[p]['note']} " for p, _ in mine if spec[p].get("note"))
            _raise(word, repo, f"planes:{needs}", needs, rules[0], f"The deploy of {repo} waits for "
                   f"{asks.wanted(needs)} on its {names} {plane}.",
                   f"Changes on the {names} {plane} ship once {holder} says {says} after they merged. {notes}"
                   f"({', '.join(rules)})",
                   [(reply, f"the deploy of {repo} starts on the next pass"),
                    ("hold", "nothing is deployed until someone says otherwise")],
                   reply, f"nothing is deployed to {repo}; the merged changes wait.", policy, ledger, now, post, res,
                   said=said if said != needs else None)
        done[repo] = "waits"
        _save(name, word, ledger)
    names = and_list([p for p, _, _ in missing])
    _set_repo(word, repo, STOPPED, "shipper.planes", f"The deploy of {repo} waits for a word on its {names} "
              f"{'plane' if len(missing) == 1 else 'planes'}.", now, ledger, waits=True)
    return False


def _preflight(forge, repo: str, sha: str, policy: PolicySet, res: Result) -> str | None:
    """Why the preflight stops the deploy of `repo` at `sha` ("" when it passes), or None when it could not be read
    this pass."""
    if (policy.ship or {}).get("checks") != "required":
        return ""
    if not offers(forge, "unmet"):
        return "The git connection cannot read the checks the default branch requires"
    try:
        red = forge.unmet(repo, sha)
    except PermissionError as err:
        return f"Mandately could not read which checks are required: {err}"
    except Exception as err:  # noqa: BLE001 - a failed read: the next pass reads again
        res.failed.append(f"{repo}: the preflight could not read the required checks: {err}")
        return None
    return f"Required checks are not green at {sha[:7]}: {', '.join(red)}" if red else ""


def _in_flight(name: str, word: dict, repo: str, unit: str, flow: str | None, requests: list[dict], forge,
               policy: PolicySet, ledger: Ledger, now: datetime, post: Callable[[str, str, list], tuple],
               res: Result) -> bool:
    """With ship.yml `preflight.in_flight: wait`: is a run of the deploy workflow of `unit` still in flight, so its
    deploy does not start this pass? The wait is said once on the train and read again each pass; after
    `preflight.wait_min` the place stops and the holders of `ship` are asked, once. A forge that shows no runs holds
    nothing, and a failed read holds the start for this pass."""
    ship = policy.ship or {}
    if ship.get("in_flight") != "wait":
        return False
    what, check = flow or "its deploy workflow", "preflight: in flight"
    spot = {"repo": repo} if unit != repo else {}
    if not offers(forge, "in_flight"):
        _checked(word, unit, [{"check": check, "result": "not read", "detail": "the git connection does not show its "
                               "runs"}], ledger)
        return False
    try:
        flying = forge.in_flight(repo, flow)
    except Exception as err:  # noqa: BLE001 - a failed read: the next pass reads again, and nothing starts blind
        res.failed.append(f"{unit}: the runs in flight could not be read: {err}")
        return True
    began = ((word.get("flying") or {}).get(unit) or {}).get("at")
    if not flying:
        waited = ""
        if began:
            waited = f", after {_minutes(round((now - datetime.fromisoformat(began)).total_seconds() / 60))}"
            del word["flying"][unit]
            _save(name, word, ledger)
        _checked(word, unit, [{"check": check, "result": "passed", "detail": f"no run of {what} in flight{waited}"}],
                 ledger)
        return False
    where = f" ({flying[0]['url']})" if flying[0].get("url") else ""
    if began is None:
        began = now.isoformat()
        word.setdefault("flying", {})[unit] = {"at": began, "repo": repo}
        _save(name, word, ledger)
    limit = ship.get("wait_min")
    if not limit or now < datetime.fromisoformat(began) + timedelta(minutes=limit):
        _set(word, unit, RIDING, "shipper.in_flight", f"The deploy of {unit} waits: a run of {what} is still in "
             f"flight{where}.", now, ledger, **spot)
        return True
    del word["flying"][unit]
    word["repos"][unit] = "late"                # the word ran out there: a `ship` again is a new one
    text = f"The deploy of {unit} did not start: a run of {what} was still in flight after {_minutes(limit)}."
    _set(word, unit, STOPPED, "shipper.in_flight", text, now, ledger, **spot)
    _checked(word, unit, [{"check": check, "result": "failed", "detail": f"a run of {what} still in flight after "
                           f"{_minutes(limit)}"}], ledger)
    _save(name, word, ledger)
    keys, rule = _keys(requests), policy.rule("ship.preflight.in_flight")
    _raise(word, unit, "in_flight", "ship", rule, text,
           f"Mandately starts no deploy while a run of the same workflow is in flight{where}. ({rule})",
           [(_reply(word, keys), f"Mandately starts the deploy of {unit} once no run is in flight"),
            ("hold", "nothing is deployed until someone says otherwise")],
           _reply(word, keys), f"nothing is deployed to {unit}; the merged changes wait.", policy, ledger, now,
           post, res)
    return True


def _rolls(name: str, word: dict, repo: str, unit: str, flow: str | None, sha: str, carried: list[Row],
           requests: list[dict], board, forge, policy: PolicySet, ledger: Ledger, now: datetime,
           res: Result) -> bool | None:
    """Does the deploy of `unit` roll nothing (`_nothing`), read before it starts from the inputs the forge would send
    (its `inputs` capability, as `deploy` takes them)? False without ship.yml `deploy.nothing` or such a forge. None when
    it cannot be read this pass: an input with no value stops the deploy as it would at its dispatch (`_none`), and a
    failed read is tried again on the next pass."""
    if not (policy.ship or {}).get("nothing") or not offers(forge, "inputs"):
        return False
    try:
        values = forge.inputs(repo, sha, **({"workflow": flow, "paths": _paths(carried)} if flow else {}),
                              **_range(forge, repo, flow, requests, ledger, call=forge.inputs))
    except ValueError as err:                   # an input's command failed: as at the dispatch
        _none(name, word, repo, unit, err, board, ledger, now, res)
        return None
    except Exception as err:  # noqa: BLE001 - a failed read: the next pass reads again, and nothing starts blind
        res.failed.append(f"{unit}: the inputs of its deploy could not be read: {err}")
        return None
    return _nothing(policy, repo, flow, values)


def _preflights(name: str, word: dict, repo: str, unit: str, flow: str | None, sha: str, carried: list[Row],
                requests: list[dict], keys: list[str], board, forge, policy: PolicySet, ledger: Ledger, now: datetime,
                post: Callable[[str, str, list], tuple], res: Result) -> bool:
    """With ship.yml `preflight.runs` for this deploy: has a run the team's machine does before it starts no pass yet,
    so the deploy does not start this pass? Read after `_in_flight` let it through, so nothing is paid while a run of
    the workflow is in flight. Each row whose `when` holds for it (`read_rows`; whether the deploy rolls nothing,
    `_rolls`, is read only once a row could need it) is asked for once per word and deploy, by the mark
    `preflight:<row>:<unit>:<word>`, which the schedule's `mand preflight` job answers (cli/preflight.py: `finished`, `exit`, `said`); the wait is said on the
    train's place and the mark read again each pass. Exit 0: the check passes with the command's last line and the
    next row is read, then the deploy starts. Another exit fails the place and asks the holders of `ship` once, with the
    command's last lines; no answer within the row's `wait_min` stops it and asks the same way. Never a second run for
    one word and deploy: a lost mark waits out its time. The control plane refreshed a stale path smoke itself right
    before the dispatch, after checking again for a run in flight, and stopped with its output's tail when it came back
    red (its tools/shipper.py:2896-2920 preflight); not for a range that rolled nothing (:2866-2872)."""
    from mandately.core import selection
    fit = read_rows((policy.ship or {}).get("runs") or [], repo, flow, selection.NOT_COMPARED)
    if not fit:
        return False
    held = word.setdefault("preflights", {}).setdefault(unit, {"repo": repo, "runs": {}})
    if "nothing" not in held:
        nothing = _rolls(name, word, repo, unit, flow, sha, carried, requests, board, forge, policy, ledger, now, res)
        if nothing is None:
            return True                         # stopped, or read again on the next pass
        held["nothing"] = nothing
        _save(name, word, ledger)
    spot, rule = ({"repo": repo} if unit != repo else {}), policy.rule("ship.preflight.runs")
    for row in read_rows(fit, repo, flow, held["nothing"]):
        ref, check = f"{PREFLIGHT}{row['name']}:{unit}:{word['event']}", f"preflight: {row['name']}"
        asked = held["runs"].get(row["name"])
        if asked is not None and asked.get("passed"):
            continue
        cost = f", about ${row['usd']:.2f}" if row["usd"] is not None else ""
        waits = f"The deploy of {unit} waits for its preflight `{row['name']}` (up to {row['limit_s']} seconds{cost})."
        if asked is None:                       # first: a mark the team's machine answers, once for this word
            ledger.set_mark(ref, json.dumps({"name": row["name"], "repo": repo, "unit": unit, "sha": sha,
                                             "workflow": flow, "asked": now.isoformat(), "word": word["event"]}))
            held["runs"][row["name"]] = {"at": now.isoformat()}
            _save(name, word, ledger)
            _set(word, unit, RIDING, "shipper.preflight", waits, now, ledger, **spot)
            return True
        options = [(_reply(word, keys), f"Mandately runs the preflight again and starts the deploy of {unit} once it "
                                        "passes"), ("hold", "nothing is deployed until someone says otherwise")]
        raw = ledger.marks(ref).get(ref)
        got = json.loads(raw) if raw else {}
        if got.get("finished"):
            ledger.set_mark(ref, None)
            lines = [x.strip() for x in str(got.get("said") or "").splitlines() if x.strip()]
            if got.get("exit") == 0:
                asked["passed"] = True
                _save(name, word, ledger)
                _checked(word, unit, [{"check": check, "result": "passed", "detail": lines[-1] if lines else "exit 0"}],
                         ledger)
                continue
            word["repos"][unit] = "failed"      # the word ends there: a `ship` again is a new one
            code = got.get("exit")
            text = f"The deploy of {unit} did not start: its preflight `{row['name']}` failed."
            _set(word, unit, FAILED, "shipper.preflight", text, now, ledger, **spot)
            _checked(word, unit, [{"check": check, "result": "failed", "detail": f"exit {code}" if isinstance(code, int)
                                   else "it did not run to its end"}], ledger)
            _save(name, word, ledger)
            said = "; ".join(lines) or "It printed nothing"
            _raise(word, unit, f"preflight-{row['name']}", "ship", rule, text,
                   f"{said}{'' if said.endswith(('.', '?')) else '.'} ({rule})", options, _reply(word, keys),
                   f"nothing is deployed to {unit}; the merged changes wait.", policy, ledger, now, post, res)
            return True
        if now < datetime.fromisoformat(asked["at"]) + timedelta(minutes=row["wait_min"]):
            _set(word, unit, RIDING, "shipper.preflight", waits, now, ledger, **spot)
            return True
        ledger.set_mark(ref, None)              # nobody waits for it now
        word["repos"][unit] = "late"            # the word ran out there: a `ship` again is a new one
        text = (f"The deploy of {unit} did not start: its preflight `{row['name']}` had no answer after "
                f"{_minutes(row['wait_min'])}.")
        _set(word, unit, STOPPED, "shipper.preflight", text, now, ledger, **spot)
        _checked(word, unit, [{"check": check, "result": "failed",
                               "detail": f"no answer after {_minutes(row['wait_min'])}"}], ledger)
        _save(name, word, ledger)
        _raise(word, unit, f"preflight-{row['name']}", "ship", rule, text,
               f"The team's machine runs it, as its schedule's `mand preflight` job, and writes the answer on the "
               f"ledger. None came. ({rule})", options, _reply(word, keys),
               f"nothing is deployed to {unit}; the merged changes wait.", policy, ledger, now, post, res)
        return True
    return False


def _unmark_preflights(ledger: Ledger) -> None:
    """Take away each preflight run's mark that nothing waits for: its word is gone, or its deploy started, failed,
    stopped or went (a state in the word that is not `after`), or its run passed already. A mark the team's machine
    answers after the deploy stopped waiting is taken away the same way."""
    words = {w["event"]: w for w in (json.loads(raw) for raw in ledger.marks(WORD).values())}
    for ref, raw in ledger.marks(PREFLIGHT).items():
        try:
            m = json.loads(raw)
            word, unit = words.get(m["word"]), m["unit"]
        except (ValueError, KeyError, TypeError):
            continue
        asked = (((word or {}).get("preflights") or {}).get(unit) or {}).get("runs", {}).get(m.get("name")) or {}
        if word is None or word["repos"].get(unit) not in (None, AFTER) or not asked or asked.get("passed"):
            ledger.set_mark(ref, None)


def candidate(repo: str, unit: str, flow: str | None, judged: str, carried: list[Row], issue: str, forge,
              policy: PolicySet, ledger: Ledger) -> tuple[minter.Want, dict] | None:
    """The release-candidate check of one deploy (ship.yml `candidate`, the first row whose `when` holds for it, read by
    core.selection `decide`), and that row:
    the commit judged, checked on a test box before the deploy starts. None when no row fits, or the row leaves
    nothing to run. It runs the parts of the requests whose changes this deploy carries (core.minter `parts_of`: each
    request's `fixture` and `verify` as one command, then the own part of each issue its `verify_with` names), each
    part once by its name or its command, and the requests' `shots`, an entry left out whose pages an earlier one
    frames already (core.boxes `pages`: `/a @ 390` and `/a@390` frame once, STK-5737), then the row's own `verify`,
    the last part (`minter.ROW_PART`), so a failure there says the rest passed. Its `recheck` is the requests' own, so a new value on
    one runs it again; its seconds are the sum of its parts', since they run one after another: each part's
    `verify_timeout` (up to `minter.MAX_VERIFY_TIMEOUT`) and the row's `timeout` for its own `verify`, the whole up to
    `minter.MAX_CANDIDATE_TIMEOUT`. Before, it joined the requests' commands and dropped only an equal whole command,
    so STK-4094's candidate ran STK-3064's tests three times, nested in STK-4028's and STK-4051's `verify` (STK-4124). `own` names the code changes the deploy carries, so a pass at an earlier commit
    carries over while only other deploys' changes merged since (`cloud.carry`).
    The control plane's rule, tools/boxminter.py:282 candidates: one box at main once every build of the request merged,
    running the requests' combined `verify` and `shots` (:325-338, each `fixture` first), the app suite last for an app
    ship (:384), the largest `verify_timeout` (:365) and every `recheck` (:359); a check from before a build of the
    request landed is no check of it (:250 lacking), and each ship is judged by its own checks (:430 split_checks).
    It had no answer for a chain that runs longer than one check may: the largest `verify_timeout`, cut by
    `verify_cap` (:355-365), stopped a train whose checks added up to more (STK-4098)."""
    row = first_row((policy.ship or {}).get("candidate") or [], repo, flow)
    if row is None:
        return None
    lasts = _lasts(repo, ledger, forge)
    mine = [c for c in carried if _code(c, policy)
            and any(w is None or w == flow for w in owed(c, forge, lasts))]
    parts, shots, rechecks, framed = [], [], [], set()
    for key, rid in sorted({request(c) for c in mine}):
        held = ledger.get(rid)
        meta = (held.data.get("metadata") if held else None) or {}
        if str(meta.get("recheck") or "").strip():      # whatever the row runs: a new value runs it again
            rechecks.append(str(meta["recheck"]).strip())
        got = minter.asks_of(meta) if row["requests"] else None
        if got is None:
            continue
        parts += [p for p in minter.parts_of(key, meta, ledger) if all(p.name != q.name and p.command != q.command
                                                                        for q in parts)]
        for entry in (e.strip() for e in (got[1] or "").split(";")):
            read = pages(entry) if entry else None
            if entry and (entry not in shots if read is None else not framed.issuperset(read)):
                shots.append(entry)
                framed.update(read or ())
    if row["verify"] and all(row["verify"] != q.command for q in parts):
        parts.append(minter.Part(minter.ROW_PART, row["verify"],
                                 min(row["timeout"] or minter.VERIFY_TIMEOUT, minter.MAX_VERIFY_TIMEOUT)))
    if not parts and not shots:
        return None
    own = hashlib.sha256(json.dumps(sorted(c.id for c in mine)).encode()).hexdigest()[:16]
    return minter.Want(f"{minter.CANDIDATE}{unit}", repo, judged, issue, None, "; ".join(shots) or None,
                       "|".join(sorted(set(rechecks))), minter.summed([p.timeout for p in parts]), own,
                       candidate=True, parts=tuple(parts)), row


def _candidate(name: str, word: dict, repo: str, unit: str, flow: str | None, judged: str, carried: list[Row],
               requests: list[dict], forge, policy: PolicySet, ledger: Ledger, now: datetime,
               post: Callable[[str, str, list], tuple], res: Result, tell: "_Teller | None" = None) -> bool:
    """With a ship.yml `candidate` row for this deploy: has its release candidate no pass on a test box yet, so the
    deploy does not start this pass? The Shipper asks the Minter for the check by a mark (`minter.CANDIDATE`), says the
    wait once on the train and reads the verdict again each pass: the word stands, and the deploy follows the pass. A
    FAIL fails the place and asks the holders of `ship`; so does no verdict within the row's `wait_min`.
    The control plane's gate, tools/shipper.py:1408 app_suite_gate: "your word stands and the dispatch follows its
    pass" (:1431), a FAIL stops the ship (:1426), and a wait is given up after 120 minutes (:154 WAIT_MAX_MIN).
    With ship.yml `pin` a FAIL asks nobody and ends nothing (`_failed`): the place waits, reading why, and the row's
    `wake` role is told; and a check with no verdict `stall_min` past its start and its `timeout` tells that role too."""
    got = candidate(repo, unit, flow, judged, carried, _train_issue(word, ledger, unit), forge, policy, ledger)
    if got is None:
        return False
    want, row = got
    check, spot = "candidate: box check", ({"repo": repo} if unit != repo else {})
    verdict = minter.verdict_for(want, ledger)
    _verdict_fact(word, unit, want, verdict, now, ledger)
    kept = (word.get("candidates") or {}).get(unit) or {}
    if kept.get("failed") and kept["failed"] != want.key:   # checked again since its FAIL (a `recheck`): a new wait
        word["candidates"][unit] = kept = {"at": now.isoformat(), "repo": repo}
        _save(name, word, ledger)
    began = kept.get("at")
    if verdict is True:
        waited = ""
        if began:
            waited = f", after {_minutes(round((now - datetime.fromisoformat(began)).total_seconds() / 60))}"
            del word["candidates"][unit]
            _save(name, word, ledger)
        ledger.set_mark(want.ref, None)         # the deploy starts: its box goes
        _checked(word, unit, [{"check": check, "result": "passed",
                               "detail": f"the release candidate passed on a test box at {judged[:7]}{waited}"}],
                 ledger)
        return False
    keys, rule = _keys(requests), policy.rule("ship.candidate")
    options = [(_reply(word, keys), f"Mandately checks the release candidate of {unit} again once it changed, "
                                    "and starts the deploy on its pass"),
               ("hold", "nothing is deployed until someone says otherwise")]
    if verdict is False and _pinned(policy):
        _failed(name, word, unit, want, row, judged, spot, policy, ledger, now, tell)
        return True
    if verdict is False:
        (word.get("candidates") or {}).pop(unit, None)
        ledger.set_mark(want.ref, None)         # judged: its box stays for a look until it sits idle
        word["repos"][unit] = "failed"
        text = (f"The deploy of {unit} did not start: its release candidate at {judged[:7]} failed its box check. The "
                f"verdict is on {_train_issue(word, ledger, unit)}.")
        _set(word, unit, FAILED, "shipper.candidate", text, now, ledger, **spot)
        _checked(word, unit, [{"check": check, "result": "failed",
                               "detail": f"the release candidate failed on a test box at {judged[:7]}"}], ledger)
        _save(name, word, ledger)
        _raise(word, unit, "candidate", "ship", rule, text,
               f"A deploy starts only once its commit passed on a test box. Land a fix, or give `recheck` a new value "
               f"on a request it carries to run the same commit again, then say `ship`. ({rule})",
               options, _reply(word, keys), f"nothing is deployed to {unit}; the merged changes wait.", policy,
               ledger, now, post, res)
        return True
    if began is None:
        began = now.isoformat()
        word.setdefault("candidates", {})[unit] = {"at": began, "repo": repo}
        _save(name, word, ledger)
    limit, gave = _wait_min(row, want), minter.gave_up(want, ledger)
    if not gave and now < datetime.fromisoformat(began) + timedelta(minutes=limit):
        _mark(want, ledger, word["event"])      # the Minter's next pass checks it
        _set(word, unit, RIDING, "shipper.candidate", f"The deploy of {unit} waits for the box check of its release "
             f"candidate at {judged[:7]}. The word stands, and the deploy starts on its pass.", now, ledger, **spot)
        if tell is not None and _pinned(policy):
            if _ask_times(word["candidates"][unit], [want], now):
                _save(name, word, ledger)
            tell.stall(word, unit, want, row, _asked_at(word["candidates"][unit], want))
        return True
    del word["candidates"][unit]
    ledger.set_mark(want.ref, None)             # nobody waits for it now
    word["repos"][unit] = "late"                # the word ran out there: a `ship` again is a new one
    _verdict_fact(word, unit, want, None, now, ledger, stalled=True)
    why = "its box could not be readied" if gave else f"after {_minutes(limit)}"
    text = f"The deploy of {unit} did not start: its release candidate at {judged[:7]} had no box verdict, {why}."
    _set(word, unit, STOPPED, "shipper.candidate", text, now, ledger, **spot)
    _checked(word, unit, [{"check": check, "result": "failed", "detail": f"no box verdict, {why}"}], ledger)
    _save(name, word, ledger)
    _raise(word, unit, "candidate", "ship", rule, text,
           f"A deploy starts only once its commit passed on a test box, and none gave a verdict. {word['issue']} has "
           f"what the box said. ({rule})", options, _reply(word, keys),
           f"nothing is deployed to {unit}; the merged changes wait.", policy, ledger, now, post, res)
    return True


def _verdict_fact(rec: dict, unit: str, want: minter.Want, verdict: bool | None, now: datetime, ledger: Ledger,
                  stalled: bool = False, run: str = "") -> None:
    """A release candidate's verdict as a fact of the place `unit` on the row of the word's train or of the departure
    `rec` (core.trains), once for each check; with `stalled`, its stall (no verdict in time, or its run `run` past its
    limit). No verdict yet is no fact."""
    if verdict is None and not stalled:
        return
    kind = "stalled" if verdict is None else "passed" if verdict else "failed"
    records.fact(records.row_of(rec, ledger, now), unit, kind, _train_issue(rec, ledger, unit), now, ledger,
                 key=want.key + run, repo=want.repo, sha=want.sha)


def _wait_min(row: dict, want: minter.Want) -> float:
    """How many minutes a `ship` waits for its release candidate's verdict: the row's `wait_min`, and the minutes its
    chained checks may run past one check's `minter.MAX_VERIFY_TIMEOUT`, so a row sized for one check never stops a
    longer chain while it still runs (STK-4098)."""
    return row["wait_min"] + -(-max(want.timeout - minter.MAX_VERIFY_TIMEOUT, 0) // 60)    # whole minutes, up


def _failed(name: str, word: dict, unit: str, want: minter.Want, row: dict, judged: str, spot: dict,
            policy: PolicySet, ledger: Ledger, now: datetime, tell: "_Teller | None") -> None:
    """A pinned word's release candidate that FAILED: nobody is asked, and the word stands for the places not started.
    The place stays open and waits, reading why, and the row's `wake` role is told once (`_Teller`). Only a person's
    `hold` on the train's issue, when that is not the control issue (`_held_since`), ends it here; a later departure
    (`_supersede`) and a `repin` end it from outside. Its
    check is no longer asked for, so a person's `ready` brings no box for it."""
    kept = word.setdefault("candidates", {}).setdefault(unit, {"at": now.isoformat(), "repo": spot.get("repo") or unit})
    if kept.get("failed") != want.key:
        kept.update(failed=want.key, failed_at=now.isoformat())
    ledger.set_mark(want.ref, None)
    who = _held_since(_train_issue(word, ledger, unit), datetime.fromisoformat(kept["failed_at"]), policy, ledger)
    if who:
        del word["candidates"][unit]
        word["repos"][unit] = "held"
        _set(word, unit, STOPPED, "shipper.held", f"The deploy of {unit} is held: its release candidate at "
             f"{judged[:7]} FAILED, and {who} said `hold`.", now, ledger, **spot)
        _save(name, word, ledger)
        return
    _set(word, unit, STOPPED, "shipper.candidate", f"Waiting for the release candidate: it FAILED at {judged[:7]}, and "
         f"{_who_fixes(row)}.", now, ledger, waits=True, **spot)
    _checked(word, unit, [{"check": "candidate: box check", "result": "failed",
                           "detail": f"the release candidate failed on a test box at {judged[:7]}"}], ledger)
    if tell is not None:
        tell.failed(word, unit, want, row)
    _save(name, word, ledger)


def _checked(word: dict, place: str, made: list[dict], ledger: Ledger,
             carries: dict[str, list[str]] | None = None) -> None:
    """Keep each check of `made` ({check, result, detail}) on the train's `place`, or, once a repository rides as its
    deploy workflows, on each of them, a plane's check only where `carries` has that plane (`_kept`): a check made
    again takes its earlier result's place. The train's row shows what was checked around each deploy, and how each
    check ended."""
    row = ledger.get(word.get("train") or "")
    if row is None or not made:
        return
    for unit, spot in row.data["repos"].items():
        if unit != place and spot.get("repo") != place:
            continue
        mine = _kept(made, (carries or {}).get(unit))
        if not mine:
            continue
        kept = list(spot.get("checks") or [])
        for c in mine:
            at = next((i for i, k in enumerate(kept) if k["check"] == c["check"]), None)
            if at is None:
                kept.append(c)
            else:
                kept[at] = c
        spot["checks"] = kept
    ledger.put(row)


def _minutes(n: float) -> str:
    return f"{n:g} minute{'' if n == 1 else 's'}"


# --- asks -------------------------------------------------------------------------------------------------------------
def _ask(word: dict, repo: str, waiting: list[dict], forge, policy: PolicySet, ledger: Ledger, now: datetime,
         post: Callable[[str, str, list], tuple], res: Result) -> bool:
    """Ask the holders for the `ship` the requests `waiting` miss, once per role, on the word's issue, or its train's
    own (the train tables): True once each ask is posted, held for a retry, or open already."""
    issue = _ticket_issue(word, ledger, repo) or word["issue"]
    for role in dict.fromkeys(r["needs"] for r in waiting):
        mine = [r for r in waiting if r["needs"] == role]
        if any(r.data.get("needs") == role for r in asks.waiting(issue, ledger)):
            continue                            # one ask for the word is enough
        raised = Event("board", "issue.comment", datetime.fromisoformat(word["at"]), issue,
                       Actor(word["by"], word["by"], "person"), {}, id=f"{word['event']}#ship:{repo}:{role}")
        key = ask_key(repo, unshipped(repo, ledger, forge), policy, ledger, forge)
        _ship_ask(issue, repo, role, mine, key, raised, word["event"], policy, ledger, now, post, res)
        _note(word, repo, "shipper.waits", f"The deploy of {repo} waits for a `ship` on "
              f"{and_list([r['key'] for r in mine])}.", now, ledger)
    return True


def ask_key(repo: str, carried: list[Row], policy: PolicySet, ledger: Ledger, forge) -> str:
    """What an ask for a `ship` is about: what `repo` runs now, each deploy stream's last successful commit (`_lasts`),
    and the commits of the changes a deploy would carry that are code (`_code`), so a change that deploys nothing never
    asks again."""
    ran = ",".join(f"{w or '*'}={row.data.get('sha')}" for w, row in sorted(
        _lasts(repo, ledger, forge).items(), key=lambda x: x[0] or "") if row is not None)
    return f"{ran}:" + ",".join(r.data["merged_sha"] for r in carried if _code(r, policy))


def _code(change: Row, policy: PolicySet) -> bool:
    """Is a merged change code, which a deploy ships: not one whose every path ship.yml's `never_deploys` names (a
    change whose paths Mandately did not see, or with none, proves nothing), and on one of ship.yml's planes when it
    names any."""
    ship = policy.ship or {}
    never, paths = ship.get("never_deploys") or {}, change.data.get("paths")
    if never and isinstance(paths, list) and paths and all(never_deploys(p, never) for p in paths):
        return False
    return bool(planes(change, policy)) if ship.get("planes") else True


def never_deploys(path: str, never: dict) -> bool:
    """Does `path` deploy nothing: one of `match` is found in it, and none of `unless` (regular expressions, each
    searched in the path)."""
    return any(re.search(m, path) for m in never["match"]) and not any(re.search(u, path) for u in never["unless"])


def _ship_ask(issue: str, repo: str, role: str, mine: list[dict], key: str, raised: Event, base: str,
              policy: PolicySet, ledger: Ledger, now: datetime, post: Callable[[str, str, list], tuple],
              res: Result) -> None:
    """Post on `issue` the ask for the `ship` of `role` that the requests `mine` miss for the deploy of `repo`, raised
    by `raised` (whose id the ask's row is named after), with the range's `key` on its row (`data.ship_key`) and the
    requests it names (`data.named`); kept unposted for the next pass when the board refuses it. Its reply is `ship
    all` (`EVERY`): it ships what waits when it is said, so the ask stays true as the range moves (`_settle_asks`). It
    goes through `post`, the watch's `_post`, as every ask does: its issue's own sub-issue, assigned to one person,
    one comment and no mention."""
    keys = [r["key"] for r in mine]
    who = [p for p in asks.holders(policy, role) if not policy.is_agent(p)]
    held = [(r["key"], h) for r in mine
            if (h := engine.standing([r["row"]], ledger, policy, for_word="ship")) is not None]
    lift = "release" if "release" in lifts_hold(policy) else lifts_hold(policy)[0]
    every = (EVERY, f"the deploy of {repo} starts, with all the merged work that waits when you answer"
             + (", once no hold keeps any of it out" if held else ""))
    stop = ("hold", "nothing is deployed until someone says otherwise")
    lifted = (f"release {' '.join(k for k, _ in held)}", f"lifts the hold on {and_list([k for k, _ in held])}; this ask "
              f"stays open, and the next `{EVERY}` deploys {'it' if len(held) == 1 else 'them'}")
    options = [every, lifted, stop] if held and lift == "release" else [every, stop]
    classes = sorted({r["class"] for r in mine})
    rules = list(dict.fromkeys(r["rule"] for r in mine))
    holder = "the owner" if role == "owner" else f"a person who holds `{role}`"
    one = len(keys) == 1
    train = _ticket(issue, ledger)              # a train's own issue (the train tables): asked there alone
    ask = asks.Ask(ref=issue, needs=role, who=who, on_issue=train is not None,
                   what=(f"the {train['kind']} train ({train.get('body') or ''}): " if train else "")
                        + f"{'its deploy' if train else f'The deploy of {repo}'} waits for a `ship`: "
                          f"{_count(len(keys), 'request')}.",
                   why=f"It carries {and_list(keys)}, which {'has' if one else 'have'} no `ship` since "
                       f"{'its' if one else 'their'} changes merged. A deploy that carries class "
                       f"{' or '.join(classes)} work waits for a `ship` from {holder}, given after its changes "
                       f"merged{_autoship(rules, ledger)}.{_holds_line(held, lift)} ({', '.join(rules)})",
                   options=options,
                   recommended=EVERY, if_no_answer=f"nothing is deployed to {repo}; the merged changes wait.",
                   word="ship" if role != "ship" else None, details=ship_summary.text(said := _summary(mine, policy,
                                                                                                       ledger, now)))
    comment, why = post(issue, ask.text(), who, ask)
    kept = {"base": base, "ship": {"repo": repo, "role": role}, "summary": said}    # the word it was raised under, its
    #                                                                                 range and the ship summary
    if why is None:
        row = asks.opened(ask, raised, rules[0], comment, now, ledger, kept)
        res.asked += 1
    else:                                       # on the ledger, so the watch's next pass tries again
        row = asks.turned_away(ask, raised, rules[0], why.split(":", 1)[0], now, ledger, kept)
        res.failed.append(f"{issue}: the ask for a `ship`: {why}")
    row.data["ship_key"], row.data["named"] = key, keys
    ledger.put(row)


def _holds_line(held: list[tuple[str, Transition]], lift: str) -> str:
    """What a ship ask says of each request a `hold` keeps out of `ship all` (`_ready_at`), so the deploy cannot start
    while it waits (STK-5335: the train STK-5324 asked again with only `ship all` and `hold`, and `ship all` left
    STK-5261 out again): who said it, where and when, and `lift`, the word that lifts it (lifecycle.yml
    `hold.lifted_by`). "" when none is held."""
    return "".join(f" {key} is on hold: {h.actor} said `hold` on {engine.said_on(h)} at "
                   f"{ship_summary.at_time(h.at)}. Until a `{lift}` lifts it, `{EVERY}` leaves it out and this "
                   "deploy waits." for key, h in held)


def _settle_asks(board, forge, policy: PolicySet, ledger: Ledger, now: datetime,
                 post: Callable[[str, str, list], tuple], res: Result) -> None:
    """One ask for a `ship` per range, and it is not posted again: an open one stands while its range's key
    (`ask_key`) is the key its repository has now. Once a deploy moved what runs, or a code change joined, it still
    stands while requests wait for its word, since its reply, `ship all`, ships what waits when it is said (STK-3326:
    STK-3182's ask was posted 14 times on 12 November 2026, once per move, each reply a longer list of keys). With
    ship.yml `asks_again: departure` it closes as `moved` and nothing takes its place: the next departure names what
    waits. With none waiting, it closes and one line on its issue says so. An ask from before `ship all`, whose reply
    named keys, or one raised before its row kept a key, is replaced once by one whose reply is `ship all`. An ask for
    a repository the git connection does not deploy (`deploys`, the one reading a word's pass uses) closes as `moved`
    with one line on its issue, and nothing takes its place: a `ship` starts nothing there. It never starts a deploy
    and never works a word again: a person's next `ship` is the only thing that does (STK-3042 B41)."""
    for row in [r for r in ledger.rows(kind="ask", open_only=True) if r.closed is None and not r.data.get("timeout")
                and not r.data.get("asked_by")]:
        found = row.data.get("ship")
        if not found or not row.refs:
            continue
        repo, role, base = found["repo"], found["role"], asks.raised_by(row)
        issue = row.refs[0].removeprefix("board:")
        named = list(row.data.get("named") or str(row.data.get("recommended") or "").split()[1:])
        if not deploys(repo, forge):
            text = (f"The ask for a `ship` on {and_list(named)} is settled: {repo} has no deploy workflow in the rules, "
                    "so a `ship` starts nothing there.")
            if _comment(board, issue, text, f"{issue}: the settled ask for a `ship`", res):
                asks.moot(row, text, now, f"{row.data['event']}#settled", ledger)
            continue
        carried = unshipped(repo, ledger, forge)
        key = ask_key(repo, carried, policy, ledger, forge)
        if row.data.get("ship_key") == key:
            continue
        mine = [r for r in _requests(carried, policy, ledger) if r["waits"] and r["needs"] == role]
        if mine and (policy.ship or {}).get("asks_again") == "departure":
            asks.moot(row, f"What a deploy of {repo} carries changed since this ask. Asked again by the next "
                           f"departure, which names what waits: {and_list([r['key'] for r in mine])}.", now,
                      f"{row.data['event']}#settled", ledger)
            continue
        if mine and row.data.get("recommended") == EVERY:
            continue                            # it stands: its `ship all` ships what waits when it is answered
        if mine:
            raised = Event("board", "issue.comment", datetime.fromisoformat(row.data["waiting_since"]), issue, BOT,
                           {}, id=f"{base}#ship:{repo}:{role}@{now.strftime('%Y%m%dT%H%M%SZ')}")
            asks.moot(row, f"What a deploy of {repo} carries changed since this ask: the deploy now waits for a "
                           f"`ship` on {and_list([r['key'] for r in mine])}, asked again.", now,
                      f"{raised.id}#settled", ledger)     # first: the new ask is no repeat of it (core.asks `repeat`)
            _ship_ask(issue, repo, role, mine, key, raised, base, policy, ledger, now, post, res)
            continue
        text = (f"The ask for a `ship` on {and_list(named)} is settled: " +
                (f"none of the requests a deploy of {repo} carries waits for a `ship` now. A `ship` deploys it "
                 "without further words." if carried else
                 f"everything it asked about has shipped, and nothing waits to deploy on {repo}."))
        if _comment(board, issue, text, f"{issue}: the settled ask for a `ship`", res):
            asks.moot(row, text, now, f"{row.data['event']}#settled", ledger)


def _shipped_asks(forge, policy: PolicySet, ledger: Ledger, now: datetime) -> None:
    """Every other ask that waits for a `ship`, settled by what shipped: an agent's of kind `ship`, about its work, and
    Mandately's own whose reply is a `ship` and that names its requests (the departure's, a re-pin's; `_waits_ship`).
    Once a train's place shipped, at or after the ask opened, with a deploy that carried one of its requests or an issue
    under one (core.engine `lineage`: a request's item carries it), and none of them has a merged change a deploy still
    owes where the git connection deploys (`unshipped`), it closes as answered by that train's word, with one line
    saying which train shipped it (`_shipped_line`, core.asks `answered_by`); the ask's own issue then closes with it
    (core.inboxes). One whose reply is `ship all` also waits while anything waits for a `ship` (`waiting`), as the
    departure's own ask stands while anything does (`depart`), and a departure's that closes ends its train issues no
    word took, as the departure does once nothing waits. The same reading as `_settle_asks`, which settles the
    Shipper's own ask per range: what a `ship` would still deploy for it. STK-3458: the Conductor's ask for a `ship` of
    STK-3417 stood open after the train of the owner's `ship all` shipped its change."""
    wait = [(r, mine) for r in ledger.rows(kind="ask") if (mine := _waits_ship(r))]
    if not wait:
        return
    above: dict[str, set[str]] = {}

    def up(key: str) -> set[str]:
        """A request's key and the keys of the issues above it."""
        if key not in above:
            row = ledger.get(f"board:{key}")
            above[key] = {key} if row is None else \
                {rid.split(":", 1)[1] for rid in engine.lineage(row.id, row.data.get("parent"), ledger)}
        return above[key]
    owing: set[str] = set()
    for repo in sorted({str(r.data["repo"]) for r in ledger.rows(kind="land")
                        if r.data.get("merged_sha") and r.data.get("repo")}):
        if deploys(repo, forge):
            for c in unshipped(repo, ledger, forge):
                owing |= up(request(c)[0])
    asked = {k for _, mine in wait for k in mine}
    places = _shipped_places(ledger, lambda keys: any(asked & up(k) for k in keys))
    still: bool | None = None
    for row, mine in wait:
        if set(mine) & owing:
            continue
        found = [p for p in places if p["at"] >= row.opened and any(set(mine) & up(k) for k in p["keys"])]
        if not found:
            continue
        if row.data.get("recommended") == EVERY:
            still = bool(waiting(policy, ledger, forge)) if still is None else still
            if still:
                continue                        # its `ship all` ships what waits when it is said: it stands
        best = max(found, key=lambda p: (p["at"], p["place"]))
        w = best["deploy"].data["shipped"]["word"]
        said = Transition(row.id, datetime.fromisoformat(w["at"]), "answered", w["by"], "person", event=w["event"],
                          verdict="proceed", rule="command.ship")
        asks.answered_by(row, said, _shipped_line([p for p in found if p["train"].id == best["train"].id]), now,
                         ledger)
        if row.data.get("departure"):
            _end_tickets({"issues": row.data.get("issues") or {}, "event": asks.raised_by(row), "kind": "departure"},
                         "Nothing waits for a `ship` at its commit any more.", ledger)


def _waits_ship(row: Row) -> list[str]:
    """The requests the open ask `row` waits for a `ship` on, as `_shipped_asks` reads them: an agent's ask of kind
    `ship`, its work; Mandately's own whose recommended reply is a `ship` (`ship all`, or `ship` naming keys), the
    requests it names. [] for every other ask: one to a role, a time limit's, one that names none (the asks about a
    train's deploy, `_raise`), and the Shipper's ask per range, which `_settle_asks` settles."""
    d = row.data
    if row.closed is not None or not row.refs or d.get("timeout") or d.get("to_role") \
            or d.get("ship"):
        return []
    if d.get("asked_by"):
        return [row.refs[0].removeprefix("board:")] if d.get("needs") == "ship" else []
    return [str(k) for k in d.get("named") or []] if str(d.get("recommended") or "").split()[:1] == ["ship"] else []


def _shipped_places(ledger: Ledger, carries: Callable[[list[str]], bool]) -> list[dict]:
    """Each train's place that shipped with a deploy Mandately started whose requests `carries` takes: {at, train,
    place, spot, deploy, keys}, `at` when the place shipped (its `shipper.shipped` transition, else when its deploy
    came back)."""
    out = []
    for d in ledger.rows(kind="ship"):
        shipped = d.data.get("shipped") or {}
        keys = [str(r["key"]) for r in shipped.get("requests") or []]
        train = ledger.get(TRAIN + str((shipped.get("word") or {}).get("event") or "")) if keys else None
        if train is None or d.data.get("state") != "success" or not carries(keys):
            continue
        for place, spot in (train.data.get("repos") or {}).items():
            if spot.get("deploy") != d.id or spot.get("state") != SHIPPED:
                continue
            ev = f"{train.data['word']['event']}#train:{place}:shipper.shipped"
            at = next((t.at for t in ledger.transitions(train.id) if t.event == ev), d.updated)
            out.append({"at": at, "train": train, "place": place, "spot": spot, "deploy": d, "keys": keys})
    return out


def _shipped_line(places: list[dict]) -> str:
    """The one line an ask settled by a train says: whose word the train was, when and where it was said, and the commit
    each of its places that carried the ask's work built, with its run."""
    places = sorted(places, key=lambda p: p["place"])
    w = places[0]["deploy"].data["shipped"]["word"]
    at = []
    for p in places:
        run = p["spot"].get("run") or p["deploy"].data.get("url")
        at.append(str(built(p["deploy"]) or "")[:7] + (f" on {p['place']}" if len(places) > 1 else "")
                  + (f" (run {run})" if run else ""))
    return (f"Shipped by the train of {w['by']}'s `{EVERY if w.get('every') else 'ship'}` at "
            f"{ship_summary.at_time(datetime.fromisoformat(w['at']))} on {w['issue']}, at {and_list(at)}: "
            "nothing waits for a `ship` here any more.")


def _autoship(rules: list[str], ledger: Ledger) -> str:
    """The clause an ask adds when the control issue's `autoship` is why a class waits."""
    if control.AUTOSHIP not in rules:
        return ""
    lv = control.levers(control.at_issue(ledger), ledger)
    return f", while {lv.autoship[1].actor}'s `autoship {lv.autoship[0]}` stands on {lv.issue}" if lv.autoship else ""


def _raise(word: dict, repo: str, kind: str, needs: str, rule: str, what: str, why: str,
           options: list[tuple[str, str]], recommended: str, if_no_answer: str, policy: PolicySet, ledger: Ledger,
           now: datetime, post: Callable[[str, str, list], tuple], res: Result, said: str | None = None) -> None:
    """One ask about the word's train in `repo`, on the word's issue, to the holders of `needs`, citing `rule`: never
    twice for the same `kind`. `said` is the word it asks for when that is not `needs`. A post the board refused waits
    on the ledger, and the watch's next pass tries it again. On the control issue (a departure's reply is said
    there) the ask offers no `hold`: there that word is the lever that stops agents getting new work (core.control),
    as the departure's own ask offers none; with no answer nothing more happens, as the ask says. With the train tables,
    on the train issue of `repo` (a place, or a repository's place that goes first), asked there alone. A new word
    asks again where a person answered the same ask before, and its question says so (`_asked_before`)."""
    issue = _ticket_issue(word, ledger, repo) or word["issue"]
    raised = Event("board", "issue.comment", now, issue, BOT, {}, id=f"{word['event']}#{kind}:{repo}")
    if ledger.get(asks.row_id(issue, raised)) is not None:
        return
    what = _asked_before(issue, f"#{kind}:{repo}", word, ledger) + what
    if issue == control.at_issue(ledger):
        options = [o for o in options if o[0] != "hold"]
    who = [p for p in asks.holders(policy, needs) if not policy.is_agent(p)]
    ask = asks.Ask(ref=issue, needs=needs, who=who, what=what, why=why, options=options, recommended=recommended,
                   if_no_answer=if_no_answer, word=said, on_issue=_ticket(issue, ledger) is not None)
    try:
        comment, failed = post(issue, ask.text(), who, ask)
    except NotImplementedError:
        comment, failed = None, "this board cannot post an ask"
    if failed is None:
        asks.opened(ask, raised, rule, comment, now, ledger, {"base": word["event"]})
        res.asked += 1
        records.decided(records.row_of(word, ledger, now), repo, "asked", kind, now, ledger, why=what, needs=needs)
    else:
        asks.turned_away(ask, raised, rule, failed.split(":", 1)[0], now, ledger, {"base": word["event"]})
        res.failed.append(f"{issue}: the ask about the deploy of {repo}: {failed}")


def _asked_before(issue: str, raised: str, word: dict, ledger: Ledger) -> str:
    """What an ask about the word's train opens with when a person answered the same ask on `issue` for an earlier
    word (raised as `_raise` raises it, its word's event and `raised`, `#<kind>:<repo>`, built and compared whole, never
    parsed): whose answer, when, and the train that ran since. Its question then differs from the one answered, so
    core.health `_asked_again` passes by a second ask a new word needs and still finds one asked again with no new word
    (STK-5112). '' when nobody answered one."""
    done = [r for r in ledger.rows(kind="ask") if r.refs[:1] == [f"board:{issue}"] and r.closed is not None
            and r.data.get("by") and r.data.get("base") and r.data["base"] != word["event"]
            and r.data.get("event") == f"{r.data['base']}{raised}"]
    if not done:
        return ""
    b = max(done, key=lambda r: (r.closed, r.id))
    said, ship = ship_summary.at_time(b.closed), EVERY if word.get("every") else "ship"
    if b.data.get("reply_base") == word["event"]:
        return (f"Asked again: {word['by']}'s `{ship}` at {said} answered the same ask, and the train it started ended "
                "the same way. ")
    return (f"Asked again: {b.data['by']} said `{b.outcome}` to the same ask at {said}. The train of {word['by']}'s "
            f"`{ship}` at {ship_summary.at_time(datetime.fromisoformat(word['at']))} ended the same way. ")


def _after(word: dict, repo: str, kind: str, rule: str, what: str, why: str, prior: str | None, policy: PolicySet,
           ledger: Ledger, now: datetime, post: Callable[[str, str, list], tuple], res: Result,
           cite: str | None = None, carried: Sequence[str] = (), tail: str = "Nothing rolls back on its own.",
           forward: str = "the deploy stays, and the fix ships with the next `ship`") -> None:
    """Ask the holders of `ship` what to do after a deploy that failed with its commit live: `rollback` or
    `rollforward`, the one ship.yml `deploy.recommend` names first and recommended (`rollback` without the row). A
    deploy that `carried` a plane whose row says `rollback: never` is offered no rollback, and the ask says why."""
    planes = (policy.ship or {}).get("planes") or {}
    never = [p for p in carried if (planes.get(p) or {}).get("rollback") == "never"]
    forth, hold = ("rollforward", forward), ("hold", "nothing more happens until someone says otherwise")
    if never:
        cite = policy.rule(f"ship.planes.{never[0]}.rollback")
        tail = f"A deploy that carried the {and_list(never)} plane{'' if len(never) == 1 else 's'} is never rolled back."
        options, recommended = [forth, hold], "rollforward"
    else:
        back = ("rollback", f"Mandately puts back {prior[:7]}, the deploy before it" if prior else
                "Mandately puts back the deploy before it")
        recommended = (policy.ship or {}).get("recommend", "rollback")
        options = [back, forth, hold] if recommended == "rollback" else [forth, back, hold]
    _raise(word, repo, kind, "ship", rule, what, " ".join(x for x in (why, tail, f"({cite})" if cite else "") if x),
           options, recommended, f"nothing is rolled back; {repo} stays as the deploy left it.", policy, ledger, now,
           post, res)


def _reply(word: dict, keys: list[str]) -> str:
    """The `ship` an ask about the word's train asks for again: `ship all` when the word was one (`EVERY`), so a train
    of many requests never asks for their keys typed out (STK-3326); else `ship` naming the train's requests."""
    return EVERY if word.get("every") else f"ship {' '.join(keys)}"


def _again(word: dict, repo: str, kind: str, rule: str, what: str, why: str, keys: list[str], policy: PolicySet,
           ledger: Ledger, now: datetime, post: Callable[[str, str, list], tuple], res: Result) -> None:
    """Ask the holders of `ship` about a deploy that ended with no real conclusion, or whose commit is not live: start
    it again, or hold."""
    reply = _reply(word, keys)
    _raise(word, repo, kind, "ship", rule, what, why,
           [(reply, f"Mandately starts the deploy of {repo} again"),
            ("hold", "nothing more is deployed until someone says otherwise")],
           reply, f"nothing more is deployed to {repo}; the merged changes wait.", policy, ledger, now, post, res)


# --- the deploy that comes back ---------------------------------------------------------------------------------------
def _link(forge, policy: PolicySet, ledger: Ledger, now: datetime, post: Callable[[str, str, list], tuple],
          res: Result) -> None:
    """Give each deploy Mandately started the `ship` row that came back for it, at the commit it was started at, record
    what it carried, and judge it: a real conclusion, then the smoke checks. A deploy that has not come back by
    ship.yml's `deploy.within_min` stops its train there, once."""
    marks = sorted(((n, json.loads(raw)) for n, raw in ledger.marks(DEPLOY).items()), key=lambda m: m[1]["dispatched"])
    within = (policy.ship or {}).get("within_min")
    for name, d in marks:
        began = datetime.fromisoformat(d["dispatched"]) - SLACK
        env = str(d.get("environment") or "").lower()
        row = min((r for r in ledger.rows(kind="ship") if r.data.get("repo") == d["repo"] and r.data.get("sha") in
                   (d["sha"], d.get("head")) and r.opened >= began and "shipped" not in r.data
                   and (not env or str(r.data.get("environment") or "").lower() == env)),
                  key=lambda r: (r.opened, r.id), default=None)
        if row is None:                         # not back yet
            if _unreturned(name, d, forge, policy, ledger, now, post, res):
                continue
            if within and not d.get("late") and now >= began + SLACK + timedelta(minutes=within):
                d["late"] = now.isoformat()
                ledger.set_mark(name, json.dumps(d))
                _late(d, within, policy, ledger, now, post, res)
            continue
        row.data["shipped"] = {k: d[k] for k in ("requests", "changes", "word", "sha", "workflow", "dispatched")}
        if d.get("cut"):
            row.data["shipped"]["cut"] = d["cut"]
        if d.get("inputs"):
            row.data["shipped"]["inputs"] = d["inputs"]
        ledger.put(row)
        w, ran = d["word"], str(row.data.get("sha") or "")
        where = f" (run from {d.get('branch') or 'the default branch'} at {ran[:7]})" if ran and ran != d["sha"] else ""
        ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                                 event=f"{w['event']}#deploy:{d['repo']}", verdict="record", rule="shipper.recorded",
                                 reason=f"Carried {_count(len(d['requests']), 'request')} and "
                                        f"{_count(len(d['changes']), 'change')} for {w['by']}'s `ship` on "
                                        f"{w['issue']} at {w['at']}: {row.state} at {d['sha'][:7]}{where}."))
        ledger.set_mark(name, None)
        res.recorded += 1
        _judge(d, row, forge, policy, ledger, now, post, res)


def _same_run(ledger: Ledger, now: datetime, forge=None) -> None:
    """A deployment that the run of a deploy Mandately linked created beside it (`run`, the GitHub Actions run its
    status names: one run can create several deployments of one deploy) is that deploy: it carries what the linked one
    carried (`shipped`: the commit it built, its cut, requests and changes, with `with` naming the linked row), kept
    once with one transition, so every reading of what a deploy shipped (`_lasts`, `_covers`, `built`, `_range`,
    `_describe`, core.metrics `carried`) reads it alike. A deployment of no such run keeps the forge's reading. On 15
    November 2026 cd-prod's run created three deployments in production at main's head, and the newest, unlinked, was
    read as the last deploy, at that head: the two changes merged after its pin read as shipped though it built the
    pin. A deployment the connection read before it kept `run` (those three among them) is asked about once, through
    the forge's `deployment_run` capability, only where it is at the head a linked deploy ran from past what it built, in
    the same repository and environment (the linked one too): its answer is kept on the row (`run`, "" for none), and a
    forge without it, or a read that fails, leaves the row for the next pass."""
    every = [r for r in ledger.rows(kind="ship") if r.data.get("repo") and r.data.get("via") != "train"]
    ask = offers(forge, "deployment_run")
    heads = ran_past(every)
    for r in every if ask and heads else []:
        found = DEPLOYMENT.match(r.id)
        if "run" in r.data or found is None or \
                (str(r.data["repo"]), str(r.data.get("environment") or "").lower(), r.data.get("sha")) not in heads:
            continue
        try:
            run = forge.deployment_run(str(r.data["repo"]), found["id"])
        except Exception:  # noqa: BLE001 - a failed read leaves the row as it is: asked again on the next pass
            continue
        r.data["run"] = str(run or "")
        ledger.put(r)
    rows = [r for r in every if r.data.get("run")]
    linked: dict[tuple[str, str], Row] = {}
    for r in sorted(rows, key=lambda r: (r.opened, r.id)):
        if (r.data.get("shipped") or {}).get("sha") and not r.data["shipped"].get("with"):
            linked.setdefault((str(r.data["repo"]), str(r.data["run"])), r)
    for r in rows:
        first = linked.get((str(r.data["repo"]), str(r.data["run"])))
        if first is None or r.id == first.id or r.data.get("shipped"):
            continue
        r.data["shipped"] = {**first.data["shipped"], "with": first.id}
        ledger.put(r)
        ledger.record(Transition(r.id, now, r.state, BOT.id, BOT.type, from_state=r.state, event=f"{first.id}#same_run",
                                 verdict="record", rule="shipper.same_run",
                                 reason=f"Created by the run of {first.id.removeprefix('git:')}, so it is that deploy: "
                                        f"it carried what that one carried, built at {str(built(first))[:7]}."))


def ran_past(rows: list[Row]) -> set[tuple]:
    """(repository, environment, head) where a deploy Mandately linked ran from a head past what it built."""
    return {(str(r.data.get("repo")), str(r.data.get("environment") or "").lower(), r.data.get("sha")) for r in rows
            if (r.data.get("shipped") or {}).get("sha") and not r.data["shipped"].get("with") and r.data.get("sha")
            and r.data.get("sha") != built(r)}


def unlinked(r: Row, heads: set[tuple]) -> bool:
    """Is deployment `r` at a head a linked deploy ran from past what it built (`ran_past`), with no `shipped` of its
    own and a run the forge did not answer as none (`run` ""): one its run created beside it, not linked yet? It ships
    nothing until `_same_run` links it. STK-6023 was given out at 19:47 on 22 December, in the 39 seconds between the
    forge's deployment of train STK-6200's run at main's head 1b87d2f9 (STK-6169's prod switch) and its link to the
    deploy pinned at 4dfcde2: core.waits read the switch as live, and lifted the `after` that waited for it."""
    return not r.data.get("shipped") and r.data.get("run") != "" and \
        (str(r.data.get("repo")), str(r.data.get("environment") or "").lower(), r.data.get("sha")) in heads


def _unreturned(name: str, d: dict, forge, policy: PolicySet, ledger: Ledger, now: datetime,
                post: Callable[[str, str, list], tuple], res: Result) -> bool:
    """A deploy that has not come back, whose run ended: with ship.yml `deploy.steps` the run is read each pass, and
    one that ended (every job of it) with no deploy back by the pass after is judged by its rows at once, where
    `deploy.within_min` would only say it is late: a job before the deploy failed, so the deploy job never ran. The
    train fails there and the holders of `ship` are asked, for a `ship` again when the rows say the commit is not
    live. The deploy's mark stays, as `late`: a run started again by hand that deploys after all is still linked."""
    rows = _step_rows(policy, d["repo"], d.get("workflow"), bool(d.get("nothing")))
    train = ledger.get(d.get("train") or "")
    if not rows or d.get("late") or train is None or not offers(forge, "run_jobs"):
        return False
    word, repo, sha = {**d["word"], "train": train.id}, d.get("unit") or d["repo"], d["sha"][:7]
    seen = _seen(forge, d["repo"], d.get("workflow"), d["dispatched"], repo, res, d.get("run"), d["sha"])
    if seen is None:
        return False
    if seen.get("id") is not None and d.get("run") != seen["id"]:
        d["run"] = seen["id"]                   # its own run from the first read on
        ledger.set_mark(name, json.dumps(d))
        key = (train.data.get("issues") or {}).get(repo)
        if key and seen.get("url") and (_ticket(key, ledger) or {}).get("word") == train.data["word"]["event"]:
            _say(key, f"The deploy of {repo} at {sha} runs: {seen['url']}", ledger, f"{train.id}#{repo}#run")
    if not seen.get("done"):
        return False
    if not d.get("ended"):                      # ended: a deploy of it comes back on the next pass, if it made one
        d["ended"] = now.isoformat()
        ledger.set_mark(name, json.dumps(d))
        return False
    v = _verdict(rows, seen["jobs"])
    if datetime.fromisoformat(d["ended"]) >= now or v["means"] in ("passed", "owed"):
        return False                            # nothing says it failed: `deploy.within_min` decides
    d["late"] = now.isoformat()
    ledger.set_mark(name, json.dumps(d))
    where = f" ({seen['url']})" if seen.get("url") else ""
    red, cite = "; ".join([*v["broke"], *v["red"]]), policy.rule("ship.deploy.steps")
    spot = {"repo": d["repo"]} if repo != d["repo"] else {}
    _set(word, repo, FAILED, "shipper.steps", f"The run of {repo} at {sha} ended without a deploy: {red}{where}.", now,
         ledger, **spot, **({"run": seen["url"]} if seen.get("url") else {}))
    _checked(word, repo, [{"check": "deploy: conclusion", "result": "failed", "detail": "its run ended without a "
                           "deploy"}, *v["checks"]], ledger)
    what = f"The run of {repo} at {sha} ended without a deploy."
    if v["means"] == "not live":
        _again(word, repo, "failed", cite, what, f"{red}{where}. {sha} is not live, so nothing needs rolling back. "
               f"({cite})", _keys(d["requests"]), policy, ledger, now, post, res)
    else:
        _after(word, repo, "failed", cite, what, f"{red}{where}.", None, policy, ledger, now, post, res, cite=cite,
               carried=d.get("planes") or ())
    return True


def _late(d: dict, within: float, policy: PolicySet, ledger: Ledger, now: datetime,
          post: Callable[[str, str, list], tuple], res: Result) -> None:
    """The deploy of a train has not come back in time: the train stops there, and the holders of `ship` are asked."""
    train = ledger.get(d.get("train") or "")
    if train is None:
        return
    word, repo = {**d["word"], "train": train.id}, d.get("unit") or d["repo"]
    why = (f"Mandately started it at {d['sha'][:7]} for {word['by']}'s `ship`. A deploy job that was skipped or "
           "cancelled never comes back.")
    what = f"The deploy of {repo} has not come back after {_minutes(within)}."
    rule = policy.rule("ship.deploy.within_min")
    _set(word, repo, STOPPED, "shipper.late", what, now, ledger)
    _checked(word, repo, [{"check": "deploy: conclusion", "result": "failed", "detail": f"not back after "
                           f"{_minutes(within)}"}], ledger)
    _again(word, repo, "late", rule, what, f"{why} ({rule})", _keys(d["requests"]), policy, ledger, now, post, res)


def _judge(d: dict, row: Row, forge, policy: PolicySet, ledger: Ledger, now: datetime,
           post: Callable[[str, str, list], tuple], res: Result) -> None:
    """Settle the train's repository by the deploy that came back: a conclusion that is no real one stops it, a failure
    fails it, and a success runs the smoke checks and waits for what concludes later (`_checks`): the workflow checks,
    the run's steps (ship.yml `deploy.steps`) and a smoke check's further tries. A failure whose run shows the commit
    is not live (a row with `miss: not live`) asks for a `ship` again, never for a rollback. A deploy that rolls nothing
    on purpose (`nothing`, ship.yml `deploy.nothing`) reads only the rows and smoke checks that are for it
    (`read_rows`).
    Each check is kept on the train's place."""
    train = ledger.get(d.get("train") or "")
    if train is None:
        return                                  # a deploy started before trains: recorded as it came
    word, repo, state = {**d["word"], "train": train.id}, d.get("unit") or d["repo"], str(row.data.get("state") or "")
    spot = {"deploy": row.id, **({"repo": d["repo"]} if repo != d["repo"] else {})}
    ship, sha, carried = policy.ship or {}, d["sha"][:7], d.get("planes") or ()
    nothing = bool(d.get("nothing"))
    real = ship.get("conclusions") or CONCLUSIONS
    rule = policy.rule("ship.deploy.conclusions") if policy.ship else "shipper.conclusions"
    _checked(word, repo, [{"check": "deploy: conclusion", "result": "passed" if state == "success" else "failed",
                           "detail": state or "none"}], ledger)
    if state not in real:
        text = f"The deploy of {repo} came back {state or 'with no state'}, which is no real conclusion."
        _set(word, repo, STOPPED, "shipper.conclusion", text, now, ledger, **spot)
        _again(word, repo, "conclusion", rule, text, "It was skipped or cancelled, or it stopped before its end. "
               f"A real conclusion is {and_list(list(real), 'or')}. ({rule})", _keys(d["requests"]), policy, ledger, now, post,
               res)
        return
    prior = before(row, ledger)
    rows = _step_rows(policy, d["repo"], d.get("workflow"), nothing)
    if state != "success":
        seen = _seen(forge, d["repo"], d.get("workflow"), d["dispatched"], repo, res, sha=d["sha"]) if rows else None
        v = _verdict(rows, seen["jobs"], ended_only=True) if seen else None
        red = "; ".join([*v["broke"], *v["red"]]) if v else ""
        red += f" ({seen['url']})" if red and seen.get("url") else ""
        if v:
            _checked(word, repo, v["checks"], ledger)
        if v and v["means"] == "not live":      # never rolled, or the workflow rolled it back: nothing to roll back
            cite = policy.rule("ship.deploy.steps")
            _set(word, repo, FAILED, "shipper.conclusion", f"The deploy of {repo} at {sha} failed: {red}.", now, ledger,
                 **spot)
            _again(word, repo, "failed", cite, f"The deploy of {repo} at {sha} failed, and that commit is not live.",
                   f"The git connection reports it as `{state}`: {red}. Nothing needs rolling back. ({cite})",
                   _keys(d["requests"]), policy, ledger, now, post, res)
            return
        text = f"The deploy of {repo} at {sha} failed."
        _set(word, repo, FAILED, "shipper.conclusion", text, now, ledger, **spot)
        _after(word, repo, "failed", "shipper.conclusion", text, f"The git connection reports it as `{state}`"
               + (f": {red}." if red else "."), prior, policy, ledger, now, post, res, carried=carried)
        return
    checks = read_rows(ship.get("smoke") or [], d["repo"], d.get("workflow"), nothing)
    flows = [c for c in checks if "workflow" in c]
    red, again, passed = [], [], 0
    for c in (c for c in checks if "url" in c):
        ok, detail, line = _smoke(c, d["sha"])
        if ok:
            passed += 1
        elif c.get("tries", 1) > 1:             # tried again on later passes (`_checks`), one try a pass
            again.append({**c, "tried": 1, "at": now.isoformat(), "red": line, "detail": detail})
            continue
        else:
            red.append(line)
        _checked(word, repo, [{"check": f"smoke: {c['url']}", "result": "passed" if ok else "failed",
                               "detail": detail}], ledger)
    if red:
        text = f"The smoke check of {repo} at {sha} failed: {'; '.join(red)}."
        _set(word, repo, FAILED, "shipper.smoke", text, now, ledger, **spot)
        rule = policy.rule("ship.smoke")
        _after(word, repo, "smoke", rule, f"The smoke check of {repo} failed after its deploy.", f"{'; '.join(red)}.",
               prior, policy, ledger, now, post, res, cite=rule, carried=carried)
        return
    said = f", and {_count(passed, 'smoke check')} passed" if passed else ""
    if flows or rows or again:                  # these conclude on later steps (_checks)
        waits = ([f"{and_list(sorted({c['workflow'] for c in flows}))} concludes success"] if flows else []) \
            + (["its run has ended as ship.yml asks"] if rows else []) \
            + (["each smoke check has answered"] if again else [])
        _set(word, repo, RIDING, "shipper.checking", f"{_succeeded(repo, sha, nothing, policy)}{said}; it has shipped "
             f"once {and_list(waits)}.", now, ledger, **spot)
        ledger.set_mark(f"{LIVE}{repo}:{word['event']}", json.dumps({
            "unit": repo, "repo": d["repo"], "sha": d["sha"], "deploy": row.id, "word": d["word"], "train": train.id,
            "smoke": passed, "begun": now.isoformat(), "planes": list(carried), "requests": _keys(d["requests"]),
            "flows": [{"repo": d["repo"], "workflow": c["workflow"], "state": "to start"}
                      for c in flows],
            **({"steps": {"workflow": d.get("workflow"), "since": d["dispatched"]}} if rows else {}),
            **({"urls": again} if again else {}), **({"nothing": True} if nothing else {})}))
        return
    _set(word, repo, SHIPPED, "shipper.shipped", f"{_succeeded(repo, sha, nothing, policy)}{said}.", now, ledger,
         **spot)


# --- a smoke check, and what a deploy's run shows (ship.yml `smoke`, `deploy.steps`) ------------------------------
def _smoke(c: dict, sha: str) -> tuple[bool, str, str]:
    """One try of the URL smoke check `c` after a deploy of `sha`: (did it pass, what it answered, why it is red). It
    passes when the URL answers its `status` and, with `json`, the answer is a JSON object that holds each value
    (`{sha}` there is the deployed commit)."""
    got = fetch(c["url"], timeout=c["timeout"]) if "timeout" in c else fetch(c["url"])
    status, body = got if isinstance(got, tuple) else (got, "")
    if status != c["status"]:
        return False, str(status), f"{c['url']} answered {status}, not {c['status']}"
    held = []
    if c.get("json"):
        try:
            doc = json.loads(body)
        except ValueError:
            doc = None
        if not isinstance(doc, dict):
            return False, "no JSON object", f"{c['url']} answered no JSON object"
        for key, want in c["json"].items():
            want = want.replace("{sha}", sha)
            if str(doc.get(key)) != want:
                return False, f"{key} {doc.get(key)}", f"{c['url']} answered {key} `{doc.get(key)}`, not `{want}`"
            held.append(f"{key} {want}")
    return True, ", ".join([str(status), *held]), ""


def _step_rows(policy: PolicySet, repo: str, workflow: str | None, nothing: bool = False) -> list[dict]:
    """The rows of ship.yml `deploy.steps` for a deploy of `repo` by its deploy workflow `workflow` (`read_rows`):
    `nothing` for a deploy that rolls nothing."""
    return read_rows((policy.ship or {}).get("steps") or [], repo, workflow, nothing)


# A ship.yml row's `when` read by the one evaluator, core.selection `decide` (AGENTS.md rule 8, STK-3627): the facts
# of one deploy (core.policy `_ship_when`). NOT_COMPARED for a fact not known yet: a row it could make hold is read.
# A control plane had no row for this: its steps were code (tools/shipper.py), which a team's rows cite.
_SKIP = {"when": [], "then": False, "why": "the row's facts do not all hold"}


def _deploy_facts(rows: Sequence[dict], repo, workflow, nothing):
    """The facts the rows' `when` name, for a deploy of `repo` by its deploy workflow `workflow` (None: it names none)
    that rolls nothing (`nothing`, ship.yml `deploy.nothing`) or not; any of the three NOT_COMPARED when not known."""
    from mandately.core import selection
    unknown = selection.NOT_COMPARED

    def fact(name: str):
        if name in SHIP_FACTS:
            return unknown if nothing is unknown else bool(nothing) == (name == "nothing")
        for prefix, value in ((SHIP_REPO, repo), (SHIP_DEPLOY, workflow)):
            if name.startswith(prefix):
                return unknown if value is unknown else name[len(prefix):] == value
        raise KeyError(name)                    # the schema refused it when the rules loaded
    return selection.Facts({}, {n: fact(n) for n in {selection.term(t)[0] for r in rows for t in r["when"]}})


def read_rows(rows: Sequence[dict], repo, workflow, nothing) -> list[dict]:
    """The rows of a ship.yml list a deploy reads (`deploy.steps`, `smoke`, `preflight.runs`): each whose `when` holds
    for it, read by core.selection `decide`, and with a fact not known yet each it could make hold."""
    from mandately.core import selection
    facts = _deploy_facts(rows, repo, workflow, nothing)
    return [r for r in rows if selection.decide([{"when": r["when"], "then": True}, _SKIP], facts)[0] is not False]


def first_row(rows: Sequence[dict], repo: str, workflow: str | None) -> dict | None:
    """The first row of ship.yml `candidate` whose `when` holds for a deploy of `repo` by `workflow`, read by
    core.selection `decide` as a table, first match wins; None when none does."""
    from mandately.core import selection
    table = [*({"when": r["when"], "then": i} for i, r in enumerate(rows)), {**_SKIP, "then": None}]
    got = selection.decide(table, _deploy_facts(rows, repo, workflow, False))[0]
    return None if got is None else rows[got]


def _nothing(policy: PolicySet | None, repo: str, workflow: str | None, values) -> bool:
    """Does a deploy of `repo` by `workflow`, started with the input values `values` the forge sent, roll nothing on
    purpose: ship.yml `deploy.nothing` is for it, and its `input` had the value `is`? Never without the forge's values.
    The control plane sent such a range as `services=none` (its tools/shipper.py:2857-2858, :2866-2872, STK-1554) and
    judged its run apart (:2296-2310 alerts_verdict), with no live check (:1997 alerts_close)."""
    row = ((policy.ship if policy else None) or {}).get("nothing")
    if row is None or not isinstance(values, dict) or row["input"] not in values:
        return False
    return row["repo"] in (None, repo) and row["deploy"] in (None, workflow) and str(values[row["input"]]) == row["is"]


def _succeeded(repo: str, sha: str, nothing: bool, policy: PolicySet) -> str:
    """The opening of the train's line for a deploy that succeeded, saying so when it rolled nothing on purpose."""
    row = (policy.ship or {}).get("nothing")
    how = f", as its `{row['input']}` input said" if row else ""
    return f"The deploy of {repo} at {sha} succeeded" + (f" and rolled nothing{how}" if nothing else "")


def _seen(forge, repo: str, workflow: str | None, since: str, unit: str, res: Result, run: int | None = None,
          sha: str | None = None):
    """The deploy's run as the forge shows it (`Forge.run_jobs`), or None when it shows none or the read failed. Its
    own run by `run` once read; before, the first since the dispatch, at the commit `sha` where one is."""
    if not offers(forge, "run_jobs"):
        return None
    try:
        return forge.run_jobs(repo, workflow, datetime.fromisoformat(since) - SLACK,
                    **({"run": run} if run is not None else {"sha": sha} if sha else {}))
    except Exception as err:  # noqa: BLE001 - a failed read: the next pass reads again
        res.failed.append(f"{unit}: its deploy's run could not be read: {err}")
        return None


def _verdict(rows: list[dict], jobs: list[dict], ended_only: bool = False) -> dict:
    """What a run's `jobs` show against the `rows` of ship.yml `deploy.steps`, read in order. A job's first row that
    misses says what the miss means for that job (its `miss`), and the run means the worst of its jobs: `not live`,
    else `failed`, else `owed`, else `passed`. -> {means, red: the lines of the jobs that failed or are not live,
    owes: the owed jobs' lines, owed: their names, broke: a line for each red job no row missed on, checks: one
    {check, result, detail} for each job or step judged, passed: how many of those passed}. `ended_only`: judge only the jobs that have a conclusion (a failed deploy
    whose run goes on). A step the forge calls `failure` is one its job failed in."""
    by = {j["name"]: j for j in jobs}
    means: dict[str, str] = {}
    pairs: dict[tuple, dict] = {}
    lines: dict[str, list[str]] = {}
    for r in rows:
        j = by.get(r["job"])
        if ended_only and not (j and j.get("conclusion")):
            continue
        if r["step"] is None:
            got = (j.get("conclusion") or "absent") if j else "absent"
        else:
            st = next((x for x in (j or {}).get("steps") or [] if x["name"] == r["step"]), None)
            got = "absent" if st is None else st.get("conclusion") or "skipped"     # in the job, and never ran
        pair = pairs.setdefault((r["job"], r["step"]), {"got": got, "missed": False})
        if got in r["is"]:
            continue
        means.setdefault(r["job"], r["miss"])
        if not pair["missed"]:
            name = f"`{r['job']}`'s step `{r['step']}`" if r["step"] else f"`{r['job']}`"
            lines.setdefault(r["job"], []).append(
                f"{name} {'is absent' if got == 'absent' else f'concluded {got}'}, not {and_list(list(r['is']), 'or')}")
        pair["missed"] = True
    for job, m in means.items():                # a red job names the steps it failed in, before its rows' lines
        failed = [f"`{x['name']}`" for x in by.get(job, {}).get("steps") or [] if x.get("conclusion") == "failure"]
        if m != "owed" and failed:
            lines[job].insert(0, f"`{job}` failed in {and_list(failed)}")
    made = [{"check": f"run: {job} / {step}" if step else f"run: {job}",
             "result": means[job] if x["missed"] else "passed",
             "detail": "not in the run" if x["got"] == "absent" else x["got"]} for (job, step), x in pairs.items()]
    worst = next((m for m in ("not live", "failed", "owed") if m in means.values()), "passed")
    broke = []                                  # the run's red jobs no row missed on: said where the deploy failed
    for j in jobs:
        if j.get("conclusion") == "failure" and j["name"] not in means:
            failed = [f"`{x['name']}`" for x in j.get("steps") or [] if x.get("conclusion") == "failure"]
            broke.append(f"`{j['name']}` failed" + (f" in {and_list(failed)}" if failed else ""))
    return {"means": worst, "broke": broke, "red": [x for j, m in means.items() if m != "owed" for x in lines[j]],
            "owes": [x for j, m in means.items() if m == "owed" for x in lines[j]],
            "owed": [j for j, m in means.items() if m == "owed"], "checks": made,
            "passed": sum(1 for x in pairs.values() if not x["missed"])}


# --- what concludes after a deploy came back: workflow checks, the run's steps, a smoke check's tries ---------------
def _checks(forge, policy: PolicySet, ledger: Ledger, now: datetime, post: Callable[[str, str, list], tuple],
            res: Result) -> None:
    """Start each workflow check a deploy that succeeded waits for and read the ones started (STK-3033), read its
    run until it ended (ship.yml `deploy.steps`), and try each red smoke check again, one try a pass. The deploy is
    settled once each concluded, or `deploy.within_min` after it came back: shipped when every one passed, else
    failed, with the ask."""
    marks = sorted(((n, json.loads(raw)) for n, raw in ledger.marks(LIVE).items()), key=lambda m: m[1]["begun"])
    within = (policy.ship or {}).get("within_min")
    taken = {f["run"] for _, m in marks for f in m["flows"] if f.get("run") is not None}   # runs a check claimed
    for name, m in marks:
        for f in m["flows"]:
            try:
                _check_step(f, forge, name, m, now, ledger, res, taken)
            except (WritesOff, NotImplementedError):
                return                          # writes turned off: the checks wait
        _run_step(m, forge, name, ledger, res)
        _url_step(m, name, now, ledger)
        late = bool(within) and now >= datetime.fromisoformat(m["begun"]) + timedelta(minutes=within)
        waits = not all(f.get("ended") for f in m["flows"]) or ("steps" in m and not m["steps"].get("ended")) \
            or any(not u.get("ok") and u["tried"] < u.get("tries", 1) for u in m.get("urls") or [])
        if waits and not late:
            continue
        ledger.set_mark(name, None)
        _settle(m, within, forge, policy, ledger, now, post, res)


def _check_step(f: dict, forge, name: str, m: dict, now: datetime, ledger: Ledger, res: Result,
                taken: set) -> None:
    """One workflow check, one step on: started, or its run read. The first run read is its own (`run`), never one
    another check claimed (`taken`, which it joins). `ended` once its conclusion is known."""
    if f.get("ended"):
        return
    if f["state"] == "to start":
        if not offers(forge, "run_workflow"):
            f.update({"state": "not run: the git connection does not run a workflow", "ended": True})
            ledger.set_mark(name, json.dumps(m))
            return
        f.update({"state": "starting", "at": now.isoformat()})   # first: a crash after the call never starts it twice
        ledger.set_mark(name, json.dumps(m))
        try:
            forge.run_workflow(f["repo"], f["workflow"])
        except (WritesOff, NotImplementedError):
            f["state"] = "to start"
            ledger.set_mark(name, json.dumps(m))
            raise
        except (NotStarted, Refused, ValueError) as err:            # surely not started: tried again on the next pass
            f["state"] = "to start"
            ledger.set_mark(name, json.dumps(m))
            res.failed.append(f"{m['unit']}: the check {f['workflow']} did not start: {err}")
            return
        except Exception as err:  # noqa: BLE001 - no answer or a 5xx: it may have started, so its run is looked for
            res.failed.append(f"{m['unit']}: the check {f['workflow']} may have started: {err}")
        f["state"] = "started"
        ledger.set_mark(name, json.dumps(m))
        return
    if not offers(forge, "run_workflow"):                  # `starting` too: a pass stopped while it started it
        f.update({"state": "not read: the git connection does not read a workflow's run", "ended": True})
        ledger.set_mark(name, json.dumps(m))
        return
    mine = {"run": f["run"]} if f.get("run") is not None else {"skip": sorted(taken)}
    try:
        got = forge.workflow_run(f["repo"], f["workflow"], datetime.fromisoformat(f["at"]) - SLACK, **mine)
    except Exception as err:  # noqa: BLE001 - a failed read: the next pass reads again
        res.failed.append(f"{m['unit']}: the run of the check {f['workflow']} could not be read: {err}")
        return
    if got is not None and f.get("run") is None and got.get("id") is not None:
        f["run"] = got["id"]                    # claimed: no other check reads it
        taken.add(got["id"])
        ledger.set_mark(name, json.dumps(m))
    if got is None or got.get("state") == "running":
        return
    f.update({"state": str(got.get("state") or "unknown"), "url": got.get("url"), "ended": True})
    ledger.set_mark(name, json.dumps(m))


def _run_step(m: dict, forge, name: str, ledger: Ledger, res: Result) -> None:
    """The deploy's run, read once more: `ended` once the forge shows the run and every job of it ended, with its
    jobs; its own run (`run`) from the first read on. A forge that shows no run ends it at once, by name."""
    st = m.get("steps")
    if st is None or st.get("ended"):
        return
    if not offers(forge, "run_jobs"):
        st.update({"ended": True, "none": "the git connection does not show a deploy's run"})
        ledger.set_mark(name, json.dumps(m))
        return
    seen = _seen(forge, m["repo"], st.get("workflow"), st["since"], m["unit"], res, st.get("run"), m["sha"])
    if seen is None:
        return
    st.update({"run": seen.get("id"), "url": seen.get("url")})
    if seen.get("done"):
        st.update({"ended": True, "jobs": seen["jobs"], "attempt": seen.get("attempt", 1)})
    ledger.set_mark(name, json.dumps(m))


def _url_step(m: dict, name: str, now: datetime, ledger: Ledger) -> None:
    """Each smoke check still red, tried once more: one try a pass, up to its row's `tries`."""
    tried = False
    for u in m.get("urls") or []:
        if u.get("ok") or u["tried"] >= u.get("tries", 1) or datetime.fromisoformat(u["at"]) >= now:
            continue
        ok, detail, line = _smoke(u, m["sha"])
        u.update({"tried": u["tried"] + 1, "at": now.isoformat(), "ok": ok, "detail": detail, "red": line})
        tried = True
    if tried:
        ledger.set_mark(name, json.dumps(m))


def _settle(m: dict, within: float | None, forge, policy: PolicySet, ledger: Ledger, now: datetime,
            post: Callable[[str, str, list], tuple], res: Result) -> None:
    """What a deploy waited for concluded, or ran out of time: its place on the train ships or fails. A run whose rows
    say the commit is not live asks for a `ship` again; a red smoke check, a red workflow check or a run that failed
    with the commit live asks to roll forward or back; a run that only owes a job ships, and the job is run again
    (`_owed`)."""
    train, deploy = ledger.get(m["train"]), ledger.get(m["deploy"])
    if train is None or deploy is None:
        return
    word, repo, sha = {**m["word"], "train": train.id}, m["unit"], m["sha"][:7]
    spot = {"deploy": deploy.id, **({"repo": m["repo"]} if repo != m["repo"] else {})}
    prior, carried, made = before(deploy, ledger), m.get("planes") or (), []
    red = []
    for f in m["flows"]:
        if not f.get("ended"):
            red.append(f"{f['workflow']} did not conclude within {_minutes(within)}")
        elif f["state"] != "success":
            how = f["state"] if f["state"].startswith("not ") else f"concluded {f['state']}"
            red.append(f"{f['workflow']} {how}" + (f" ({f['url']})" if f.get("url") else ""))
        made.append({"check": f"check: {f['workflow']}", "result": "passed" if f.get("state") == "success" else "failed",
                     "detail": f["state"] if f.get("ended") else "not concluded"})
    smoke_red, smoke = [], m["smoke"] + len(m["flows"])
    for u in m.get("urls") or []:
        if u.get("ok"):
            smoke += 1
        else:
            smoke_red.append(f"{u['red']}, on each of {u['tried']} tries" if u["tried"] > 1 else u["red"])
        made.append({"check": f"smoke: {u['url']}", "result": "passed" if u.get("ok") else "failed",
                     "detail": u["detail"] + (f" (try {u['tried']})" if u["tried"] > 1 else "")})
    st, v, where = m.get("steps"), None, ""
    if st is not None:
        where = f" ({st['url']})" if st.get("url") else ""
        if st.get("none") or not st.get("ended"):
            v = {"means": "failed", "red": [st.get("none") or f"it had not ended after {_minutes(within)}"],
                 "owes": [], "owed": [], "broke": [], "checks": [], "passed": 0}
        else:
            v = _verdict(_step_rows(policy, m["repo"], st.get("workflow"), bool(m.get("nothing"))), st["jobs"])
        made += v["checks"]
        spot = {**spot, **({"run": st["url"]} if st.get("url") else {})}
    _checked(word, repo, made, ledger)
    if v and v["means"] != "passed" and v["red"]:
        cite, lines = policy.rule("ship.deploy.steps"), "; ".join(v["red"])
        _set(word, repo, FAILED, "shipper.steps", f"The run of {repo} at {sha} did not end as ship.yml asks: "
             f"{lines}{where}.", now, ledger, **spot)
        what = f"The run of {repo} did not end as your rules ask, after its deploy."
        if v["means"] == "not live":
            _again(word, repo, "steps", cite, what, f"{lines}{where}. {sha} is not live, so nothing needs rolling "
                   f"back. ({cite})", m.get("requests") or [], policy, ledger, now, post, res)
        else:
            _after(word, repo, "steps", cite, what, f"{lines}{where}. {sha} is live.", prior, policy, ledger, now, post,
                   res, cite=cite, carried=carried)
        return
    if smoke_red:
        rule = policy.rule("ship.smoke")
        _set(word, repo, FAILED, "shipper.smoke", f"The smoke check of {repo} at {sha} failed: {'; '.join(smoke_red)}.",
             now, ledger, **spot)
        _after(word, repo, "smoke", rule, f"The smoke check of {repo} failed after its deploy.",
               f"{'; '.join(smoke_red)}.", prior, policy, ledger, now, post, res, cite=rule, carried=carried)
        return
    if red:
        rule = policy.rule("ship.smoke")
        _set(word, repo, FAILED, "shipper.check", f"The check of {repo} at {sha} failed: {'; '.join(red)}.",
             now, ledger, **spot)
        _after(word, repo, "check", rule, f"The check of {repo} failed after its deploy.", f"{'; '.join(red)}.",
               prior, policy, ledger, now, post, res, cite=rule, carried=carried)
        return
    parts = ([_count(smoke, "smoke check")] if smoke else []) + \
        ([_count(v["passed"], "step check")] if v and v["passed"] else [])
    text = _succeeded(repo, sha, bool(m.get("nothing")), policy) + (f", and {and_list(parts)} passed" if parts else "") \
        + "."
    if v and v["owed"]:                         # the train ships; the owed jobs are run again (`_owed`)
        jobs, rules = and_list([f"`{j}`" for j in v["owed"]]), (policy.ship or {}).get("owed")
        again = bool(rules) and offers(forge, "rerun")
        text += f" Owed: {'; '.join(v['owes'])}{where}."
        if again:
            text += (f" Mandately runs {jobs} again every {_minutes(rules['every_min'])}, up to "
                     f"{rules['tries']} time{'' if rules['tries'] == 1 else 's'}.")
            ledger.set_mark(f"{OWED}{repo}:{word['event']}", json.dumps({
                "unit": repo, "repo": m["repo"], "sha": m["sha"], "deploy": deploy.id, "word": m["word"],
                "train": train.id, "planes": list(carried), "workflow": st.get("workflow"), "since": st["since"],
                "run": st.get("run"), "url": st.get("url"), "attempt": st.get("attempt", 1), "jobs": v["owed"],
                "tries": 0, "next": (now + timedelta(minutes=rules["every_min"])).isoformat(),
                **({"nothing": True} if m.get("nothing") else {})}))
        spot = {**spot, "owed": v["owed"]}
    _set(word, repo, SHIPPED, "shipper.shipped", text, now, ledger, **spot)


# --- an owed job, run again (ship.yml `deploy.owed`) ---------------------------------------------------------------
def _owed(forge, policy: PolicySet, ledger: Ledger, now: datetime, post: Callable[[str, str, list], tuple],
          res: Result) -> None:
    """Run each shipped deploy's owed jobs again, as ship.yml `deploy.owed` says: every `every_min`, up to `tries`
    times, a run again that has not ended after `within_min` counting as a try. Passed: one line on the train. Red
    for another reason, or still owed after the last try: one ask to the holders of `ship`. Never beside a run of the
    deploy workflow in flight, and not at all once a later deploy of another commit succeeded: its own run does the
    job."""
    rules = (policy.ship or {}).get("owed")
    marks = sorted(((n, json.loads(raw)) for n, raw in ledger.marks(OWED).items()), key=lambda x: x[1]["next"])
    for name, m in marks:
        train, deploy = ledger.get(m["train"]), ledger.get(m["deploy"])
        if rules is None or train is None or deploy is None or not offers(forge, "rerun"):
            ledger.set_mark(name, None)         # the row is gone, or nothing runs a job again
            continue
        word, unit, sha = {**m["word"], "train": train.id}, m["unit"], m["sha"][:7]
        jobs, where = and_list([f"`{j}`" for j in m["jobs"]]), f" ({m['url']})" if m.get("url") else ""
        cite = policy.rule("ship.deploy.owed")

        def ask(what: str, why: str) -> None:
            _said(train.id, unit, what, now, ledger)
            _after(word, unit, "owed", cite, what, why, before(deploy, ledger), policy, ledger, now, post, res,
                   cite=cite, carried=m.get("planes") or (), tail="",
                   forward="the deploy stays, and the next deploy runs the job again")
            ledger.set_mark(name, None)

        def tried(lines: str) -> None:
            """One more try ended still owed: the next one in `every_min`, or the ask after the last."""
            if m["tries"] >= rules["tries"]:
                ask(f"{jobs} of {unit} is still owed after {m['tries']} tr{'y' if m['tries'] == 1 else 'ies'}.",
                    f"{sha} is live; only this job lags. {lines}{where}.")
                return
            m["next"] = (now + timedelta(minutes=rules["every_min"])).isoformat()
            ledger.set_mark(name, json.dumps(m))

        if m.get("ran"):                        # a run again in flight: read it
            seen = _seen(forge, m["repo"], m.get("workflow"), m["since"], unit, res, m.get("run"))
            fresh = seen is not None and seen.get("attempt", 1) > m["attempt"] and seen.get("done")
            if not fresh and now < datetime.fromisoformat(m["ran"]) + timedelta(minutes=rules["within_min"]):
                continue
            del m["ran"]
            m["tries"] += 1
            if not fresh:
                tried(f"Its run again had not ended after {_minutes(rules['within_min'])}")
                continue
            m["attempt"] = seen["attempt"]
            v = _verdict([r for r in _step_rows(policy, m["repo"], m.get("workflow"), bool(m.get("nothing")))
                          if r["job"] in m["jobs"]], seen["jobs"])
            _checked(word, unit, [{**c, "detail": f"{c['detail']} (try {m['tries']})"} for c in v["checks"]], ledger)
            if v["means"] == "passed":
                _said(train.id, unit, f"The owed {jobs} of {unit} at {sha} passed when it ran again (try "
                      f"{m['tries']}).", now, ledger, clear=True)
                ledger.set_mark(name, None)
            elif v["red"]:
                ask(f"{jobs} of {unit} failed when it ran again.",
                    f"{sha} is live; only this job failed. {'; '.join(v['red'])}{where}.")
            else:
                tried("; ".join(v["owes"]))
            continue
        if now < datetime.fromisoformat(m["next"]):
            continue
        lasts = _lasts(m["repo"], ledger, forge)
        last = lasts.get(m.get("workflow")) if m.get("workflow") in lasts else lasts.get(None)
        if last is not None and built(last) != m["sha"] and last.opened > deploy.opened:
            _said(train.id, unit, f"The owed {jobs} of {unit} at {sha} is not run again: a later deploy of "
                  f"{m['repo']} succeeded, and its own run does the job.", now, ledger, clear=True)
            ledger.set_mark(name, None)
            continue
        try:
            if offers(forge, "in_flight") and forge.in_flight(m["repo"], m.get("workflow")):
                continue                        # never beside a deploy in flight
        except Exception as err:  # noqa: BLE001 - a failed read costs no try: the next pass reads again
            res.failed.append(f"{unit}: the runs in flight could not be read for its owed {jobs}: {err}")
            continue
        m["ran"] = now.isoformat()              # first: a crash after the call never runs it twice
        ledger.set_mark(name, json.dumps(m))
        try:
            forge.rerun(m["repo"], m["run"], list(m["jobs"]))
        except (WritesOff, NotImplementedError):
            del m["ran"]
            ledger.set_mark(name, json.dumps(m))
            return                              # writes turned off: the owed jobs wait
        except (NotStarted, Refused, ValueError) as err:    # surely not started: a try, and the next one in its time
            res.failed.append(f"{unit}: its owed {jobs} did not run again: {err}")
            del m["ran"]
            m["tries"] += 1
            tried(f"The job did not run again: {err}")
        except Exception as err:  # noqa: BLE001 - no answer or a 5xx: it may have started, so its run is read
            res.failed.append(f"{unit}: its owed {jobs} may have run again: {err}")


def _said(train: str, unit: str, text: str, now: datetime, ledger: Ledger, clear: bool = False) -> None:
    """One line about an owed job on its train, shipped already: a transition that moves no state. `clear`: the
    place owes nothing any more."""
    row = ledger.get(train)
    if row is None:
        return
    if clear:
        (row.data["repos"].get(unit) or {}).pop("owed", None)
        ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"{row.data['word']['event']}#train:{unit}:shipper.owed:{now.isoformat()}",
                             verdict="record", rule="shipper.owed", reason=text, data={"place": unit}))


def before(deploy: Row, ledger: Ledger) -> str | None:
    """The commit a rollback of `deploy` puts back: the one the deploy before it built (`built`), that deploy found by
    the forge's `previous_sha` (in the same environment first), else the last success the ledger holds for its
    repository before it. A pinned deploy before it came back at main's head at its dispatch, past what it built, so
    that head (the forge's `previous_sha`) is never the commit put back while the ledger holds the deploy."""
    wins = [r for r in ledger.rows(kind="ship") if r.data.get("repo") == deploy.data.get("repo")
            and r.data.get("state") == "success" and r.opened < deploy.opened and r.id != deploy.id]
    prev = deploy.data.get("previous_sha")
    if prev:
        env = deploy.data.get("environment")
        same = max((r for r in wins if r.data.get("sha") == prev), default=None,
                   key=lambda r: (r.data.get("environment") == env, r.opened))
        return str(built(same)) if same is not None else str(prev)
    last = max(wins, key=lambda r: r.opened, default=None)
    return str(built(last)) if last is not None and built(last) else None


def fetch(url: str, timeout: float = SMOKE_TIMEOUT) -> tuple[int | str, str]:
    """One smoke check: GET `url`, and the HTTP status it answered (or why there was none) with the answer's text,
    which a check's `json` reads."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "mandately-smoke"}),
                                    timeout=timeout) as r:
            return int(r.status), r.read(SMOKE_BYTES).decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        return int(err.code), ""
    except Exception as err:  # noqa: BLE001 - no answer is a red smoke check, named
        return f"no answer ({type(err).__name__})", ""


# --- roll forward or back ---------------------------------------------------------------------------------------------
def _back(name: str, b: dict, board, forge, policy: PolicySet, ledger: Ledger, now: datetime, res: Result) -> None:
    """Work through a `rollback` or `rollforward`: on the newest train for its issue that deployed something."""
    issue, verb = b["issue"], "roll back" if b["word"] == "rollback" else "roll forward"
    train = _train_for(b, ledger)
    if train is None:
        text = f"Nothing to {verb} for {issue}: no deploy Mandately started for it has come back."
        if _comment(board, issue, text, f"{issue}: the reply to {b['by']}'s `{b['word']}`", res):
            ledger.set_mark(name, None)
        return
    _close_asks(train, b, ledger)
    spots = train.data["repos"]
    repos = sorted(r for r, s in spots.items() if s.get("deploy") and s.get("state") == FAILED) or \
        sorted(r for r, s in spots.items() if s.get("deploy"))
    said = {"by": b["by"], "at": b["at"], "event": b["event"], "issue": issue}
    if b["word"] == "rollforward":
        text = (f"Rolling forward on {and_list(repos)}: nothing is rolled back, and the fix ships with the next "
                "`ship`.")
        if not _comment(board, issue, text, f"{issue}: the reply to {b['by']}'s `rollforward`", res):
            return
        train = ledger.get(train.id)
        train.data["rollforward"] = said
        ledger.put(train)
        ledger.record(Transition(train.id, now, train.state, BOT.id, BOT.type, event=f"{b['event']}#rollforward",
                                 verdict="record", rule="shipper.rollforward",
                                 reason=f"{b['by']} said `rollforward` on {issue}: the deploy of {and_list(repos)} "
                                        "stays."))
        ledger.set_mark(name, None)
        return
    done = b["repos"]
    roll = offers(forge, "rollback")
    named = (policy.ship or {}).get("planes") or {}
    for repo in repos:
        if repo in done and done[repo] != "rolling":
            continue
        to = before(ledger.get(spots[repo]["deploy"]), ledger) if ledger.get(spots[repo]["deploy"]) else None
        where = spots[repo].get("repo") or repo  # the repository itself, when its place on the train is one workflow
        never = [x for x in spots[repo].get("planes") or [] if (named.get(x) or {}).get("rollback") == "never"]
        if never and done.get(repo) != "rolling":   # ship.yml `rollback: never`: not rolled back, whoever says so
            text = (f"{repo} is not rolled back: its deploy carried the {and_list(never)} "
                    f"plane{'' if len(never) == 1 else 's'}, which your rules never roll back. Say `rollforward`: the "
                    "fix ships with the next `ship`.")
            if not _comment(board, issue, text, f"{issue}: the reply to {b['by']}'s `rollback`", res):
                continue
            done[repo] = "never"
            _rolled(train.id, repo, said, None, "never", text, now, ledger)
            continue
        if done.get(repo) == "rolling":         # a pass stopped, or got no clear answer, while it started it
            done[repo] = "unknown"
            _rolled(train.id, repo, said, to, "unknown", f"The rollback of {repo} may not have started: Mandately "
                    "stopped, or got no clear answer, while it was starting it.", now, ledger)
        elif to is None:
            text = f"{repo} has no earlier deploy on the ledger to roll back to. Roll it back by hand."
            if not _comment(board, issue, text, f"{issue}: the reply to {b['by']}'s `rollback`", res):
                continue
            done[repo] = "none"
            _rolled(train.id, repo, said, None, "none", text, now, ledger)
        elif not roll:
            text = f"Roll {repo} back to {to[:7]} by hand: the git connection does not roll back."
            if not _comment(board, issue, text, f"{issue}: the reply to {b['by']}'s `rollback`", res):
                continue
            done[repo] = "by hand"
            _rolled(train.id, repo, said, to, "by hand", text, now, ledger)
        else:
            done[repo] = "rolling"              # first: a crash after the call never starts it twice
            _save_back(name, b, ledger)
            try:
                got = forge.rollback(where, to) or {}
            except (WritesOff, NotImplementedError):
                del done[repo]
                _save_back(name, b, ledger)
                raise
            except (NotStarted, Refused, ValueError) as err:     # before any write, or turned away: tried again
                del done[repo]
                _save_back(name, b, ledger)
                res.failed.append(f"{repo}: the rollback for {b['by']}'s `rollback` on {issue}: {err}")
                continue
            except Exception as err:  # noqa: BLE001 - no answer or a 5xx: it may have started, so never again
                res.failed.append(f"{repo}: the rollback for {b['by']}'s `rollback` on {issue} may have started: "
                                  f"{err}")
                continue
            done[repo] = "started"
            _rolled(train.id, repo, said, to, "started", f"Started the rollback of {repo} to {to[:7]} "
                    f"({got.get('workflow')}) for {b['by']}'s `rollback`.", now, ledger)
        _save_back(name, b, ledger)
    if all(r in done and done[r] != "rolling" for r in repos):
        ledger.set_mark(name, None)


STARTED = ("dispatching", "dispatched", "unknown")     # a deploy's states in a word once it was started, or may have


def _repin(name: str, rp: dict, board, forge, policy: PolicySet, ledger: Ledger, now: datetime,
           post: Callable[[str, str, list], tuple], res: Result) -> None:
    """Work through a `repin` (ship.yml `pin`): in each pinned word said on its issue before it, each repository none
    of whose deploys started gets main as it is now as its pin. The word is used up there (a `ship` said before the
    re-pin does not carry over), its open asks about the old pin close as moved, the release candidate is asked for at
    the new pin, as the departure asks for it, and the `ship` is asked again: "again, re-pinned (<who> at <HH:MM>
    UTC): it ships <sha> now", that ask keeping the new pin for the word that answers it (`_asked_pins`). With a
    `candidate` row, that ask waits for the new pin's pass, as the departure's does (`ASKING`, `_waiting_asks`). A
    departure that waits for its pass on the issue gets main as it is now as its pins, and its ask follows the pass
    there, for the trains it has not asked about yet (`asked`: those keep their commit and their ask). A repository with a started deploy is not re-pinned, with one note. The control plane's `repin` (its
    tools/shipper.py:601-657: :639 the refusal once a train dispatched, :652-654 the ask again); its Conductor's
    metadata way has none here. With the train tables, a `repin` said on a train's own issue is for the word and the
    departure that train is of, and their train issues list the new commit from then on (`_repinned`)."""
    issue, by, said = rp["issue"], rp["by"], datetime.fromisoformat(rp["at"])
    notes: list[str] = []
    on = _repin_issues(rp, ledger)
    mine, waits = _pinned_on(on, said, ledger)
    posted = _posted_on(on, rp, ledger)
    if not mine and not waits and not posted:
        notes.append(f"Nothing to re-pin on {issue}: no pinned `ship` waits there.")
    for wname, word in mine:
        for repo in sorted(word["pin"]):
            places = _places(word, ledger)
            units = [u for u, spot in places.items() if spot.get("repo") == repo] or [repo]
            started = [u for u in units if word["repos"].get(u) in STARTED]
            old, new = word["pin"][repo], newest(repo, ledger)
            if started:
                notes.append(f"Not re-pinned: {started[0]} has started; a fix rides the next train.")
                continue
            if new == old:
                notes.append(f"Not re-pinned: {repo} is pinned at {old[:7]}, main as it is now.")
                continue
            for u in units:                     # the word is used up there
                word["repos"][u] = "repinned"
                for kept in ("candidates", "flying", "preflights", "after"):
                    (word.get(kept) or {}).pop(u, None)
                _unask(u, board, ledger, now, res)
                records.fact(records.row_of(word, ledger, now), u, "repin", _train_issue(word, ledger, u), now, ledger,
                             key=rp["event"], by=by)        # whose word re-pinned it (core.trains `ended`)
                _set(word, u, STOPPED, "shipper.repin", f"Re-pinned to {new[:7]} by {by}: a new `ship` ships it.", now,
                     ledger, **({"repo": repo} if u != repo else {}))
            word["repos"][repo] = "repinned"
            _save(wname, word, ledger)
            trains = _issues_of(word, ledger)
            _repinned(trains, repo, new, ledger)
            for row in [r for i in dict.fromkeys([word["issue"], *trains.values()]) for r in asks.waiting(i, ledger)]:
                if row.data.get("base") == word["event"] or \
                        (row.data.get("pin") or {}).get(repo) == old:
                    asks.moot(row, f"Re-pinned to {new[:7]}: this ask was about {old[:7]}.", now,
                              f"{rp['event']}#moved", ledger)
            carried = unshipped(repo, ledger, forge, new)
            rec = {"kind": "repin", "issue": word["issue"], **({"on": word["on"]} if word.get("on") else {}),
                   "event": f"{rp['event']}#repin:{repo}", "at": now.isoformat(), "by": by, "said": rp["at"],
                   "repin": rp["event"], "repo": repo, "pins": {repo: new}, **({"issues": trains} if trains else {})}
            needed = _needed(rec, forge, policy, ledger) if _pinned(policy) else []
            parts, running = _read(needed, ledger)
            if parts:                           # the ask follows the new pin's pass
                for unit, want, _ in needed:
                    if unit in running:
                        _mark(want, ledger, rec["event"], keep=True)
                rec.update(units=running, why=_why(parts))
                _asking(ASKING + rec["event"], rec, now, ledger)
                _on_issue(_train_issue(rec, ledger), f"{rec['event']}#waits", "shipper.waiting", rec["why"], now,
                          ledger)
                continue
            for unit, flow in _flows(forge, repo, carried, ledger):   # the check at the new pin, as at a departure
                got = candidate(repo, unit, flow, new, carried, _train_issue(word, ledger, unit), forge, policy,
                                ledger)
                if got is not None and minter.verdict_for(got[0], ledger) is None:
                    _mark(got[0], ledger)
            row, why = _ask_again(word, rp, repo, new, carried, policy, ledger, now, post, res)
            if row is not None and why is None:
                res.asked += 1
            elif why is not None:
                res.failed.append(f"{word['issue']}: the ask again after the re-pin: {why}")
    for pname, rec in waits:
        moved = {repo: newest(repo, ledger) for repo in rec["pins"] if newest(repo, ledger) != rec["pins"][repo]}
        if not moved:
            notes.append(f"Not re-pinned: the departure's commit is main as it is now "
                         f"({and_list([sha[:7] for _, sha in sorted(rec['pins'].items())])}).")
            continue
        rec["pins"].update(moved)
        rec.pop("why", None)
        rec["told"], rec["repinned"] = [], {"by": by, "at": rp["at"]}
        for repo, sha in moved.items():                     # a train asked about alone already keeps its commit
            _repinned(_issues_of(rec, ledger), repo, sha, ledger)
        needed = _needed(rec, forge, policy, ledger)
        for unit, want, _ in needed:
            if minter.verdict_for(want, ledger) is None and unit not in rec.get("asked", ()):
                _mark(want, ledger, rec["event"], keep=True)
        _ask_times(rec, [want for _, want, _ in needed], now, moved)    # a check's stall counts from its ask
        _asking(pname, rec, now, ledger)
        row = records.row_of(rec, ledger, now)
        for unit, _, _ in needed:               # each place re-pinned, by whose word (core.trains)
            records.fact(row, unit, "repin", _train_issue(rec, ledger, unit), now, ledger, key=rp["event"], by=by)
            records.decided(row, unit, "re-pinned", "", now, ledger, by=by)
        text = (f"Re-pinned the departure's commit to {and_list([sha[:7] for _, sha in sorted(moved.items())])} by "
                f"{by}: its ask for a `ship` follows the release candidate's pass there.")
        _on_issue(rec["issue"], f"{rp['event']}#repinned", "shipper.repin", text, now, ledger)
        notes.append(text)
    for ask in posted:
        notes.append(_repin_asked(ask, rp, forge, policy, ledger, now))
    for text in notes:
        _comment(board, issue, text, f"{issue}: the reply to {by}'s `repin`", res)
    ledger.set_mark(name, None)


def _pinned_on(issues: list[str], said: datetime, ledger: Ledger) -> tuple[list[tuple[str, dict]],
                                                                         list[tuple[str, dict]]]:
    """(the pinned words, the departures waiting for their pass) said by `said` on one of `issues` or on a train of
    theirs (`_issues_of`), oldest first: what a `repin` said for those issues works through."""
    keys = set(issues)
    words = sorted(((n, json.loads(raw)) for n, raw in ledger.marks(WORD).items()), key=lambda w: w[1]["at"])
    mine = [(n, w) for n, w in words if (w["issue"] in keys or keys & set(_issues_of(w, ledger).values()))
            and w.get("pin") and datetime.fromisoformat(w["at"]) <= said]
    waits = [(n, p) for n, p in _pending_marks(ledger) if p["kind"] == "departure"
             and (p["issue"] in keys or keys & set(_issues_of(p, ledger).values()))
             and datetime.fromisoformat(p["at"]) <= said]
    return mine, waits


def _posted_on(issues: list[str], rp: dict, ledger: Ledger) -> list[Row]:
    """The departure's asks for a `ship` of pinned trains, posted, on one of `issues` or a train of theirs, that a
    `repin` said at `rp` re-pins: open, or answered by that word, oldest first; never one of a departure that still
    waits for its pass (`ASKING`), whose `repin` moves the trains not asked about yet (`_repin`)."""
    keys, said = set(issues), datetime.fromisoformat(rp["at"])
    waits = {rec["event"] for _, rec in _pending_marks(ledger)}  # a train asked about alone keeps its commit and its ask
    return sorted((r for r in ledger.rows(kind="ask") if r.data.get("departure") and r.data.get("pin")
                   and r.opened <= said and r.state != "unposted" and asks.raised_by(r) not in waits
                   and (r.closed is None or rp["event"] in (r.data.get("reply"), r.data.get("reply_base")))
                   and keys & ({x.removeprefix("board:") for x in r.refs} | set((r.data.get("issues") or {}).values()))),
                  key=lambda r: (r.opened, r.id))


def _repin_asked(ask: Row, rp: dict, forge, policy: PolicySet, ledger: Ledger, now: datetime) -> str:
    """A `repin` of a departure's posted ask (`_posted_on`): the ask closes as moved, and its trains wait again as a
    departure that waits for its release candidates' pass, at main as it is now (`ASKING`, `_waiting_asks`), on
    their own issues, which list the new commit: its next pass asks for a `ship` there once they passed, or ends the
    trains with nothing left. Returns the reply's line. Before STK-5251 a `repin` re-pinned only a word or a departure
    that still waited for its pass, and on a posted ask said "Nothing to re-pin"."""
    pins = dict(ask.data["pin"])
    moved = {repo: newest(repo, ledger) for repo in pins if newest(repo, ledger) != pins[repo]}
    if not moved:
        return (f"Not re-pinned: the train's commit is main as it is now "
                f"({and_list([sha[:7] for _, sha in sorted(pins.items())])}).")
    pins.update(moved)
    new = and_list([sha[:7] for _, sha in sorted(moved.items())])
    if ask.closed is None:
        asks.moot(ask, f"Re-pinned to {new} by {rp['by']}: this ask was about "
                       f"{and_list([sha[:7] for _, sha in sorted(ask.data['pin'].items())])}.", now,
                  f"{rp['event']}#moved", ledger)
    trains = {u: k for u, k in (ask.data.get("issues") or {}).items()
              if not ask.data.get("units") or u in ask.data["units"]}
    rec = {"kind": "departure", "issue": control.at_issue(ledger) or ask.refs[0].removeprefix("board:"),
           "event": f"{DEPARTURE}{now.isoformat()}", "at": now.isoformat(), "pins": pins, "named": list(ask.data.get("named")
                                                                                             or []),
           "repinned": {"by": rp["by"], "at": rp["at"]}, **({"issues": trains} if trains else {})}
    for repo, sha in moved.items():
        _repinned(trains, repo, sha, ledger)
    for key in trains.values():                 # the trains are this record's now, so its end ends them
        t = _ticket(key, ledger)
        if t is not None and not t.get("closed"):
            t["departure"] = rec["event"]
            _keep(t, ledger)
    needed = _needed(rec, forge, policy, ledger)
    for _, want, _ in needed:
        if minter.verdict_for(want, ledger) is None:
            _mark(want, ledger, rec["event"], keep=True)
    _ask_times(rec, [want for _, want, _ in needed], now, moved)
    _asking(ASKING + rec["event"], rec, now, ledger)
    row = records.row_of(rec, ledger, now)
    for unit, _, _ in needed:
        records.fact(row, unit, "repin", _train_issue(rec, ledger, unit), now, ledger, key=rp["event"], by=rp["by"])
        records.decided(row, unit, "re-pinned", "", now, ledger, by=rp["by"])
    text = f"Re-pinned the train's commit to {new} by {rp['by']}: its ask for a `ship` follows the release " + \
        "candidate's pass there." if needed else f"Re-pinned the train's commit to {new} by {rp['by']}: its ask " \
        "for a `ship` follows on the next pass."
    _on_issue(rec["issue"], f"{rp['event']}#repinned", "shipper.repin", text, now, ledger)
    return text


def _reread(forge, policy: PolicySet, ledger: Ledger, now: datetime, post: Callable[[str, str, list], tuple],
            res: Result) -> None:
    """Each open departure ask for a `ship` of pinned trains, read again against main once a pass (STK-5251). A train
    left with nothing that waits for a `ship` at its pins, once a revert took its change out (`_owing`), or one asked
    for a `repin` (`_train_ask`), ends: the ask closes as moved, and its train issues end `nothing_left` with one line
    saying why (`_end_tickets`); what only rides along (a class that ships alone) keeps no train. An ask whose reply is
    `ship all` for trains whose `ship` cannot deploy their pin as their lists say any more (`_stuck`: main reverted a
    change in it, or its deploy's inputs could not be read) closes, and the `repin` is asked in its place."""
    for row in [r for r in ledger.rows(kind="ask", open_only=True) if r.closed is None and r.data.get("departure")
                and isinstance(r.data.get("pin"), dict) and r.data["pin"] and r.data.get("issues")
                and not r.data.get("timeout") and not r.data.get("asked_by")]:
        pins, units, base = row.data["pin"], row.data.get("units"), asks.raised_by(row)
        trains = {u: k for u, k in row.data["issues"].items() if not units or u in units}
        due = [r for r in _unit_due(pins, units, forge, policy, ledger) if r["waits"]] if units else \
            waiting(policy, ledger, forge, pins)
        undone = [(c, by) for repo, pin in sorted(pins.items()) for rid, by in sorted(_owing(repo, ledger, forge,
                                                                                             pin)[1].items())
                  if (c := ledger.get(rid)) is not None and c.data.get("reverted_by")]
        if not due and (undone or row.data.get("recommended") == "repin"):
            why = (f"{and_list([_head(c) for c, _ in undone])} left the train, reverted by "
                   f"{and_list(sorted({by for _, by in undone}))} before either shipped, and nothing else in it waits "
                   "for a `ship`." if undone else "Nothing waits for a `ship` at its commit any more.")
            asks.moot(row, why, now, f"{row.data['event']}#reread", ledger)
            _end_tickets({"issues": trains, "event": base, "kind": "departure"}, why, ledger)
            continue
        if not due or row.data.get("recommended") != EVERY:
            continue
        found = [t for t in (_ticket(k, ledger) for k in trains.values()) if t is not None and not t.get("closed")]
        if not any(_stuck(t, policy, ledger, forge) for t in found):
            continue
        asks.moot(row, "Its `ship all` cannot deploy what its trains' lists say any more: a `repin` is asked in its "
                       "place.", now, f"{row.data['event']}#reread", ledger)
        got, why = _train_ask(trains, due, pins, f"{row.data['event']}#repin", policy, ledger, now, post,
                              {"base": base, **({"units": list(units)} if units else {})}, forge)
        if got is not None:
            res.asked += 1
        if why is not None:
            res.failed.append(f"{row.refs[0].removeprefix('board:')}: the ask for a `repin`: {why}")


def _repin_issues(rp: dict, ledger: Ledger) -> list[str]:
    """The issues a `repin` is for: those it names (`repin STK-12`); else the issue it was said on, an ask issue's work
    (`_work_issue`), where a pinned `ship` or a departure waits there or on its train; else, said in reply to an ask
    that offered `repin` (any ask: an agent's, the shipper's own), the issue it is about: the one its `repin` reply
    names (`repin STK-3935`, STK-3959), else the keys its question names (`what`, a text read: an agent's ask holds no
    other record of the train it is about), each only where such a `ship` or departure waits. STK-4004: the Conductor's
    ask on STK-3947 offered `repin` for the app train STK-3995, the owner said it on the ask's issue, and nothing was
    re-pinned, as on STK-3959 two days before (STK-4116). With none of these, the issue it was said on."""
    if rp.get("issues"):
        return list(rp["issues"])
    issue, said = rp["issue"], datetime.fromisoformat(rp["at"])
    if any(_pinned_on([issue], said, ledger)):
        return [issue]
    for ask in ledger.rows(kind="ask"):
        if rp["event"] not in (ask.data.get("reply"), ask.data.get("reply_base")):
            continue
        offered = [cmd for o in asks.offered(ask) if (cmd := commands.parse(o)) and cmd.word == "repin"]
        named = [k for cmd in offered for k in cmd.targets] or \
            [k.upper() for k in re.findall(rf"\b{commands.KEY}\b", str(ask.data.get("what") or ""), re.I)]
        found = [k for k in dict.fromkeys(named) if k != issue and any(_pinned_on([k], said, ledger))]
        if offered and found:
            return found
    return [issue]


def _ask_again(word: dict, rp: dict, repo: str, pin: str, carried: list[Row], policy: PolicySet, ledger: Ledger,
               now: datetime, post: Callable[[str, str, list], tuple], res: Result) -> tuple[Row | None, str | None]:
    """The `ship` asked again after a re-pin, on the word's issue (or its train's own, the train tables), keeping the
    new pin on its row: (its row, why it was not posted), as `asks.post` returns them."""
    issue = _ticket_issue(word, ledger, repo) or word["issue"]
    requests = _requests(carried, policy, ledger)
    keys, rule = [r["key"] for r in requests], policy.rule("ship.pin")
    who = [p for p in asks.holders(policy, "ship") if not policy.is_agent(p)]
    at = datetime.fromisoformat(rp["at"]).astimezone(timezone.utc)
    options = [(EVERY, f"Mandately deploys {repo} at {pin[:7]} once it is checked, with the merged work in it"),
               ("hold", "nothing is deployed until someone says otherwise")]
    if issue == control.at_issue(ledger):
        options = options[:1]                   # there `hold` stops agents getting new work (core.control)
    train = _ticket(issue, ledger)              # a train's own issue: its list above names what it deploys
    ask = asks.Ask(ref=issue, needs="ship", who=who, on_issue=train is not None,
                   what=f"again, re-pinned ({rp['by']} at {at:%H:%M} UTC): it ships {pin[:7]} now"
                        + (f", the {train['kind']} train ({_body([r['key'] for r in requests])})." if train else "."),
                   why=f"{rp['by']} said `repin`, so main as it is now is the pin of {repo}: "
                       f"{_count(len(carried), 'change')} merged and not deployed"
                       + (", as the list above says" if train else f", from {and_list(keys)}" if keys else "")
                       + f". A `ship` said before the re-pin does not carry over. ({rule})",
                   options=options, recommended=EVERY,
                   if_no_answer=f"nothing is deployed to {repo}; the merged changes wait.",
                   details=ship_summary.text(said := _summary(requests, policy, ledger, now)))
    raised = Event("board", "issue.comment", now, issue, BOT, {}, id=f"{rp['event']}#repin:{repo}")
    return asks.post(ask, raised, rule, now, post, ledger, {"pin": {repo: pin}, "named": keys, "base": rp["event"],
                                                            "summary": said})


def _train_for(b: dict, ledger: Ledger) -> Row | None:
    """The newest train a `rollback` or `rollforward` is for, among those that deployed something: one that rode on a
    word said on its issue or carries it, or one that carries a request it names."""
    named = set(b.get("requests") or [])
    trains = [r for r in ledger.rows(kind="ship") if r.data.get("via") == "train"
              and any(s.get("deploy") for s in (r.data.get("repos") or {}).values())
              and (named & set(r.data["metadata"]["train_members"]) if named else
                   r.data["word"]["issue"] == b["issue"] or b["issue"] in r.data["metadata"]["train_members"]
                   or b["issue"] in (r.data.get("issues") or {}).values())]
    return max(trains, key=lambda r: (r.opened, r.id), default=None)


def _close_asks(train: Row, b: dict, ledger: Ledger) -> None:
    """Close the train's open asks on the issue the word was said on: the word answers them."""
    by = next((t for t in ledger.transitions(f"board:{b['issue']}") if t.event == b["event"]
               and t.rule.startswith("command.")), None)
    if by is None:
        return
    for issue in dict.fromkeys([train.data["word"]["issue"], *(train.data.get("issues") or {}).values()]):
        for row in asks.waiting(issue, ledger):
            if row.data.get("base") == train.data["word"]["event"] and row.state == "open":
                asks.answered(row, by, ledger)


def _rolled(rid: str, repo: str, said: dict, to: str | None, state: str, reason: str, now: datetime,
            ledger: Ledger) -> None:
    """Record a rollback on the train: who said it, the commit it puts back and what became of it."""
    train = ledger.get(rid)
    train.data.setdefault("rollback", {})[repo] = {**said, "to": to, "state": state}
    ledger.put(train)
    ledger.record(Transition(rid, now, train.state, BOT.id, BOT.type, event=f"{said['event']}#rollback:{repo}:{state}",
                             verdict="record", rule="shipper.rollback", reason=reason))


def _save_back(name: str, b: dict, ledger: Ledger) -> None:
    ledger.set_mark(name, json.dumps(b))


def _noting(issue: str, ledger: Ledger) -> bool:
    """Is `issue` a train's own issue, where the stop the caller records next is posted as its note (`_noted`), so the
    caller posts no comment of its own?"""
    return _ticket(issue, ledger) is not None


def _comment(board, issue: str, text: str, what: str, res: Result) -> bool:
    """Post `text` on the issue, mentioning nobody: True once posted. Raises WritesOff when the board's writes are
    off."""
    try:
        board.comment(issue, text)
    except NotImplementedError:
        raise
    except Exception as err:  # noqa: BLE001 - a comment the board refused is tried again on the next pass
        res.failed.append(f"{what}: {err}")
        return False
    return True


def _note(word: dict, repo: str, rule: str, reason: str, now: datetime, ledger: Ledger) -> None:
    """Record what became of a word on its issue's row, Mandately's own bookkeeping."""
    row = ledger.get(f"board:{word['issue']}")
    if row is None:
        return
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"{word['event']}#ship:{repo}:{rule}", verdict="record", rule=rule, reason=reason))


def _save(name: str, word: dict, ledger: Ledger) -> None:
    ledger.set_mark(name, json.dumps(word))


def _merged_at(r: Row) -> datetime:
    """When the change `r` merged: its merge's own time (core.engine `merged_at`), else when its row closed, else last
    moved. A revert reopens the row and moves it, so a change reverted before STK-5251 reads as merged at its revert."""
    return datetime.fromisoformat(r.data["merged_at"]) if r.data.get("merged_at") else r.closed or r.updated


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"

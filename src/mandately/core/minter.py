# SPDX-License-Identifier: BUSL-1.1
"""The Minter, as code: a test box for each change whose issue asks for a check, the check run there, one verdict on
the issue, and the box deleted after.

An issue asks in its metadata: `verify`, a shell command run in the repository's folder on the box, and `shots`, the
pages to frame (core.boxes `parse_shots`), either or both. `fixture`, a shell command that makes the rows the check
needs, runs before `verify` and the shots, as one step with `verify` (`Want.command`; the control plane's
tools/boxminter.py:208 with_fixture). `recheck`, any value, runs the same commits again when it
changes; `verify_timeout` gives `verify` more than its 1,500 seconds, up to 3,600. A check is a list of named parts
(`Part`, `parts_of`): the issue's own `fixture` and `verify`, named by its key, then the own part of each issue its
`verify_with` names (keys separated by commas, followed on through theirs), one after another. A part runs once: parts
with the same name, or the same `fixture` and `verify`, run as one, the first of them, which names the rest too
(`Part.also`, STK-4590: on 2026-12-02 STK-4393's check ran one script four times, the whole `verify` of three
issues). Each part's `verify_timeout` adds to one limit for the whole check, up to MAX_CANDIDATE_TIMEOUT (`summed`): no
part has a limit of its own. An issue that relies on another's check names it so, never pastes its command (STK-4124: on
2026-11-23 a release candidate ran STK-3064's tests three times, nested in two other issues' pasted `verify`). A change
that touches a path a row of connections.yml `cloud.parts` names runs the own part of each issue the row names too,
after the rest, each once, never followed through that issue's `verify_with`, whether its issue asks a check or not
(core.policy `box_parts`, STK-4783: STK-4729's change added a caller of a recorded component, named five checks and no
replay, and only the release candidate's replay found the miss); the paths are read less main's echoes (`net`), as the
merge check reads them, so both name the same parts. A part `verify_with` names is left out at a head when no change
of its issue touched a file the change touches (`apart`, STK-5021), those no box check reads aside, and the verdict
names it and says why; the merge check reads the same paths, so it waits for no such part. A change that touches only
paths connections.yml `cloud.unboxed` names (core.policy `boxless`) adds no part by its paths or `verify_with`, but its
issue's own `verify`, `fixture` or `shots` still runs, and the merge check waits for it (STK-6196). A check whose
command a pot's `box_checks` row in prices.yml prices starts neither its box nor its run past the pot's month or task
cap, and says why once a month on its issue (`_refused`); each run that starts is one `spend` row against the pot (core.spend `box_pot`,
`box_run`). A pass (`run_once`, which core.watch runs once the cloud connection is given) checks each open change whose
issue asks, once per (head commit, `verify`, `shots`, `recheck`): that key is kept on the ledger as the event of the
verdict's transition, so a second pass, a restart or a re-read posts nothing new. Only a change whose title or branch
names the issue counts: anyone can name one in a description.

Each pass is short, because the watch runs it every minute: nothing waits for a box. For each such change, one pass
asks the cloud for the change's box, which boots on its own (the cloud's `create` returns at once). A later pass reads
the head commit's files (the forge's `tree`), generates the box template from its compose file (core.boxes), puts the
files and the check's script on the box, and starts that script there in a session of its own (`job_script`). It takes
the last check's services down with their volumes, so each check starts clean, then runs `docker compose up --wait`,
`verify` and the shots, each step writing its exit code and the last of its output to a file. A later pass reads those
files and posts the verdict; until then the change is `running`. A restart reads the check from the box's row and
carries on: one box and one verdict for each check.
`verify` runs with `$CHECK_OUT` set to a folder whose files go on the verdict (at most MAX_FILES text files of
MAX_FILE_BYTES each: first the files the output names by their path, in the order it first names them, then the
folder's top before its subfolders, then by path, STK-3042 B34), and the `shots` run in a headless browser, in a
container of the pinned image SHOTS_IMAGE on the box (at most MAX_FRAMES frames). A PNG `verify` writes to
`$CHECK_OUT` is a frame too, after the shots' frames and within the same MAX_FRAMES of MAX_FRAME_BYTES each (the
control plane's tools/boxminter.py:2579 OUT_FRAME, STK-859; STK-4232: STK-4179's 31 own-PDF pages were left out). The
names are read from the whole output of `verify` and its parts, as the box keeps each line that names a `$CHECK_OUT`
path (`verify.said`), not only from its last OUT_BYTES, so a first part's record is not lost behind a later part's
output (STK-4232). A check of several parts prints a line before each part (`_marked`), and when it fails, the files the
failing part names go before those a passing part named (`named`, STK-5025). $CHECK_OUT is listed first, and only the
files the verdict carries are read from the box, as the control plane's tools/boxminter.py:2593 `out_plan` did: a file
over its limit or past the count is named on the verdict and never read (STK-4281). A route that fails, or a page wider
than the screen at any width, is a FAIL. The verdict is one comment on the issue; its first line is `Verified on box:
pass (exit 0) for <repo>@<sha12> at <time>` or `... FAIL (exit N) ...`, N being `verify`'s exit, or 1 when only the
shots failed. Then come the output's last lines, redacted (evidence.redact), and the files: attached when the board can
(`comment_files`), else named. A release
candidate's FAIL also keeps its check and its output's last lines on its box row (`failed_lines`), which core.shipper's
wake quotes. A verdict the
board did not take is posted again on a later pass, with its files read from the box again while it holds them, else
saying they were not attached.

A pass carries over a clean update of its change (`cloud.carry`, on unless the team turns it off; STK-3339): when
the change's own files against its merge base, as the forge lists them at each head (`own_of`), are the same at the new
head as at the head the check ran at, and its `verify`, `shots` and `recheck` are the same, the check counts there too.
A check still running when the head moves that way goes on, and its pass is the new head's verdict; a pass already
recorded is recorded again for the new head, with no box. Each verdict says "Carried over from <sha12>". A FAIL never
carries: it stays the verdict of the commit it ran at, and the new head is checked. So a change brought up to date
with its base is not checked again for that alone (STK-2845, STK-2999: 4 and 2 checks that would have passed were
dropped). A file whose content at the head equals its base branch's tip is an echo of main, never one of the
change's own (`net`, as the merge check reads it, STK-3403): a head that only adds such files, as a board runtime's
commit of main's newer files onto a builder's branch does, is a clean update too (STK-4049: three such commits on
STK-4028 dropped two checks and would have dropped a third). A file a classes.yml `built` row names is left out of
the change's own files too (`own_of`): a merge of main that only rebuilt them is a clean update (STK-4594: each merge
of main into a change to a committed app's sources rebuilt it, and its pass was asked again), and so is a file no box
check reads (connections.yml `cloud.unboxed`), unless the change holds no other. With `cloud.merged`, a pass also
carries to a head whose merge onto its base is the very tree the check ran on (`_same_tree`), whatever the forge lists:
main and the change had touched one file, the check ran on the two merged, and the update then made that same merge.
(Of one team's 95 checks run again after a pass, 2026-12-13 to 12-27, 44 had changed only in files no box check reads
and 13 more merged to the tree that had passed: 29 hours of boxes, and 3 FAILs.) A carried pass ran the same change on
an older base; CI still runs at the new head, and its check proves the built files match their
sources. The control plane's rule (tools/boxminter.py at ec376dc5: `own_paths` 3956, `changed_paths` 3893,
`carry_over` 3976) carried a paid pass when the paths that differ between the heads and that are the change's own at
either were all docs; here none may differ, and every check carries.

A setup failure gives no verdict, and never a FAIL: a refused template, a box that did not boot within BOOT_LIMIT,
services that never became healthy, a check that ran past its limit, a lost box, a head that moved during the
check in any other way (the new head is checked instead), or an error in Mandately itself during that change's check,
which is also a line in the pass's `errors`: the pass goes on to the next change, and nothing one change holds stops another's. It gets one line on the issue the first time, a transition on the box's row
each time, and a retry on a later pass: at most SETUP_TRIES for one key, the next one at least RETRY_AFTER after the
last. The last try that fails gets one more line: no verdict will come for that commit, and a push or a new `recheck`
value runs it again.

Each box is a `box` row: `refs` the change and the issue; `data` the provider's id, the template's hash, when it was
made and last used, until when it may run (`until`) and its cost tag (`cost`), both also labels on the box in the cloud
(base.UNTIL, base.COST), so the row is the same whichever cloud made it, the check running on it (`job`: its key,
commit and token, and until when it may run) and the keys it checked. Each state change and each verdict is a
transition on it, and the verdict is also a transition on the change's row (rule `minter.verdict`), for the gate to
read (`verdict_of`): a change whose issue asks for a check merges only on a pass at its head, for the `verify`, `shots`
and `recheck` it asks for now, and never on the pass of a record run (a prices.yml `box_checks` row with `record: true`
prices its command, core.gate `recorded`). A box is deleted through its cloud when its change merges or closes, after
`idle_hours` unused, or once past its `until`, `max_hours` after it started; at most `max_boxes` run at once, and a
change waits for a free one, on a planned row that says so, the longest wait first. A box the cloud lists with this ledger's label and no open
row is deleted too, with a row of its own for the record; one made for a planned row whose start was never recorded is
that row's box. A delete that fails is tried again each pass, and a box up past its time is a line in core.health. With
the cloud's or the board's writes off, nothing is created, run, posted or deleted.

A team whose services are already on its own machine image (the cloud connection's `image`) names `cloud.setup` in
place of a compose file (core.boxes `own`, STK-3042 B29). Then no compose file is read and nothing is built: the box
is asked for before any file is read, the commit's files are read once the box takes a script, and the check runs
`setup` in the commit's folder (with `$MANDATELY_FILES` naming it, and `$MANDATELY_PATHS` a file of the change's own
paths, `box_paths`) within `cloud.setup_timeout`, then `verify` in `cloud.folder`, else the commit's folder. A `setup` that fails or runs past its limit is a setup failure, its output's
last lines on the issue's line. With `cloud.merged`, the files are the change merged onto its base branch as that
branch is at the check (the git connection's `merged_tree`); a change that does not merge is a setup failure, a merge
the connection has not made yet (None) is read on a later pass, and the verdict names the base it was merged onto.
A change that does not merge because it conflicts with its base (the connection's Conflict, naming the files) is a
setup failure tried once at its head (`Conflicted`): another try cannot fix it. Its issue's line says so, and the
Integrator's recovery job opens for that head (core.integrator `recover`, the mark `recovery:<ref>`), so the agent of
a role that may build is woken on the issue with the files and the issue's consent, at once and once, and the
Integrator opens no second job there; core.health's `box_setup` leaves it out while that job stands (`recovering`).
The commit that resolves it is a new key, checked as any. A person's own change stays theirs: only the line. STK-5233:
the box checks of STK-5143's and STK-4677's changes failed 3 tries each, their merge checks waited on the box, so the
forge never refused a merge and the job never came; the doctor and the Conductor woke the Lander by hand both times.
The control plane stopped a box at such a conflict and never retried it (tools/boxminter.py:2291-2298, CONFLICT_EXPIRE
:1311), its land PR's conflict going to the Integrator through the gate's note (:1299-1300).

A person's own box (core.personal) is a `box` row too, marked `personal` in its data, and its machine carries
base.KEEP: the sweep never deletes either, and neither counts against `max_boxes`.

A person who holds the `box` right (people.yml), or the owner, keeps a change's box up with `box <hours>` on its issue
(STK-3042 B50): from the word, that many hours (1 to MAX_WORD_HOURS), idle or not and past `max_hours`. The word is one
`box.hours` transition on the issue's row (`track`, in the watch's pass; `<comment>#box:hours=24`, its data the
comment's id, `base`, and a standing word's `hours`), standing or refused:
from someone else, with no hours, or on an issue with no box up. The sweep reads the latest end the standing words give
(`held_until`): while it is to come, the idle rule passes the box by, and a box whose `until` is earlier gets it as its
`until`, once (`minter.extended` on its row), which `mand health` reads; a later, shorter word never shortens it. The
cloud's `mandately-until` label keeps the time the box was made with. The control plane's word (tools/boxminter.py
BOX_CMD and box_extension: "deleted at max_hours whatever happens unless his own `box <hours>` extends it", and its idle
rule skips a box it holds).

A failed check that is the box's, not the change's, runs again and gives no verdict (`cloud.reruns`, `_rerun`,
STK-3459): the rows are the team's, none by default. A person's `ready` on a change's issue holds its box for their
look, `done` or `ok` ends that, and a `ready` or a `box <hours>` on an issue whose box went down brings one back,
readied and not checked again (`claim_of`, `claim_hold`, `_look`; `cloud.hold_hours`, `cloud.grace_hours`,
`cloud.look`). A change waiting for a free box has its planned row, one `minter.waiting` transition and one line on its
issue (`_waits`). A change whose issue waits on what lifecycle.yml `waits.box` names (core.waits: by default an `after`
still open) gets no box until the wait is over, with one `minter.held` transition on the change's row and one line on
its issue for each wait (`_holds`); a box already up for it carries on. Each is the control plane's rule, cited where
it is read.

A FAIL keeps its output's last lines on the change's verdict (`failed_lines`), so its failed tests are read by
lifecycle.yml `main.test_line` (`failed_tests`). Once something shows the fix of its failed tests is on main
(core.integrator `fixed`: a merge that changed one of their files or failed one of them itself, main's red in them
closed, or another change that failed them passes since), the FAIL runs again once by itself (`again`): the head gets
a `recheck` of Mandately's own (the mark `boxagain:<ref>`, set only then, read by `wanted`, and gone with the change's
other marks once it merges or closes, core.integrator `_passed`), recorded on the change's row (`minter.again`) and
said on its issue. New: the control plane re-ran a failed check only on the same commits, for its own reasons
(tools/boxminter.py:1237 `rerun_owed`); STK-3920's check failed three times on the J4 flake (STK-4097) on 2026-11-23,
and each run after needed a person's `recheck`, the last after STK-4097's fix merged.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import secrets
import shlex
import tarfile
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import BinaryIO, Callable, Iterator, Mapping, Sequence

from mandately.adapters.base import (COST, KEEP, UNTIL, BoxLost, Cloud, Conflict, NotAllowed, NotReady, Ran, WritesOff,
                                     offers, stamp, until_of)
from mandately.core import asks, boxes, commands, control, spend
from mandately.core.events import NAMES_ISSUE, Event
from mandately.core.ledger import Ledger, Row, Transition, made_from
from mandately.core.lines import said_hours
from mandately.evidence import redact

BOT = asks.ASKER
VERIFY_TIMEOUT, MAX_VERIFY_TIMEOUT = 1500, 3600
MAX_CANDIDATE_TIMEOUT = 3 * MAX_VERIFY_TIMEOUT    # a check's parts, summed: a release candidate's (STK-4098) or a
#                                                   change's with `verify_with` (STK-4124)
MAX_FILES, MAX_FILE_BYTES = 8, 1_000_000
MAX_FRAMES, MAX_FRAME_BYTES = 20, 10_000_000     # a frame of the shots or a PNG of $CHECK_OUT
TAIL_LINES, TAIL_CHARS = 60, 6000
SETUP_TAIL_LINES = 20           # the last lines of a failed `docker compose up` or `setup` on the issue's line
SETUP_TRIES = 3
RETRY_AFTER = timedelta(minutes=10)
UP_SECONDS = boxes.WAIT_SECONDS + 1200      # building the images, then waiting for them to be healthy
SHOTS_SECONDS = 900
RUN_SECONDS = 60                # each script a pass runs on a box: it starts a step, never waits for one
BOOT_LIMIT = timedelta(minutes=15)          # a box that takes no script this long after it was asked for is deleted
JOB_BYTES, OUT_BYTES = 100_000, 60_000      # out/job is read whole; each step keeps the last OUT_BYTES of its output
SHOTS_IMAGE = ("mcr.microsoft.com/playwright/python:v1.64.1-noble"
               "@sha256:330d401ae23c905896a0c26c66c36fc971b621519e7b11b435a8328d7bf6e031")
PLAYWRIGHT = "1.64.1"           # the image's Playwright, installed in it when the image lacks the package
INSTALL = "boxes:install"       # the mark holding this ledger's label value, so two teams' boxes never mix
HOURS = "box.hours"             # a person's `box <hours>` on a change's issue: its box stays up that long (B50)
HOURS_RIGHT = "box"             # who may say it beside the owner, as `up` and `down` on a person's own box
MAX_WORD_HOURS = 999            # the control plane's bound (boxminter BOX_CMD: three digits)
LABEL = "mandately"
LISTED_AT_MOST = 3000           # GitHub lists at most this many files of a pull request: a longer list may be cut
SEEN = "seen"                   # on a change's row: its paths and listed files at a head, as the merge check read them
PLANNED, UP, DELETING, DELETED, LOST, DROPPED = "planned", "up", "deleting", "deleted", "lost", "dropped"
RUNNING = (UP, DELETING)        # a machine that costs money


@dataclass
class BoxResult:
    passed: int = 0             # verdicts posted that passed
    failed: int = 0             # and that failed
    setup: list[str] = field(default_factory=list)      # setup failures this pass: "<change>: <why>"
    created: int = 0
    started: int = 0            # checks started on a box this pass
    deleted: int = 0
    stopped: int = 0            # people's own boxes stopped this pass (core.personal)
    running: list[str] = field(default_factory=list)    # changes whose check still runs on its box
    carried: list[str] = field(default_factory=list)    # changes whose pass carried over a clean update (in `passed`)
    waiting: list[str] = field(default_factory=list)    # changes waiting for a free box
    held: list[str] = field(default_factory=list)       # changes whose issue waits (lifecycle.yml `waits.box`): no box
    unready: list[str] = field(default_factory=list)    # changes in a repository no box readies (`cloud.repos`): none
    again: list[str] = field(default_factory=list)      # changes whose failed check runs again (`cloud.reruns`)
    refused: list[str] = field(default_factory=list)    # changes whose paid check its pot refused (`_refused`)
    errors: list[str] = field(default_factory=list)     # reads, posts and deletes that failed, tried again


@dataclass(frozen=True)
class Part:
    """One named part of a box check: one issue's own `fixture` and `verify` as one command, within its own
    `verify_timeout`, named by the issue's key (a release candidate's row's own `verify` by ROW_PART). `also` names
    the issues whose part had the same command and runs as this one (`parts_of`)."""
    name: str
    command: str
    timeout: int
    also: tuple[str, ...] = field(default=(), compare=False)
    seeds: bool = field(default=False, compare=False)       # its issue has a `fixture`: rows another's `shots` may read

    @property
    def label(self) -> str:
        return _label(self.name, self.also)


def _label(name: str, also: tuple[str, ...]) -> str:
    """A part's name as a verdict says it: with the issues it also stands for, "WX-1 (also WX-2, WX-3)"."""
    return f"{name} (also {', '.join(also)})" if also else name


ROW_PART = "ship.yml"           # the name of a release candidate's row's own `verify`, the last part


def _with_fixture(fixture: str | None, verify: str | None) -> str | None:
    """An issue's `fixture` before its `verify`, either alone when the other is not set (the control plane's
    tools/boxminter.py:208 with_fixture)."""
    return f"( {fixture} ) && {verify}" if fixture and verify else fixture or verify


def _chain(commands: list[str | None]) -> str | None:
    """Commands run one after another, each in a subshell when there are several: one alone as it is."""
    got = [c for c in commands if c]
    return None if not got else got[0] if len(got) == 1 else " && ".join(f"( {c} )" for c in got)


PART = "Mandately runs part"            # the line a check of several parts prints before each (`_marked`)
PART_AT = re.compile(rf"^{PART} ([0-9]+) of [0-9]+: ", re.M)
PART_GREP = f"^{PART} [0-9]+ of [0-9]+: "


def _marked(want: Want) -> str | None:
    """What the box's `verify` step runs: the check's command (`Want.command`), with a PART line printed before each
    part when it has several ("Mandately runs part 2 of 7: WX-8"), so its verdict knows which part named which file
    (`named`, STK-5025). One part runs as it is."""
    own = _with_fixture(want.fixture, want.verify)
    runs = ([(_label(want.issue, want.also), own)] if own else []) + [(p.label, p.command) for p in want.parts
                                                                      if p.command]
    if len(runs) < 2:
        return want.command
    return " && ".join(f"echo {shlex.quote(f'{PART} {n} of {len(runs)}: {label}')} && ( {c} )"
                       for n, (label, c) in enumerate(runs, 1))


@dataclass(frozen=True)
class Want:
    """A change whose issue asks for a box check, at its head commit."""
    ref: str
    repo: str
    sha: str
    issue: str
    verify: str | None
    shots: str | None
    recheck: str
    timeout: int
    own: str | None = field(default=None, compare=False)    # own_of the change at this head
    fixture: str | None = None      # the issue's `fixture`: the rows its check needs, made before `verify` and `shots`
    candidate: bool = field(default=False, compare=False)   # a release candidate: a commit of the default branch
    parts: tuple[Part, ...] = ()    # the parts run after the issue's own `fixture` and `verify`, each once (parts
    #                                 with the same name or command run as one): the issues its `verify_with` names,
    #                                 or a release candidate's list
    also: tuple[str, ...] = field(default=(), compare=False)    # the issues whose part runs as the issue's own
    ruled: tuple[str, ...] = field(default=(), compare=False)   # the issues connections.yml `cloud.parts` names for
    #                                                             the change's paths (core.policy `box_parts`)
    left: tuple[str, ...] = field(default=(), compare=False)    # the issues `verify_with` names whose part is left
    #                                                             out at this head: their changes share no file (`apart`)

    @property
    def key(self) -> str:
        """One check: the commit and what the issue asks. A `fixture` is part of it only where one is set, and the
        parts run after `verify` are read with it as one chain, so a check with none keeps the key it had, and a
        release candidate the key its chain of the same commands had (STK-4124)."""
        run = _chain([self.verify, *(p.command for p in self.parts)]) if self.parts else self.verify
        parts = [self.sha, run, self.shots, self.recheck, *([self.fixture] if self.fixture else [])]
        return hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:16]

    @property
    def command(self) -> str | None:
        """What the check's `verify` step runs: the issue's `fixture` before its `verify`, then each part."""
        return _chain([_with_fixture(self.fixture, self.verify), *(p.command for p in self.parts)])

    @property
    def names(self) -> list[str]:
        """The names of the check's parts, in the order they run: the issue's own, then each of `parts`, each with the
        issues it also stands for (`Part.label`)."""
        return ([_label(self.issue, self.also)] if self.fixture or self.verify else []) + [p.label for p in self.parts]

    @property
    def at(self) -> str:
        return f"{self.repo}@{self.sha[:12]}"

    @property
    def number(self) -> int | None:
        """The pull request's number, from its ref (`<repo>#<number>`)."""
        tail = self.ref.rsplit("#", 1)[-1]
        return int(tail) if "#" in self.ref and tail.isdigit() else None


AGAIN = "boxagain:"              # a FAIL run again once after a fix landed: {sha, fix, at}, for the change's head


def wanted(change: dict, ledger: Ledger, policy=None) -> Want | None:
    """The box check the change's issue asks for, from the issue's metadata on the ledger, with the own part of each
    issue connections.yml `cloud.parts` names for the change's `paths` (core.policy `box_parts`, STK-4783); None when
    it asks none and no row names one, and only the issue's own check when every path is one no box check reads
    (`boxless`). Its `recheck` takes Mandately's own after the issue's when a FAIL at this head
    runs again after a fix (`again`). `policy`: the team's rules, whose `built` rows its `own` leaves out (`own_of`)."""
    issue, sha = change.get("issue"), change.get("sha")
    if not issue or not sha or (change.get("issue_from") or "title") not in NAMES_ISSUE:
        return None
    row = ledger.get(f"board:{issue}")
    meta = (row.data.get("metadata") if row else None) or {}
    repo = str(change.get("repo") or change["ref"].split("#", 1)[0])
    paths = [str(p) for p in change.get("paths") or []]
    # only paths no box check reads (connections.yml `cloud.unboxed`): no part a path or `verify_with` adds, but the
    # issue's own `verify`, `fixture` and `shots` still run (STK-6196)
    boxless = policy is not None and not cut(change) and policy.boxless(repo, paths)
    ruled = policy.box_parts(repo, paths) if policy is not None and not boxless else ()
    got = asks_of(meta)
    if got is None and not ruled:
        return None
    verify, shots, fixture, recheck, timeout = got or (None, None, None, str(meta.get("recheck") or ""),
                                                       VERIFY_TIMEOUT)
    mine = parts_of(str(issue), meta, ledger, ruled)  # a named part whose command is the issue's own runs as its own
    own = next((p for p in mine if p.name == str(issue).upper()), None)
    named, left = ((), ()) if boxless else apart(tuple(p for p in mine if p is not own), repo, change, ruled, ledger,
                                                policy)
    if not (verify or fixture or named or shots):
        return None                             # `verify_with` names no issue with a check of its own
    timeout = summed(([own.timeout if own else timeout] if verify or fixture else []) + [p.timeout for p in named])
    mark = json.loads(ledger.marks(AGAIN).get(AGAIN + change["ref"]) or "{}")
    if mark.get("sha") == sha and mark.get("fix"):
        recheck = f"{recheck} again:{mark['fix']}".strip()
    return Want(change["ref"], repo, str(sha), str(issue), verify, shots, recheck, timeout, own_of(change, policy),
                fixture, parts=named, also=own.also if own else (), ruled=ruled, left=left)


def apart(parts: tuple[Part, ...], repo: str, change: dict, ruled: Sequence[str], ledger: Ledger,
          policy=None) -> tuple[tuple[Part, ...], tuple[str, ...]]:
    """The parts `verify_with` names for a check of `change` (in `repo`), less each whose issues' changes share no file
    with it (`changed_by`): (the parts kept, the issues left out, in order). A part stays when one issue it stands for
    (its name and `also`) has no change yet, touched one of the change's paths in `repo`, or is one a `cloud.parts`
    row runs for those paths (`ruled`), which runs by its paths; every part stays when the change lists no paths, or
    so many that the list may be cut (`cut`). Read at each head, as the paths the merge check reads (core.watch `_net`),
    and kept on the change's row for health and autogo (`keep_seen`, `at_row`), so each leaves out the same parts and
    reads the same key, and the verdict names them (`verdict_text`). New (STK-5021,
    K8): intake asked each check whose change touched a path an issue's consent scope covers, so STK-4394, an item that
    changed one file of another repository, was asked 17 checks, and each ran at every head; the control plane read
    only an issue's own `verify` (gate/gatekeeper.py:1065-1069). A shared file that no box check reads (`policy`'s
    `cloud.unboxed`, `boxless`) keeps a part only where its issue has a `fixture` (`seeds`), whose rows the change's own
    `shots` may frame: from 2026-12-28 to 31 a doc page alone brought a part to 13 of 90 changes, on 11 of them tests of
    code the change never touched, about 15 minutes a check."""
    paths = {str(p) for p in change.get("paths") or []}
    if not parts or not paths or cut(change):
        return parts, ()
    by, held = changed_by(ledger), {str(k).upper() for k in ruled}

    def shares(n: str, p: Part) -> bool:        # a file no box check reads counts for a part that seeds alone
        return any((repo, f) in by[n] and (p.seeds or policy is None or not policy.boxless(repo, [f])) for f in paths)
    kept, left = [], []
    for p in parts:
        names = [p.name, *p.also]
        if any(n in held or n not in by or shares(n, p) for n in names):
            kept.append(p)
        else:
            left.extend(names)
    return tuple(kept), tuple(dict.fromkeys(left))


def changed_by(ledger: Ledger) -> dict[str, frozenset[tuple[str, str]]]:
    """The files each issue's changes touched, as (repository, path), by the issue's key in upper case: every change
    (`land` row) whose title or branch names the issue, open or closed, its paths less the copies of main its head held
    (core.engine `note_change`'s `same.copied`, the merge check's `net`). An issue with no change is not in it. Once
    per snapshot of the ledger (core.reads `memo`)."""
    from mandately.core import reads            # it reads the ledger only
    def make() -> dict[str, frozenset[tuple[str, str]]]:
        out: dict[str, set[tuple[str, str]]] = {}
        for r in reads.peek(ledger, "land"):
            issue = str(r.data.get("issue") or "").upper()
            if issue and (r.data.get("issue_from") or "title") in NAMES_ISSUE:
                repo = str(r.data.get("repo") or r.id.removeprefix("git:").split("#", 1)[0])
                out.setdefault(issue, set()).update((repo, p) for p in own_paths(r))
        return {k: frozenset(v) for k, v in out.items()}
    return reads.memo(ledger, "minter.changed_by", make)


def own_paths(row: Row) -> list[str]:
    """The paths a change row lists, less the copies of main its head held when last read (core.engine `note_change`'s
    `same.copied`): what it changes against main, as the merge check reads it (`net`). An open change's row lists none
    (core.engine `_learn` keeps them at the merge): its paths are those the merge check last read (`keep_seen`)."""
    copied = (row.data.get("same") or {}).get("copied") or {}
    same = set(copied.get("paths") or ()) if copied.get("at") == row.data.get("head_sha") else set()
    paths = row.data.get("paths")
    if paths is None:
        paths = (row.data.get(SEEN) or {}).get("paths")
    return [str(p) for p in paths or [] if str(p) not in same]


def listed(change: dict) -> int:
    """How many files the forge listed for `change` at its head: its `listed` once `net` took main's copies out of
    its `files`, else how many those are."""
    n = change.get("listed")
    return n if isinstance(n, int) else len(change.get("files") or ())


def cut(change: dict) -> bool:
    """Does the forge's list of `change`'s files reach LISTED_AT_MOST, so that it may be cut?"""
    return listed(change) >= LISTED_AT_MOST


def keep_seen(row: Row | None, change: dict) -> bool:
    """Keep on change `change`'s row its paths and how many files the forge listed, at its head, as the merge check
    read them (core.watch `_net`), and the lines it adds to and deletes from each file (`added`, `deleted`: the escapes
    report counts net engine code by them, core.metrics `escapes`): what health and autogo read the change from
    (`at_row`, `as_read`), so their `wanted` leaves out the parts the Minter's and the merge check's leaves out
    (`apart`), and finds their key. True when the
    row changed. New (STK-5021): an open change's row kept no paths, so health's `box_setup` and `held_merges` looked
    up a key no check ran once a part was left out; the control plane's checks had no parts to leave out
    (gate/gatekeeper.py:1065-1069)."""
    if row is None or not change.get("sha"):
        return False
    got = {"sha": str(change["sha"]), "paths": sorted({str(p) for p in change.get("paths") or []}),
           "listed": listed(change)}
    if any(isinstance(f, dict) for f in change.get("files") or ()):     # the forge listed each file's lines
        got["added"], got["deleted"] = ({str(f["path"]): int(f.get(k) or 0) for f in change["files"]
                                         if isinstance(f, dict) and f.get("path") and f.get(k)}
                                        for k in ("additions", "deletions"))
    if row.data.get(SEEN) == got:
        return False
    row.data[SEEN] = got
    return True


def as_read(row: Row | None, sha: str | None) -> dict:
    """The paths and listed count the merge check read of change `row` at commit `sha` (`keep_seen`), as `wanted`
    reads them; {} when it read none there."""
    seen = (row.data.get(SEEN) if row is not None else None) or {}
    if not sha or seen.get("sha") != sha:
        return {}
    return {"paths": list(seen.get("paths") or []), "listed": int(seen.get("listed") or 0)}


def at_row(row: Row) -> dict:
    """Change `row` at its head as `wanted` reads a change: its ref, repository, issue, and the paths and listed count
    the merge check read there (`as_read`)."""
    sha = row.data.get("head_sha")
    return {"ref": row.id.removeprefix("git:"), "repo": row.data.get("repo"), "sha": sha,
            "issue": row.data.get("issue"), "issue_from": row.data.get("issue_from"), **as_read(row, sha)}


def queued(ref: str, ledger: Ledger) -> bool:
    """Does change `ref`'s box check wait for a free test box: its box row is planned and says so (`_waits`)?"""
    row = _current(rows_for(ref, ledger))
    return row is not None and row.state == PLANNED and \
        any(t.event == f"{row.id}#waiting" for t in ledger.transitions(row.id))


def failed_tests(repo: str, since: datetime, ledger: Ledger, policy, besides: str | None = None) -> list[str]:
    """The failed tests the box checks that failed since `since` on changes of `repo` name (their verdicts' last
    lines, by lifecycle.yml `main.test_line`), less change `besides`'s, sorted."""
    from mandately.core import mainline         # core.mainline reads core.plans, which reads this module's readers
    out: set[str] = set()
    for row in ledger.rows(kind="land"):       # a change closed before `since` had no check since
        if row.data.get("repo") != repo or row.id == f"git:{besides}" or (row.closed is not None and row.closed < since):
            continue
        for t in ledger.transitions(row.id):
            if t.rule == "minter.verdict" and t.at >= since and t.data.get("lines"):
                out.update(mainline.tests_in("\n".join(t.data["lines"]), policy))
    return sorted(out)


def again(want: Want, board, policy, ledger: Ledger, now: datetime) -> str | None:
    """A FAIL at `want`'s head runs again once by itself after a fix (module docstring): the id of what shows the fix
    (core.integrator `fixed`) when it is due now (the mark set, recorded and said on the issue), else None. Never for a release candidate, a head that
    ran again so already, or a FAIL whose last lines name no failed test."""
    if policy is None or want.candidate or verdict_for(want, ledger) is not False or \
            json.loads(ledger.marks(AGAIN).get(AGAIN + want.ref) or "{}").get("sha") == want.sha:
        return None
    from mandately.core import integrator, mainline
    change = ledger.get(f"git:{want.ref}")
    t = next((x for x in reversed(list(ledger.transitions(change.id))) if x.rule == "minter.verdict"
              and x.event == f"box:{want.key}#verdict"), None) if change is not None else None
    tests = mainline.tests_in("\n".join(t.data.get("lines") or []), policy) if t is not None else []
    got = integrator.fixed(want.repo, want.ref, tests, t.at, policy, ledger) if tests else None
    if got is None:
        return None
    fix, why = got
    ledger.set_mark(AGAIN + want.ref, json.dumps({"sha": want.sha, "fix": fix.removeprefix("git:"),
                                                  "at": now.isoformat()}))
    line = (f"The box check of {want.at} runs again once by itself: it failed in {', '.join(tests[:5])}"
            + (f" and {len(tests) - 5} more" if len(tests) > 5 else "")
            + f", and since then {why}. Its verdict is the check's; nothing is needed from you.")
    ledger.record(Transition(change.id, now, change.state, BOT.id, BOT.type, from_state=change.state,
                             event=f"box:{want.key}#again", verdict="record", rule="minter.again", reason=line,
                             data={"sha": want.sha, "fix": fix, "tests": tests}))
    try:
        board.comment(want.issue, line)
    except Exception:  # noqa: BLE001 - the record stands, and the check's verdict is said when it comes
        pass
    return fix


def asks_of(meta: dict) -> tuple[str | None, str | None, str | None, str, int] | None:
    """What an issue's metadata asks of a box: (`verify`, `shots`, `fixture`, `recheck`, the seconds `verify` may
    run); None when it asks for no check. `verify_with` alone asks one: the parts it names (`parts_of`)."""
    verify, shots, fixture = (_text(meta.get(k)) for k in ("verify", "shots", "fixture"))
    if verify is None and shots is None and not with_of(meta):
        return None                             # a `fixture` alone asks for no check
    try:
        timeout = min(max(int(meta.get("verify_timeout") or VERIFY_TIMEOUT), 1), MAX_VERIFY_TIMEOUT)
    except (TypeError, ValueError):
        timeout = VERIFY_TIMEOUT
    return verify, shots, fixture, str(meta.get("recheck") or ""), timeout


def with_of(meta: dict) -> list[str]:
    """The issues whose own check an issue's check runs as parts: its `verify_with` metadata, keys separated by
    commas, each once, in upper case and in order."""
    return list(dict.fromkeys(k.strip().upper() for k in str(meta.get("verify_with") or "").split(",") if k.strip()))


def own_part(key: str, meta: dict) -> Part | None:
    """An issue's own part of a box check: its `fixture` and `verify` as one command, within its `verify_timeout`,
    named by its key; None when it has neither."""
    got = asks_of(meta)
    command = _with_fixture(got[2], got[0]) if got is not None else None
    return Part(key.upper(), command, got[4], seeds=bool(got[2])) if got is not None and command else None


def parts_of(key: str, meta: dict, ledger: Ledger, ruled: Sequence[str] = ()) -> list[Part]:
    """Each part of issue `key`'s box check, each run once (`meta` its metadata): its own
    (`own_part`), then the parts of each issue its `verify_with` names, as that issue's metadata on the ledger gives
    them, in order, then the own part of each issue in `ruled` (connections.yml `cloud.parts`, core.policy
    `box_parts`), never followed through that issue's `verify_with`: a row names the checks a path needs, and an issue
    whose check runs others' would run them all on every change to it (STK-4783). A name met again, or an issue the
    ledger holds no row of, adds nothing; a part whose command (its
    `fixture` and `verify`) equals an earlier part's runs as that one, which keeps its name, names it too (`also`) and
    may run the larger of their `verify_timeout`s. Before, only names were compared, so STK-4393's check ran one
    script four times, the whole `verify` of three issues, and timed out (STK-4590)."""
    out: list[Part] = []
    seen: set[str] = set()
    named = _named(key, meta, ledger, seen)
    for k in ruled:
        row = ledger.get(f"board:{k}") if k.upper() not in seen else None
        seen.add(k.upper())
        named += [p for p in (own_part(k, (row.data.get("metadata") or {}) if row else {}),) if row and p]
    for p in named:
        i = next((i for i, q in enumerate(out) if q.command == p.command), None)
        if i is None:
            out.append(p)
        else:
            out[i] = replace(out[i], timeout=max(out[i].timeout, p.timeout), also=(*out[i].also, p.name))
    return out


def _named(key: str, meta: dict, ledger: Ledger, seen: set[str]) -> list[Part]:
    """Each part of issue `key`'s box check once by name, in order (`parts_of`)."""
    if key.upper() in seen:
        return []
    seen.add(key.upper())
    out = [p for p in (own_part(key, meta),) if p is not None]
    for k in with_of(meta):
        row = ledger.get(f"board:{k}")
        if row is not None:
            out += _named(k, row.data.get("metadata") or {}, ledger, seen)
    return out


def summed(timeouts: list[int]) -> int:
    """The seconds a check of parts may run: their sum, since they run one after another, up to
    MAX_CANDIDATE_TIMEOUT."""
    return min(sum(timeouts) or VERIFY_TIMEOUT, MAX_CANDIDATE_TIMEOUT)


def own_of(change: dict, policy=None) -> str | None:
    """The change's own files against its merge base, as the forge lists them at its head (`files`: each path, its
    status and its blob; `paths` also names a renamed file's earlier path), as one hash; `run_once` first takes out the
    files main's tip holds as they are (`net`). Two heads with the same hash change the same files to the same content,
    whatever their base. None when the forge lists no files, a file without its blob, or so many that the list may be
    cut: then nothing carries. With `policy`, a file its classes.yml `built` rows name is left out, as the merge check's
    fingerprint leaves it (core.engine `change_of`, STK-4594): CI's check proves it matches its sources. So is one no
    box check reads (connections.yml `cloud.unboxed`, core.policy `boxless`), as no verdict turns on it; a change of
    such files alone, whose issue asks a check of its own, is read whole."""
    if len(change.get("files") or ()) >= LISTED_AT_MOST:
        return None                             # the list may be cut, built files or not
    change = policy.unbuilt(change) if policy is not None else change
    files = change.get("files")
    if not isinstance(files, list) or not files:
        return None
    listed = []
    for f in files:
        if not isinstance(f, dict) or not f.get("path") or not (f.get("sha") or f.get("status") == "removed"):
            return None
        listed.append([str(f["path"]), str(f.get("status") or ""), str(f.get("sha") or "")])
    paths = sorted({str(p) for p in change.get("paths") or []})
    repo = change.get("repo")
    if policy is not None and repo and not policy.boxless(repo, [*paths, *(f[0] for f in listed)]):
        listed = [f for f in listed if not policy.boxless(repo, f[:1])]
        paths = [p for p in paths if not policy.boxless(repo, [p])]
    return hashlib.sha256(json.dumps([sorted(listed), paths]).encode()).hexdigest()[:16]


def net(forge, change: dict, base: str | None) -> dict:
    """Change `change` less the files whose content at its head equals its base branch's tip `base` (the forge's
    `same_as_base`), with those paths as `same_as_base` and how many files the forge listed as `listed` (`cut`): echoes
    of main, which the merge takes nothing from. The forge
    lists a pull request's files against the commit it parted from its base at, so a change behind its base still
    shows the files main has since taken as they are (STK-3403), and a board runtime's commit that copies main's newer
    files onto the branch adds them to the list (STK-4049). The merge check (core.watch `_net`) and the Minter's clean
    update (`own_of`) read the change so. Unchanged from a forge that cannot say, or without the tip; raises what the
    forge's compare raised."""
    files = change.get("files")
    if not base or not change.get("sha") or not files or not offers(forge, "same_as_base"):
        return change
    same = set(forge.same_as_base(change["repo"], change["sha"], base, files, list(change.get("paths") or [])))
    if not same:
        return change
    return {**change, "paths": [p for p in change.get("paths") or [] if p not in same],
            "files": [f for f in files if str(f.get("path")) not in same], "same_as_base": sorted(same),
            "listed": listed(change)}


def _netted(want: Want, change: dict, forge, tips: dict[str, str | None], res: BoxResult, ledger: Ledger,
            policy=None) -> Want | None:
    """`want` with its `own` read from the change less main's echoes (`net`), against its base branch's tip as the
    forge's `main_checks` reads it, once a pass for each repository (`tips`), for every change that asks a check, so
    the `own` a check keeps when it starts is read as the new head's is. A tip or a compare that failed is a line in the
    pass's `errors`, and leaves the change whole, as before: its head then carries only when its whole list is the
    same. A check with parts a `cloud.parts` row named (`ruled`) or `verify_with` named (`apart`), or under rules that
    name paths no box check reads (`cloud.unboxed`), is read again from those paths, as the merge check reads them
    (core.watch `_net`), so both name the same parts and the same key: None when only echoes named them, or the rest
    is paths no box check reads and the issue asks no check of its own."""
    again = bool(want.ruled or want.parts or want.left or (policy is not None and policy.unboxed))
    if not (want.own or again) or not offers(forge, "same_as_base") or not offers(forge, "main_checks"):
        return want
    try:
        if want.repo not in tips:
            tips[want.repo] = None              # a tip that could not be read is read again on the next pass
            tips[want.repo] = (forge.main_checks(want.repo) or {}).get("sha") or None
        netted = net(forge, change, tips[want.repo])
    except Exception as err:  # noqa: BLE001 - read whole, as before
        res.errors.append(f"{want.ref}: could not compare it with its base branch's tip, so it is read whole: {err}")
        return want
    got = wanted(netted, ledger, policy) if again else want
    return None if got is None else replace(got, own=own_of(netted, policy) if want.own else None)


def _clean(want: Want, sha: str, key: str, own: str | None, cfg: boxes.Settings) -> bool:
    """Whether a check at commit `sha` (its key, and own_of the change there) counts for `want`: `want`'s head is a
    clean update of `sha`, with the change's own files the same, and `verify`, `shots` and `recheck` the same (the key
    of `want` at `sha`). The change is one repository's, so its set of repositories is the same."""
    return (cfg.carry and want.own is not None and own == want.own and sha != want.sha
            and replace(want, sha=sha).key == key)


def _same_tree(want: Want, base: tuple[str, ...] | None, ledger: Ledger,
               cfg: boxes.Settings) -> tuple[Row, dict] | None:
    """The change's last verdict, with its row, when it is a pass on the very tree a check of `want` would run on now:
    its merge onto its base (`cloud.merged`), by the id the forge's `merged_tree` gives. None without an id."""
    last = _last(rows_for(want.ref, ledger)) if base and len(base) > 2 else None
    same = last and last[1]["passed"] and _clean(replace(want, own=base[2]), last[1]["sha"], last[1]["key"],
                                                 last[1].get("tree"), cfg)
    return last if same else None


def verdict_of(change: dict, ledger: Ledger, policy=None) -> tuple[Want, bool | None] | None:
    """The box check the change's issue asks for at the change's head, and its verdict: True for a pass, False for a
    FAIL, None while none has come (running, waiting for a box, or given up after setup failures). None when the issue
    asks for no check. `change` holds ref, repo, sha, issue, issue_from and the paths the merge check reads, as `wanted`
    reads them; `policy`, the rules whose `cloud.parts` rows add parts by those paths."""
    want = wanted(change, ledger, policy)
    if want is None:
        return None
    return want, verdict_for(want, ledger)


def verdict_for(want: Want, ledger: Ledger) -> bool | None:
    """The verdict of the check `want` is: True for a pass, False for a FAIL, None while none has come."""
    event = f"box:{want.key}#verdict"
    for row_id in (f"git:{want.ref}", *(r.id for r in rows_for(want.ref, ledger))):
        for t in ledger.transitions(row_id):
            if t.event == event and t.rule == "minter.verdict":
                return t.reason.startswith(f"{VERIFIED}: {PASS}")
    return None


def verdict_in(judged: dict) -> bool:
    """Is a change's merge check, as core.watch keeps it at the head (`data.judged`), waiting on its box check with the
    verdict in, so the move is the builder's: a FAIL or a check stopped at its time limit (core.gate `_box_failed`), or
    a record run's pass (core.gate `recorded`, kept as `box.record`), whose recordings it commits and whose `verify` it
    puts back. Else the verdict is still to come, and nobody but the box moves it (STK-5968: STK-5887's record pass at
    02:15Z on 2026-12-17 was read as a box still to come, and nobody was woken for 18 hours)."""
    return judged.get("why") == "box" and (judged.get("conclusion") == "failure" or
                                           bool((judged.get("box") or {}).get("record")))


# A release candidate (STK-3459): the commit a deploy is about to ship, checked on a box before the deploy starts.
# The Shipper asks for one by a mark, `candidate:<the deploy's name>`, holding the check as a Want's fields
# (core.shipper `_candidate`); each pass checks it as it checks a change, on a box row whose ref is that name, and the
# Shipper reads the verdict (`verdict_for`). The control plane's rule: tools/boxminter.py:282 candidates.
CANDIDATE = "candidate:"


def candidate_want(name: str, held: dict) -> Want:
    """The check a candidate's mark holds."""
    return Want(name, str(held["repo"]), str(held["sha"]), str(held["issue"]), held.get("verify"), held.get("shots"),
                str(held.get("recheck") or ""), int(held.get("timeout") or VERIFY_TIMEOUT), held.get("own"),
                candidate=True, parts=tuple(Part(str(n), str(c), int(t)) for n, c, t in held.get("parts") or []))


def gave_up(want: Want, ledger: Ledger) -> bool:
    """Has the Minter used every try to ready a box for this check, so no verdict will come for it?"""
    return len(setups(want, ledger)) >= SETUP_TRIES


def setups(want: Want, ledger: Ledger) -> list[Transition]:
    """The tries that could not ready a box for this check, oldest first, each saying why (core.health `box_setup`)."""
    return _setups(want, rows_for(want.ref, ledger), ledger)


STEPS = ("minter.planned", "minter.started", "minter.setup", "minter.rerun")    # a check's steps, by its key


def late(want: Want, ledger: Ledger, now: datetime) -> tuple[datetime | None, bool]:
    """(when this check began, whether it is past the time its box gives it), read from the steps of this check alone:
    the transitions on the change's box rows that carry its key (STEPS). A release candidate's ref is its deploy's
    name, which every train reuses, so a check is never late by an earlier check's rows (STK-4939). Started, it has
    the box's own limit from its last start (`job_seconds`, with the `setup` limit that start kept); planned, after a
    setup failure or owing a re-run, it has the time a box takes to boot on top, from when its next start is due. An
    open row with no step that carries a key (planned before the planned step carried one) counts from when it opened.
    (None, False) while no box row is planned for it."""
    rows = rows_for(want.ref, ledger)
    steps = sorted((t for r in rows for t in ledger.transitions(r.id)
                    if t.rule in STEPS and t.data.get("key") == want.key), key=lambda t: t.at)
    if not steps:
        old = [r for r in rows if r.closed is None and not any(t.data.get("key") for t in ledger.transitions(r.id))]
        if not old:
            return None, False
        return old[-1].opened, now - old[-1].opened > BOOT_LIMIT + timedelta(seconds=job_seconds(want))
    setup = next((t.data["setup_timeout"] for t in reversed(steps) if t.data.get("setup_timeout")), None) or \
        next(((r.data.get("job") or {}).get("setup_timeout") for r in rows
              if (r.data.get("job") or {}).get("key") == want.key), None)
    last = steps[-1]
    if last.rule == "minter.started":
        return steps[0].at, now - last.at > timedelta(seconds=job_seconds(want, setup))
    due = (datetime.fromisoformat(last.data["at"]) if last.rule == "minter.rerun" and last.data.get("at") else
           last.at + RETRY_AFTER if last.rule == "minter.setup" else last.at)
    return steps[0].at, now - due > BOOT_LIMIT + timedelta(seconds=job_seconds(want, setup))


def candidates(ledger: Ledger) -> list[Want]:
    """The release candidates the Shipper asks a box check of now, by their marks."""
    out = []
    for name, raw in sorted(ledger.marks(CANDIDATE).items()):
        try:
            out.append(candidate_want(name, json.loads(raw)))
        except (ValueError, KeyError, TypeError):
            continue                            # a mark this version cannot read asks for nothing
    return out


def _text(v) -> str | None:
    return v.strip() if isinstance(v, str) and v.strip() else None


def run_once(ledger: Ledger, board, forge, cloud: Cloud, cfg: boxes.Settings | None = None,
             now: datetime | None = None, policy=None, register=None) -> BoxResult:
    """One pass: post what an earlier pass could not, delete the boxes that are done, then check each change that
    asks. `policy`: the team's rules, for the time zone a hold's notes give their times in. `register`: the role
    register, for the recovery job of a change that does not merge onto its base (`_conflict`)."""
    now, cfg, res = now or datetime.now(timezone.utc), cfg or boxes.Settings(), BoxResult()
    if forge is None or not _writes(cloud) or board is None:     # the board only where the gate writes `other`
        return res
    try:
        changes, read = list(forge.open_changes()), True
    except Exception as err:  # noqa: BLE001 - a failed read must not stop the deletes
        changes, read = [], False
        res.errors.append(f"open changes: {err}")
    _repost(board, cloud, ledger, res)
    ahead = candidates(ledger)
    try:
        _sweep(cloud, ledger, cfg, now, {c["ref"] for c in changes} | {w.ref for w in ahead} if read else None, res,
               board, policy)
    except (WritesOff, NotImplementedError):
        return res
    tips: dict[str, str | None] = {}           # each repository's base branch tip, read once a pass (`_netted`)
    since = {ref: r.opened for r in ledger.rows(kind="box", open_only=True) if r.state == PLANNED for ref in r.refs}
    changes.sort(key=lambda c: since.get(f"git:{c['ref']}", now))      # the longest wait gets the next free box: the
    #                                                                    forge lists the newest change first
    for c in [*ahead, *changes]:                # a release candidate first: a person's `ship` waits for it
        try:
            want = c if isinstance(c, Want) else wanted(c, ledger, policy)
        except Exception as err:  # noqa: BLE001 - a change that cannot be read is skipped, the others are checked
            res.errors.append(f"{c.get('ref') if isinstance(c, dict) else c}: could not read what its issue asks "
                              f"({type(err).__name__}: {err})")
            continue
        if want is None:
            continue
        if not want.candidate and not boxes.readies(cfg.repos, want.repo):
            _unready(want, cfg.repos, board, ledger, now, res)
            continue
        if isinstance(c, dict):
            want = _netted(want, c, forge, tips, res, ledger, policy)
            if want is None:
                continue                        # a row named its parts for an echo of main alone
        why = _held(want, policy, ledger, now)
        if why:
            _holds(want, why, board, ledger, now, res)
            continue
        if isinstance(c, dict) and again(want, board, policy, ledger, now):
            want = _netted(wanted(c, ledger, policy) or want, c, forge, tips, res, ledger, policy) or want   # its
            #                                                                                     new `recheck`
        try:
            _check(want, board, forge, cloud, ledger, cfg, now, res, policy, register)
        except (WritesOff, NotImplementedError):
            return res                          # writes turned off: nothing more changes
        except NotAllowed as e:
            res.errors.append(f"{want.ref}: {e}")
            return res                          # the account may not start a box: the next pass tries again
        except Exception as err:  # noqa: BLE001 - one change's check must not stop the others' or the deletes
            _unexpected(want, err, board, ledger, now, res)
    return res


def _writes(cloud) -> bool:
    """Whether the cloud writes: one that does not say is read as writing. The board's writes are the gate's
    (core.writing): the watch gives the Minter its board only where the gate writes `other`."""
    return cloud is not None and getattr(cloud, "writes", True) is not False


# --- the rows ----------------------------------------------------------------------------------------------------
def rows_for(ref: str, ledger: Ledger) -> list[Row]:
    """The change's box rows, oldest first."""
    return [r for r in ledger.rows(kind="box") if f"git:{ref}" in r.refs]


def _current(rows: list[Row]) -> Row | None:
    return next((r for r in reversed(rows) if r.closed is None and r.state in (PLANNED, UP)), None)


def _running(ledger: Ledger) -> int:
    return sum(1 for r in ledger.rows(kind="box", open_only=True) if r.closed is None and r.state in RUNNING
               and not r.data.get("personal"))


def _done(want: Want, rows: list[Row], ledger: Ledger) -> bool:
    return any(t.event == f"box:{want.key}#verdict" for r in rows for t in ledger.transitions(r.id))


def _setups(want: Want, rows: list[Row], ledger: Ledger) -> list[Transition]:
    return sorted((t for r in rows for t in ledger.transitions(r.id)
                   if t.rule == "minter.setup" and t.data.get("key") == want.key), key=lambda t: t.at)


def _move(row: Row, to: str, at: datetime, event: str, reason: str, ledger: Ledger, closed: bool = False) -> None:
    before = row.state
    row.state, row.updated = to, max(row.updated, at)
    if closed:
        row.closed, row.outcome = at, to
    ledger.put(row)
    ledger.record(Transition(row.id, at, to, BOT.id, BOT.type, from_state=before, event=event, verdict="record",
                             rule=f"minter.{to}", reason=reason))


def _plan(want: Want, rows: list[Row], now: datetime, ledger: Ledger, why: str | None = None,
          look: str | None = None) -> Row:
    """A box row for the change, not started yet. `why`: the reason on its first transition, when it is not a check
    its issue asks for; `look`: the row is for a person's look (`_look`), under this name."""
    rid = f"box:{want.ref}/{len(rows) + 1}"
    row = Row(rid, "box", PLANNED, now, now, owner=BOT.id, refs=[f"git:{want.ref}", f"board:{want.issue}"],
              data={"repo": want.repo, "issue": want.issue, "checks": [], **({"look": look} if look else {})})
    ledger.put(row)
    asked = " and ".join(k for k, v in (("fixture", want.fixture), ("verify", want.verify or want.parts),
                                        ("shots", want.shots)) if v)
    if why is None and want.candidate:
        why = (f"The deploy of {want.ref.removeprefix(CANDIDATE)} waits for a box check of its release candidate, "
               f"{want.at}: {asked}.")
    ledger.record(Transition(rid, now, PLANNED, BOT.id, BOT.type, event=f"{rid}#planned", verdict="record",
                             rule="minter.planned", data={"key": want.key},
                             reason=why or f"{want.issue} asks for a box check of {want.ref}: {asked}."))
    return row


def _waits(want: Want, row: Row, cfg: boxes.Settings, board, ledger: Ledger, now: datetime, res: BoxResult) -> None:
    """A change whose box waits for a free one: one transition on its planned row and one line on its issue, the first
    time. The control plane said a queued box once (tools/boxminter.py:21 `queue`, :1233) and kept the wait on the
    issue's row (cp/steps/box.py:136 holds); its refresh every 20 minutes fed a stall timer, which reads the row's
    state here."""
    res.waiting.append(want.ref)
    event = f"{row.id}#waiting"
    if any(t.event == event for t in ledger.transitions(row.id)):
        return
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state, event=event,
                             verdict="record", rule="minter.waiting",
                             reason=f"{want.at} waits for a free test box: all {cfg.max_boxes} are in use."))
    _post(want.issue, f"No test box is free for {want.at}: all {cfg.max_boxes} are in use. Its box starts when one is "
          "free, and nothing is needed from you.", {}, board, row, ledger, res)


def _refused(want: Want, paid: tuple[str, float], policy, board, ledger: Ledger, now: datetime, res: BoxResult) -> bool:
    """Whether a check a pot pays for (`paid`: the pot and what a run costs) may not start now: its pot's month, or its
    task, would pass its cap with this run (core.spend `box_refused`). Then no box starts and no run, and its issue
    gets one line a month, kept on the change's row (`spend.box_over`); a later pass starts it once the pot has room. A
    box already up stays until its idle time. The control plane's money pots (tools/delegation.py `pot_check`) checked
    a plan's paid step only; a box check that costs money is new here (STK-4783)."""
    pot, usd = paid
    why = spend.box_refused(want.issue, pot, usd, policy, ledger, now)
    if why is None:
        return False
    res.refused.append(want.ref)
    target = ledger.get(f"git:{want.ref}") or ledger.get(f"board:{want.issue}")
    event = f"box:{want.key}#box_over:{now.astimezone(timezone.utc):%Y-%m}"
    if target is None or any(t.event == event for t in ledger.transitions(target.id)):
        return True
    line = (f"No box check of {want.at} starts: {why}. It runs once the pot has room, in a new month or under a "
            f"higher cap (prices.yml `caps.{pot}`, or `pot {pot} <month>/<task>` on the control issue).")
    try:
        board.comment(want.issue, line)
    except Exception as err:  # noqa: BLE001 - a post the board refused is tried again on the next pass
        res.errors.append(f"{want.issue}: the board did not take the post ({err})")
        return True
    ledger.record(Transition(target.id, now, target.state, BOT.id, BOT.type, from_state=target.state, event=event,
                             verdict="record", rule=spend.BOX_OVER, reason=line,
                             data={"key": want.key, "pot": pot, "usd": usd}))
    return True


def _held(want: Want, policy, ledger: Ledger, now: datetime) -> str | None:
    """Why the change's issue waits as lifecycle.yml's `waits.box` rows read it (core.waits: by default an open `after`),
    so its check cannot pass yet and it gets no box; None without the team's rules, for a release candidate, or once a
    box is planned or up for the change (its check goes on)."""
    if policy is None or want.candidate or _current(rows_for(want.ref, ledger)) is not None:
        return None
    from mandately.core import waits            # it reads core.checks, which reads the gate's modules
    return waits.box(ledger.get(f"board:{want.issue}"), policy, ledger, now.date().isoformat())


def _holds(want: Want, why: str, board, ledger: Ledger, now: datetime, res: BoxResult) -> None:
    """A change whose issue waits gets no box: one line on its issue and one transition on the change's row, once for
    each wait; a line the board refused is tried again on the next pass. The control plane's box came down with "its
    `after` (...) is still open, so its check cannot pass yet; a box comes back, and the check runs, when that closes"
    (tools/boxminter.py:752 `held`, :998; STK-530: a known FAIL ran again on every push for 20 h)."""
    res.held.append(want.ref)
    change = ledger.get(f"git:{want.ref}")
    event = f"box:{want.ref}#held:{hashlib.sha256(why.encode()).hexdigest()[:12]}"
    if change is None or any(t.event == event for t in ledger.transitions(change.id)):
        return
    try:
        board.comment(want.issue, f"No test box for {want.at} while {want.issue} waits ({why}): its check cannot pass "
                      "until then. Its box starts once the wait is over, and nothing is needed from you.")
    except Exception as err:  # noqa: BLE001 - a post the board refused is tried again on the next pass
        res.errors.append(f"{want.issue}: the board did not take the post ({err})")
        return
    ledger.record(Transition(change.id, now, change.state, BOT.id, BOT.type, from_state=change.state, event=event,
                             verdict="record", rule="minter.held", reason=f"{want.issue} waits ({why}): no test box "
                                                                          f"for {want.at}."))


def _unready(want: Want, repos: tuple[str, ...], board, ledger: Ledger, now: datetime, res: BoxResult) -> None:
    """A change in a repository no box readies (`cloud.repos`) gets no box: one line on its issue and one transition
    on the change's row, once; a line the board refused is tried again on the next pass. Ported from the control
    plane, whose box check held only a change in the parent repository, never in a `ci-only` one
    (gate/gatekeeper.py:2794 and :3361-3364 `boxed`, policy/repos.yml:31), and whose Minter read that repository alone
    (tools/boxminter.py:113-116 `REPOS`). Without it a box ran one repository's setup on another's commits, exit 127 on
    every try, and the merge check waited for it (STK-4628)."""
    res.unready.append(want.ref)
    change = ledger.get(f"git:{want.ref}")
    event = f"box:{want.ref}#unready"
    if change is None or any(t.event == event for t in ledger.transitions(change.id)):
        return
    line = boxes.unready_line(want.ref, repos)
    try:
        board.comment(want.issue, f"{line} Its merge check waits for no box, and {want.issue} needs no "
                                  "`verify_with` for one.")
    except Exception as err:  # noqa: BLE001 - a post the board refused is tried again on the next pass
        res.errors.append(f"{want.issue}: the board did not take the post ({err})")
        return
    ledger.record(Transition(change.id, now, change.state, BOT.id, BOT.type, from_state=change.state, event=event,
                             verdict="record", rule="minter.unready", reason=line))


def _install(ledger: Ledger) -> str:
    """This ledger's label value, made once."""
    value = ledger.marks(INSTALL).get(INSTALL)
    if not value:
        value = secrets.token_hex(6)
        ledger.set_mark(INSTALL, value)
    return value


def labels(ledger: Ledger, row_id: str | None = None) -> dict[str, str]:
    out = {LABEL: _install(ledger)}
    if row_id:
        out[f"{LABEL}-box"] = hashlib.sha256(row_id.encode()).hexdigest()[:12]
    return out


# --- deleting ----------------------------------------------------------------------------------------------------
def _sweep(cloud: Cloud, ledger: Ledger, cfg: boxes.Settings, now: datetime, open_refs: set[str] | None,
           res: BoxResult, board=None, policy=None) -> None:
    """Delete each box that is done, retry each delete that failed, then delete the boxes with no open row. A person's
    own box (core.personal), its row or its machine, is never deleted here. A box a person's `ready` holds (`claim_hold`)
    or a re-run is owed on (`_rerun`) is not idle, and a hold that ended takes its box down."""
    for row in [r for r in ledger.rows(kind="box", open_only=True) if r.closed is None and not r.data.get("personal")]:
        ref = row.refs[0].removeprefix("git:") if row.refs else ""
        gone = open_refs is not None and ref not in open_refs
        if row.state == PLANNED:
            if gone:
                _move(row, DROPPED, now, f"{row.id}#dropped",
                      f"The deploy of {ref.removeprefix(CANDIDATE)} no longer waits for this check."
                      if ref.startswith(CANDIDATE) else f"{ref} merged or closed before its box started.",
                      ledger, closed=True)
            continue
        gone = gone and not ref.startswith(CANDIDATE)   # a release candidate's box goes idle, or at a hold's end
        age = (now - datetime.fromisoformat(row.data["created"])).total_seconds() / 3600
        idle = (now - datetime.fromisoformat(row.data.get("last_use") or row.data["created"])).total_seconds() / 3600
        held = held_until(row, ledger)          # a person's `box <hours>`: up until then, idle or not
        holds = held is not None and held[0] > now
        if holds and held[0] > _until(row, cfg) and not gone:
            _extend(row, held[0], held[1], now, ledger)
        claim = None if gone else claim_of(str(row.data.get("issue") or ""), ledger, row.refs[0] if row.refs else None)
        hold = claim_hold(claim, row, now, cfg)   # a person's `ready`: theirs until its end, idle or not
        if hold and hold[0] == "over" and holds:
            hold = None                         # the hold ran out, and `box <hours>` still holds the box
        if hold and hold[0] in ("held", "remind") and board is not None:
            _hold(row, claim, hold, cloud, board, policy, cfg, now, ledger, res)
        if gone:
            why = f"{ref} merged or closed"
        elif hold and hold[0] in ("done", "over"):
            why = DONE_LINE if hold[0] == "done" else OVER_LINE
        elif row.state != DELETING and (hold or _owes(row, now)):
            if now < _until(row, cfg):
                continue                        # held for a person, or for the re-run it owes
            why = f"up for {said_hours(age)}, its limit"
        elif idle > cfg.idle_hours and not holds:
            why = f"unused for {said_hours(idle)}, past its limit of {said_hours(cfg.idle_hours)}"
        elif now >= _until(row, cfg):
            why = f"up for {said_hours(age)}, its limit"
        elif row.state == DELETING:
            why = row.data.get("deleting") or "its delete failed before"
        else:
            continue
        _delete(cloud, row, why, now, ledger, res)
    try:
        listed = cloud.boxes(labels(ledger))
    except Exception as err:  # noqa: BLE001 - a failed read is tried again on the next pass
        res.errors.append(f"boxes: {err}")
        return
    known = {r.data.get("id") for r in ledger.rows(kind="box", open_only=True) if r.closed is None}
    planned = {labels(ledger, r.id)[f"{LABEL}-box"]: r for r in ledger.rows(kind="box", open_only=True)
               if r.closed is None and r.state == PLANNED and not r.data.get("personal")}
    for b in listed:
        if b.get("id") in known or (b.get("labels") or {}).get(KEEP) == "true":
            continue                            # a row's box, or a person's own (core.personal takes it)
        mine = planned.pop((b.get("labels") or {}).get(f"{LABEL}-box", ""), None)
        if mine is not None:                    # made for a row whose record of it was lost: that row keeps it
            _adopt(mine, b, cfg, now, ledger)
            continue
        rid = f"box:orphan/{b['id']}"
        row = ledger.get(rid) or Row(rid, "box", DELETING, now, now, owner=BOT.id,
                                     data={"id": b["id"], "name": b.get("name"), "created": now.isoformat()})
        _delete(cloud, row, "it carries this ledger's label and no open row has it", now, ledger, res)


def hours_word(text: str) -> int | None:
    """The hours a comment's first line gives as `box <hours>` (`box 24`, `box 4h`, `box 12 hours`, a note after a
    colon or a spaced hyphen), 0 for `box` with no hours or 0, None when it is no such word."""
    lines = [ln for ln in (text or "").strip().splitlines() if ln.strip()]
    m = commands._FIRST.match(lines[0].strip()) if lines else None
    raw = (m.group("rest") or "") if m else ""
    if not m or m.group("word").lower() != "box" or raw and not (raw[0].isspace() or raw[0] == ":"):
        return None
    rest = re.split(r"\s*:\s*|\s+-\s+", commands._STRIP.sub("", raw).strip().lower(), maxsplit=1)[0]
    n = re.fullmatch(r"(\d{1,3})\s*(h|hours?)?\.?", rest)
    return 0 if not rest else int(n.group(1)) if n else None


def _boxes_of(issue: str, ledger: Ledger) -> list[Row]:
    return [r for r in ledger.rows(kind="box", open_only=True) if r.closed is None and not r.data.get("personal")
            and str(r.data.get("issue") or "").upper() == issue.upper()]


def track(event: Event, t: Transition | None, policy, ledger: Ledger) -> Transition | None:
    """Record the `box <hours>` a comment on a change's issue carries, once: one `box.hours` transition on the issue's
    row, standing or refused. `t` is the comment's own transition (None when it was recorded already). A person's own
    box's issue is core.personal's."""
    if t is None or event.kind != "issue.comment":
        return None
    text = str(event.data.get("text", ""))
    hours = hours_word(text)
    row = ledger.get(t.row_id)
    if row is None:
        return None
    from mandately.core import personal          # personal reads this module
    if personal.of_issue(event.ref, getattr(policy, "boxes", ()) or ()) is not None:
        return None
    if hours is None:
        return _track_look(event, t, row, text, policy, ledger)
    issue, actor, said = event.ref.upper(), policy.person(event.actor.id), f"box {hours}"
    if hours == 0 and not _boxes_of(issue, ledger):
        return None                             # `box` alone where no box is up: a sentence, not a word
    end, verdict, values = "#box", "refuse", {}
    if event.data.get("edited"):
        reason = f"`{said}` is in an edited comment, so it changes nothing. Say it in a new one."
    elif event.actor.type != "person" or policy.is_agent(actor):
        reason = f"{actor} is not a person; only a person may say `box`, so it changes nothing."
    elif not policy.has_role(actor, HOURS_RIGHT) and not policy.has_role(actor, "owner"):
        reason = f"{actor} said `{said}` without holding `{HOURS_RIGHT}`, so it changes nothing."
    elif hours == 0:
        reason = f"Say how many hours, 1 to {MAX_WORD_HOURS}, such as `box 24`. Nothing changed."
    elif not _boxes_of(issue, ledger) and _down_at(issue, ledger) is None:
        reason = (f"{issue} has no test box up, so `{said}` changes nothing: a box comes with a check its issue asks "
                  "for (metadata `verify` or `shots`).")
    else:
        verdict, end, values = "proceed", f"#box:hours={hours}", {"hours": hours}
        reason = (f"{actor} keeps the test box of {issue} up until "
                  f"{control.clock(event.at + timedelta(hours=hours), policy.tz)}, idle or not: {hours} hours from "
                  "this word." + ("" if _boxes_of(issue, ledger) else BACK_LINE))
    eid, data = made_from(t, end, **values)
    out = Transition(row_id=row.id, at=t.at, to_state=row.state, from_state=row.state, actor=t.actor,
                     actor_type=t.actor_type, event=eid, verdict=verdict, rule=HOURS, reason=reason, data=data)
    return out if ledger.record(out) else None


BACK_LINE = " Its box went down, so one comes back first, while its change is open; a note here says when it is up."


def look_word(text: str) -> str | None:
    """`ready`, `done` or `ok` when a comment's first line is that word alone (a note after a colon or a spaced
    hyphen), as a command is read; None for a sentence."""
    got = commands.answer(text, set(LOOK_WORDS))
    return got[0] if got else None


def _track_look(event: Event, t: Transition, row: Row, text: str, policy, ledger: Ledger) -> Transition | None:
    """Record a person's `ready`, `done` or `ok` on an issue with a test box, once: one transition on the issue's row
    (`box.ready`, `box.done`, `box.ok`), standing or refused. `ready` counts where a box is up or one went down;
    `done` and `ok` only where the same person's `ready` stands, so neither word is taken from the sentences, steps
    and asks it answers elsewhere."""
    word = look_word(text)
    if word is None:
        return None
    issue, actor = event.ref.upper(), policy.person(event.actor.id)
    up = bool(_boxes_of(issue, ledger))
    if word == "ready":
        if not up and _down_at(issue, ledger) is None:
            return None                         # no box, and none before: a sentence here
    elif not any(c is not None and c.end is None and policy.person(c.by) == actor
                 for c in (_claim(issue, ledger, r) for r in {x.refs[0] for x in _rows_of(issue, ledger) if x.refs})):
        return None                             # no hold of theirs to end
    verdict, reason = "refuse", ""
    if event.data.get("edited"):
        reason = f"`{word}` is in an edited comment, so it changes nothing. Say it in a new one."
    elif event.actor.type != "person" or policy.is_agent(actor):
        reason = f"{actor} is not a person; only a person may say `{word}` for a test box, so it changes nothing."
    elif not policy.has_role(actor, LOOK_RIGHT):
        reason = f"{actor} said `{word}` without holding `{LOOK_RIGHT}`, so the test box of {issue} is not held."
    elif word == "ready":
        verdict = "proceed"
        reason = (f"{actor} holds the test box of {issue} for a look, from when it is up." if up else
                  f"{actor} holds the test box of {issue} for a look." + BACK_LINE)
    else:
        verdict = "proceed"
        reason = (f"{actor} has finished with the test box of {issue}: it goes down." if word == "done" else
                  f"{actor}'s look at the test box of {issue} is done (`ok`): the hold ends, and the box goes down "
                  "once it is idle.")
    eid, data = made_from(t, f"#box:{word}")
    out = Transition(row_id=row.id, at=t.at, to_state=row.state, from_state=row.state, actor=t.actor,
                     actor_type=t.actor_type, event=eid, verdict=verdict, rule=LOOK_WORDS[word], reason=reason,
                     data=data)
    return out if ledger.record(out) else None


def held_until(row: Row, ledger: Ledger) -> tuple[datetime, Transition] | None:
    """The latest end the standing `box <hours>` words on the box's issue give it (each word's time and its hours), and
    the word that gives it; None without one."""
    issue = str(row.data.get("issue") or "")
    best = None
    for t in ledger.transitions(f"board:{issue}") if issue else ():
        h = t.data.get("hours") if t.rule == HOURS and t.verdict == "proceed" else None
        if h is not None and (best is None or t.at + timedelta(hours=h) > best[0]):
            best = (t.at + timedelta(hours=h), t)
    return best


def _extend(row: Row, end: datetime, word: Transition, now: datetime, ledger: Ledger) -> None:
    """The box's `until` moved to the end a `box <hours>` gives it, once for each word."""
    row.data["until"] = end.isoformat()
    row.updated = max(row.updated, now)
    ledger.put(row)
    hours = word.data["hours"]
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"{row.id}#extended@{word.event}", verdict="record", rule="minter.extended",
                             reason=f"Box {row.data.get('name')} runs until {end.isoformat()}: {word.actor} said "
                                    f"`box {hours}` on {str(row.data.get('issue') or '').upper()}."))


def _until(row: Row, cfg: boxes.Settings) -> datetime:
    """When the box's time is up: its `until`, else `max_hours` after it was made."""
    if row.data.get("until"):
        return datetime.fromisoformat(row.data["until"])
    return datetime.fromisoformat(row.data["created"]) + timedelta(hours=cfg.max_hours)


def _adopt(row: Row, b: dict, cfg: boxes.Settings, now: datetime, ledger: Ledger) -> None:
    """A box the cloud made for a planned row before the pass could record it (a restart, or a create that answered
    late): the row takes it, and the until and cost tag it carries, so one change never has two boxes."""
    made = max(row.opened, b["created"]) if isinstance(b.get("created"), datetime) else row.opened
    until = until_of(b.get("labels")) or made + timedelta(hours=cfg.max_hours)
    row.data.update(id=b["id"], name=b.get("name") or box_name(row.id), created=made.isoformat(),
                    last_use=now.isoformat(), until=until.isoformat(),
                    cost=(b.get("labels") or {}).get(COST) or cfg.cost)
    _move(row, UP, now, f"{row.id}#up", f"Found box {row.data['name']} ({b['id']}), made for this row before its "
                                        "start was recorded, and kept it.", ledger)


def _delete(cloud: Cloud, row: Row, why: str, now: datetime, ledger: Ledger, res: BoxResult) -> None:
    name = row.data.get("name") or row.data.get("id")
    try:
        cloud.delete(row.data["id"])
    except (WritesOff, NotImplementedError):
        raise
    except Exception as err:  # noqa: BLE001 - a failed delete is tried again on every pass
        res.errors.append(f"delete {name}: {err}")
        if row.state != DELETING or ledger.get(row.id) is None:
            row.data["deleting"] = why
            _move(row, DELETING, now, f"{row.id}#deleting",
                  f"Could not delete box {name} ({err}). Each pass tries again.", ledger)
        return
    res.deleted += 1
    _move(row, DELETED, now, f"{row.id}#deleted", f"Deleted box {name}: {why}.", ledger, closed=True)


# --- checking ----------------------------------------------------------------------------------------------------
class Setup(Exception):
    """A check that could not run: no verdict, never a FAIL."""

    def __init__(self, why: str, tail: str = "") -> None:
        super().__init__(why)
        self.why, self.tail = why, tail


class Conflicted(Setup):
    """A check that could not run because the change does not merge onto its base (`cloud.merged`): `files` changed
    on both sides. A later try at the same head cannot fix it, so none is made: its builder gets the Integrator's
    recovery job instead (`_conflict`)."""

    def __init__(self, why: str, files: Sequence[str]) -> None:
        super().__init__(why)
        self.files = list(files)


class Later(Exception):
    """The files a check runs on are not ready yet (the forge has not made the change's merge): a later pass reads
    them. Not a setup failure, and nothing is recorded."""


def _check(want: Want, board, forge, cloud: Cloud, ledger: Ledger, cfg: boxes.Settings, now: datetime,
           res: BoxResult, policy=None, register=None) -> None:
    """One step of the change's check, never a wait: start its box, start the check on it, or collect the check's
    result once the box has written it. A check a pot pays for (prices.yml `box_checks`, core.spend `box_pot`) starts
    neither its box nor its run past the pot's cap (`_refused`)."""
    rows = rows_for(want.ref, ledger)
    if _done(want, rows, ledger):
        _look(want, rows, board, forge, cloud, ledger, cfg, now, res)   # a person's word brings its box back
        return
    tries = _setups(want, rows, ledger)
    if len(tries) >= SETUP_TRIES or tries and tries[-1].data.get("conflict") is not None:
        _forget(rows, ledger)                   # no run will come for this key: the re-run it owed is over
        if tries[-1].data.get("conflict") is not None:      # a later try cannot fix a conflict: its builder can
            _conflict(want, tries[-1].data["conflict"], board, ledger, now, res, policy, register)
        return
    if tries and now - tries[-1].at < RETRY_AFTER:
        return
    row = _current(rows)
    job = row.data.get("job") if row else None
    owed = (row.data.get("rerun") if not job else None) if row else _inherit(rows, ledger)
    if owed and now < datetime.fromisoformat(owed["at"]):
        res.running.append(want.ref)            # held until its re-run is due, whatever changed on the change since
        return
    again = owed if owed and (owed["key"] == want.key
                              or _clean(want, owed["sha"], owed["key"], owed.get("own"), cfg)) else None
    if owed and again is None:                  # the change or its ask moved since: a check of its own, no re-run
        if row is not None:
            row.data["rerun"] = None
            ledger.put(row)
        else:
            _forget(rows, ledger)
    ran: Want | None = None
    try:
        if job and not job.get("look") and (job["key"] == want.key
                                            or _clean(want, job["sha"], job["key"], job.get("own"), cfg)):
            ran = want if job["key"] == want.key else replace(want, sha=job["sha"])
            verdict = _collect(ran, row, job, cloud, ledger, now)
            if verdict is None:
                res.running.append(want.ref)
            elif not _rerun(want, ran, row, job, verdict, rows, board, ledger, cfg, now, res):
                _verdict(want, row, verdict, board, ledger, now, res)
            return
        if job:
            _replace(want, row, job, board, ledger, now, res)
        last = _last(rows)
        if last and last[1]["passed"] and _clean(want, last[1]["sha"], last[1]["key"], last[1].get("own"), cfg):
            _carry(want, last[0], last[1], board, ledger, now, res)
            return
        paid = spend.box_pot(want.command, policy) if policy is not None else None
        if paid and _refused(want, paid, policy, board, ledger, now, res):
            return
        if row is None:
            row = _plan(want, rows, now, ledger)
            if again:                           # the re-run a box that went down owed is this row's now
                row.data["rerun"] = again
                ledger.put(row)
                _forget(rows, ledger)
        if row.state == PLANNED and _running(ledger) >= cfg.max_boxes:
            _waits(want, row, cfg, board, ledger, now, res)
            return
        _begin(want, row, len(tries) + 1, board, forge, cloud, ledger, cfg, now, res, again, policy if paid else None)
    except Later:
        return                                  # the change's merge is not made yet: a later pass reads it
    except Setup as s:
        if ran is not None and ran is not want:
            row.data["job"] = None              # the check of the commit before the update ends with it
            ledger.put(row)
        _setup(want, row, s, len(tries) + 1, board, ledger, now, res)
        if isinstance(s, Conflicted):
            _conflict(want, s.files, board, ledger, now, res, policy, register)


def _conflict(want: Want, files: list[str], board, ledger: Ledger, now: datetime, res: BoxResult, policy,
              register) -> None:
    """The change does not merge onto its base, so no box check can run at its head: the Integrator's recovery job for
    that head, once (core.integrator `recover`, the mark `recovery:<ref>`), so its builder resolves the conflict and
    its new head is checked. Asked again on a later pass while the board refused it; never for a release candidate,
    which is its base's own commit, or without the team's rules."""
    if want.candidate or policy is None or register is None:
        return
    from mandately.core import integrator       # core.integrator reads core.gate, which reads this module
    _, failed = integrator.recover(want.ref, want.sha, want.issue, files, board, policy, ledger, register, now)
    res.errors.extend(f"{want.ref}: {line}" for line in failed)


def recovering(want: Want, ledger: Ledger) -> bool:
    """Is the check's last setup failure a conflict with its base, whose recovery job stands at its head (`_conflict`)?
    Then its builder resolves it: core.health's `box_setup` leaves it out, as nothing waits on Mandately."""
    tries = setups(want, ledger)
    from mandately.core import integrator
    return bool(tries) and tries[-1].data.get("conflict") is not None and \
        ledger.marks(integrator.RECOVERY + want.ref).get(integrator.RECOVERY + want.ref) == want.sha


# --- a failed check that runs again ------------------------------------------------------------------------------
RERUN_SLACK = timedelta(hours=1)        # a re-run not started this long after it was due holds its box no longer


def _inherit(rows: list[Row], ledger: Ledger) -> dict | None:
    """The re-run the change's last box owed when it went down (a person's `done`, its limit): the next box runs it
    when it is due, so it is neither lost nor counted as run."""
    closed = [r for r in rows if r.closed is not None]
    last = max(closed, key=lambda r: r.closed) if closed else None
    return last.data.get("rerun") if last is not None else None


def _forget(rows: list[Row], ledger: Ledger) -> None:
    """Take the owed re-run off every row of the change that still keeps one."""
    for r in rows:
        if r.data.get("rerun"):
            r.data["rerun"] = None
            ledger.put(r)


def _owes(row: Row, now: datetime) -> bool:
    """Does the box still wait for a re-run: one is owed and its time, with RERUN_SLACK, is not past?"""
    owed = row.data.get("rerun")
    return bool(owed) and now < datetime.fromisoformat(owed["at"]) + RERUN_SLACK

def _rerun(want: Want, ran: Want, row: Row, job: dict, v: "Verdict", rows: list[Row], board, ledger: Ledger,
           cfg: boxes.Settings, now: datetime, res: BoxResult) -> bool:
    """Whether the check `ran`, which failed, runs again and so gives no verdict now (`cloud.reruns`, the first row its
    `verify`'s output matches): one line on the issue, a `minter.rerun` transition on the box's row, and the row's
    `rerun`, which `_check` starts once it is due and the sweep keeps the box for. A row whose re-runs are used leaves
    the FAIL to stand, saying so (`v.again`). The control plane's rule (tools/boxminter.py): a RATE-LIMITED run is
    held to the time it names and runs again by itself (:145, :1019, :3077), a SETUP-FAIL once, 5 minutes later
    (:160, :3088), and a leg that failed only on the network once (:2832, :3106); none is a verdict or wakes anyone."""
    if v.ran is None or v.ran.exit == 0:
        return False
    from mandately.core import selection
    # read by `decide` (STK-3630): a row for a release candidate's check alone (`only`), or a change's, is the fact
    # `candidate`; its pattern over the check's output is a text read the row declares
    reruns = [{"when": [] if r.only is None else ["candidate" if r.only == "candidate" else "not candidate"],
               "then": (r, hit)} for r in cfg.reruns if (hit := r.hit(v.ran.output)) is not None]
    got = selection.decide([*reruns, {"when": [], "then": None}], {"candidate": ran.candidate})[0]
    if got is not None:
        rule, hit = got
        slug = _slug(rule.name)
        n = sum(1 for r in rows for t in ledger.transitions(r.id)
                if t.rule == "minter.rerun" and t.data.get("key") == ran.key and t.data.get("row") == slug)
        if rule.times is not None and n >= rule.times:
            v.again = (f"It failed on {rule.name} again after {_times(n, 're-run')}, so this FAIL stands."
                       + (f" {rule.then}" if rule.then else ""))
            return False
        at = max(now + timedelta(minutes=rule.after_min), _named_time(hit) or now)
        said = _inline((redact.text(hit.group(0))[0].strip().splitlines() or [""])[0])[:200]
        row = ledger.get(row.id) or row
        row.data.update(job=None, last_use=now.isoformat(),
                        rerun={"key": ran.key, "sha": ran.sha, "own": job.get("own"), "row": rule.name, "n": n + 1,
                               "at": at.isoformat()})
        ledger.put(row)
        left = None if rule.times is None else rule.times - n - 1
        ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                                 event=f"box:{ran.key}#rerun:{slug}:{n + 1}", verdict="record", rule="minter.rerun",
                                 data={"key": ran.key, "row": slug, "n": n + 1, "at": at.isoformat()},
                                 reason=f"No verdict for {ran.at}: `verify` failed (exit {v.ran.exit}) on {rule.name} "
                                        f"(`{said}`). It runs again at {at.isoformat()}."))
        _post(ran.issue, rerun_line(ran, v.ran.exit, rule.name, said, at, now, left, v.ran.output), {}, board, row,
              ledger, res)
        res.again.append(want.ref)
        return True
    return False


def rerun_line(want: Want, exit: int, name: str, said: str, at: datetime, now: datetime, left: int | None,
               tail: str = "") -> str:
    """The line a first run gets on its issue when it runs again. `left`: the re-runs the row still gives after this
    one, None when it gives one each time."""
    when = "on the next pass" if at <= now else f"after {at.astimezone(timezone.utc):%H:%M} UTC and not before"
    after = ("A pass then is the verdict." if left is None else
             "A pass then is the verdict, and a failure then is the FAIL." if left == 0 else
             f"A pass then is the verdict; it may run again {_times(left, 'more time')} for this before a failure "
             "is the FAIL.")
    return (f"No box verdict yet for {want.at}: its check failed (exit {exit}) on {name}: `{said}`. This is not a "
            f"FAIL. It runs again by itself {when}. {after}" + _output(tail))


def _times(n: int, noun: str) -> str:
    return f"{n} {noun}" + ("" if n == 1 else "s")


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "row"


def _named_time(hit: re.Match) -> datetime | None:
    """The UTC time a `match` names in its group `at` (`2026-12-07 10:30`); None without one, or one not a time."""
    text = hit.groupdict().get("at") if "at" in hit.re.groupindex else None
    try:
        return datetime.strptime(text.strip(), "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc) if text else None
    except ValueError:
        return None


# --- a person's look ---------------------------------------------------------------------------------------------
# `ready` on a change's issue holds its test box for the person who said it, `done` or `ok` ends that, and a box that
# went down comes back for them. Ported from the control plane (tools/boxminter.py, STK-2555): box_claim :848 (the
# newest `ready` by a person who may accept, said since the issue's box last went down; its end is their own `done` or
# `ok` after it), claim_hold :877 (held `hold_hours` from when the box is up and never before the `ready`; then one
# reminder; down CLAIM_GRACE_H after it unless a `box <hours>` holds the box; `done` takes it down at once, unless a
# `box <hours>` came after it), plan :1052-1072 (a held box never goes down idle, and lives to the hold's end and its
# grace past `max_hours`) and :1224 (a `ready` or a `box <hours>` brings back a box that is down). Its 24-hour
# `acceptance` idle budget (:80, policy/pickup.yml:148) was read for a box no rule made any more (kind :801: a held box
# skips the idle rule, :1102), so it is no row here.
READY, DONE, OK = "box.ready", "box.done", "box.ok"
LOOK_RIGHT = "accept"           # who may hold a box for a look: the people who may answer a `test` ask, else the owner
LOOK_WORDS = {"ready": READY, "done": DONE, "ok": OK}


@dataclass(frozen=True)
class Claim:
    """A person's hold on an issue's box: their `ready`, and what ended it."""
    by: str
    at: datetime
    event: str
    end: str | None = None              # DONE or OK, by the same person after it
    end_at: datetime | None = None
    box_at: datetime | None = None      # the newest standing `box <hours>` on the issue


def _rows_of(issue: str, ledger: Ledger, ref: str | None = None) -> list[Row]:
    """The issue's box rows, open and closed, never a person's own: all of them, or those of one change (`ref`, the
    row's first ref)."""
    return [r for r in ledger.rows(kind="box") if not r.data.get("personal")
            and str(r.data.get("issue") or "").upper() == issue.upper() and (ref is None or r.refs[:1] == [ref])]


def _down_at(issue: str, ledger: Ledger, ref: str | None = None) -> datetime | None:
    """When a box of the issue (of its change `ref`) last went down; None when none has. Only a box that was up for
    its check or a look counts: a row dropped before its box started, and one being readied for a look that never
    was, took no box down that a `ready` held."""
    return max((r.closed for r in _rows_of(issue, ledger, ref) if r.closed is not None and r.state != DROPPED
                and not (r.data.get("look") and not r.data.get("ready_at"))), default=None)


def claim_of(issue: str, ledger: Ledger, ref: str | None = None) -> Claim | None:
    """The hold a person's `ready` gives the box of the issue's change `ref` now: the newest standing one said since a
    box of that change last went down, and not before that change had a box at all. One said before is over for good:
    its box went down, and it holds no later one; one said on an issue whose change had no box yet holds none that
    comes later. Without `ref`, any of the issue's changes."""
    refs = sorted({r.refs[0] for r in _rows_of(issue, ledger) if r.refs}) if ref is None else [ref]
    got = [c for c in (_claim(issue, ledger, x) for x in refs) if c is not None]
    return max(got, key=lambda c: c.at) if got else None


def _claim(issue: str, ledger: Ledger, ref: str) -> Claim | None:
    rows = _rows_of(issue, ledger, ref)
    if not rows:
        return None
    since, first = _down_at(issue, ledger, ref), min(r.opened for r in rows)
    said = [t for t in ledger.transitions(f"board:{issue}") if t.verdict == "proceed"
            and t.rule in (READY, DONE, OK, HOURS)]
    ready = [t for t in said if t.rule == READY and t.at >= first and (since is None or t.at > since)]
    if not ready:
        return None
    r = max(ready, key=lambda t: t.at)
    ends = sorted((t.at, t.rule) for t in said if t.rule in (DONE, OK) and t.actor == r.actor and t.at > r.at)
    return Claim(r.actor, r.at, r.event, ends[0][1] if ends else None, ends[0][0] if ends else None,
                 max((t.at for t in said if t.rule == HOURS), default=None))


def claim_hold(claim: Claim | None, row: Row, now: datetime, cfg: boxes.Settings) -> tuple[str, datetime | None] | None:
    """Where an up box stands under a person's `ready`: None (no hold: no `ready`, it ended with an `ok`, or a
    `box <hours>` came after their `done` and holds the box instead), ("done", None) (their `done` came while this box
    was up: down at once), or ("held", until), ("remind", until) or ("over", until): held until `until`, then one
    reminder, then down `grace_hours` after it."""
    if claim is None or row.state != UP:
        return None
    life = datetime.fromisoformat(row.data.get("ready_at") or row.data["created"])
    if claim.end == DONE:
        if claim.box_at is not None and claim.box_at > claim.end_at:
            return None
        return ("done", None) if claim.end_at > life else None
    if claim.end:
        return None
    mine = row.data.get("claim") or {}
    if mine.get("event") == claim.event and mine.get("reminded"):
        end = datetime.fromisoformat(mine["reminded"]) + timedelta(hours=cfg.grace_hours)
        return ("over", end) if now >= end else ("held", end)
    until = max(claim.at, life) + timedelta(hours=cfg.hold_hours)
    return ("remind", until) if now >= until else ("held", until)


def _hold(row: Row, claim: Claim, hold: tuple[str, datetime | None], cloud: Cloud, board, policy,
          cfg: boxes.Settings, now: datetime, ledger: Ledger, res: BoxResult) -> None:
    """Say a hold where the person said `ready`, once each: that the box is theirs, once it is up, and that the hold
    ran out. The box's `until` moves to the hold's end and its grace when that is later."""
    mine = row.data.get("claim") or {}
    issue = str(row.data.get("issue") or "").upper()
    tz = getattr(policy, "tz", None) or timezone.utc
    if mine.get("event") != claim.event:
        if row.data.get("look") and not row.data.get("ready_at"):
            return                              # still being readied for them: said once it is up
        end = hold[1] + timedelta(hours=cfg.grace_hours)
        row.data["claim"] = {"event": claim.event, "by": claim.by, "at": claim.at.isoformat()}
        if end > _until(row, cfg):
            row.data["until"] = end.isoformat()
        row.updated = max(row.updated, now)
        ledger.put(row)
        text = (f"The test box of {issue} is {claim.by}'s until {control.clock(hold[1], tz)}: {said_hours(cfg.hold_hours)} "
                f"from when it was up.{_reach(row, cloud, cfg)} Say `done` when you have finished, and it goes "
                "down; `box <hours>` keeps it longer.")
        ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                                 event=f"{row.id}#held@{claim.event}", verdict="record", rule="minter.held",
                                 reason=text))
        _post(issue, text, {}, board, row, ledger, res)
    elif hold[0] == "remind":
        end = now + timedelta(hours=cfg.grace_hours)
        row.data["claim"] = {**mine, "reminded": now.isoformat()}
        if end > _until(row, cfg):
            row.data["until"] = end.isoformat()
        row.updated = max(row.updated, now)
        ledger.put(row)
        text = (f"{claim.by}'s hold on the test box of {issue} ran out. The box goes down at {control.clock(end, tz)} "
                "unless you say `box <hours>` here; `done` takes it down now.")
        ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                                 event=f"{row.id}#reminded@{claim.event}", verdict="record", rule="minter.reminded",
                                 reason=text))
        _post(issue, text, {}, board, row, ledger, res)


def _hold_of(row: Row, ledger: Ledger, now: datetime, cfg: boxes.Settings) -> tuple[str, datetime | None] | None:
    """`claim_hold` for the box row's own change."""
    return claim_hold(claim_of(str(row.data.get("issue") or ""), ledger, row.refs[0] if row.refs else None), row, now,
                      cfg)


def _reach(row: Row, cloud: Cloud, cfg: boxes.Settings) -> str:
    """How the person reaches the box, as the team wrote it in `cloud.look`; else the box's name."""
    name, box = str(row.data.get("name") or ""), str(row.data.get("id") or "")
    if not cfg.look:
        return f" It is box {name}."
    address = ""
    machine = getattr(cloud, "machine", None)
    if "{address}" in cfg.look and callable(machine):
        try:
            address = str((machine(box) or {}).get("address") or "")
        except Exception:  # noqa: BLE001 - an address the cloud cannot give is left out, never a failed pass
            address = ""
    said = cfg.look
    for key, value in (("name", name), ("id", box), ("address", address or "(no address yet)"),
                       ("issue", str(row.data.get("issue") or ""))):
        said = said.replace("{" + key + "}", value)
    return f" {said.strip()}"


DONE_LINE = "its look is finished (`done`); its verdict stays, and `ready` brings the box back"
OVER_LINE = ("the hold from `ready` ran out and no `done` came after the reminder; its verdict stays, and `ready` "
             "brings the box back")


def _asked(issue: str, ledger: Ledger, now: datetime, ref: str | None = None) -> tuple[str, str, str] | None:
    """The standing word that wants the box of the issue's change `ref` back: (its event, who said it, the word), said
    since a box of that change last went down. A `ready` not ended, else a `box <hours>` whose hours still run."""
    claim = claim_of(issue, ledger, ref)
    if claim is not None and claim.end is None:
        return claim.event, claim.by, "ready"
    since = _down_at(issue, ledger, ref)
    best = None
    for t in ledger.transitions(f"board:{issue}"):
        h = t.data.get("hours") if t.rule == HOURS and t.verdict == "proceed" else None
        if h is not None and (since is None or t.at > since) and t.at + timedelta(hours=h) > now \
                and (best is None or t.at > best.at):
            best = t
    return (best.event, best.actor, f"box {best.data['hours']}") if best else None


def _look(want: Want, rows: list[Row], board, forge, cloud: Cloud, ledger: Ledger, cfg: boxes.Settings,
          now: datetime, res: BoxResult) -> None:
    """A person's `ready` or `box <hours>` on an issue whose check is done and whose box went down brings a box back
    with the change's head on it, readied and not checked again: its verdict stands. One step a pass, as a check."""
    row = _current(rows)
    if row is not None and not row.data.get("look"):
        return                                  # its check's box is still up: the sweep holds it
    if row is not None and row.data.get("ready_at"):
        return                                  # readied already
    word = None if row is not None else _asked(want.issue, ledger, now, f"git:{want.ref}")
    if row is None and word is None:
        return
    name = row.data["look"] if row is not None else f"look:{word[0]}"
    look = replace(want, verify=None, shots=None, fixture=None, recheck=name)
    tries = _setups(look, rows, ledger)
    if len(tries) >= SETUP_TRIES:
        if row is not None and row.state != PLANNED:    # given up: its box is no use to anyone, so it goes now
            _delete(cloud, row, "it could not be readied for a look", now, ledger, res)
        elif row is not None:
            _move(row, DROPPED, now, f"{row.id}#dropped", "Its box could not be readied for a look.", ledger,
                  closed=True)
        return
    if tries and now - tries[-1].at < RETRY_AFTER:
        return
    job = row.data.get("job") if row is not None else None
    try:
        if job and job["key"] == look.key:
            if _collect(look, row, job, cloud, ledger, now) is None:
                res.running.append(want.ref)
                return
            row = ledger.get(row.id) or row
            row.data.update(job=None, ready_at=now.isoformat(), last_use=now.isoformat())
            ledger.put(row)
            ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                                     event=f"box:{look.key}#ready", verdict="record", rule="minter.ready",
                                     reason=f"Box {row.data.get('name')} is up with {want.at} on it, for a person's "
                                            "look. No check ran: the verdict it has stands."))
            hours = held_until(row, ledger)
            if hours is not None and hours[0] > now and _hold_of(row, ledger, now, cfg) is None:
                # a `ready` that holds it gets its own line from the sweep (`_hold`)
                _post(want.issue, f"The test box of {want.issue.upper()} is back up with {want.at} on it."
                                  f"{_reach(row, cloud, cfg)} It stays up as the `box <hours>` on this issue says.",
                      {}, board, row, ledger, res)
            return
        if row is None:
            row = _plan(look, rows, now, ledger, look=name,
                        why=f"{word[1]} said `{word[2]}` on {want.issue}, whose box went down: one comes back with "
                            f"{want.at} on it, for a look.")
        if row.state == PLANNED and _running(ledger) >= cfg.max_boxes:
            _waits(look, row, cfg, board, ledger, now, res)
            return
        _begin(look, row, len(tries) + 1, board, forge, cloud, ledger, cfg, now, res)
    except Later:
        return
    except Setup as s:
        _setup(look, row, s, len(tries) + 1, board, ledger, now, res)


def _last(rows: list[Row]) -> tuple[Row, dict] | None:
    """The change's latest verdict, with the box row that keeps it: what `_record` keeps as the row's `verdict`."""
    got = [(r, r.data["verdict"]) for r in rows if isinstance(r.data.get("verdict"), dict)]
    return max(got, key=lambda x: x[1]["at"]) if got else None


def _unexpected(want: Want, err: Exception, board, ledger: Ledger, now: datetime, res: BoxResult) -> None:
    """An error in Mandately itself during one change's check: a line in `res.errors`, and a setup failure for that
    change, counted toward its tries and never a FAIL, so the pass goes on and a later one tries again."""
    said = (redact.text(str(err))[0].strip().splitlines() or [""])[0][:200]
    why = f"an error in Mandately itself ({type(err).__name__}" + (f": {said})" if said else ")")
    res.errors.append(f"{want.ref}: {why}")
    try:
        rows = rows_for(want.ref, ledger)
        row = _current(rows) or _plan(want, rows, now, ledger)
        _setup(want, row, Setup(why), len(_setups(want, rows, ledger)) + 1, board, ledger, now, res)
    except Exception as again:  # noqa: BLE001 - the ledger did not take it either: the line in errors stands
        res.errors.append(f"{want.ref}: could not record that on the ledger ({again})")


def _shots(want: Want) -> list[boxes.Shot]:
    try:
        return boxes.parse_shots(want.shots) if want.shots else []
    except ValueError as e:
        raise Setup(f"{e}. Fix it in the issue's metadata") from e


def _begin(want: Want, row: Row, n: int, board, forge, cloud: Cloud, ledger: Ledger, cfg: boxes.Settings,
           now: datetime, res: BoxResult, again: dict | None = None, paid=None) -> None:
    """Start the change's box, or, once it has booted, put the commit's files on it and start the check there, on its
    own: every call returns in seconds. A box of the team's own image (`cloud.setup`) is asked for before any file is
    read, and its files are read once it takes a script: a compose box reads its compose file first, to refuse what no
    box can run before one is paid for. `again`: the re-run this start is (the row's `rerun`), which keeps the output
    of the run before it on the box. `paid`: the rules, when a pot pays for the check: each run that starts is one
    `spend` row against it (core.spend `box_run`). No check starts on the tree the change's last pass ran on: that
    pass is this head's too (`_same_tree`)."""
    shots = _shots(want)
    archive: bytes | BinaryIO | None = None
    try:
        base: tuple[str, ...] | None = None
        if cfg.setup is not None:
            tpl = boxes.own(cfg)
            if shots and tpl.web is None:
                raise Setup("a box made from your own image has no compose file to find the shots' port in. Name the "
                            "port in `cloud.web`")
        else:
            archive, base, tpl = _template(want, forge, cfg)
            if shots and tpl.web is None:
                raise Setup(f"{tpl.compose} publishes no fixed port for the shots to read. Name one in `cloud.web`")
        if row.state == PLANNED:
            _start(want, row, tpl, cloud, ledger, cfg, now, res)
            return                                  # the box boots; a later pass starts the check on it
        box, token = row.data["id"], secrets.token_hex(6)
        try:
            if again:
                cloud.run(box, KEEP_LAST, RUN_SECONDS)   # the output of the run before it, for `$MANDATELY_RERUN_OF`
            cloud.run(box, STOP, RUN_SECONDS)       # a check still running there stops, and its files go
            if archive is None:
                archive, base = _files(want, forge, cfg)
            if same := _same_tree(want, base, ledger, cfg):
                _carry(want, *same, board, ledger, now, res)
                return
            cloud.put(box, archive, "incoming/repo")
            framed, files, unframed = _base_of(want, base, shots, forge, ledger, cfg)
            try:
                if files is not None:
                    cloud.put(box, files, "incoming/before")
            finally:
                _close(files)
            script = job_script(want, tpl, row.data.get("compose"), token, again["row"] if again else None,
                                before=files is not None)
            measured = look_plan(cfg, Members(archive) if cfg.tokens else None) if shots else None
            cloud.put(box, _kit(tpl, shots, script, measured, box_paths(want, ledger)), "incoming/kit")
            started = cloud.run(box, START, RUN_SECONDS)
        except NotReady:
            if now - datetime.fromisoformat(row.data["created"]) < BOOT_LIMIT:
                return                              # still booting
            _delete(cloud, row, f"it took no script for {_minutes(BOOT_LIMIT)}", now, ledger, res)
            raise Setup(f"the box did not start within {_minutes(BOOT_LIMIT)}") from None
        except BoxLost as e:
            _move(row, LOST, now, f"{row.id}#lost", f"Box {row.data.get('name')} was lost before a check ({e}).",
                  ledger, closed=True)
            raise Setup(f"the box was lost before the check started ({e})") from e
        except (Setup, Later, WritesOff, NotImplementedError, NotAllowed):
            raise
        except Exception as e:  # noqa: BLE001 - a box that did not answer is a setup failure, tried again
            raise Setup(f"the box did not answer ({e})") from e
        if started.exit != 0:
            raise Setup(f"the check did not start on the box (exit {started.exit})", started.output)
        until = now + timedelta(seconds=job_seconds(want, tpl.setup_timeout if tpl.setup is not None else None)
                                + (before_seconds(tpl) if files is not None else 0))
        job = {"key": want.key, "sha": want.sha, "at": want.at, "issue": want.issue, "token": token, "try": n,
               "started": now.isoformat(), "until": until.isoformat()}
        if tpl.setup is not None:
            job.update(start="setup", setup_timeout=tpl.setup_timeout)
        if base:
            job["base"] = list(base)
        if framed or unframed:
            job["before"] = {"sha": framed, **({"why": unframed} if unframed else {})}
        if want.own:
            job["own"] = want.own
        look = want.command is None and not want.shots      # a box readied for a person's look: no check runs
        if look:
            job["look"] = True
        if again:
            job["rerun"] = {"row": again["row"], "n": again["n"]}
        row.data.update(compose=tpl.compose, last_use=now.isoformat(), job=job, rerun=None)
        if not look:
            row.data.pop("look", None)              # the row is its check's from here
            row.data.pop("ready_at", None)
        ledger.put(row)
        what = (f"Started readying box {row.data.get('name')} with {want.at} on it, for a person's look" if look else
                f"Started the check of {want.at} on box {row.data.get('name')}")
        how = f", the re-run after {again['row']}" if again else ""
        event = f"box:{want.key}#started:{n}" + (f":rerun:{again['n']}" if again else "")
        ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                                 event=event, verdict="record", rule="minter.started",
                                 data={"key": want.key, "n": n, **({"rerun": again["n"]} if again else {}),
                                       **({"setup_timeout": tpl.setup_timeout} if tpl.setup is not None else {})},
                                 reason=f"{what}{how}, try {n} of {SETUP_TRIES}. Its result is read by "
                                        f"{until:%H:%M} UTC at the latest."))
        res.started += 1
        got = spend.box_pot(want.command, paid) if paid is not None and not look else None
        if got:
            spend.box_run(want.issue, event, got[0], got[1], f"the box check of {want.at}", paid, ledger, now)
    finally:
        _close(archive)


def _base_of(want: Want, base: tuple[str, ...] | None, shots: list[boxes.Shot], forge, ledger: Ledger,
             cfg: boxes.Settings) -> tuple[str | None, bytes | BinaryIO | None, str | None]:
    """(the base commit whose shots are framed first, its files, why they are not) for `cloud.before` (STK-4844): a
    change whose look is asked (core.gate `visual`) and which frames shots, at the commit it was merged onto
    (`cloud.merged`), else its base branch's tip (the forge's `main_checks`). All None when nothing is framed before."""
    from mandately.core import gate
    if not cfg.before or not shots or want.candidate or not gate.visual(f"board:{want.issue}", ledger):
        return None, None, None
    sha = base[1] if base else None
    try:
        sha = sha or ((forge.main_checks(want.repo) or {}).get("sha") if offers(forge, "main_checks") else None)
    except Exception as e:  # noqa: BLE001 - the check goes on without its frames before
        return None, None, f"its base branch's tip could not be read ({e})"
    if not sha:
        return None, None, "its base branch's tip is not known"
    if not offers(forge, "tree"):
        return str(sha), None, "this git connection cannot give a commit's files"
    try:
        return str(sha), forge.tree(want.repo, str(sha)), None
    except Exception as e:  # noqa: BLE001 - the check goes on without its frames before
        return str(sha), None, f"the files of {str(sha)[:12]} could not be read ({e})"


def _close(archive: bytes | BinaryIO | None) -> None:
    """Close a commit's archive that came as a file: a temporary file, which closing deletes (STK-3042 B33)."""
    if archive is not None and not isinstance(archive, bytes):
        archive.close()


def _collect(want: Want, row: Row, job: dict, cloud: Cloud, ledger: Ledger, now: datetime) -> "Verdict | None":
    """The check's result once the box has written it; None while it still runs."""
    box = row.data["id"]
    try:
        done = cloud.get(box, "out/job", JOB_BYTES, only=("done",))
        if (done.get("done") or b"").decode().strip() != job["token"]:
            if now < datetime.fromisoformat(job["until"]):
                return None
            took = datetime.fromisoformat(job["until"]) - datetime.fromisoformat(job["started"])
            raise Setup(f"the check did not finish within {_minutes(took)}")
        state = cloud.get(box, "out/job", JOB_BYTES)   # read whole once the job has ended: no step still writes it
        if job.get("start") == "setup":
            up = _ran(state, "setup")
            if up is None or up.exit != 0:
                raise Setup(_setup_failed(up, int(job.get("setup_timeout") or boxes.SETUP_SECONDS)),
                            up.output if up else "")
        else:
            up = _ran(state, "up")
            if up is None or up.exit != 0:
                raise Setup(f"the services did not become healthy (`docker compose up` exit "
                            f"{up.exit if up else 'unknown'})", up.output if up else "")
        ran = _ran(state, "verify") if want.command else None
        if want.command and ran is None:
            raise Setup("`verify` did not run on the box")
        frames: dict[str, bytes | None] = {}
        results: list[dict] = []
        shots = _shots(want)
        if shots:
            took = _ran(state, "shots") or Ran(-1, "")
            frames = cloud.get(box, "out/shots", MAX_FRAME_BYTES)
            try:
                results = json.loads((frames.pop("result.json", None) or b"").decode())
                assert isinstance(results, list) and len(results) == sum(len(s.widths) for s in shots)
            except (ValueError, AssertionError):
                raise Setup(f"the shots did not run (exit {took.exit})", took.output) from None
        before = _before(job, state, shots, cloud, box, frames)
        said = (state.get("verify.said") or b"").decode("utf-8", "replace") if want.command else ""
        files, left = _out(cloud, box, frames, (said, ran.output) if ran else None, failed=bool(ran and ran.exit))
    except NotReady:
        return None                             # the box is restarting: its result is read on a later pass
    except BoxLost as e:
        _move(row, LOST, now, f"{row.id}#lost", f"Box {row.data.get('name')} was lost during a check ({e}).",
              ledger, closed=True)
        raise Setup("the box was lost during the check") from e
    except (Setup, WritesOff, NotImplementedError, NotAllowed):
        raise
    except Exception as e:  # noqa: BLE001 - a box that did not answer is a setup failure, tried again
        raise Setup(f"the box did not answer ({e})") from e
    finally:
        if row.state == UP:
            row.data["last_use"] = now.isoformat()
            ledger.put(row)
    base = job.get("base")
    return Verdict(want, ran, results, frames, files, tuple(map(str, base)) if base else None, left=left,
                   before=before)


def _before(job: dict, state: dict[str, bytes | None], shots: list[boxes.Shot], cloud: Cloud, box: str,
            frames: dict[str, bytes | None]) -> dict | None:
    """What the `before` step framed (`cloud.before`): {sha, shots (its result.json), why (when it framed nothing)},
    its frames added to `frames` as `before/<name>`; None when the check framed nothing before. A step that failed is
    said, and fails nothing of the check."""
    asked = job.get("before")
    if not asked:
        return None
    if asked.get("why"):
        return {"sha": asked.get("sha"), "shots": [], "why": asked["why"]}
    took = _ran(state, "before")
    if took is None or took.exit != 0:
        how = "it did not run" if took is None else "its services were not readied" if took.exit == 3 else \
            f"its shots did not run (exit {took.exit})"
        return {"sha": asked.get("sha"), "shots": [], "why": f"the base commit was not framed: {how}"}
    got = cloud.get(box, BEFORE, MAX_FRAME_BYTES)
    try:
        results = json.loads((got.pop("result.json", None) or b"").decode())
        assert isinstance(results, list) and len(results) == sum(len(s.widths) for s in shots)
    except (ValueError, AssertionError):
        return {"sha": asked.get("sha"), "shots": [], "why": "the base commit's shots left no result"}
    frames.update({f"before/{n}": b for n, b in got.items() if n.endswith(".png")})
    return {"sha": asked.get("sha"), "shots": results}


def _setup_failed(ran: Ran | None, limit: int) -> str:
    """Why a box of the team's own image was not ready: its `setup` did not run, stopped at its limit, or failed."""
    if ran is None:
        return "`setup` did not run on the box"
    if ran.exit == 124:
        return f"`setup` did not ready the box: it ran past its limit of {limit:,} second" + ("" if limit == 1 else "s")
    return f"`setup` did not ready the box (exit {ran.exit})"


def _ran(state: dict[str, bytes | None], step: str) -> Ran | None:
    """What a step of the check did, from the files it left in out/job; None when it did not run."""
    code = state.get(f"{step}.exit")
    if code is None:
        return None
    try:
        exit = int(code.decode().strip())
    except ValueError:
        return None
    return Ran(exit, (state.get(f"{step}.out") or b"").decode("utf-8", "replace"))


def _replace(want: Want, row: Row, job: dict, board, ledger: Ledger, now: datetime, res: BoxResult) -> None:
    """A check still on the box for another commit that this head is no clean update of (`_clean`), or for another
    ask, gives way to this one; when the commit moved, the issue gets one line saying so."""
    row.data["job"] = None
    ledger.put(row)
    moved = job["sha"] != want.sha
    why = (f"the change moved to {want.sha[:12]} during the check of {job['at']}" if moved else
           f"the issue's ask changed during the check of {job['at']}")
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"box:{job['key']}#replaced", verdict="record", rule="minter.replaced",
                             reason=f"No verdict for {job['at']}: {why}. The check of {want.at} starts instead."))
    if moved and not job.get("look"):
        res.setup.append(f"{want.ref}: {why}")
        _post(job["issue"], moved_line(job["at"], want), {}, board, row, ledger, res)


def moved_line(old: str, want: Want) -> str:
    if want.candidate:
        return (f"No box verdict for {old}: the release candidate of {want.ref.removeprefix(CANDIDATE)} moved to "
                f"{want.sha[:12]} during the check. This is not a FAIL. Mandately checks {want.at} instead.")
    return (f"No box verdict for {old}: the change moved to {want.sha[:12]} during the check. This is not a FAIL. "
            f"Mandately checks {want.at} instead.")


def _minutes(d: timedelta) -> str:
    n = round(d.total_seconds() / 60)
    return f"{n:,} minute" + ("" if n == 1 else "s")


def job_seconds(want: Want, setup: int | None = None) -> int:
    """How long the check may run on the box before a pass gives up on it: each step's limit, and a margin. `setup`:
    the limit of a box of the team's own image's `setup`, which runs in place of the compose steps."""
    start = setup + 60 if setup is not None else boxes.WAIT_SECONDS + UP_SECONDS
    return start + (want.timeout + 60 if want.command else 0) + (SHOTS_SECONDS if want.shots else 0) + 300


def _files(want: Want, forge, cfg: boxes.Settings) -> tuple[bytes | BinaryIO, tuple[str, ...] | None]:
    """The files the check runs on, as a tar archive (a file the caller closes, or bytes), and (the base branch, its
    commit, the merged files' tree where the forge names it) when they are the change merged onto it (`cloud.merged`).
    Raises Later while the forge has not made that merge yet, and Setup when it cannot."""
    if cfg.merged and not want.candidate:       # a release candidate is the default branch's own commit
        if not offers(forge, "merged_tree"):
            raise Setup("this git connection cannot give a change merged onto its base, so `cloud.merged` cannot be "
                        "checked")
        if want.number is None:
            raise Setup(f"{want.ref} names no pull request number, so its merge cannot be read")
        try:
            got = forge.merged_tree(want.repo, want.number, want.sha)
        except Conflict as e:
            raise Conflicted(str(e).rstrip("."), e.files) from e
        except ValueError as e:
            raise Setup(str(e).rstrip(".")) from e
        except Exception as e:  # noqa: BLE001 - a merge that cannot be read is a setup failure
            raise Setup(f"could not read {want.at} merged onto its base ({e})") from e
        if got is None:
            raise Later()
        archive, *base = got
        return archive, tuple(base)
    if not offers(forge, "tree"):
        raise Setup("this git connection cannot give a commit's files, so nothing can go on a box")
    try:
        return forge.tree(want.repo, want.sha), None
    except Exception as e:  # noqa: BLE001 - a commit that cannot be read is a setup failure
        raise Setup(f"could not read the files of {want.at} ({e})") from e


def _template(want: Want, forge, cfg: boxes.Settings
              ) -> tuple[bytes | BinaryIO, tuple[str, ...] | None, boxes.Template]:
    archive, base = _files(want, forge, cfg)
    try:
        files = Members(archive)
        path = boxes.find_compose(set(files), cfg)
        return archive, base, boxes.template(path, files, cfg)
    except boxes.Refused as e:
        _close(archive)
        raise Setup(str(e)) from e
    except BaseException:
        _close(archive)
        raise


class Members(Mapping[str, bytes]):
    """The regular files in a tar archive, by their path, each read only when it is asked for: the template reads a
    compose file and an env file, and the commit can hold gigabytes (STK-3042 B33: one team's is 1.36 GB). The archive
    is bytes or a binary file, which stays open; a cloud reads a file from its start whatever this read last."""

    def __init__(self, archive: bytes | BinaryIO) -> None:
        f = io.BytesIO(archive) if isinstance(archive, bytes) else archive
        f.seek(0)
        self._tar = tarfile.open(fileobj=f)
        self._files = {m.name.removeprefix("./"): m for m in self._tar.getmembers() if m.isfile()}

    def __getitem__(self, name: str) -> bytes:
        f = self._tar.extractfile(self._files[name])
        return f.read() if f else b""

    def __iter__(self) -> Iterator[str]:
        return iter(self._files)

    def __len__(self) -> int:
        return len(self._files)


def _start(want: Want, row: Row, tpl: boxes.Template, cloud: Cloud, ledger: Ledger, cfg: boxes.Settings,
           now: datetime, res: BoxResult) -> None:
    """Ask the cloud for the change's box. It returns before the box has booted."""
    name = box_name(row.id)
    until = now + timedelta(hours=cfg.max_hours)
    try:
        box = cloud.create(name, tpl.startup, {**labels(ledger, row.id), COST: cfg.cost, UNTIL: stamp(until)})
    except (WritesOff, NotImplementedError, NotAllowed):
        raise
    except Exception as e:  # noqa: BLE001 - a box that did not start is a setup failure, tried again
        raise Setup(f"the box did not start ({e})") from e
    res.created += 1
    row.data.update(id=box, name=name, template=tpl.hash, created=now.isoformat(), last_use=now.isoformat(),
                    until=until.replace(microsecond=0).isoformat(), cost=cfg.cost)
    made_of = tpl.compose or "your own image, readied by `setup`"
    _move(row, UP, now, f"{row.id}#up", f"Started box {name} ({box}) from the template {tpl.hash} of {made_of}.",
          ledger)


def box_name(row_id: str) -> str:
    return "mandately-" + hashlib.sha256(row_id.encode()).hexdigest()[:10]


def _setup(want: Want, row: Row, s: Setup, n: int, board, ledger: Ledger, now: datetime, res: BoxResult) -> None:
    """Record a setup failure on the box's row. The first one for this key gets one line on the issue, and the last
    try's another, saying no verdict will come."""
    res.setup.append(f"{want.ref}: {s.why}")
    row = ledger.get(row.id) or row
    if (row.data.get("job") or {}).get("key") == want.key:
        row.data["job"] = None                  # the next try starts the check again
        ledger.put(row)
    conflict = {"conflict": s.files} if isinstance(s, Conflicted) else {}
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"box:{want.key}#setup:{n}", verdict="record", rule="minter.setup",
                             data={"key": want.key, "n": n, **conflict},
                             reason=f"No verdict for {want.at}, try {n} of {SETUP_TRIES}: {s.why}."))
    if conflict:
        _post(want.issue, f"No box verdict for {want.at}: {s.why}. This is not a FAIL. Another try cannot fix a conflict, "
              "so Mandately makes none at this commit: the commit that resolves it is checked.", {}, board, row, ledger, res)
    elif n >= SETUP_TRIES:
        _post(want.issue, gave_up_line(want, s.why, s.tail), {}, board, row, ledger, res)
    elif n == 1:
        _post(want.issue, setup_line(want, s.why, s.tail), {}, board, row, ledger, res)


def setup_line(want: Want, why: str, tail: str = "") -> str:
    if want.command is None and not want.shots:     # a box for a person's look: no verdict is owed
        return (f"The test box for a look at {want.at} is not up yet: {why}. Mandately tries again on a later pass, "
                f"up to {SETUP_TRIES} times." + _output(tail))
    return (f"No box verdict yet for {want.at}: {why}. This is not a FAIL. Mandately tries again on a later pass, up "
            f"to {SETUP_TRIES} times for this commit." + _output(tail))


def gave_up_line(want: Want, why: str, tail: str = "") -> str:
    if want.command is None and not want.shots:
        return (f"No test box will come for a look at {want.at}: {why}. That was the last of {SETUP_TRIES} tries. Say "
                "`ready` again to try once more." + _output(tail))
    return (f"No box verdict will come for {want.at}: {why}. That was the last of {SETUP_TRIES} tries, and this is not "
            "a FAIL. To check it again, push a new commit, or give `recheck` a new value in the issue's metadata."
            + _output(tail))


def _output(tail: str) -> str:
    """The last lines of what a step that could not ready the box wrote, redacted, for its line on the issue."""
    text = _tail(tail, SETUP_TAIL_LINES).strip("\n") if tail and tail.strip() else ""
    if not text:
        return ""
    fence = "`" * max(3, max((len(m) for m in re.findall(r"`+", text)), default=0) + 1)
    return f"\n\nIts output's last {SETUP_TAIL_LINES} lines:\n{fence}text\n{text}\n{fence}"


# --- the verdict -------------------------------------------------------------------------------------------------
@dataclass
class Verdict:
    want: Want
    ran: Ran | None                     # verify, when the issue asks for it
    shots: list[dict]                   # one result per route and width
    frames: dict[str, bytes | None]
    files: dict[str, bytes]             # what goes on the verdict: the shots' frames and what verify left in
    #                                     $CHECK_OUT, within the limits (`_pick`), by `shots/<name>` or `check/<name>`
    base: tuple[str, ...] | None = None     # what the change was merged onto, `cloud.merged` (`_files`)
    again: str = ""                     # what a FAIL says of the re-runs it had (`cloud.reruns`), when it had any
    left: list[str] = field(default_factory=list)   # a line for each file left out, and why (`_pick`)
    before: dict | None = None          # the base commit's shots, `cloud.before` (`_before`): {sha, shots, why}

    @property
    def shots_ok(self) -> bool:
        return all(r.get("ok") and not r.get("overflow") for r in self.shots)

    @property
    def passed(self) -> bool:
        return (self.ran is None or self.ran.exit == 0) and self.shots_ok

    @property
    def exit(self) -> int:
        if self.ran is not None and self.ran.exit != 0:
            return self.ran.exit
        return 0 if self.shots_ok else 1


VERIFIED, PASS, FAIL = "Verified on box", "pass", "FAIL"      # a verdict's first line, which `verdict_of` reads


def first_line(v: Verdict, at: datetime) -> str:
    return _first(v.passed, v.exit, v.want.at, at)


def _first(passed: bool, exit: int, where: str, at: datetime) -> str:
    at = at.astimezone(timezone.utc)
    return f"{VERIFIED}: {PASS if passed else FAIL} (exit {exit}) for {where} at {at.day} {at:%B %Y %H:%M} UTC"


def carried_line(ran: str, want: Want) -> str:
    """The line a carried pass's verdict gives after its first: `ran` the commit the check ran at."""
    if want.candidate:
        return (f"Carried over from {ran[:12]}: the check ran at that commit, and this deploy carries the same "
                f"changes at {want.sha[:12]}. Only other deploys' changes merged since.")
    return (f"Carried over from {ran[:12]}: the check ran at that commit, and what a box check reads of this change is "
            f"the same at {want.sha[:12]}.")


def left_line(want: Want) -> str:
    """The line a verdict gives for the parts `verify_with` names that it left out at its head (`apart`)."""
    return (f"Left out at this head: {', '.join(want.left)}, which `verify_with` names, as no change of "
            f"{'theirs' if len(want.left) > 1 else 'its'} touched a file this change touches and a box check reads.")


def _size(n: int) -> str:
    return f"{n} bytes" if n < 1000 else f"{round(n / 1000):,} KB" if n < 1_000_000 else f"{n / 1e6:.1f} MB"


def named(output: str | Sequence[str], names, failed: bool = False) -> list[str]:
    """The files of $CHECK_OUT that `verify`'s output names by their path, as `$CHECK_OUT/<name>`, `${CHECK_OUT}/<name>`
    or the full path on the box (`.../out/check/<name>`), in the order the output first names them: the record the
    check points its reader at, a first part's before a later part's (STK-4232). When the check `failed` and its parts
    printed their PART lines (`_marked`), the files the failing part's own output names go first, in the order it first
    names them, then the rest in the output's order: the failing part's record before a passing part's (STK-5025: on
    STK-4365's verdict six passing parts named 9 files, and the failing e2e part's 3 ranked 10 to 12, none attached).
    The failing part is the last that started, since each part runs only once the one before it passed. A check of one
    part, or one that passed, keeps the output's order. `output` is one text, or several read one after another
    (`verify.said`, then the output's last lines): in each, a part's output runs from its PART line to the next. A
    longer name (`<name>.tmp`) is another file; a full stop after it ends a sentence."""
    texts = [output] if isinstance(output, str) else list(output)
    whole = "\n".join(texts)
    if not whole:
        return []
    root = r"(?:/out/check/|\$\{?CHECK_OUT\}?/)"
    found = {n: re.compile(rf"{root}{re.escape(n)}(?![\w-]|\.\w)") for n in names}
    at = {n: m.start() for n, f in found.items() if (m := f.search(whole))}
    order = sorted(at, key=lambda n: (at[n], n))
    spans = _failing(texts) if failed else []
    mine = {n: min(hits) for n, f in found.items()
            if (hits := [m.start() for a, b in spans if (m := f.search(whole, a, b))])}
    return sorted(mine, key=lambda n: (mine[n], n)) + [n for n in order if n not in mine]


def _failing(texts: Sequence[str]) -> list[tuple[int, int]]:
    """Where the failing part's output is in `texts` joined by newlines: each span from one of its PART lines to the
    next PART line or the end of its text; none when no part printed one. The failing part is the last that started,
    the highest number a PART line gives."""
    marks, at = [], 0
    for t in texts:
        marks.append((at, t, list(PART_AT.finditer(t))))
        at += len(t) + 1
    last = max((int(m.group(1)) for _, _, ms in marks for m in ms), default=None)
    return [(at + m.start(), at + (ms[k + 1].start() if k + 1 < len(ms) else len(t)))
            for at, t, ms in marks for k, m in enumerate(ms) if int(m.group(1)) == last]


def _out(cloud: Cloud, box: str, frames: dict[str, bytes | None], output: str | Sequence[str] | None,
         first: Sequence[str] | None = None, failed: bool = False) -> tuple[dict[str, bytes], list[str]]:
    """The files that go on the verdict and a line for each left out (`_pick`): `frames` the shots' folder, `output`
    what names the files of $CHECK_OUT that go first (`named`: a failing part's before a passing part's when the check
    `failed`, else in the output's order), or None when the check ran no `verify`, and $CHECK_OUT is not read; `first`
    those files instead, a retry's. $CHECK_OUT is listed first, and only what `_pick` keeps is read from the box
    (STK-4281: 200 logs of 5 MB were read whole into the watch's memory, and all left out)."""
    if output is None:
        return _pick({}, lambda names: {}, frames)
    sizes = cloud.files(box, "out/check")
    return _pick(sizes, lambda names: cloud.get(box, "out/check", MAX_FRAME_BYTES, only=names), frames,
                 named(output, sizes, failed) if first is None else first)


def _pick(sizes: Mapping[str, int], read: Callable[[list[str]], Mapping[str, bytes | None]],
          frames_got: dict[str, bytes | None], first: Sequence[str] = ()) -> tuple[dict[str, bytes], list[str]]:
    """The files that go on the verdict, within the limits, and a line for each left out: `sizes` what verify left in
    $CHECK_OUT, each file's bytes by its path (the cloud's `files`), `read` the bytes of those it names (the cloud's
    `get`), `frames_got` the shots' folder. The order, so the limits cut the bulk and not the record: the files in
    `first` (what the output names, in its order, a failing part's first: `named`, STK-5025), then those at the top of
    $CHECK_OUT before those in a folder, then by path, as the control plane's minter did (STK-1250; STK-3042 B34:
    STK-3196's `stk3196-summary.txt` was left out behind 8 per-run files that sort before it). A PNG of $CHECK_OUT is a
    frame, after the shots' frames and within the same MAX_FRAMES, as the control plane's OUT_FRAME was
    (tools/boxminter.py:2579, STK-859; STK-4232). Only the files the limits keep are read, as the control plane's
    `out_plan` read only what it attached (tools/boxminter.py:2593, STK-4281): a text file is known to be one only once
    read, so one that is not makes room for the next."""
    rank = {n: i for i, n in enumerate(first)}
    out: dict[str, bytes] = {}
    left: list[str] = []
    names = sorted(sizes, key=lambda n: (rank.get(n, len(rank)), "/" in n, n))
    pngs = [n for n in names if n.lower().endswith(".png")]
    rest = [n for n in names if not n.lower().endswith(".png")]
    texts, asked, got = 0, set(), {}
    for i, name in enumerate(rest):
        if sizes[name] > MAX_FILE_BYTES:
            left.append(f"`{name}` (over {_size(MAX_FILE_BYTES)})")
            continue
        if texts >= MAX_FILES:
            left.append(f"`{name}` (past the first {MAX_FILES} files)")
            continue
        if name not in asked:
            batch = _round(rest[i:], sizes, MAX_FILES - texts, wide=bool(asked))
            got, asked = read(batch), asked | set(batch)
        data = got.get(name)
        if data is None:
            left.append(f"`{name}` (gone from the box before it was read)")
        elif b"\0" in data or not _utf8(data):
            left.append(f"`{name}` (not text)")
        else:
            out[f"check/{name}"] = redact.text(data.decode())[0].encode()
            texts += 1
    frames = 0
    for name in sorted(n for n in frames_got if n.endswith(".png")):
        data = frames_got[name]
        if data is None:
            left.append(f"`{name}` (over {_size(MAX_FRAME_BYTES)})")
        elif frames >= MAX_FRAMES:
            left.append(f"`{name}` (past the first {MAX_FRAMES} frames)")
        else:
            out[name if name.startswith("before/") else f"shots/{name}"] = data
            frames += 1
    take = [n for n in pngs if sizes[n] <= MAX_FRAME_BYTES][:MAX_FRAMES - frames]
    got = read(take) if take else {}
    for name in pngs:
        if sizes[name] > MAX_FRAME_BYTES:
            left.append(f"`{name}` (over {_size(MAX_FRAME_BYTES)})")
        elif name not in take:
            left.append(f"`{name}` (past the first {MAX_FRAMES} frames)")
        elif got.get(name) is None:
            left.append(f"`{name}` (gone from the box before it was read)")
        else:
            out[f"check/{name}"] = got[name]
    return out, left


def _round(names: Sequence[str], sizes: Mapping[str, int], room: int, wide: bool) -> list[str]:
    """The next files of `names` to read for the verdict's `room` text files left: the first `room` of them within
    MAX_FILE_BYTES; after a read that found one not text (`wide`), as many more as fit in `room` files' bytes, so a
    folder of small binary files takes a few reads, never one a file, and never more than that in memory at once."""
    take, total = [], 0
    for n in (n for n in names if sizes[n] <= MAX_FILE_BYTES):
        if len(take) >= room and (not wide or total + sizes[n] > room * MAX_FILE_BYTES):
            break
        take.append(n)
        total += sizes[n]
    return take


def _utf8(b: bytes) -> bool:
    try:
        b.decode()
        return True
    except UnicodeDecodeError:
        return False


def verdict_text(v: Verdict, at: datetime, files: dict[str, bytes], left: list[str], attached: bool,
                 ran: str | None = None) -> str:
    """The verdict's comment; `ran` the commit the check ran at, when its pass carried over to `v.want`'s head."""
    lines = [first_line(v, at), ""]
    if v.want.candidate:
        lines.append(f"The release candidate of {v.want.ref.removeprefix(CANDIDATE)}: the commit its deploy ships, "
                     "checked before the deploy starts.")
    if ran:
        lines.append(carried_line(ran, v.want))
    if v.base:
        lines.append(f"Checked merged onto {v.base[0]} at {v.base[1][:12]}, as the pull request would merge.")
    if v.again:
        lines.append(v.again)
    if v.ran is not None:
        how = "stopped at its timeout" if v.ran.exit == 124 else f"exit {v.ran.exit}"
        what = ("`fixture`, then `verify`" if v.want.fixture and v.want.verify else
                "`fixture`" if v.want.fixture else "`verify`")
        lines.append(f"{what}: `{_inline(v.want.command or '')}`, {how}.")
        if v.want.parts:
            lines.append(f"Its parts, each run once, one after another: {', '.join(v.want.names)}.")
    if v.want.left:
        lines.append(left_line(v.want))
    if v.shots:
        bad = [r for r in v.shots if not r.get("ok") or r.get("overflow")]
        lines.append(f"Shots: {len(v.shots)} frames, {len(bad) or 'none'} failed"      # and those opened again
                     + (f", {n} opened again." if (n := sum(1 for r in v.shots if r.get("again"))) else "."))
        for r in bad:
            where = r.get("route", "") + (f"#{r['selector']}" if r.get("selector") else "")
            why = r.get("error") or f"the page is wider than the screen ({r.get('width_px')} px)"
            lines.append(f"- `{_inline(where)}` at {r.get('width')} px: {_inline(str(why))}")
        lines += look_lines(v)
    if files:
        names = ", ".join(f"`{n}` ({_size(len(b))})" for n, b in files.items())
        lines.append(f"Attached: {names}." if attached else
                     f"This board takes no attached files, so they stay on the box until its next check: {names}.")
    if left:
        lines.append("Left out: " + ", ".join(left) + ".")
    if v.ran is not None:
        tail = _tail(v.ran.output)
        fence = "`" * max(3, max((len(m) for m in re.findall(r"`+", tail)), default=0) + 1)
        lines += ["", f"The output's last {TAIL_LINES} lines:", f"{fence}text", tail, fence]
    return "\n".join(lines).rstrip() + "\n"


def look_lines(v: Verdict) -> list[str]:
    """What the verdict says for a person's look (STK-4844): what the shots measured, over all its frames, and the
    frames before (`cloud.before`)."""
    got = [r["measures"] for r in v.shots if isinstance(r.get("measures"), dict) and "contrast" in r["measures"]]
    out = []
    if got:
        def frames(test) -> str:
            n = sum(1 for m in got if test(m))
            return f"{n} of {len(got)} frames" if n else "none"
        said = [f"text under AA contrast on {frames(lambda m: m['contrast']['failed'])}",
                f"spacing off the {got[0]['grid']['unit']} px grid on {frames(lambda m: m['grid']['off'])}"]
        if any(m.get("tokens") for m in got):
            said.append(f"colours outside your tokens on {frames(lambda m: (m.get('tokens') or {}).get('off'))}")
        out.append("Measured for the look: " + ", ".join(said) + ". Each frame's detail is in its look kit.")
    if v.before is not None:
        out.append(f"Frames before: {len(v.before['shots'])} of the base commit {str(v.before.get('sha'))[:12]}, "
                   "for the look." if not v.before.get("why") else f"Frames before: none, as {v.before['why']}.")
    return out


def look_of(v: Verdict) -> dict | None:
    """What the box row keeps of a verdict for the look kit (core.look_kit): each frame's result with what it measured,
    the frames before (`cloud.before`) and the names of the files that went on the verdict. None without shots."""
    if not v.shots:
        return None
    keep = ("route", "selector", "width", "file", "ok", "overflow", "width_px", "error", "measures")
    out = {"frames": [{k: r.get(k) for k in keep} for r in v.shots], "files": list(v.files)}
    if v.before is not None:
        out["before"] = {"sha": v.before.get("sha"), "frames": [{k: r.get(k) for k in keep} for r in v.before["shots"]],
                         **({"why": v.before["why"]} if v.before.get("why") else {})}
    return out


def _inline(s: str) -> str:
    return s.replace("`", "'").replace("\n", " ")


def _tail(output: str, lines: int = TAIL_LINES) -> str:
    text = redact.text(output)[0]
    tail = "\n".join(text.rstrip("\n").splitlines()[-lines:])
    return tail[-TAIL_CHARS:] if len(tail) > TAIL_CHARS else tail


def _verdict(want: Want, row: Row, v: Verdict, board, ledger: Ledger, now: datetime, res: BoxResult) -> None:
    """Post and record the verdict of the check `v.want` ran, for `want`, the change's head now. A pass at a commit
    `want`'s head cleanly updates is `want`'s, saying so; a FAIL never carries, and stays the commit's it ran at."""
    ran = v.want
    if ran.sha != want.sha and not v.passed:
        want = ran
    v = replace(v, want=want)
    carried = ran.sha if ran.sha != want.sha else None
    files, left = v.files, v.left
    attached = bool(files) and offers(board, "issues")
    text = verdict_text(v, now, files, left, attached, carried)
    row.data["job"] = None
    ledger.put(row)
    _post(want.issue, text, files if attached else {}, board, row, ledger, res, want.key)
    _record(want, row, first_line(v, now), v.passed, ran.sha, want.at, ledger, now, checked=True,
            lines=failed_lines(v) if want.candidate and not v.passed else None,
            said=failed_lines(v) if not v.passed else None, look=look_of(v), tree=(v.base or ())[2:3])
    if v.passed:
        res.passed += 1
        if carried:
            res.carried.append(want.ref)
    else:
        res.failed += 1


def _carry(want: Want, row: Row, last: dict, board, ledger: Ledger, now: datetime, res: BoxResult) -> None:
    """The pass recorded at an earlier head (`last`, on `row`) is `want`'s too, as `want`'s head cleanly updates it:
    one verdict on the issue naming the commit the check ran at, and no box."""
    line = _first(True, 0, want.at, now)
    _post(want.issue, f"{line}\n\n{carried_line(last['ran'], want)} Its output and files are on the verdict for "
                      f"{last['shown']}.\n", {}, board, row, ledger, res)
    _record(want, row, line, True, last["ran"], last["shown"], ledger, now,
            tree=[last["tree"]] if last.get("tree") else ())
    res.passed += 1
    res.carried.append(want.ref)


FAILED_TAIL = 12               # the output's last lines a failed release candidate's row keeps for the Shipper's wake


def failed_lines(v: Verdict) -> list[str]:
    """What a failed release candidate's box row keeps of its verdict, for the role core.shipper wakes about it (the
    control plane's FAIL mentioned its Conductor with the verdict, tools/boxminter.py:3150-3166): the check and how it
    ended, each shot that failed, and the output's last lines, redacted, which name what failed."""
    out = []
    if v.ran is not None:
        how = "stopped at its timeout" if v.ran.exit == 124 else f"exit {v.ran.exit}"
        out.append(f"`{_inline(v.want.command or '')}`, {how}.")
    for r in v.shots:
        if not r.get("ok") or r.get("overflow"):
            where = r.get("route", "") + (f"#{r['selector']}" if r.get("selector") else "")
            out.append(f"Shot `{_inline(where)}` at {r.get('width')} px: "
                       f"{_inline(str(r.get('error') or 'the page is wider than the screen'))}")
    if v.ran is not None:
        out += [ln for ln in _tail(v.ran.output).splitlines() if ln.strip()][-FAILED_TAIL:]
    return out


def _record(want: Want, row: Row, line: str, passed: bool, ran: str, shown: str, ledger: Ledger, now: datetime,
            checked: bool = False, lines: list[str] | None = None, said: list[str] | None = None,
            look: dict | None = None, tree: Sequence[str] = ()) -> None:
    """The verdict on the ledger: a transition on the box's row and the change's (rule `minter.verdict`, which
    `verdict_of` reads), and the row's `verdict`, which `_last` reads for a later head: the commit the check ran at
    (`ran`), and where its output was posted (`shown`). `checked`: a check ran on the box for this key. `lines`: what a
    failed release candidate's verdict says (`failed_lines`), kept for the Shipper's wake; `said`: a FAIL's, kept on
    the change's transition for the tests it names (`failed_tests`, `again`); `look`: what the shots measured and the
    frames before (`look_of`), kept for the look kit (core.look_kit). `tree`: the merged files' tree the check ran on,
    where the forge names one (`_same_tree`)."""
    row = ledger.get(row.id) or row
    if checked:
        row.data["checks"] = [*row.data.get("checks", []), want.key]
        row.data["sha"] = want.sha
    row.data["verdict"] = {"key": want.key, "sha": want.sha, "own": want.own, "passed": passed, "ran": ran,
                           "shown": shown, "at": now.isoformat(), **({"lines": lines} if lines else {}),
                           **({"ruled": list(want.ruled)} if want.ruled else {}), **({"look": look} if look else {}),
                           **({"left": list(want.left)} if want.left else {}), **({"tree": tree[0]} if tree else {})}
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"box:{want.key}#verdict", verdict="record", rule="minter.verdict", reason=line))
    change = ledger.get(f"git:{want.ref}")
    if change is not None:
        ledger.record(Transition(change.id, now, change.state, BOT.id, BOT.type, from_state=change.state,
                                 event=f"box:{want.key}#verdict", verdict="record", rule="minter.verdict", reason=line,
                                 data={"lines": said} if said else {}))


def _post(issue: str, text: str, files: dict[str, bytes], board, row: Row, ledger: Ledger, res: BoxResult,
          key: str | None = None) -> None:
    """Post on the issue; one the board did not take waits on the box's row, and each pass tries it again. A verdict
    with files keeps their names and its check's key, so the retry reads them from the box again (`_again`)."""
    try:
        if files:
            board.comment_files(issue, text, files)
        else:
            board.comment(issue, text)
        return
    except Exception as err:  # noqa: BLE001 - a post the board refused is tried again on the next pass
        res.errors.append(f"{issue}: the board did not take the post ({err})")
    row = ledger.get(row.id) or row
    entry = {"issue": issue, "text": text}
    if files:
        entry.update(files=list(files), key=key)        # in the order they went on: the record first (B34)
    row.data["unposted"] = [*row.data.get("unposted", []), entry]
    ledger.put(row)


def _repost(board, cloud: Cloud, ledger: Ledger, res: BoxResult) -> None:
    for row in ledger.rows(kind="box"):
        waiting = row.data.get("unposted") or []
        if not waiting:
            continue
        left = []
        for p in waiting:
            try:
                if p.get("files"):
                    text, files = _again(p, row, cloud)
                    if files:
                        board.comment_files(p["issue"], text, files)
                    else:
                        board.comment(p["issue"], text)
                else:
                    board.comment(p["issue"], p["text"])
            except Exception as err:  # noqa: BLE001 - still refused: it waits for the next pass
                res.errors.append(f"{p['issue']}: the board did not take the post ({err})")
                left.append(p)
        row.data["unposted"] = left
        ledger.put(row)


def _again(p: dict, row: Row, cloud: Cloud) -> tuple[str, dict[str, bytes]]:
    """A verdict's text and files for a retry: the files read from the box again while it still holds them, the same
    as the first time (those it attached come first again, as the output's named ones did); else the text says they
    were not attached."""
    checks = row.data.get("checks") or []
    if (row.closed is None and row.state == UP and not row.data.get("job") and checks and checks[-1] == p.get("key")
            and callable(getattr(cloud, "get", None))):
        try:
            first = [n.removeprefix("check/") for n in p["files"] if n.startswith("check/")]
            frames = cloud.get(row.data["id"], "out/shots", MAX_FRAME_BYTES)
            if any(n.startswith("before/") for n in p["files"]):
                frames.update({f"before/{n}": b for n, b in cloud.get(row.data["id"], BEFORE, MAX_FRAME_BYTES).items()
                               if n.endswith(".png")})
            files, _ = _out(cloud, row.data["id"], frames, "", first)
            if sorted(files) == sorted(p["files"]):
                return p["text"], {n: files[n] for n in p["files"]}
        except Exception:  # noqa: BLE001 - files the box no longer gives are named instead
            pass
    return unattached(p["text"]), {}


def unattached(text: str) -> str:
    """The verdict's text with its "Attached:" line saying the files were not attached."""
    return "\n".join(f"Not attached: {line.removeprefix('Attached: ').rstrip('.')}. The board did not take them "
                     "with the verdict, and the box no longer holds them." if line.startswith("Attached: ") else line
                     for line in text.split("\n"))


# --- what runs on the box ----------------------------------------------------------------------------------------
# A pass runs only short scripts on a box. STOP ends a check still running there and clears its files; the commit's
# files and the kit then go to incoming/, and START begins the kit's job.sh in a session of its own, which runs the
# long steps and writes each one's result to out/job for a later pass to read. A pass reads out/job while the job runs,
# so the job removes nothing there: a step's whole output goes to out/log. A file listed and then gone failed the read
# as a setup failure, and the check started again (STK-4795).
# Every process the job starts carries MARK, set to its token, in its environment, and the job leaves that token in
# job.mark; STOP kills each process that carries it, in a session of its own or not: a `setsid` child of a team's check
# (its dev server) outlived the kill of the job's session and held its port, so the next check on that box failed
# setup (STK-4944). The box's own services, started at its boot or by Docker, do not carry it. A process forked during
# a sweep is caught by the next; a process that clears its environment escapes.
KEPT = "last/verify.out"       # the output of the run a re-run follows, kept across STOP for `$MANDATELY_RERUN_OF`
KEEP_LAST = "rm -rf last && mkdir -p last && cp out/job/verify.out last/verify.out 2>/dev/null || true\n"
MARK = "MANDATELY_BOX_CHECK"
STOP = ("if [ -f job.pid ]; then pkill -KILL -s \"$(cat job.pid)\" 2>/dev/null; rm -f job.pid; fi\n"
        "m=$(cat job.mark 2>/dev/null || true)\n"
        "case $m in ''|*[!0-9a-f]*) m= ;; esac\n"
        "for _ in 1 2 3 4 5; do\n"
        "  [ -n \"$m\" ] || break\n"
        "  left=\n"
        "  for e in /proc/[0-9]*/environ; do\n"
        f"    tr '\\0' '\\n' 2>/dev/null < \"$e\" | grep -aqx \"{MARK}=$m\" || continue\n"
        "    p=${e#/proc/}; p=${p%/environ}\n"
        "    kill -KILL \"$p\" 2>/dev/null && left=1\n"
        "  done\n"
        "  [ -n \"$left\" ] || break\n"
        "done\n"
        "rm -f job.mark\n"
        "rm -rf incoming out\n")
START = ("set -eu\nmkdir -p out/job\n"
         "setsid bash incoming/kit/job.sh </dev/null >/dev/null 2>&1 &\n")


def job_script(want: Want, tpl: boxes.Template, last_compose: str | None, token: str,
               again: str | None = None, before: bool = False) -> str:
    """The check on the box, run on its own: the last check's services and data down, the commit's files in place, then
    `up`, `verify` and the shots. Each step writes `<step>.exit` and the last of its output to `<step>.out` in out/job,
    and `done`, holding `token`, comes last. `again`: the name of the `cloud.reruns` row this run is a re-run for.
    `before`: the base commit's files came too (`cloud.before`): its shots are framed first (`before_script`), so the
    box ends at the head, as a person's look reads it; a `before` step that fails fails nothing of the check.
    `verify` runs `_marked`, and keeps in `verify.said` each line of its whole output that names a $CHECK_OUT path, once
    within each part, and each part's PART line (`named`)."""
    lines = ["#!/bin/bash",
             f"# The check of {want.at}, started by Mandately. Each step writes its exit code and the last of its output",
             "# to out/job; `done` comes last.",
             "set -u", "echo $$ > job.pid", f"echo {shlex.quote(token)} > job.mark",
             f"export {MARK}={shlex.quote(token)}", "J=out/job", "L=out/log", 'mkdir -p "$L"',
             "step() {",
             '  echo "$1" > "$J/step"',
             '  timeout -k 10 "$2" bash -c "$3" </dev/null >"$L/$1.log" 2>&1',
             "  code=$?",
             f'  tail -c {OUT_BYTES} "$L/$1.log" > "$J/$1.out"',
             # every line of verify's whole output that names a $CHECK_OUT path, once each within a part, in order,
             # and each part's PART line (`named`)
             '  if [ "$1" = verify ]; then',
             f"""    grep -aE '/out/check/|[$][{{]?CHECK_OUT[}}]?/|{PART_GREP}' "$L/$1.log" \\""",
             f"""      | awk '/{PART_GREP}/ {{ split("", seen) }} !seen[$0]++' | head -c {OUT_BYTES} \\""",
             '      > "$J/$1.said"',
             '  fi',
             '  rm -f "$L/$1.log"',
             '  echo "$code" > "$J/$1.exit"',
             '  return "$code"',
             "}",
             f'finish() {{ rm -f job.pid; echo {shlex.quote(token)} > "$J/done"; exit 0; }}']
    if last_compose:
        lines.append(f"step down {boxes.WAIT_SECONDS} {shlex.quote(down_script(last_compose))}")
    if before:
        lines.append("rm -rf repo kit before && mv incoming/repo repo && mv incoming/kit kit && mv incoming/before before "
                     "&& rmdir incoming || finish")
        lines.append(f"step before {before_seconds(tpl)} {shlex.quote(before_script(tpl))}")
    else:
        lines.append("rm -rf repo kit && mv incoming/repo repo && mv incoming/kit kit && rmdir incoming || finish")
    if tpl.setup is not None:
        lines.append(f"step setup {int(tpl.setup_timeout)} {shlex.quote(setup_script(tpl.setup))} || finish")
    else:
        lines.append(f"step up {UP_SECONDS} {shlex.quote(up_script(tpl))} || finish")
    if want.command:
        lines.append(f"step verify {want.timeout + 60} "
                     f"{shlex.quote(verify_script(_marked(want), want.timeout, tpl.folder, again))}")
    if want.shots:
        lines.append(f"step shots {SHOTS_SECONDS} {shlex.quote(shots_script())}")
    lines.append("finish")
    return "\n".join(lines) + "\n"


def up_script(tpl: boxes.Template, folder: str = "repo") -> str:
    env = f" --env-file {shlex.quote(tpl.env_file)}" if tpl.env_file else ""
    return (f"set -eu\ncd {folder}\n"
            f"docker compose -p mandately -f {shlex.quote(tpl.compose)} -f ../kit/override.yml{env} up -d --build "
            f"--remove-orphans --wait --wait-timeout {boxes.WAIT_SECONDS} </dev/null 2>&1\n")


def down_script(compose: str, folder: str = "repo") -> str:
    return (f"cd {folder} 2>/dev/null && docker compose -p mandately -f {shlex.quote(compose)} -f ../kit/override.yml "
            "down --volumes --remove-orphans </dev/null 2>&1 || true\n")


PATHS = "kit/paths.txt"          # the change's own paths, one per line, beside the commit's folder (`box_paths`)
OWN_PATHS = f'if [ -f {PATHS} ]; then MANDATELY_PATHS="$(pwd)/{PATHS}"; export MANDATELY_PATHS; fi\n'


def box_paths(want: Want, ledger: Ledger) -> list[str]:
    """The paths change `want` changes against main at its head (`own_paths`), as the merge check read them there
    (`keep_seen`), which the check's PATHS lists and `$MANDATELY_PATHS` names, so a team's check can pick what to run
    by the change's own files against main now, not against an older copy of main on its box (STK-6840); none for a
    release candidate or a head the merge check has not read, and `$MANDATELY_PATHS` is then unset. New: the control
    plane's box diffed the change against the copy of main its image held (tools/boxminter.py:2987 `MAIN_DIR`)."""
    row = None if want.candidate else ledger.get(f"git:{want.ref}")
    if row is None or (row.data.get(SEEN) or {}).get("sha") != want.sha:
        return []
    return own_paths(row)


def setup_script(command: str, folder: str = "repo") -> str:
    """A box of the team's own image (`cloud.setup`): its command, run in the commit's folder, which
    `$MANDATELY_FILES` names too, with `$MANDATELY_PATHS` where the change's own paths came (`box_paths`)."""
    return (OWN_PATHS + f"cd {folder} || exit 1\n"
            'MANDATELY_FILES="$(pwd)"\nexport MANDATELY_FILES\n'
            f"exec bash -c {shlex.quote(command)} </dev/null 2>&1\n")


def verify_script(command: str, timeout: int, folder: str | None = None, again: str | None = None) -> str:
    """`verify`, run in the commit's folder, or in `folder` on a box of the team's own image (`cloud.folder`), with
    `$CHECK_OUT`, `$MANDATELY_FILES`, the commit's folder, and `$MANDATELY_PATHS` as `setup_script` has it. A re-run (`again`, its `cloud.reruns` row's name) also
    gets `$MANDATELY_RERUN`, that name, and `$MANDATELY_RERUN_OF`, the file holding the output of the run before it, so
    a team's own check can run again only what failed."""
    rerun = (f"MANDATELY_RERUN={shlex.quote(again)}\nMANDATELY_RERUN_OF=\"$(pwd)/{KEPT}\"\n"
             "export MANDATELY_RERUN MANDATELY_RERUN_OF\n") if again else ""
    return (rerun + OWN_PATHS +
            'CHECK_OUT="$(pwd)/out/check"\nMANDATELY_FILES="$(pwd)/repo"\nexport CHECK_OUT MANDATELY_FILES\n'
            'rm -rf "$CHECK_OUT" && mkdir -p "$CHECK_OUT"\n'
            f"cd {shlex.quote(folder) if folder else 'repo'} || exit 1\n"
            f"exec timeout -k 10 {int(timeout)} bash -c {shlex.quote(command)} </dev/null 2>&1\n")


def shots_script(into: str = "out/shots") -> str:
    install = (f"python3 -c 'import playwright' 2>/dev/null || pip install --quiet --break-system-packages "
               f"playwright=={PLAYWRIGHT}")
    return (f"set -eu\nrm -rf {into} && mkdir -p {into}\n"
            f'docker run --rm --network host --ipc host -v "$PWD/kit:/kit:ro" -v "$PWD/{into}:/out" {SHOTS_IMAGE} '
            f"sh -c {shlex.quote(install + ' && python3 /kit/shots.py /kit/shots.json /out')} </dev/null 2>&1\n")


BEFORE = "out/before"           # the base commit's frames and their result.json, when `cloud.before` framed them


def before_script(tpl: boxes.Template) -> str:
    """The base commit's shots, before the head's (`cloud.before`, STK-4844): its files readied as the head's are (`up`
    in the folder `before`, or `setup` there on a box of the team's own image), framed into BEFORE, and its services
    taken down again on a compose box. Exits non-zero when it could not ready them or frame them."""
    ready = (f"( {setup_script(tpl.setup, 'before')} )" if tpl.setup is not None else
             f"( {up_script(tpl, 'before')} )")
    down = f"\n( {down_script(tpl.compose, 'before')} )" if tpl.setup is None and tpl.compose else ""
    return f"{ready} || exit 3\n( {shots_script(BEFORE)} )\ncode=$?{down}\nexit $code\n"


def before_seconds(tpl: boxes.Template) -> int:
    """How long the `before` step may run: the services readied, then framed."""
    return (tpl.setup_timeout + 60 if tpl.setup is not None else UP_SECONDS) + SHOTS_SECONDS


def _kit(tpl: boxes.Template, shots: list[boxes.Shot], job: str, look: dict | None = None,
         paths: Sequence[str] = ()) -> bytes:
    """What Mandately adds beside the repository: the check's script, the override, the shots' script, its plan
    and what it measures (`look`: the grid unit and the team's token colours, `look_plan`), and the change's own
    `paths` (PATHS), where there are any."""
    plan = {"base": f"http://127.0.0.1:{tpl.web[2]}" if tpl.web else "",
            "shots": [{"route": s.route, "selector": s.selector, "widths": list(s.widths)} for s in shots],
            **({"look": look} if look else {})}
    return tar({"job.sh": job.encode(), "override.yml": tpl.override.encode(), "shots.py": SHOTS_PY.encode(),
                "shots.json": json.dumps(plan, indent=1, sort_keys=True).encode(), "measure.js": MEASURE_JS.encode(),
                **({"paths.txt": "".join(f"{p}\n" for p in paths).encode()} if paths else {})})


COLOUR = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b|rgba?\(\s*(\d{1,3})[\s,]+(\d{1,3})[\s,]+(\d{1,3})")
MOST_COLOURS = 500


def look_plan(cfg: boxes.Settings, files: Mapping[str, bytes] | None) -> dict:
    """What the shots measure against (STK-4844): the grid unit (`cloud.grid`) and each colour, as [r, g, b], that the
    team's tokens file holds (`cloud.tokens`, read from the commit's `files`: every `#rgb`, `#rrggbb` and `rgb(...)` in
    it, at most MOST_COLOURS); none when the file is not there."""
    out: dict = {"grid": cfg.grid}
    raw = files.get(cfg.tokens) if cfg.tokens and files is not None and cfg.tokens in files else None
    seen: list[list[int]] = []
    for m in COLOUR.finditer(raw.decode("utf-8", "replace") if raw else ""):
        if m.group(1):
            c = [min(int(m.group(i)), 255) for i in (1, 2, 3)]
        else:
            h = m.group(0)[1:]
            h = "".join(x * 2 for x in h) if len(h) == 3 else h
            c = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
        if c not in seen:
            seen.append(c)
    if seen:
        out["colors"] = seen[:MOST_COLOURS]
    return out


def tar(files: dict[str, bytes]) -> bytes:
    """A tar archive of `files`, the same bytes for the same files."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as t:
        for name in sorted(files):
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.mtime = len(files[name]), 0o644, 0
            t.addfile(info, io.BytesIO(files[name]))
    return buf.getvalue()


# What the shots measure on each frame for a person's look (STK-4844, the look kit; core.boxes), in the page before its
# frame: each element with text of its own under WCAG AA contrast (4.5, or 3 for large text) against the colour behind
# it, unknown over an image; each margin, padding and gap off the grid unit (`look.grid`); and each colour of text, a
# background or a border that no colour of the team's tokens holds (`look.colors`, within 6 of the three channels'
# sum). At most MEASURE_MOST elements and MEASURE_SHOWN examples of each. A measure informs the look: no frame fails
# on one, as one wider than the screen does.
MEASURE_MOST, MEASURE_SHOWN = 4000, 5
MEASURE_JS = """\
(look) => {
  const MOST = %d, SHOWN = %d;
  const rgba = (t) => { const m = /rgba?\\(([^)]+)\\)/.exec(t || ""); if (!m) return null;
    const p = m[1].split(/[\\s,\\/]+/).filter(Boolean).map(parseFloat); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const lin = (c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); };
  const lum = (c) => 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]);
  const hex = (c) => "#" + c.slice(0, 3).map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
  const name = (el) => el.tagName.toLowerCase() + (el.id ? "#" + el.id : "") + (typeof el.className === "string"
    && el.className.trim() ? "." + el.className.trim().split(/\\s+/).slice(0, 2).join(".") : "");
  const ground = (el) => { const layers = [];
    for (let e = el; e; e = e.parentElement) { const st = getComputedStyle(e);
      if (st.backgroundImage && st.backgroundImage !== "none") return null;
      const c = rgba(st.backgroundColor); if (c && c[3] > 0) { layers.push(c); if (c[3] >= 1) break; } }
    let out = [255, 255, 255]; for (const c of layers.reverse()) out = out.map((v, i) => c[i] * c[3] + v * (1 - c[3]));
    return out; };
  const els = Array.from(document.body ? document.body.querySelectorAll("*") : []).slice(0, MOST);
  const contrast = {checked: 0, failed: 0, unknown: 0, shown: []};
  const grid = {unit: look.grid || 0, checked: 0, off: 0, shown: []};
  const colors = look.colors || [], tokens = colors.length ? {known: colors.length, checked: 0, off: 0, shown: []} : null;
  const strange = new Map();
  const known = (c) => colors.some((t) => Math.abs(t[0] - c[0]) + Math.abs(t[1] - c[1]) + Math.abs(t[2] - c[2]) <= 6);
  for (const el of els) {
    const box = el.getBoundingClientRect(), st = getComputedStyle(el);
    if (!box.width || !box.height || st.visibility === "hidden" || st.display === "none" || parseFloat(st.opacity) === 0)
      continue;
    const text = Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim());
    const fg = rgba(st.color), bg = text ? ground(el) : null;
    if (text && (!fg || !bg)) contrast.unknown++;
    else if (text) {
      contrast.checked++;
      const f = fg.map((v, i) => i < 3 ? v * fg[3] + bg[i] * (1 - fg[3]) : 1);
      const a = lum(f), b = lum(bg), ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
      const size = parseFloat(st.fontSize), weight = parseInt(st.fontWeight, 10) || 400;
      const need = size >= 24 || (size >= 18.66 && weight >= 700) ? 3 : 4.5;
      if (ratio < need) { contrast.failed++;
        if (contrast.shown.length < SHOWN) contrast.shown.push({what: name(el), text: el.textContent.trim().slice(0, 40),
          ratio: Math.round(ratio * 100) / 100, need: need, color: hex(f), ground: hex(bg)}); } }
    if (grid.unit) { const off = [];
      for (const k of ["marginTop", "marginBottom", "paddingTop", "paddingRight", "paddingBottom", "paddingLeft",
                       "rowGap", "columnGap"]) {
        const v = parseFloat(st[k]);
        if (v && Math.abs(v / grid.unit - Math.round(v / grid.unit)) > 0.01)
          off.push(k.replace(/[A-Z]/g, (m) => "-" + m.toLowerCase()) + " " + Math.round(v * 100) / 100 + "px"); }
      grid.checked++;
      if (off.length) { grid.off++; if (grid.shown.length < SHOWN) grid.shown.push({what: name(el), off: off.slice(0, 3)}); } }
    if (tokens) for (const [k, on] of [["color", text], ["backgroundColor", true],
                                       ["borderTopColor", parseFloat(st.borderTopWidth) > 0]]) {
      const c = on ? rgba(st[k]) : null; if (!c || c[3] === 0) continue;
      tokens.checked++; if (!known(c)) { tokens.off++; if (!strange.has(hex(c))) strange.set(hex(c), name(el)); } }
  }
  if (tokens) tokens.shown = Array.from(strange).slice(0, SHOWN).map(([color, what]) => ({color: color, what: what}));
  return {elements: els.length, contrast: contrast, grid: grid, tokens: tokens};
}
""" % (MEASURE_MOST, MEASURE_SHOWN)


# The shots, run on the box with Python in the pinned Playwright image: each route at each width, a frame each, and
# result.json with one entry per frame, with what the page measures (`MEASURE_JS`, beside it in the kit). A route that
# fails to load (or answers 400 or above) is not ok; a page wider than the screen is an overflow. An open that fails
# below HTTP (a reset, closed, refused or empty connection: the box's web server answering nothing for a while, as a
# dev server does while it restarts, STK-6858) waits up to `wait` seconds (60) for the plan's base to answer, then
# opens the frame once more, marked `again`; a frame that still fails keeps its error. A base that never answers in
# that time is not waited for again until a page loads, so a server that is gone fails its frames, not the step's time.
SHOTS_PY = '''\
import json
import os
import sys
import time
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright

plan, out = json.load(open(sys.argv[1])), sys.argv[2]
measure = open(os.path.join(os.path.dirname(sys.argv[1]), "measure.js")).read()
DROPPED = ("ERR_CONNECTION_RESET", "ERR_CONNECTION_CLOSED", "ERR_CONNECTION_REFUSED", "ERR_CONNECTION_ABORTED",
           "ERR_SOCKET_NOT_CONNECTED", "ERR_EMPTY_RESPONSE", "ERR_CONNECTION_FAILED")
results, gone = [], False


def answers(base, wait):
    end = time.monotonic() + wait
    while True:
        try:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(base, timeout=5).close()
            return True
        except urllib.error.HTTPError:
            return True
        except Exception:
            if time.monotonic() >= end:
                return False
            time.sleep(1)


def opened(page, url, r):
    global gone
    try:
        answer = page.goto(url, wait_until="networkidle", timeout=30000)
    except Exception as e:
        if gone or not any(c in str(e) for c in DROPPED):
            raise
        gone = not answers(plan["base"] + "/", plan.get("wait", 60))
        if gone:
            raise
        r["again"] = True
        answer = page.goto(url, wait_until="networkidle", timeout=30000)
    gone = False
    return answer


with sync_playwright() as p:
    browser = p.chromium.launch()
    for i, shot in enumerate(plan["shots"]):
        for width in shot["widths"]:
            name = "%02d-%d.png" % (i + 1, width)
            r = {"route": shot["route"], "selector": shot["selector"], "width": width, "file": name, "ok": False,
                 "overflow": False, "width_px": None, "error": "", "again": False}
            page = browser.new_page(viewport={"width": width, "height": 900})
            try:
                answer = opened(page, plan["base"] + shot["route"], r)
                if answer is not None and answer.status >= 400:
                    r["error"] = "HTTP %d" % answer.status
                r["width_px"] = page.evaluate("document.documentElement.scrollWidth")
                r["overflow"] = r["width_px"] > page.evaluate("document.documentElement.clientWidth")
                try:
                    r["measures"] = page.evaluate(measure, plan.get("look") or {})
                except Exception as e:
                    r["measures"] = {"error": (str(e).strip().splitlines() or [type(e).__name__])[0][:200]}
                if shot["selector"]:
                    page.locator(shot["selector"]).first.screenshot(path=out + "/" + name, timeout=10000)
                else:
                    page.screenshot(path=out + "/" + name, full_page=True)
                r["ok"] = not r["error"]
            except Exception as e:
                r["error"] = (str(e).strip().splitlines() or [type(e).__name__])[0][:200]
            page.close()
            results.append(r)
    browser.close()
with open(out + "/result.json", "w") as f:
    json.dump(results, f, indent=1)
'''

# SPDX-License-Identifier: BUSL-1.1
"""Main's own checks on the ledger (STK-3385): a check the default branch requires that ends red on it, or with no
verdict, is a `main` row until it is green again, so a rule can re-run it, time it and tell someone, where the merge
check used to read it live each pass, hold every change on it in silence and record nothing.

Every decision is a row of lifecycle.yml `main` (core.policy `Main`; off in a pack that has no block):
- `red`: the ends that make a check red on main. Any other end (cancelled, skipped) is no verdict: the check keeps the
  last one it had, as the control plane read main (gate/gatekeeper.py:1755-1800 `main_ci`: MAIN_RED is failure,
  timed_out and startup_failure, "skipped, cancelled and neutral say nothing", and a run dispatched by hand is a trial).
- `rerun`: how many times the failed jobs of its run are run again at a commit before the red is real, through the
  forge's `rerun_failed`, also after an end with no verdict (a job cancelled at its time limit). This part is new: the
  control plane never ran main's checks again, and its box check's rule did (a failed check that is the box's own
  runs again once). While the re-run goes the row stays open, so main stays red in that check. Green on the re-run at
  the same commit closes the row as `flaky`, with the jobs, the steps and the tests that failed (`test_line` reads
  their names from the log's end, and each one's line, its reason, STK-5557); green after an end with no verdict, or at a later commit, closes it as `green`.
  A re-run the forge turns away because the run is still going (adapters.base RUN_GOING, STK-4870) records nothing: the
  next pass reads the check again.
- still not green after that, or nothing could run it again (no run of the forge's behind the check, a token without
  the right, `rerun: 0`): the row is `red` (a token without the right names the run's page and the command a person
  runs, adapters.base `Unpermitted`, STK-4125), and `wake` names the role whose agent hears it, once per red, with the
  control plane's note (gate/gatekeeper.py:1852-1860 `main_red_text`): the check, its run, the commit, the changes
  held on it, "make sure main's red has an open issue", and when a change is sent back. It is said on the issue whose
  merge made that commit while that is open, else on the issue of a change held on it, else on the merge's issue; with
  none of them, or no such agent, it is a line of the pass and a finding of `mand health`. A red at a later commit of
  the same red tells nobody again.
- `holds: [same_check]`: a change whose own red checks are all red on main too waits for main, and its agent is not
  told to fix it (core.integrator reads `red` here; the control plane's `main_holds`, gate/gatekeeper.py:1805: by job,
  not by test). A change green in its own checks never waits for main. Once main is green again, each change held on
  it is brought up to date once and its own checks decide (`:3574`).
- `states.red` with an `owner` and a `timeout_h`: main still red past it asks that person (core.timeouts).
- A check that never reported at main's head (a repository whose CI does not run on a push to main) has the verdict it
  had at the head of the pull request whose merge made that head, where the forge proves that run checked main's exact
  tree (`main_checks` `from`, STK-5601). Green there closes the row as `green`, naming the change, its issue and its
  run, so a red fixed by day ends at the fix's merge and asks nobody at `states.red`'s time limit; red there is red, and
  nothing runs a merged change's jobs again. A merge whose tree is not the change's lends nothing, and the row waits
  for main's own run, which decides over a lent verdict once it reports at the head. The control plane had no such
  source: `main_ci` (gate/gatekeeper.py:1771-1800) took each check's newest verdict from main's own commits alone, so
  a red there stood until the next scheduled run; the tree as the proof is its approval rule's (gate/gatekeeper.py:844-852,
  STK-566).
- `flaky` and `flaky_days`: from a check's second flake in that many days, each is one comment on the issue the rows
  name for it, never an issue per test; without a row for the check it is counted on `mand health` alone.

A check sensitive.yml lists as known red is never a row: the open row of a check listed after it went red, of one
main no longer requires (the forge's `required`), or of a repository the forge's `repos` no longer lists, closes as
`green`. `run` moves the rows in the watch's pass, before the merge checks; `tell` says what a pass moved, after the
Integrator recorded which changes wait on main. Nothing here reads the forge beyond `main_checks`, which keeps a green
head, and, for a check that just ended, `failures` once.

A red main is an incident (STK-3765; on 2026-11-16 mandately's main was red 5.5 hours and no person was told). Each
pass, once the rows moved, lifecycle.yml `main.incident` (rows read by core.selection `decide`, the first that holds
deciding) is read for each repository whose main the pass read, with three facts from its open rows: `red` (a check red
after its re-runs), `no_verdict` (one with no verdict after them) and `rerunning` (one whose failed jobs run again). A
row's `then` is the severity, or `none`. While the rows give a severity the repository has one open `incident` row
(`of: main`, no alert `key`, so core.incidents and DORA never read it as production's), naming each red check, its
commit and its failing jobs with their logs' last lines; once they say `none` it closes, with the minutes main was red
(`red_min`, from the first red its rows saw). core.notify tells it (`standing`) as `incident.opened` and
`incident.resolved`, by connections.yml `notify` rows. The issue that fixes it names its repository in the metadata
`fixes_main` (FIXES), which selection.yml rows read as the fact `fixes_red_main` (`fixes`). The control plane's spec:
its tools/hygiene.py:26-31 and :407-440 (`assess_ci`: a red on main outside the known red is urgent, naming each failed
job's step and log tail, STK-1883), :2085-2093 (an urgent finding is a Chat line the first time it is seen) and
policy/alerts.yml:27 (`hygiene-urgent`, pushed); the finding stood until a run no longer found it (hygiene.py:107-109).
Its incident issues ran as expedite by an `unasked` row (policy/pickup.yml:113-118). New here: the incident row, its
minutes and the severity, which the control plane did not keep; it read main once a day.
"""
from __future__ import annotations

import fnmatch
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from mandately.adapters.base import RUN_GOING, NotStarted, Unpermitted, WritesOff, offers
from mandately.core import consent as _consent
from mandately.core import control, plans, selection
from mandately.core.events import Actor
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.policy import PolicySet
from mandately.core.roles import Role
from mandately.evidence import redact

BOT = Actor("mandately", "Mandately", "bot")
RERUN, RED, FLAKY, GREEN, TOLD, SAID = "main.rerun", "main.red", "main.flaky", "main.green", "main.wake", "main.flaky.said"
INCIDENT, ENDED = "main.incident", "main.incident.closed"     # an incident of a red main opens, and closes
HELD = "mainheld:"                      # the mark of a change that waits for main (core.integrator): {sha, rows, names}
GOING = ("running", "expected")         # a check that has not ended at the head
TAIL = 1500                             # what a row keeps of a failed job's log
WHY = 300                               # what a row keeps of each named test's failure line
SHOWN = 10                              # the failed tests a job's line names
OF = "main"                             # an incident row's `of` and `source`: main's checks, not an alert
NONE = "none"                           # lifecycle.yml `main.incident`'s verdict for no incident
FIXES = "fixes_main"                    # the metadata on the issue that fixes a red main: its repository's name
LINES = 3                               # a failing job's last log lines an incident names


@dataclass
class Result:
    heads: dict[str, str] = field(default_factory=dict)        # repo -> its default branch's head, as read this pass
    red: dict[str, list[str]] = field(default_factory=dict)    # repo -> the checks red at that head, known red or not
    rerun: int = 0          # re-runs of main's failed jobs started
    flaky: int = 0          # reds that passed on their re-run
    reds: int = 0           # reds that stayed red
    green: int = 0          # reds a later commit, or a later run, turned green
    told: int = 0           # agents woken about a red that stayed, and flakes said on their issue
    incidents: int = 0      # incidents of a red main opened
    closed: int = 0         # and closed, main green again
    failed: list[str] = field(default_factory=list)            # read again, or said again, on the next pass


def row_id(repo: str, check: str, sha: str) -> str:
    return f"main:{repo}/{check}@{sha[:12]}"


def open_rows(ledger: Ledger) -> dict[tuple[str, str], Row]:
    """{(repo, check): its open row}: the checks that are not green on main now."""
    return {(str(r.data.get("repo")), str(r.data.get("check"))): r for r in ledger.rows(kind="main", open_only=True) if r.closed is None}


def red(repo: str, ledger: Ledger) -> dict[str, Row]:
    """{name: row} for each check that is red on `repo`'s main now, and each job of its run that did not pass: what a
    change may be red in and wait for main. A row with no verdict (a cancelled job being run again) holds nothing."""
    out: dict[str, Row] = {}
    for (r, check), row in open_rows(ledger).items():
        if r == repo and row.data.get("verdict") == "red":
            for name in (check, *(row.data.get("jobs") or [])):
                out.setdefault(str(name), row)
    return out


def run(forge, changes: list[dict], policy: PolicySet, ledger: Ledger, now: datetime) -> Result:
    """One pass: read what each repository's main requires says at its head, and move the rows."""
    res = Result()
    if not offers(forge, "main_checks"):
        return res
    rows = open_rows(ledger)
    watched = {str(c["repo"]) for c in changes} | set(forge.repos)
    gone = sorted({rp for rp, _ in rows} - watched)
    for (rp, name), row in rows.items():       # nothing reads main of a repository the forge no longer lists
        if rp in gone:
            _drop(row, f"`{name}` is no longer red on main: git.repos no longer lists {rp}.", ledger, now)
    for repo in sorted(watched):
        try:
            got = forge.main_checks(repo)
        except Exception as err:  # noqa: BLE001 - a failed read must not stop the pass: read again on the next one
            res.failed.append(f"{repo}: could not read main's checks: {err}")
            continue
        sha = got.get("sha")
        if not sha:
            continue
        res.heads[repo] = sha
        res.red[repo] = sorted(n for n, c in got["checks"].items() if c["state"] in policy.main.red)
        for name, c in got["checks"].items():
            if not policy.known_red(repo, name):
                _step(repo, sha, name, c, rows.get((repo, name)), forge, policy, ledger, now, res)
        for (rp, name), row in rows.items():    # a check main no longer requires, or now known red, never passes here
            if rp != repo:
                continue
            why = ("sensitive.yml lists it as known red." if policy.known_red(repo, name)
                   else "main no longer requires it." if got.get("required") and name not in got["checks"] else None)
            if why:
                _drop(row, f"`{name}` is no longer red on main at {sha[:7]}: {why}", ledger, now)
    if policy.main.incident:
        moved = open_rows(ledger)
        for repo in [*res.heads, *gone]:
            _incident(repo, [r for (rp, _), r in sorted(moved.items()) if rp == repo], policy, ledger, now, res)
    return res


# --- a red main is an incident (the module docstring) --------------------------------------------------------------
def incident_facts(rows: list[Row]) -> dict[str, bool]:
    """The facts lifecycle.yml `main.incident` reads for one repository, from its open `main` rows."""
    return {"red": any(r.state == "red" and r.data.get("verdict") == "red" for r in rows),
            "no_verdict": any(r.state == "red" and r.data.get("verdict") != "red" for r in rows),
            "rerunning": any(r.state == "rerun" for r in rows)}


def incidents(ledger: Ledger, repo: str | None = None) -> list[Row]:
    """The incidents of a red main, of `repo` when given, oldest first."""
    return sorted((r for r in ledger.rows(kind="incident") if r.data.get("of") == OF
                   and (repo is None or r.data.get("repo") == repo)), key=lambda r: (r.opened, r.id))


def _incident(repo: str, rows: list[Row], policy: PolicySet, ledger: Ledger, now: datetime, res: Result) -> None:
    """Open, keep or close the repository's incident as the rows say, from its open `main` rows."""
    facts = incident_facts(rows)
    verdict, row, _ = selection.decide(list(policy.main.incident),
                                       selection.Facts({k: (lambda v=v: v) for k, v in facts.items()}))
    severity = str(verdict).strip()
    inc = next((r for r in reversed(incidents(ledger, repo)) if r.closed is None), None)
    if severity.lower() != NONE:
        said = {"severity": severity, "why": str(row["why"]), "checks": [_check(r) for r in rows]}
        if inc is None:
            opened = min((r.opened for r in rows), default=now)
            inc = Row(id=f"incident:{OF}:{repo}@{opened.isoformat()}", kind="incident", state="open", opened=opened,
                      updated=now, owner="owner", data={"of": OF, "source": OF, "repo": repo,
                                                        "name": f"main of {repo} is red", **said})
            ledger.put(inc)
            ledger.record(Transition(inc.id, now, "open", BOT.id, BOT.type, event=f"{inc.id}#opened", verdict="record",
                                     rule=INCIDENT, reason=f"Main of {repo} is red: an incident, {severity} "
                                                           f"(lifecycle.yml main.incident: {said['why']})."))
            res.incidents += 1
        elif {k: inc.data.get(k) for k in said} != said:
            inc.data.update(said)
            inc.updated = now
            ledger.put(inc)
    elif inc is not None:
        minutes = max(0, round((now - inc.opened).total_seconds() / 60))
        inc.data.update({"red_min": minutes, "green": res.heads.get(repo), "closed_why": str(row["why"])})
        inc.state, inc.closed, inc.outcome, inc.updated = "closed", now, "green", now
        ledger.put(inc)
        ledger.record(Transition(inc.id, now, "closed", BOT.id, BOT.type, from_state="open", event=f"{inc.id}#closed",
                                 verdict="record", rule=ENDED,
                                 reason=f"Main of {repo} is green again: {minutes} minutes red."))
        res.closed += 1


def _check(row: Row) -> dict:
    """What an incident names of one red check: its commit, how it ended, its run and each failing job with the last
    lines of its log."""
    d = row.data
    jobs = [{"job": job, "steps": list(f.get("steps") or []), "ended": f.get("ended"),
             "lines": [ln.strip() for ln in str(f.get("tail") or "").splitlines() if ln.strip()][-LINES:]}
            for job, f in sorted((d.get("again") or d.get("failed") or {}).items())]
    return {"check": d.get("check"), "sha": str(d.get("latest") or d.get("sha") or ""), "end": d.get("end"),
            "url": d.get("url"), "state": row.state, "jobs": jobs}


def standing(ledger: Ledger) -> list[Row]:
    """The incidents of a red main a person is told of now: each open one, and each repository's last closed one while
    none of it is open (its green), oldest first."""
    last: dict[str, Row] = {}
    for r in incidents(ledger):
        last[str(r.data.get("repo"))] = r
    return [r for r in incidents(ledger) if r.closed is None] + \
        sorted((r for r in last.values() if r.closed is not None), key=lambda r: (r.opened, r.id))


def red_minutes(ledger: Ledger, since: datetime, until: datetime) -> dict[str, int]:
    """{repository: minutes} its main had a required check not green in [since, until): the union of its `main` rows'
    spans, a flake's included, from the first end the watch read to green."""
    spans: dict[str, list[tuple[datetime, datetime]]] = {}
    for r in ledger.rows(kind="main"):
        a, b = max(r.opened, since), min(r.closed or until, until)
        if b > a:
            spans.setdefault(str(r.data.get("repo")), []).append((a, b))
    out = {}
    for repo, got in sorted(spans.items()):
        total, end = 0.0, since
        for a, b in sorted(got):
            total += max(0.0, (b - max(a, end)).total_seconds())
            end = max(end, b)
        out[repo] = round(total / 60)
    return out


def fixes(ledger: Ledger, ref: str, lineage: list[str]) -> bool:
    """Does the issue `ref` fix a red main: its row, a row above it (`lineage`, core.engine) or an open issue under it
    names, in the metadata FIXES, a repository (its full or short name) whose main has an open incident now?"""
    names = {n for r in incidents(ledger) if r.closed is None
             for n in (str(r.data.get("repo")), str(r.data.get("repo")).rsplit("/", 1)[-1])}
    if not names:
        return False
    rows = [r for r in (ledger.get(x) for x in lineage) if r is not None]
    rows += [r for r in ledger.rows(kind="request", open_only=True) if r.closed is None and str(r.data.get("parent") or "") == ref]
    return any(set(str((r.data.get("metadata") or {}).get(FIXES) or "").replace(",", " ").split()) & names
               for r in rows)


def _step(repo: str, sha: str, name: str, c: dict, row: Row | None, forge, policy: PolicySet, ledger: Ledger,
          now: datetime, res: Result) -> None:
    """Move the row of check `name` by what the forge says of it at main's head `sha`."""
    state = c["state"]
    ended = state != "success" and state not in GOING
    if row is None:
        if not ended or not (policy.main.red or policy.main.rerun):
            return                              # green, still running, or no pack reads main
        row = Row(id=row_id(repo, name, sha), kind="main", state="", opened=now, updated=now, owner="owner",
                  refs=_refs(repo, sha, ledger),
                  data={"repo": repo, "check": name, "sha": sha, "reruns": 0, **_end(c, policy),
                        "failed": _failed(forge, repo, sha, c, name, policy)})
        _again(row, c, forge, policy, ledger, now, res)
    elif state == "success":
        same = row.data.get("sha") == sha
        lent = _lent(c, repo, sha, ledger)
        if c.get("from"):
            row.data["from"] = c["from"]
        if same and row.data.get("verdict") == "red":
            tests = sorted({t for f in (row.data.get("failed") or {}).values() for t in f.get("tests") or []})
            _move(row, "flaky", FLAKY, f"`{name}` passed at {sha[:7]} when it ran again: a flake"
                  + (f" ({lent})." if lent else ".")
                  + (f" Failed the first time: {', '.join(tests)}." if tests else ""), ledger, now, close=True)
            res.flaky += 1
        else:
            _move(row, "green", GREEN, f"`{name}` is green on main at {sha[:7]}"
                  + ("" if same else f", after {str(row.data.get('sha'))[:7]}") + (f": {lent}." if lent else "."),
                  ledger, now, close=True)
            res.green += 1
    elif not ended:
        return                                  # running at the head: it keeps its last verdict
    elif row.state == "rerun":
        row.data.update(_end(c, policy) if row.data.get("verdict") != "red" or state in policy.main.red else {})
        row.data["again"] = _failed(forge, repo, sha, c, name, policy)
        if row.data.get("sha") != sha:          # a fresh run at a later commit ended the same way: it is real
            row.data["latest"] = sha
            _real(row, f"it ended `{state}` again at the later commit {sha[:7]}", ledger, now, res)
        else:
            _again(row, c, forge, policy, ledger, now, res)
    elif row.data.get("latest", row.data.get("sha")) != sha:
        row.data["latest"] = sha                # still red at a later commit: the same red, nobody is told again
        if state in policy.main.red and row.data.get("verdict") != "red":
            row.data.update(_end(c, policy))
        ledger.put(row)


def _end(c: dict, policy: PolicySet) -> dict:
    """What a row keeps of how the check ended: the word, whether it is a verdict, its run and the jobs behind it."""
    return {"end": c["state"], "verdict": "red" if c["state"] in policy.main.red else None, "run": c.get("run"),
            "url": c.get("url"), "jobs": list(c.get("jobs") or [])}


def _failed(forge, repo: str, sha: str, c: dict, name: str, policy: PolicySet) -> dict:
    """{job: {steps, tail, tests, failures[, ended]}} of the jobs behind a check that ended without passing, read
    through the forge's `failures` and redacted; {} from a forge that cannot read them. `failures` keeps the log line
    that named each of the first SHOWN tests, so a report says why it failed (STK-5557). The check is read first: it brings the other
    red jobs of its run with how each ended, "cancelled (time limit)" at its time limit (STK-3587). The jobs the check
    names that it did not bring (a forge that leaves them out) are read after, in one more call."""
    out: dict = {}

    def take(names: list[str]) -> None:
        try:
            got = forge.failures(repo, sha, names) if offers(forge, "failures") and names else {}
        except Exception:  # noqa: BLE001 - the record goes without the log
            got = {}
        for job, (steps, tail, *more) in got.items():
            for j, ended, s, t in [(job, None, steps, tail), *(more[0] if more else [])]:
                if (s or t) and j not in out:
                    text = redact.text(t)[0] if t else ""
                    out[j] = {"steps": list(s), "tail": text[-TAIL:],
                              "tests": tests_in(text, policy), "failures": failures_in(text, policy),
                              **({"ended": str(ended)} if ended else {})}

    sha = (c.get("from") or {}).get("sha") or sha  # a verdict lent by a merged change: its jobs ran at its head
    take([name])
    take([j for j in c.get("jobs") or [] if j != name and j not in out])
    return out


def _lent(c: dict, repo: str, sha: str, ledger: Ledger) -> str:
    """The words for a verdict main's head `sha` has from the pull request whose merge made it, which checked main's
    exact tree (the forge's `main_checks` `from`, STK-5601), naming the change, its issue and its run; "" for main's
    own verdict."""
    lent = c.get("from")
    if not lent:
        return ""
    issue = _made_by(repo, sha, ledger)
    did = "passed it" if c["state"] == "success" else f"ended it `{c['state']}`"
    return (f"pull request #{lent['change']}{f' ({issue})' if issue else ''} {did} at its head {str(lent['sha'])[:7]}"
            + (f" in run {lent['run']}" if lent.get("run") else "") + ", on main's exact tree, and main has no run of "
            "its own there")


def tests_in(text: str | None, policy: PolicySet) -> list[str]:
    """The failed tests a log's end names, by lifecycle.yml `main.test_line`, sorted, each once; [] without the key.
    The forge gives a log's end on one line, its lines joined by ` | ` (adapters/github.py `log_tail`), so it is split
    there first: read whole, a pattern that starts at a line's start (`^FAILED`) found nothing past the first, and every
    red kept no test from 2026-11-17 (STK-3385) to STK-4129."""
    if not text or not policy.main.test_line:
        return []
    line = re.compile(policy.main.test_line, re.M)
    return sorted({t for part in text.split(" | ") for t in line.findall(part.strip())})


def failures_in(text: str | None, policy: PolicySet) -> dict[str, str]:
    """{test: the log line that names it} for the first SHOWN of `tests_in`'s tests, each line its first, cut to WHY
    characters: pytest's `FAILED <test> - AssertionError: ...` keeps the reason its test id alone loses (STK-5557)."""
    if not text or not policy.main.test_line:
        return {}
    line, out = re.compile(policy.main.test_line), {}
    for part in text.split(" | "):
        for ln in part.strip().splitlines():         # as `tests_in` reads them
            m = line.search(ln)
            if m and m.group(1) not in out:
                out[m.group(1)] = ln.strip()[:WHY]
    return {t: out[t] for t in sorted(out)[:SHOWN]}


def _again(row: Row, c: dict, forge, policy: PolicySet, ledger: Ledger, now: datetime, res: Result) -> None:
    """Run the failed jobs of the row's check again when the rows allow one more and the forge can; else it is real."""
    check, sha, end = row.data["check"], row.data["sha"], row.data["end"]
    if row.data["reruns"] >= policy.main.rerun:
        why = f"it ended `{end}` after {row.data['reruns']} re-run(s)" if row.data["reruns"] else \
            f"it ended `{end}`, and your rules run it again 0 times"
    elif c.get("from"):                         # a merged change's run is never run again for main
        why = _lent(c, row.data["repo"], sha, ledger)
    elif not c.get("run") or not offers(forge, "rerun_failed"):
        why = f"it ended `{end}`, and no run of it can be started again from here"
    else:
        try:
            forge.rerun_failed(row.data["repo"], int(c["run"]))
        except WritesOff:
            return                              # writes are off: nothing is recorded, the next pass reads it again
        except Unpermitted as err:              # the git connection may not: the red is real, and says who re-runs it
            how = f" (`{err.how[0]}`)" if err.how else ""
            why = (f"it ended `{end}`, and the git connection may not run it again without `{err.permission}`: a "
                   f"person re-runs it{f' at {err.url}' if err.url else ''}{how}")
        except NotStarted as err:
            if err.kind == RUN_GOING:
                return                          # its run still goes (STK-4870): the next pass reads it again
            why = f"it ended `{end}`, and its re-run was turned away: {redact.text(str(err))[0]}"
        except Exception as err:  # noqa: BLE001 - a re-run the forge turned away: the red is real, and says why
            why = f"it ended `{end}`, and its re-run was turned away: {redact.text(str(err))[0]}"
        else:
            row.data["reruns"] += 1
            res.rerun += 1
            _move(row, "rerun", RERUN, f"`{check}` ended `{end}` on main at {sha[:7]}: the failed jobs of run "
                  f"{c['run']} run again, {row.data['reruns']} of {policy.main.rerun}.", ledger, now)
            return
    _real(row, why, ledger, now, res)


def _real(row: Row, why: str, ledger: Ledger, now: datetime, res: Result) -> None:
    kind = "is red" if row.data.get("verdict") == "red" else "has no verdict"
    _move(row, "red", RED, f"`{row.data['check']}` {kind} on main at {str(row.data.get('latest') or row.data['sha'])[:7]}: "
          f"{why}.", ledger, now)
    res.reds += 1


def _move(row: Row, to: str, rule: str, reason: str, ledger: Ledger, now: datetime, close: bool = False) -> None:
    before = row.state or None
    row.state, row.updated = to, now
    if close:
        row.closed, row.outcome = now, to
    ledger.put(row)
    ledger.record(Transition(row.id, now, to, BOT.id, BOT.type, from_state=before,
                             event=f"{row.id}#{to}.{row.data.get('reruns', 0)}", verdict="record", rule=rule,
                             reason=reason))


def _drop(row: Row, reason: str, ledger: Ledger, now: datetime) -> None:
    """Close `row` as `green` with no pass: its check can no longer pass on main. `no_pass` keeps core.integrator
    `fixed` from reading it as the fix of the check's failed tests on main."""
    row.data["no_pass"] = True
    _move(row, "green", GREEN, reason, ledger, now, close=True)


def _refs(repo: str, sha: str, ledger: Ledger) -> list[str]:
    """The issue whose merge made main's commit `sha` (its land row), then the control issue: where a red that stays
    is said, and where its time limit asks."""
    at = control.at_issue(ledger)
    return [f"board:{x}" for x in dict.fromkeys(filter(None, [_made_by(repo, sha, ledger), at]))]


def _made_by(repo: str, sha: str, ledger: Ledger) -> str | None:
    """The issue whose merge made main's commit `sha`, by its land row."""
    land = next((r for r in ledger.rows(kind="land") if r.data.get("repo") == repo and sha in (
        r.data.get("merged_sha"), (r.data.get("merged_for") or {}).get("commit")) and r.data.get("issue")), None)
    return str(land.data["issue"]) if land else None


def held_on(row: Row, ledger: Ledger) -> list[tuple[str, dict]]:
    """[(change, its mark)] for each open change that waits for main on `row` (core.integrator's marks)."""
    out = []
    for name, raw in sorted(ledger.marks(HELD).items()):
        mark = json.loads(raw)
        if row.id in (mark.get("rows") or []):
            out.append((name.removeprefix(HELD), mark))
    return out


def tell(board, changes: list[dict], policy: PolicySet, ledger: Ledger, register: list[Role], now: datetime,
         res: Result) -> None:
    """Say what the pass moved: wake `main.wake`'s agent about each red that stayed, once, and say each repeated
    flake on the issue lifecycle.yml names for its check, once. Lines for what the board did not take, said again on
    the next pass; nothing without a board, which the watch gives only where the gate writes `other` (core.writing)."""
    if board is None:
        return
    since = now - timedelta(days=policy.main.flaky_days)
    rows = list(ledger.rows(kind="main"))
    for row in rows:
        if row.closed is None and row.state == "red" and not row.data.get("told"):
            _wake(row, board, changes, policy, ledger, register, now, res)
        elif row.outcome == "flaky" and not row.data.get("said") and row.closed and row.closed >= since:
            again = [r for r in rows if r.outcome == "flaky" and r.closed and since <= r.closed <= row.closed
                     and (r.data.get("repo"), r.data.get("check")) == (row.data.get("repo"), row.data.get("check"))]
            issue = flaky_issue(row, policy)
            if len(again) >= 2 and issue:
                _say(row, issue, len(again), board, policy, ledger, now, res)


def flaky_issue(row: Row, policy: PolicySet) -> str | None:
    """The issue lifecycle.yml `main.flaky` names for the row's check, or for a job of its run that failed."""
    names = [str(row.data.get("check")), *(row.data.get("failed") or {}), *(row.data.get("jobs") or [])]
    return next((issue for repo, pattern, issue in policy.main.flaky
                 if _consent._same_repo(repo, str(row.data.get("repo")))
                 and any(fnmatch.fnmatchcase(n, pattern) for n in names)), None)


def _lines(failed: dict) -> list[str]:
    """A line for each failed job: how it ended, its steps and the tests it names, each test's failure line under it.
    A job whose tests have no failure line (a row from before STK-5557, or a log whose end lost it) shows its log's
    tail instead, as a job that names no test does: the control plane quoted each red job's tail (its
    tools/hygiene.py:407-440 `assess_ci`)."""
    out = []
    for job, f in sorted(failed.items()):
        named = (f.get("tests") or [])[:SHOWN]
        why = [(f.get("failures") or {}).get(t) for t in named]
        steps = f" at step {', '.join(f'`{s}`' for s in f['steps'])}" if f.get("steps") else ""
        tests = f"; failed: {', '.join(named)}" if named else ""
        ended = f" {f['ended']}" if f.get("ended") else ""
        out.append(f"- `{job}`{ended}{steps}{tests}"
                   + (f"; log tail: {f['tail'][-400:]}" if f.get("tail") and not any(why) else ""))
        out += [f"  - {w}" for w in why if w]
    return out


def red_text(row: Row, held: list[str]) -> str:
    """What the agent `main.wake` names hears about a red on main that stayed: the control plane's note
    (gate/gatekeeper.py:1852 `main_red_text`), once per red."""
    d = row.data
    sha = str(d.get("latest") or d["sha"])
    what = "is red" if d.get("verdict") == "red" else "ended with no verdict"
    ran = f" after {d['reruns']} re-run(s) of its failed jobs" if d.get("reruns") else ", and nothing could run it again"
    lines = _lines(d.get("again") or d.get("failed") or {})
    waits = (f"Waiting for main, red only in what is red there: {', '.join(held)}." if held
             else "No open change waits for it now: a change green in its own checks merges as before.")
    return (f"Main of {d['repo']} {what} in `{d['check']}` at `{sha}` (`{d['end']}`){ran}"
            + (f": {d['url']}" if d.get("url") else ".") + "\n" + ("\n".join(lines) + "\n" if lines else "")
            + f"{waits}\n"
            f"Make sure main's red has an open issue. Set its metadata `{FIXES}` to {d['repo']}, so your rules know "
            "it is the fix. If an open change is the fix for it, or touches the failing "
            "tests, its red is its own: send it back to its agent. Otherwise nothing goes back and nothing parks: "
            "once a later commit on main passes the check, each change that waits is brought up to date once and its "
            "own checks decide. The match is by job, not by test: reproduce on both trees if a change stays red "
            "after that.")


def _wake(row: Row, board, changes: list[dict], policy: PolicySet, ledger: Ledger, register: list[Role],
          now: datetime, res: Result) -> None:
    held = held_on(row, ledger)
    by_ref = {c["ref"]: c for c in changes}
    made = row.refs[0].removeprefix("board:") if row.refs and row.refs[0] != f"board:{control.at_issue(ledger)}" else None
    made_row = ledger.get(f"board:{made}") if made else None
    waiting = [str(by_ref[ref].get("issue")) for ref, _ in held if ref in by_ref and by_ref[ref].get("issue")]
    issue = next(iter([*([made] if made_row is not None and made_row.closed is None else []), *waiting,
                       *([made] if made else [])]), None)
    role = next((r for r in register if policy.main.wake and r.name.lower() == policy.main.wake.lower() and r.agent),
                None)
    try:
        agent = next((a for a in board.people() if a.type == "agent" and plans.acts_as(a, role, policy)), None) \
            if role is not None and offers(board, "runs") and issue else None
    except Exception as err:  # noqa: BLE001 - a failed read is tried again on the next pass
        res.failed.append(f"{row.data['repo']}: main's red in {row.data['check']}: could not read who is on the "
                          f"board: {err}")
        return
    text = red_text(row, [ref for ref, _ in held])
    if agent is None:
        row.data["told"] = {"at": now.isoformat(), "to": None}
        ledger.put(row)
        res.failed.append(text.splitlines()[0] + (" No rule names who hears it (lifecycle.yml `main.wake`)."
                                                  if not policy.main.wake else " Nobody could be woken about it."))
        return
    try:
        board.wake(issue, agent.id, text)
    except NotImplementedError:
        return                                  # this board cannot: it waits
    except Exception as err:  # noqa: BLE001 - a request the board refused is tried again on the next pass
        res.failed.append(f"{row.data['repo']}: the note about main's red in {row.data['check']}: {err}")
        return
    row.data["told"] = {"at": now.isoformat(), "to": agent.name, "issue": issue}
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state, event=f"{row.id}#told",
                             verdict="record", rule=TOLD,
                             reason=f"{agent.name} woken on {issue}: main is red in `{row.data['check']}`."))
    res.told += 1


def _say(row: Row, issue: str, n: int, board, policy: PolicySet, ledger: Ledger, now: datetime, res: Result) -> None:
    d = row.data
    lines = _lines(d.get("failed") or {})
    text = (f"`{d['check']}` flaked on main of {d['repo']} at `{d['sha']}`: red, then green when its failed jobs ran "
            f"again. That is {n} times in {policy.main.flaky_days} days." + (f" {d['url']}" if d.get("url") else "")
            + ("\n" + "\n".join(lines) if lines else ""))
    try:
        board.comment(issue, text)
    except NotImplementedError:
        return
    except Exception as err:  # noqa: BLE001 - said again on the next pass
        res.failed.append(f"{issue}: the note about the flake of {d['check']}: {err}")
        return
    row.data["said"] = {"at": now.isoformat(), "issue": issue}
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state, event=f"{row.id}#said",
                             verdict="record", rule=SAID, reason=f"Said on {issue}: flake {n} of `{d['check']}` in "
                                                                 f"{policy.main.flaky_days} days."))
    res.told += 1

"""Nothing fails or goes stale in silence (STK-3484): a scheduled job that keeps failing, one that ran and had nothing
to do, one that never ran, and what a team's own script says, each a notice through the one path (core.notify), by the
rules; and the pass that tells a stopped scheduler runs outside it.

The cases, from a team's dev box in November 2026: a daily facts job logged "nothing written" and exited 0 for two
mornings, and its check said "nothing to check" and exited 0, so a page stayed empty and nobody was told; a job failed
every 10 minutes for three days as a line in a log; each script carried its own copy of the alert call; and the pass
that tells a stopped watch ran on the scheduler it would have had to report.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest

from mandately import cli
from mandately.adapters.base import NOTICE_KINDS, Notice
from mandately.cli import local
from mandately.cli import schedule as schedule_cli
from mandately.core import health, notify, queue, said, schedule
from mandately.core.ledger import SQLiteLedger
from mandately.core import lines as core_lines

from test_cli import fake_sources, merge_init, repo, sh, write_answers  # noqa: F401 - fixtures
from test_notify_connections import NOTIFY, hook, team_with  # noqa: F401 - hook a fixture
from test_reads import team_rules
from test_scheduler import merged, system, worker  # noqa: F401 - fixtures

UTC = timezone.utc
T = datetime(2026, 11, 13, 6, 5, tzinfo=UTC)
JOBS = ("limits:\n  failing: 30 minutes\n  silent: 15 minutes\n"
        "jobs:\n  watch:\n    every: minute\n    run: mand watch --once\n"
        "  facts-check:\n    every: day\n    at: \"06:05\"\n    run: scripts/factsdb.py check\n    empty: 3\n"
        "  agent-data:\n    every: 10 minutes\n    run: scripts/agent_data.py\n"
        "  notices:\n    every: 5 minutes\n    run: mand health --push\n    outside: true\n")


class Chat:
    name, writes = "chat", True

    def __init__(self):
        self.got: list[Notice] = []

    def push(self, n: Notice) -> None:
        self.got.append(n)


def job(name: str) -> schedule.Job:
    return next(j for j in schedule.parse(JOBS) if j.name == name)


def fire(led, name: str, due: datetime, code: int, printed: str = "", took: int = 2) -> str:
    return queue.fire(led, job(name), due, lambda argv: (code, printed), iter([due, due + timedelta(seconds=took)]).__next__)


def found(led, pol, now: datetime, jobs=None, running: tuple = ()) -> dict[str, str]:
    """Each job notice that holds now, by key; the jobs in `running` have run for their latest due time."""
    led.set_cursor("watch:board", now)
    for name in running:
        queue.fire(led, job(name), schedule.last_due(job(name), now, UTC), lambda argv: 0, lambda: now)
    got = notify.notices(notify.Settings(), pol, led, now, schedule.parse(JOBS) if jobs is None else jobs)
    return {n.key: n.text for n in got if n.kind.startswith(("job.", "schedule."))}


@pytest.fixture
def pol(tmp_path):
    return team_rules(tmp_path)


# --- a job's run on the ledger --------------------------------------------------------------------------------------
def test_a_run_keeps_what_it_printed_last_and_since_when_its_runs_failed():
    led = SQLiteLedger()
    assert fire(led, "agent-data", T, 0, "boxes: 3 read\n") == "done"
    assert queue.runs(led)["agent-data"] == queue.Run("agent-data", T, T, T + timedelta(seconds=2), 0, said="boxes: 3 read")
    lines = "".join(f"line {n}\n" for n in range(9)) + "\n  boxes: Mandately cannot be imported here\n"
    assert fire(led, "agent-data", T + timedelta(minutes=10), 1, lines) == "failed"
    run = queue.runs(led)["agent-data"]
    assert (run.state, run.exit, run.streak, run.failing) == ("failed", 1, 1, T + timedelta(minutes=10, seconds=2))
    assert run.said == "line 5\nline 6\nline 7\nline 8\n  boxes: Mandately cannot be imported here"    # its last 5 lines
    for n in (2, 3):
        fire(led, "agent-data", T + timedelta(minutes=10 * n), 1, "again")
    run = queue.runs(led)["agent-data"]
    assert (run.streak, run.failing, run.said) == (3, T + timedelta(minutes=10, seconds=2), "again")     # the first's
    assert fire(led, "agent-data", T + timedelta(minutes=40), 0) == "done"
    run = queue.runs(led)["agent-data"]
    assert (run.state, run.streak, run.failing, run.said) == ("done", 0, None, "")
    assert json.loads(led.marks("schedule:agent-data")["schedule:agent-data"]).keys() == {"due", "started", "finished",
                                                                                         "exit"}     # as before


def test_a_secret_a_run_printed_is_not_kept():
    led = SQLiteLedger()
    fire(led, "agent-data", T, 1, "could not sign in with token ghp_" + "a" * 36 + "\n")
    assert "ghp_" not in led.marks("schedule:")["schedule:agent-data"]
    assert "[redacted:" in queue.runs(led)["agent-data"].said


def test_a_secret_the_kept_output_cuts_in_two_is_not_kept_in_part():
    led = SQLiteLedger()
    token = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
    fire(led, "agent-data", T, 1, f"auth {token} " + "x" * 570 + "\n")     # the last 600 characters start mid-token
    assert token[-12:] not in led.marks("schedule:")["schedule:agent-data"]
    assert queue.runs(led)["agent-data"].said.endswith("x" * 570)


def test_a_command_that_cannot_start_is_a_failed_run_that_says_why():
    led = SQLiteLedger()

    def run(argv):
        raise FileNotFoundError("scripts/agent_data.py")
    assert queue.fire(led, job("agent-data"), T, run, lambda: T) == "failed"
    run = queue.runs(led)["agent-data"]
    assert (run.exit, run.said) == (127, "The command could not start: scripts/agent_data.py")


def test_a_mark_an_older_mandately_wrote_reads_as_before():
    old = json.dumps({"due": T.isoformat(), "started": T.isoformat(), "finished": T.isoformat(), "exit": 1})
    run = queue.Run.read("leaks", old)
    assert (run.state, run.streak, run.failing, run.said, run.empty) == ("failed", 0, None, "", False)


# --- a job that keeps failing ---------------------------------------------------------------------------------------
def test_a_job_that_failed_for_the_limit_is_told_once_with_what_it_said(pol):
    """The case: agent-data failed every 10 minutes for three days. One failed run that the next run mends is no
    notice; failed runs for 30 minutes are one, once, until a run is done."""
    led = SQLiteLedger()
    queue.seen(led, schedule.parse(JOBS), T - timedelta(days=1))
    others = ("facts-check", "notices")
    fire(led, "agent-data", T, 1, "boxes: Mandately cannot be imported here")
    since = T + timedelta(seconds=2)
    assert found(led, pol, T + timedelta(minutes=9), running=others) == {}  # one failed run: not yet
    fire(led, "agent-data", T + timedelta(minutes=10), 0)
    assert found(led, pol, T + timedelta(minutes=45), running=(*others, "agent-data")) == {}    # it mended: never told
    led.set_mark("schedule:agent-data", None)
    fire(led, "agent-data", T, 1, "boxes: Mandately cannot be imported here")
    for n in (1, 2):
        fire(led, "agent-data", T + timedelta(minutes=10 * n), 1, "boxes: Mandately cannot be imported here")
    led.set_mark("schedule:notices", None)
    assert found(led, pol, T + timedelta(minutes=29), running=others) == {}
    fire(led, "agent-data", T + timedelta(minutes=30), 1, "boxes: Mandately cannot be imported here")
    key = f"job.failed:agent-data:{since.isoformat()}"
    assert found(led, pol, T + timedelta(minutes=31), running=others) == {key: (
        "The scheduled job `agent-data` has failed since 13 November 2026 06:05 UTC: 4 runs in a row, the last with "
        "exit 1. It said: boxes: Mandately cannot be imported here")}
    chat = Chat()
    jobs = schedule.parse(JOBS)
    for minutes in (31, 32, 41):
        if minutes == 41:
            fire(led, "agent-data", T + timedelta(minutes=40), 1, "boxes: Mandately cannot be imported here")
        found(led, pol, T + timedelta(minutes=minutes), running=others)
        notify.run([chat], notify.Settings(), pol, led, T + timedelta(minutes=minutes), True, jobs)
    assert [n.key for n in chat.got] == [key]                               # once, however long it goes on
    fire(led, "agent-data", T + timedelta(minutes=50), 0)
    assert found(led, pol, T + timedelta(minutes=51), running=others) == {}


def test_a_daily_job_that_failed_is_told_the_same_morning(pol):
    """The control plane's rule asked for two failed passes, so a daily job was told a day late. The time alone
    counts here: its failed run, still its last one after the limit."""
    led = SQLiteLedger()
    fire(led, "facts-check", T, 1, "3 panels return no rows")
    assert found(led, pol, T + timedelta(minutes=29), running=("agent-data", "notices")) == {}
    [(key, text)] = found(led, pol, T + timedelta(minutes=31), running=("agent-data", "notices")).items()
    assert key.startswith("job.failed:facts-check:") and "1 run, the last with exit 1. It said: 3 panels" in text


def test_the_limit_is_a_row(pol):
    led = SQLiteLedger()
    fire(led, "agent-data", T, 1)
    at_once = schedule.parse(JOBS.replace("failing: 30 minutes", "failing: 0 minutes"))
    assert [k.split(":")[0] for k in found(led, pol, T + timedelta(minutes=1), at_once)] == ["job.failed"]
    later = schedule.parse(JOBS.replace("failing: 30 minutes", "failing: 2 hours"))
    assert found(led, pol, T + timedelta(minutes=9), later) == {}


# --- a job that ran and had nothing to do ---------------------------------------------------------------------------
def test_a_job_that_had_nothing_to_do_is_told_at_once(pol):
    """The case: the facts check found no settings file, said "nothing to check" and exited 0, two mornings in a row.
    Its row names the exit code that says so (`empty: 3`), and the first such run is told."""
    led = SQLiteLedger()
    assert fire(led, "facts-check", T, 3, "facts check: nothing to check, no facts.env in ~/.config/acme") == "empty"
    run = queue.runs(led)["facts-check"]
    assert (run.state, run.empty, run.exit) == ("empty", True, 3)
    key = f"job.empty:facts-check:{(T + timedelta(seconds=2)).isoformat()}"
    assert found(led, pol, T + timedelta(minutes=1)) == {key: (
        "The scheduled job `facts-check` ran and had nothing to do, though it should have: 1 run since 13 November "
        "2026 06:05 UTC. It said: facts check: nothing to check, no facts.env in ~/.config/acme")}
    fire(led, "facts-check", T + timedelta(days=1), 3, "facts check: nothing to check")
    assert list(found(led, pol, T + timedelta(days=1, minutes=1))) == [key]             # the same spell: no new notice
    (f,) = [f for f in health.check(pol, led, T + timedelta(days=1, minutes=1), T, jobs=schedule.parse(JOBS))
            if f.kind == "failed_jobs"]
    assert "facts-check, had nothing to do for 06:05 UTC on 14 November 2026, though it should have, 2 runs in a row" \
        in core_lines.health_line(f, T, 24)
    fire(led, "facts-check", T + timedelta(days=2), 0)
    assert found(led, pol, T + timedelta(days=2, minutes=1)) == {}
    assert fire(led, "agent-data", T, 3) == "failed"                        # a job whose row names no such code


def test_only_a_job_with_a_command_takes_empty_and_outside():
    assert (job("facts-check").empty, job("agent-data").empty, job("notices").outside, job("watch").outside) == \
        (3, None, True, False)
    for text, said_ in ((JOBS + "    empty: 3\n", None),
                        (JOBS.replace("empty: 3", "empty: 0"), "jobs.facts-check.empty is the exit code, from 1 to 255"),
                        (JOBS.replace("empty: 3", "empty: true"), "jobs.facts-check.empty is the exit code"),
                        (JOBS + "  runs:\n    with: watch\n    outside: true\n", "jobs.runs.outside is true or false, "
                                                                                 "for a job with a `run`"),
                        (JOBS.replace("outside: true", "outside: yes please"), "jobs.notices.outside is true or false")):
        if said_ is None:
            assert next(j for j in schedule.parse(text) if j.name == "notices").empty == 3
            continue
        with pytest.raises(schedule.PolicyError) as e:
            schedule.parse(text)
        assert said_ in str(e.value)


# --- a job that never ran -------------------------------------------------------------------------------------------
def test_a_job_that_never_ran_is_told_once_its_first_due_time_passed(pol):
    """A job with no run had no mark, so nothing read it: a new job that never started was invisible. The watch's pass
    keeps when each job joined the schedule, and its first due time after that is one it missed."""
    led = SQLiteLedger()
    jobs = schedule.parse(JOBS)
    assert found(led, pol, T) == {} and queue.first_seen(led) == {}         # no pass saw the schedule yet: nothing said
    joined = T - timedelta(minutes=3)                                       # 06:02
    assert queue.seen(led, jobs, joined) == dict.fromkeys(("watch", "facts-check", "agent-data", "notices"), joined)
    assert queue.seen(led, jobs, T) == dict.fromkeys(("watch", "facts-check", "agent-data", "notices"), joined)  # kept
    fire(led, "notices", T, 0)
    assert found(led, pol, T + timedelta(minutes=14)) == {}                 # facts-check was due 06:05: 15 minutes yet
    got = found(led, pol, T + timedelta(minutes=26))
    assert got == {
        "schedule.silent:facts-check:never": "The scheduled job `facts-check` has not run since it joined the "
        "schedule, and missed 13 November 2026 06:05 UTC. Check that `mand schedule` is running.",
        "schedule.silent:agent-data:never": "The scheduled job `agent-data` has not run since it joined the schedule, "
        "and missed 13 November 2026 06:10 UTC. Check that `mand schedule` is running.",
        f"schedule.silent:notices:{T.isoformat()}": "The scheduled job `notices` last ran for 13 November 2026 06:05 "
        "UTC, and missed 13 November 2026 06:15 UTC. Run `mand schedule install` again: a timer of its own runs it."}
    (f,) = [f for f in health.check(pol, led, T + timedelta(minutes=26), T, jobs=jobs) if f.kind == "failed_jobs"]
    assert "facts-check, never run, due 06:05 UTC on 13 November 2026" in core_lines.health_line(f, T, 24)
    fire(led, "facts-check", T, 0)
    assert "schedule.silent:facts-check:never" not in found(led, pol, T + timedelta(minutes=27))
    queue.seen(led, [j for j in jobs if j.name != "agent-data"], T)        # a job the schedule no longer names
    assert "agent-data" not in queue.first_seen(led)


def test_the_watchs_pass_keeps_when_each_job_joined_the_schedule(pol, tmp_path):
    from mandately.core import watch
    from test_reads import BoardSource
    led = SQLiteLedger(tmp_path / "l.db")
    watch.run_once(pol, led, BoardSource("multica", []), start=T, now=T, jobs=schedule.parse(JOBS))
    assert queue.first_seen(led) == dict.fromkeys(("watch", "facts-check", "agent-data", "notices"), T)


# --- what a team's own script says ----------------------------------------------------------------------------------
RULES = {"other_every_h": 6, "rules": [
    {"id": "hygiene-urgent", "when": ["kind_job.said"], "then": "push", "match": "^Hygiene, urgent: ", "every_h": 24,
     "why": "hygiene's own urgent class, once a day"},
    {"id": "facts-check", "when": ["kind_job.*"], "then": "hold", "match": "^facts check: ", "why": "a papercut: on health"}]}


def test_what_a_script_says_is_a_notice_by_the_rules_once_a_spell(pol):
    """The control plane's tools/alert.sh and policy/alerts.yml: a one-line summary, the first rule whose `match` fits
    decides, an unmatched one pushes, and `every_h` holds a repeat with its numbers blurred."""
    led, chat, conf = SQLiteLedger(), Chat(), notify.settings(RULES)
    hour = timedelta(hours=1)

    def run(now):
        led.set_cursor("watch:board", now)
        return notify.run([chat], conf, pol, led, now, True)
    said.say(led, "Hygiene, urgent: 3 backups over 8 days old", "Run backup.sh.", "job.said", "hygiene", T)
    said.say(led, "facts check: 2 panels return no rows", "", "job.said", "facts-check", T)
    said.say(led, "Weekly backup failed at step 4", "", "job.said", "backup", T)
    res = run(T + timedelta(minutes=1))
    assert [k.split(": ")[1].split(":")[0] for k in res.pushed] == ["job.said", "job.said"] and len(res.held) == 1
    assert sorted(n.text for n in chat.got) == ["Hygiene, urgent: 3 backups over 8 days old\nRun backup.sh.",
                                                "Weekly backup failed at step 4"]
    marks = {json.loads(v)["rule"]: json.loads(v) for v in led.marks("notify:").values()}
    assert (marks["hygiene-urgent"]["every_h"], marks["other"]["every_h"], marks["facts-check"]["state"]) == (24, 6, "held")
    # said again each hour with other numbers: the same notice, pushed again only after its rule's hours
    for h in range(1, 24):
        said.say(led, f"Hygiene, urgent: {3 + h} backups over {8 + h} days old", "", "job.said", "hygiene", T + h * hour)
        said.say(led, f"Weekly backup failed at step {h}", "", "job.said", "backup", T + h * hour)
        said.say(led, "facts check: 2 panels return no rows", "", "job.said", "facts-check", T + h * hour)
        run(T + h * hour + timedelta(minutes=1))
    assert [n.text.split(":")[0] for n in chat.got].count("Hygiene, urgent") == 1
    assert sum(n.text.startswith("Weekly backup") for n in chat.got) == 4       # at 0, 6, 12 and 18 hours: other, 6 h
    said.say(led, "Hygiene, urgent: 30 backups over 30 days old", "", "job.said", "hygiene", T + 24 * hour)
    run(T + 24 * hour + timedelta(minutes=1))
    assert [n.text for n in chat.got if n.text.startswith("Hygiene")][-1] == "Hygiene, urgent: 30 backups over 30 days old"
    assert sum(n.text.startswith("Hygiene") for n in chat.got) == 2             # a day later: once more
    assert len(led.marks("said:")) == 3                                         # one mark each, however often said
    (f,) = [f for f in health.check(pol, led, T + 24 * hour, T) if f.kind == "said"]
    assert f.count == 3 and {s["job"]: s["count"] for s in f.data["said"]} == {"hygiene": 25, "facts-check": 24,
                                                                               "backup": 24}


def test_what_was_said_is_kept_eight_days_and_shown_one(pol):
    """alert_policy.py `_memo_write` cut its memo of pushes at 8 days: a daily or weekly job that says the same again
    is still the same notice, so its rule's `every_h` holds. `mand health` lists the last day's."""
    led, chat = SQLiteLedger(), Chat()
    conf = notify.settings({"rules": [{"id": "no-credential", "when": ["kind_job.said"], "then": "push",
                                       "match": "^facts-daily: no credential", "every_h": 168, "why": "a person's"}]})
    day = timedelta(days=1)

    def run(now):
        led.set_cursor("watch:board", now)
        notify.run([chat], conf, pol, led, now, True)
    for d in range(8):                              # a daily job, a few minutes later each day
        at = T + d * day + timedelta(minutes=3 * d)
        said.say(led, "facts-daily: no credential for search", "", "job.said", "facts-daily", at)
        run(at + timedelta(minutes=1))
    assert len(chat.got) == 2                       # on the first day, and a week later: `every_h: 168`
    last = T + 7 * day + timedelta(minutes=21)
    assert len(said.standing(led, last + timedelta(hours=23), said.SHOWN)) == 1
    assert said.standing(led, last + timedelta(hours=24), said.SHOWN) == []        # health: the last day's
    assert [f.kind for f in health.check(pol, led, last + 2 * day, T) if f.kind == "said"] == []
    assert len(said.standing(led, last + 7 * day)) == 1
    late = last + 8 * day
    assert said.standing(led, late) == []
    run(late)
    assert led.marks("said:") == {} == led.marks("notify:")                     # the mark and its notice's
    said.say(led, "facts-daily: no credential for search", "", "job.said", "facts-daily", late)
    run(late + timedelta(minutes=1))
    assert len(chat.got) == 3                                                   # said anew: a new notice


def test_a_push_rule_without_every_h_pushes_each_time_it_is_said(pol):
    """alert_policy.py `decide`: only a rule with `every_h` holds a repeat (its `prod` rule had none, and pushed each
    time). A notice nobody says again (no `at`) is still pushed once, and one no rule fits once per 6 hours."""
    led, chat = SQLiteLedger(), Chat()
    conf = notify.settings({"rules": [{"id": "prod", "when": ["kind_job.said"], "then": "push", "match": "^prod ",
                                       "why": "prod is down for users"}]})
    assert conf.other_every_h == 6 == notify.Settings().other_every_h
    hour = timedelta(hours=1)
    for h in range(3):
        said.say(led, "prod down: the api answers 502", "", "job.said", "prod-watch", T + h * hour)
        said.say(led, "Weekly backup failed", "", "job.said", "backup", T + h * hour)
        for m in (1, 2):                            # two passes after each: the second pushes nothing
            led.set_cursor("watch:board", T + h * hour + timedelta(minutes=m))
            notify.run([chat], conf, pol, led, T + h * hour + timedelta(minutes=m), True)
    assert sum(n.text.startswith("prod down") for n in chat.got) == 3
    assert sum(n.text.startswith("Weekly backup") for n in chat.got) == 1

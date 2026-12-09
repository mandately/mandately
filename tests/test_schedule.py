"""The schedule (core.schedule): the default pack's schedule.yml names every recurring job, each runnable one runs a
real `mand` command, a team's file replaces it or its absence leaves it, a mistake names its line, and the cron and
systemd forms for one machine are pinned here and shown as they are in the install guide. A team's own command runs
as written (STK-3063), and every pack's schedule names only open issues under `later`."""
from __future__ import annotations

import shlex
import shutil
from pathlib import Path

import pytest

from conftest import OWN, OWN_RULES, private_pack
from mandately import cli
from mandately.core import policy, schedule
from mandately.core import schedule as core_schedule

ROOT = Path(__file__).resolve().parents[1]
PACKS = ROOT / "src" / "mandately" / "packs"
PACK = PACKS / "default"

CRONTAB = """\
# Mandately's schedule, in this machine's time.
# watch, every minute
* * * * * cd $HOME/src/your-repo && set -a && . $HOME/.config/mandately/env && $HOME/.local/bin/mand watch --once
# baseline, every hour
0 * * * * cd $HOME/src/your-repo && set -a && . $HOME/.config/mandately/env && $HOME/.local/bin/mand baseline --if-none
# dashboards, every 15 minutes
*/15 * * * * cd $HOME/src/your-repo && set -a && . $HOME/.config/mandately/env && $HOME/.local/bin/mand dashboards --once
# runs: done by the watch job's pass
# timeouts: done by the watch job's pass
# incidents: done by the watch job's pass
# spend: done by the watch job's pass
# rotation: done by the watch job's pass
# proposals: done by the watch job's pass, every hour
# leaks, every hour
0 * * * * cd $HOME/src/your-repo && set -a && . $HOME/.config/mandately/env && $HOME/.local/bin/mand leaks
# merge-check: done by the watch job's pass
# dispatch: done by the watch job's pass
# isolation, every 10 minutes
*/10 * * * * cd $HOME/src/your-repo && set -a && . $HOME/.config/mandately/env && $HOME/.local/bin/mand runner check
# skills, every 10 minutes
*/10 * * * * cd $HOME/src/your-repo && set -a && . $HOME/.config/mandately/env && $HOME/.local/bin/mand skills push
# notices, every 5 minutes
*/5 * * * * cd $HOME/src/your-repo && set -a && . $HOME/.config/mandately/env && $HOME/.local/bin/mand health --push
# rerun, every minute
* * * * * cd $HOME/src/your-repo && set -a && . $HOME/.config/mandately/env && $HOME/.local/bin/mand ready --rerun
# signin, every hour
0 * * * * cd $HOME/src/your-repo && set -a && . $HOME/.config/mandately/env && $HOME/.local/bin/mand ready --signin
# boxes: done by the watch job's pass
# steward-canary: done by the watch job's pass
# digest, every day at 07:00: not runnable yet (STK-2621)
# retention, every day at 03:00
0 3 * * * cd $HOME/src/your-repo && set -a && . $HOME/.config/mandately/env && $HOME/.local/bin/mand retention --apply
# report, every week on friday at 09:00
0 9 * * 5 cd $HOME/src/your-repo && set -a && . $HOME/.config/mandately/env && $HOME/.local/bin/mand report
# departure, every day at 18:30
30 18 * * * cd $HOME/src/your-repo && set -a && . $HOME/.config/mandately/env && $HOME/.local/bin/mand departure
# defaults, every month on day 1 at 06:00
0 6 1 * * cd $HOME/src/your-repo && set -a && . $HOME/.config/mandately/env && $HOME/.local/bin/mand defaults --propose
"""

UNITS = """\
# mandately-watch.service
[Unit]
Description=Mandately: watch

[Service]
Type=oneshot
WorkingDirectory=%h/src/your-repo
EnvironmentFile=%h/.config/mandately/env
ExecStart=%h/.local/bin/mand watch --once
# mandately-watch.timer
[Unit]
Description=Mandately: watch, every minute

[Timer]
OnCalendar=*-*-* *:*:00
Persistent=true

[Install]
WantedBy=timers.target
# mandately-baseline.service
[Unit]
Description=Mandately: baseline

[Service]
Type=oneshot
WorkingDirectory=%h/src/your-repo
EnvironmentFile=%h/.config/mandately/env
ExecStart=%h/.local/bin/mand baseline --if-none
# mandately-baseline.timer
[Unit]
Description=Mandately: baseline, every hour

[Timer]
OnCalendar=*-*-* *:00:00
Persistent=true

[Install]
WantedBy=timers.target
# mandately-dashboards.service
[Unit]
Description=Mandately: dashboards

[Service]
Type=oneshot
WorkingDirectory=%h/src/your-repo
EnvironmentFile=%h/.config/mandately/env
ExecStart=%h/.local/bin/mand dashboards --once
# mandately-dashboards.timer
[Unit]
Description=Mandately: dashboards, every 15 minutes

[Timer]
OnCalendar=*-*-* *:00/15:00
Persistent=true

[Install]
WantedBy=timers.target
# mandately-leaks.service
[Unit]
Description=Mandately: leaks

[Service]
Type=oneshot
WorkingDirectory=%h/src/your-repo
EnvironmentFile=%h/.config/mandately/env
ExecStart=%h/.local/bin/mand leaks
# mandately-leaks.timer
[Unit]
Description=Mandately: leaks, every hour

[Timer]
OnCalendar=*-*-* *:00:00
Persistent=true

[Install]
WantedBy=timers.target
# mandately-isolation.service
[Unit]
Description=Mandately: isolation

[Service]
Type=oneshot
WorkingDirectory=%h/src/your-repo
EnvironmentFile=%h/.config/mandately/env
ExecStart=%h/.local/bin/mand runner check
# mandately-isolation.timer
[Unit]
Description=Mandately: isolation, every 10 minutes

[Timer]
OnCalendar=*-*-* *:00/10:00
Persistent=true

[Install]
WantedBy=timers.target
# mandately-skills.service
[Unit]
Description=Mandately: skills

[Service]
Type=oneshot
WorkingDirectory=%h/src/your-repo
EnvironmentFile=%h/.config/mandately/env
ExecStart=%h/.local/bin/mand skills push
# mandately-skills.timer
[Unit]
Description=Mandately: skills, every 10 minutes

[Timer]
OnCalendar=*-*-* *:00/10:00
Persistent=true

[Install]
WantedBy=timers.target
# mandately-notices.service
[Unit]
Description=Mandately: notices

[Service]
Type=oneshot
WorkingDirectory=%h/src/your-repo
EnvironmentFile=%h/.config/mandately/env
ExecStart=%h/.local/bin/mand health --push
# mandately-notices.timer
[Unit]
Description=Mandately: notices, every 5 minutes

[Timer]
OnCalendar=*-*-* *:00/5:00
Persistent=true

[Install]
WantedBy=timers.target
# mandately-rerun.service
[Unit]
Description=Mandately: rerun

[Service]
Type=oneshot
WorkingDirectory=%h/src/your-repo
EnvironmentFile=%h/.config/mandately/env
ExecStart=%h/.local/bin/mand ready --rerun
# mandately-rerun.timer
[Unit]
Description=Mandately: rerun, every minute

[Timer]
OnCalendar=*-*-* *:*:00
Persistent=true

[Install]
WantedBy=timers.target
# mandately-signin.service
[Unit]
Description=Mandately: signin

[Service]
Type=oneshot
WorkingDirectory=%h/src/your-repo
EnvironmentFile=%h/.config/mandately/env
ExecStart=%h/.local/bin/mand ready --signin
# mandately-signin.timer
[Unit]
Description=Mandately: signin, every hour

[Timer]
OnCalendar=*-*-* *:00:00
Persistent=true

[Install]
WantedBy=timers.target
# mandately-retention.service
[Unit]
Description=Mandately: retention

[Service]
Type=oneshot
WorkingDirectory=%h/src/your-repo
EnvironmentFile=%h/.config/mandately/env
ExecStart=%h/.local/bin/mand retention --apply
# mandately-retention.timer
[Unit]
Description=Mandately: retention, every day at 03:00

[Timer]
OnCalendar=*-*-* 03:00:00
Persistent=true

[Install]
WantedBy=timers.target
# mandately-report.service
[Unit]
Description=Mandately: report

[Service]
Type=oneshot
WorkingDirectory=%h/src/your-repo
EnvironmentFile=%h/.config/mandately/env
ExecStart=%h/.local/bin/mand report
# mandately-report.timer
[Unit]
Description=Mandately: report, every week on friday at 09:00

[Timer]
OnCalendar=Fri *-*-* 09:00:00
Persistent=true

[Install]
WantedBy=timers.target
# mandately-departure.service
[Unit]
Description=Mandately: departure

[Service]
Type=oneshot
WorkingDirectory=%h/src/your-repo
EnvironmentFile=%h/.config/mandately/env
ExecStart=%h/.local/bin/mand departure
# mandately-departure.timer
[Unit]
Description=Mandately: departure, every day at 18:30

[Timer]
OnCalendar=*-*-* 18:30:00
Persistent=true

[Install]
WantedBy=timers.target
# mandately-defaults.service
[Unit]
Description=Mandately: defaults

[Service]
Type=oneshot
WorkingDirectory=%h/src/your-repo
EnvironmentFile=%h/.config/mandately/env
ExecStart=%h/.local/bin/mand defaults --propose
# mandately-defaults.timer
[Unit]
Description=Mandately: defaults, every month on day 1 at 06:00

[Timer]
OnCalendar=*-*-01 06:00:00
Persistent=true

[Install]
WantedBy=timers.target
"""


@pytest.fixture
def rules(tmp_path: Path) -> Path:
    """A team's rules folder from before the schedule: the four files and nothing else."""
    d = tmp_path / ".mandately"
    d.mkdir()
    for name in policy.FILES:
        shutil.copy(PACK / name, d / name)
    return d


def test_the_default_schedule_names_every_recurring_job():
    jobs = {j.name: j for j in schedule.load(PACK)}
    assert list(jobs) == ["watch", "baseline", "dashboards", "runs", "timeouts", "incidents", "spend", "rotation", "proposals",
                          "leaks", "merge-check", "dispatch", "isolation", "skills", "notices", "rerun", "signin", "boxes",
                          "steward-canary",
                          "digest",
                          "retention", "report", "departure", "defaults"]
    minute = [n for n, j in jobs.items() if j.every == "minute"]
    assert minute == ["watch", "runs", "timeouts", "incidents", "spend", "rotation", "merge-check", "dispatch",
                      "rerun", "boxes", "steward-canary"]   # `with`: its job's cadence
    assert (jobs["leaks"].every, jobs["leaks"].run) == ("hour", "mand leaks")
    assert (jobs["baseline"].every, jobs["baseline"].run, jobs["baseline"].unless) == (
        "hour", "mand baseline --if-none", "recorded")                  # measured while none is recorded (STK-3080)
    assert (jobs["dashboards"].every, jobs["dashboards"].run) == ("15 minutes", "mand dashboards --once")  # STK-3366
    assert jobs["isolation"].every == jobs["skills"].every == "10 minutes"
    assert jobs["skills"].run == "mand skills push"
    assert (jobs["notices"].every, jobs["notices"].run) == ("5 minutes", "mand health --push")
    assert jobs["rerun"].run == "mand ready --rerun"                        # on the daemon's machine (STK-3111)
    assert (jobs["signin"].every, jobs["signin"].run) == ("hour", "mand ready --signin")   # the same (STK-3115)
    assert [n for n, j in jobs.items() if j.every == "day"] == ["digest", "retention", "departure"]
    assert jobs["retention"].run == "mand retention --apply"
    assert (jobs["report"].every, jobs["report"].day) == ("week", "friday")
    assert (jobs["departure"].at, jobs["departure"].run) == ("18:30", "mand departure")    # the ship ask (STK-3227)
    assert (jobs["defaults"].every, jobs["defaults"].day, jobs["defaults"].run) == (
        "month", "1", "mand defaults --propose")             # the rules' numbers from the ledger (STK-3228)
    assert jobs["runs"].with_ == "watch" and not jobs["runs"].runnable
    assert jobs["timeouts"].with_ == "watch" and not jobs["timeouts"].runnable
    assert jobs["incidents"].with_ == jobs["spend"].with_ == jobs["merge-check"].with_ == "watch"


def test_a_run_now_on_the_baseline_job_measures_again_and_replaces_it_where_its_timed_runs_keep_if_none(rules):
    """Reports' Measure again (STK-4550): a person's Run now runs a job's `asked_run`. The baseline job's (`unless:
    recorded`) drops the `--if-none` its timed runs keep and replaces the recorded baseline; a team's own options stay,
    and every other job's Run now is its own command. Both commands parse as `mand` reads them."""
    jobs = {j.name: j for j in schedule.load(PACK)}
    assert (jobs["baseline"].run, jobs["baseline"].asked_run) == ("mand baseline --if-none", "mand baseline --replace")
    assert all(j.asked_run == j.run for n, j in jobs.items() if n != "baseline")
    for words in (shlex.split(jobs["baseline"].run), shlex.split(jobs["baseline"].asked_run)):
        cli.parser().parse_args(words[1:])
    (rules / "schedule.yml").write_text("jobs:\n  history:\n    every: day\n    run: mand baseline --days 30\n"
                                        "    unless: recorded\n  again:\n    every: day\n"
                                        "    run: mand baseline --replace --if-none\n    unless: recorded\n")
    own = {j.name: j for j in schedule.load(rules)}
    assert (own["history"].run, own["history"].asked_run) == ("mand baseline --days 30 --if-none",
                                                              "mand baseline --days 30 --replace")
    assert own["again"].asked_run == "mand baseline --replace"          # never twice


def test_every_job_runs_a_real_command_or_names_the_issue_that_builds_it():
    for job in schedule.load(PACK):
        if job.runnable:
            words = shlex.split(job.run)
            assert words[0] == "mand" and words[1] in cli.VERBS, job
            cli.parser().parse_args(words[1:])                  # the whole command parses, options included
        elif not job.with_:
            assert job.later.startswith("STK-"), job


def test_every_job_of_the_default_pack_and_the_teams_own_has_a_title_and_a_does_line():
    """Flows > Loops names each job in words and says in one line what it does (STK-3867): the default pack and
    the operating team's own file set both on every job, in sentence case, one line ending with a full stop."""
    for folder in (PACK, *([OWN_RULES] if OWN_RULES.is_dir() else [])):
        for job in schedule.load(folder):
            assert job.title and job.title[0].isupper() and "\u2014" not in job.title, (folder, job.name)
            assert job.does.endswith(".") and "\n" not in job.does and "\u2014" not in job.does, (folder, job.name)


def test_a_job_without_a_title_or_a_does_line_loads_as_before():
    """Both are optional: a file from before STK-3867 loads its jobs as it did, empty, and Loops says the job's name
    and its command; a `with` job keeps its own words, not its host's."""
    old = schedule.parse("jobs:\n  watch:\n    every: minute\n    run: mand watch --once\n  runs:\n    with: watch\n")
    assert [(j.title, j.does) for j in old] == [("", ""), ("", "")]
    new = schedule.parse("jobs:\n  watch:\n    title: The watch\n    every: minute\n    run: mand watch --once\n"
                         "  runs:\n    title: Agents' runs\n    does: Records your agents' runs.\n    with: watch\n")
    assert [(j.title, j.does, j.every) for j in new] == [("The watch", "", "minute"),
                                                         ("Agents' runs", "Records your agents' runs.", "minute")]
    with pytest.raises(policy.PolicyError, match="jobs.watch.title is the job's name in words"):
        schedule.parse("jobs:\n  watch:\n    title: ''\n    every: minute\n    run: mand watch --once\n")


# The default jobs not runnable yet, each with the open issue that builds it (STK-2983). Every other default job has a
# `run` or a `with`, so a new `later` in the pack changes this list, and review decides it. Read when that issue
# closes: the board is not read here.
WAITING = {"digest": "STK-2621"}


def test_every_default_job_runs_but_the_ones_listed_as_waiting():
    jobs = schedule.load(PACK)
    assert {j.name: j.later for j in jobs if not j.run and not j.with_} == WAITING


def test_rules_without_the_file_load_and_get_the_default_schedule(rules):
    assert policy.load(rules).owner                             # the rules folder still loads as it did
    assert schedule.load(rules) == schedule.load(PACK)


def test_a_teams_own_file_replaces_the_default_whole(rules):
    (rules / "schedule.yml").write_text("jobs:\n  watch:\n    every: 5 minutes\n    run: mand watch --once\n")
    assert schedule.load(rules) == [schedule.Job("watch", "5 minutes", run="mand watch --once")]


@pytest.mark.parametrize("text, needle", [
    ("jobs:\n  watch:\n    every: minute\n    run: mand watch --once\n    evry: hour\n",
     "line 5: jobs.watch.evry is not a setting"),
    ("jobs:\n  watch:\n    every: fortnight\n    run: mand watch --once\n",
     "line 3: jobs.watch.every: `fortnight` is not a cadence"),
    ("jobs:\n  watch:\n    every: 7 minutes\n    run: mand watch --once\n", "line 3: jobs.watch.every: `7 minutes`"),
    ("jobs:\n  watch:\n    every: 7 seconds\n    run: mand watch --once\n", "line 3: jobs.watch.every: `7 seconds`"),
    ("jobs:\n  watch:\n    every: 2 seconds\n    run: mand watch --once\n", "line 3: jobs.watch.every: `2 seconds`"),
    ("jobs:\n  watch:\n    every: 60 seconds\n    run: mand watch --once\n", "line 3: jobs.watch.every: `60 seconds`"),
    ("jobs:\n  backups:\n    every: day\n    at: 10:30\n    later: STK-1\n", "line 4: jobs.backups.at is a time in quotes"),
    ("jobs:\n  backups:\n    every: day\n    at: \"25:00\"\n    later: STK-1\n", "line 4: jobs.backups.at"),
    ("jobs:\n  watch:\n    every: minute\n    at: \"09:00\"\n    run: mand watch --once\n",
     "line 4: jobs.watch.at is for a job that runs every day"),
    ("jobs:\n  watch:\n    every: minute\n    day: friday\n    run: mand watch --once\n",
     "line 4: jobs.watch.day is for a job that runs every week or month"),
    ("jobs:\n  report:\n    every: week\n    day: Fri\n    run: mand report\n", "line 4: jobs.report.day is a weekday"),
    ("jobs:\n  restore:\n    every: month\n    day: 31\n    later: STK-1\n", "line 4: jobs.restore.day is a day of the"),
    ("jobs:\n  watch:\n    every: minute\n    run: mand watch --once\n    later: STK-1\n", "line 2: jobs.watch takes one"),
    ("jobs:\n  watch:\n    every: minute\n", "line 2: jobs.watch takes one"),
    ("jobs:\n  watch:\n    run: mand watch --once\n", "line 2: jobs.watch: missing `every`"),
    ("jobs:\n  watch:\n    every: minute\n    run: mand\n", "line 4: jobs.watch.run names a `mand` command"),
    ("jobs:\n  n:\n    every: day\n    run: scripts/a.sh && scripts/b.sh\n", "line 4: jobs.n.run has shell syntax"),
    ("jobs:\n  n:\n    every: day\n    run: scripts/a.sh > out.log\n", "line 4: jobs.n.run has shell syntax"),
    ("jobs:\n  n:\n    every: day\n    run: echo $HOME\n", "line 4: jobs.n.run has shell syntax"),
    ("jobs:\n  n:\n    every: day\n    run: \"scripts/a.sh 'b\"\n", "line 4: jobs.n.run has a quote that does not"),
    ("jobs:\n  Watch:\n    every: minute\n    run: mand watch --once\n", "line 2: jobs.Watch: a job's name"),
    ("jobs:\n  runs:\n    with: watch\n", "line 3: jobs.runs.with names `watch`"),
    ("jobs:\n  a:\n    every: minute\n    later: STK-1\n  runs:\n    with: a\n", "line 6: jobs.runs.with names `a`"),
    ("jobs:\n  w:\n    every: minute\n    run: mand watch\n  runs:\n    with: w\n    every: hour\n",
     "line 7: jobs.runs.every: a job done `with` another"),
    ("timezone: UTC\njobs:\n  w:\n    every: minute\n    run: mand watch\n", "line 1: `timezone` is not a setting"),
    ("jobs: []\n", "line 1: `jobs` maps each job's name"),
    ("jobs:\n  b:\n    every: hour\n    run: mand baseline\n    unless: done\n", "line 5: jobs.b.unless: `done` is not a"),
    ("jobs:\n  b:\n    every: hour\n    run: mand report\n    unless: recorded\n", "line 5: jobs.b.unless: `recorded` is for"),
    ("jobs:\n  b:\n    every: hour\n    later: STK-1\n    unless: recorded\n", "line 5: jobs.b.unless: `recorded` is for"),
    ("jobs:\n  w: [minute]\n", "line 2: jobs.w must be a mapping"),
    ("jobs: {w: {every: minute\n", "not valid YAML"),
])
def test_a_mistake_names_its_line_and_key(rules, text, needle):
    (rules / "schedule.yml").write_text(text)
    with pytest.raises(policy.PolicyError) as e:
        schedule.load(rules)
    assert e.value.args[0].startswith("schedule.yml") and needle in e.value.args[0], e.value.args[0]


@pytest.mark.parametrize("spec, cron, calendar", [
    ("every: 10 seconds", "* * * * *", "*-*-* *:*:00/10"),     # cron's floor is a minute: `crontab` adds the rest
    ("every: minute", "* * * * *", "*-*-* *:*:00"),
    ("every: 15 minutes", "*/15 * * * *", "*-*-* *:00/15:00"),
    ("every: hour", "0 * * * *", "*-*-* *:00:00"),
    ("every: 6 hours", "0 */6 * * *", "*-*-* 00/6:00:00"),
    ("every: day", "0 0 * * *", "*-*-* 00:00:00"),
    ("{every: day, at: \"23:45\"}", "45 23 * * *", "*-*-* 23:45:00"),
    ("every: week", "0 0 * * 1", "Mon *-*-* 00:00:00"),
    ("{every: week, day: sunday, at: \"06:30\"}", "30 6 * * 0", "Sun *-*-* 06:30:00"),
    ("every: month", "0 0 1 * *", "*-*-01 00:00:00"),
    ("{every: month, day: 15, at: \"12:00\"}", "0 12 15 * *", "*-*-15 12:00:00"),
])
def test_each_cadence_reads_the_same_in_cron_and_systemd(spec, cron, calendar):
    body = spec if spec.startswith("{") else "{" + spec + "}"
    job, = schedule.parse(f"jobs:\n  j: {body[:-1]}, run: mand report}}\n")
    assert (schedule.cron(job), schedule.on_calendar(job)) == (cron, calendar)


def test_a_job_every_n_seconds_gets_a_line_for_each_part_of_the_minute_in_cron_and_a_timer_to_the_second():
    """STK-4785: the watch every 10 seconds. Cron starts a line once a minute at most, so the job has one line for each
    15 seconds here, each after a sleep of its offset; systemd's timer fires to the second, as its default accuracy is a
    minute."""
    jobs = schedule.parse("jobs:\n  watch:\n    every: 15 seconds\n    run: mand watch --once\n")
    lines = [line for line in schedule.crontab(jobs).splitlines() if not line.startswith("#")]
    tail = "cd $HOME/src/your-repo && set -a && . $HOME/.config/mandately/env && $HOME/.local/bin/mand watch --once"
    assert lines == [f"* * * * * {tail}", f"* * * * * sleep 15; {tail}", f"* * * * * sleep 30; {tail}",
                     f"* * * * * sleep 45; {tail}"]
    assert "# watch, every 15 seconds" in schedule.crontab(jobs)
    timer = schedule.systemd_units(jobs)["mandately-watch.timer"]
    assert "OnCalendar=*-*-* *:*:00/15\nAccuracySec=1s\nPersistent=true\n" in timer
    assert "AccuracySec" not in schedule.systemd_units(schedule.parse(
        "jobs:\n  watch:\n    every: minute\n    run: mand watch --once\n"))["mandately-watch.timer"]


def test_a_percent_sign_in_a_command_is_escaped_for_cron_and_systemd():
    jobs = schedule.parse("jobs:\n  r:\n    every: day\n    run: mand report --since 2026-11-16%\n")
    assert r"--since 2026-11-16\%" in schedule.crontab(jobs)
    assert "ExecStart=%h/.local/bin/mand report --since 2026-11-16%%\n" in schedule.systemd_units(jobs)[
        "mandately-r.service"]


def test_the_default_schedule_renders_as_pinned_for_cron_and_systemd():
    jobs = schedule.load(PACK)
    assert schedule.crontab(jobs) == CRONTAB
    assert "".join(f"# {n}\n{t}" for n, t in schedule.systemd_units(jobs).items()) == UNITS


def test_the_install_guide_starts_and_stops_the_schedule_with_one_command_each():
    """The guide's hand-written units went (STK-2804): `mand schedule install` writes them from the same function."""
    guide = (ROOT / "docs" / "getting-started" / "turn-your-rules-on.md").read_text()    # Keep the watch running
    assert "```bash\nmand schedule install\n```" in guide and "```bash\nmand schedule remove\n```" in guide
    assert "cat > ~/.config/systemd/user" not in guide and "crontab -e" not in guide


def test_a_command_of_the_teams_own_parses_and_runs_as_written_in_cron_and_systemd():
    jobs = schedule.parse("jobs:\n  hygiene:\n    every: hour\n    run: python3 scripts/hygiene.py --act\n"
                          "  nightly:\n    every: day\n    at: \"05:15\"\n    run: scripts/nightly.sh 'a b' 10%\n"
                          "  watch:\n    every: minute\n    run: mand watch --once\n")
    assert [(j.name, j.runnable, schedule.is_mand(j.run)) for j in jobs] == [
        ("hygiene", True, False), ("nightly", True, False), ("watch", True, True)]
    tab = schedule.crontab(jobs)
    assert ("0 * * * * cd $HOME/src/your-repo && set -a && . $HOME/.config/mandately/env && python3 "
            "scripts/hygiene.py --act\n") in tab
    assert "15 5 * * * cd $HOME/src/your-repo && set -a && . $HOME/.config/mandately/env && scripts/nightly.sh 'a b' 10\\%\n" in tab
    assert "&& $HOME/.local/bin/mand watch --once\n" in tab                  # a `mand` job is as it was
    units = schedule.systemd_units(jobs)
    assert "ExecStart=/usr/bin/env python3 scripts/hygiene.py --act\n" in units["mandately-hygiene.service"]
    assert "ExecStart=/usr/bin/env scripts/nightly.sh 'a b' 10%%\n" in units["mandately-nightly.service"]
    assert "WorkingDirectory=%h/src/your-repo\n" in units["mandately-nightly.service"]
    assert "ExecStart=%h/.local/bin/mand watch --once\n" in units["mandately-watch.service"]


# The jobs of every pack that are not runnable yet, each with the open issue that builds or switches it on. A new
# `later` changes this list, and review decides it. Read when one of these issues closes: the board is not read here.
OPEN_LATER = {
    "default": {"digest": "STK-2621"},
    OWN: {"digest": "STK-2621"},            # the operating team's own jobs run since STK-3062
}


def test_every_packs_schedule_parses_and_names_only_open_issues_under_later():
    packs = {p.parent.name: p for p in sorted(PACKS.glob("*/schedule.yml"))}
    if (OWN_RULES / "schedule.yml").exists():
        packs[OWN] = OWN_RULES / "schedule.yml"     # the operating team's own rules, where this copy holds them
    assert set(packs) == set(OPEN_LATER) - ({OWN} - set(packs))   # they stay private
    for name, path in packs.items():
        jobs = schedule.parse(path.read_text())
        assert {j.name: j.later for j in jobs if j.later} == OPEN_LATER[name], name


def test_the_stack_follows_main_in_the_private_pack_and_the_default_pack_only_names_the_job():
    """`mand up --follow` (STK-3350): the team's checkout is a value in its row; a team on a released package upgrades
    by a pin change, so the default pack carries the row as a comment, and nothing runs it there."""
    [job] = [j for j in schedule.load(private_pack()) if j.name == "follow-main"]
    assert job.run.startswith("mand up --follow /") and len(job.run.split()) == 4 and schedule.is_mand(job.run)
    assert not schedule.stack_job(job.run)              # the host's schedule runs it, never the stack's services
    assert "follow-main" not in {j.name for j in schedule.load(PACK)}
    text = (PACK / schedule.FILE).read_text()
    assert "#   follow-main:\n#     every: 10 minutes\n#     run: mand up --follow " in text.replace("  #", "#")


def test_a_must_have_job_says_why_and_the_default_pack_marks_the_engines():
    jobs = schedule.parse("jobs:\n  watch:\n    every: minute\n    run: mand watch --once\n    must: The engine.\n"
                          "  runs:\n    with: watch\n    must: Runs are read here.\n  leaks:\n    every: hour\n"
                          "    run: mand leaks\n")
    assert [(j.name, j.must) for j in jobs] == [("watch", "The engine."), ("runs", "Runs are read here."), ("leaks", "")]
    with pytest.raises(policy.PolicyError, match="jobs.watch.must says in one sentence why the job is a must-have"):
        schedule.parse("jobs:\n  watch:\n    every: minute\n    run: mand watch --once\n    must: ''\n")
    assert list(schedule.must_haves()) == ["watch", "runs", "timeouts", "incidents", "spend", "rotation", "merge-check",
                                           "dispatch"]


def test_the_watchs_cadence_is_the_schedules_watch_job_else_the_default_packs(tmp_path):
    """STK-3309: the stack's watch and its healthcheck read one cadence, schedule.yml's `watch` job, in seconds."""
    assert schedule.every("watch") == (60, "every minute")                      # the default pack's
    assert schedule.every("watch", tmp_path) == (60, "every minute")            # a team with no schedule.yml
    (tmp_path / "schedule.yml").write_text("jobs:\n  watch:\n    every: 5 minutes\n    run: mand watch --once\n")
    assert schedule.every("watch", tmp_path) == (300, "every 5 minutes")
    (tmp_path / "schedule.yml").write_text("jobs:\n  hygiene:\n    every: hour\n    run: scripts/hygiene.py\n")
    assert schedule.every("watch", tmp_path) == (60, "every minute")            # one without a watch job
    (tmp_path / "schedule.yml").write_text("jobs:\n  watch:\n    every: 7 minutes\n    run: mand watch --once\n")
    with pytest.raises(policy.PolicyError, match="jobs.watch.every"):
        schedule.every("watch", tmp_path)
    assert [schedule.seconds(e) for e in ("minute", "10 minutes", "hour", "2 hours", "day", "week")] == [
        60, 600, 3600, 7200, 86400, 604800]
    (tmp_path / "schedule.yml").write_text("jobs:\n  watch:\n    every: 10 seconds\n    run: mand watch --once\n")
    assert schedule.every("watch", tmp_path) == (10, "every 10 seconds")     # STK-4785: near real time
    assert [schedule.seconds(f"{n} seconds") for n in (5, 6, 10, 12, 15, 20, 30)] == [5, 6, 10, 12, 15, 20, 30]


def test_the_dashboards_cadence_is_the_schedules_dashboards_job_else_the_default_packs(tmp_path):
    """STK-3366: the stack's dashboards write at schedule.yml's `dashboards` cadence, read as the watch's is."""
    assert schedule.every("dashboards") == (900, "every 15 minutes")            # the default pack's
    assert schedule.every("dashboards", tmp_path) == (900, "every 15 minutes")  # a team with no schedule.yml
    (tmp_path / "schedule.yml").write_text("jobs:\n  dashboards:\n    every: 30 minutes\n"
                                           "    run: mand dashboards --once\n")
    assert schedule.every("dashboards", tmp_path) == (1800, "every 30 minutes")
    (tmp_path / "schedule.yml").write_text("jobs:\n  watch:\n    every: 5 minutes\n    run: mand watch --once\n")
    assert schedule.every("dashboards", tmp_path) == (900, "every 15 minutes")  # one without a dashboards job
    (tmp_path / "schedule.yml").write_text("jobs:\n  dashboards:\n    every: 7 minutes\n"
                                           "    run: mand dashboards --once\n")
    with pytest.raises(policy.PolicyError, match="jobs.dashboards.every"):
        schedule.every("dashboards", tmp_path)


def test_the_stack_runs_the_dashboards_job_so_no_schedule_does_and_health_leaves_it_out(tmp_path, monkeypatch):
    """STK-3366: the default pack's `dashboards` job is one of the stack's verbs (core.schedule STACK_VERBS): the
    schedule's install, queue and Hatchet leave it to the stack where one runs (cli/schedule.py `stack_jobs`), and
    health's `failed_jobs` never reads it (core.schedule `watched`)."""
    from mandately.cli import local
    from mandately.cli import schedule as schedule_cli
    jobs = schedule.load(tmp_path)
    job = next(j for j in jobs if j.name == "dashboards")
    assert job.run == "mand dashboards --once" and schedule.stack_job(job.run)
    assert "dashboards" not in [j.name for j in core_schedule.jobs_watched(tmp_path)]
    monkeypatch.setattr(local, "here", lambda: tmp_path)
    assert schedule_cli.stack_jobs(jobs) == ["watch", "baseline", "dashboards"]
    monkeypatch.setattr(local, "here", lambda: None)                              # no stack on this machine
    assert schedule_cli.stack_jobs(jobs) == []

# SPDX-License-Identifier: BUSL-1.1
"""What Settings > Setup check decides of the stack (STK-4498; STK-5394, from cli/settings.py, which draws it): each
service `mand up` starts, up, stopped, waiting or not used, by what the stack keeps on the ledger, and the rule that
decides it (`stack`); and the watch's last whole pass (`watch_passed`), with when the stack's own checks count it
stopped (`WATCH_PASSED`, `watch_after`, from cli/up.py).
"""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from mandately.core.stands import rule


# Each service `mand up` starts (cli/up.py `SERVICES`), up or stopped by what the stack keeps on the ledger (core.reads
# `readings`, STK-4492), never by asking docker: the page is served by the stack, so it starts and stops nothing.
UP, STOPPED, WAITING, UNUSED, ADDRESS, UNNAMED = "up", "stopped", "waiting", "not used", "address", "not named"


START, STOP = "mand up", "mand up --stop"


def _at(raw) -> datetime | None:
    try:
        return datetime.fromisoformat(raw) if isinstance(raw, str) and raw else None
    except ValueError:
        return None


def _minutes(d) -> int:
    return round(d.total_seconds() / 60)


def _limits(folder: Path) -> tuple:
    """(schedule.yml `limits`, the watch's and the dashboards' cadence in seconds), from the page's rules, else the
    default pack's, as the stack's own loops read them (core.schedule `every`)."""
    from mandately.core import policy as core_policy
    from mandately.core import schedule
    try:
        jobs = schedule.load(folder)
        return schedule.limits_of(jobs), schedule.every("watch", folder)[0], schedule.every("dashboards", folder)[0]
    except (core_policy.PolicyError, OSError, ValueError):
        return schedule.Limits(), schedule.every("watch")[0], schedule.every("dashboards")[0]


def stack(kept: dict | None, watched: datetime | None, links: dict, folder: Path, now: datetime,
          down: bool = False) -> dict:
    """Your stack: each service of `mand up` with its state, its last beat and the rule that decides it. `kept` is
    core.reads `readings` (None when the ledger did not open: `down`), `watched` the watch's last whole pass (its
    cursors, as core.health `silent_watch` reads them), `links` the stack's addresses (cli/signin.py `team_from`).
    - Postgres is up when the ledger the page opened is the Postgres one; not used when the ledger is a SQLite file.
    - Hatchet is the scheduler's beat (core.notify `beat`): stopped while a gap stands, as Integrations says.
    - The watch is stopped once its last pass is older than schedule.yml `limits.watch` (core.health `silent_watch`).
    - The dashboards writer is stopped once its last write is older than its cadence and `limits.silent`.
    - Grafana is its address, which the page links to; the page cannot see it run."""
    limits, _, dash_every = _limits(folder)
    kept = kept or {}
    store = kept.get("ledger")
    pg = {"key": "postgres", "name": "Postgres", "beat": "Answered", "rule": rule("cli/local.py", "open_ledger")}
    if down:
        pg.update(state=STOPPED, at=None, says="Your ledger did not answer this page.")
    elif store == "postgres":
        pg.update(state=UP, at=now.isoformat(), says="Your ledger answers from it.")
    else:
        pg.update(state=UNUSED, at=None, says="Your ledger is a SQLite file, so no Postgres holds it.")

    hatchet = {"key": "hatchet", "name": "Hatchet", "beat": "A job started", "rule": rule("core/notify.py", "beat"),
               "address": links.get("hatchet") or None}
    beat = kept.get("scheduler") or {}
    gap = beat.get("gap") if isinstance(beat.get("gap"), dict) else None
    if down or not beat.get("beat"):
        hatchet.update(state=WAITING, at=None, says="No job of your schedule has started yet.")
    elif gap and not gap.get("resumed"):
        hatchet.update(state=STOPPED, at=beat["beat"], since=gap.get("since"),
                       says="No job of your schedule has started since its last beat.")
    else:
        hatchet.update(state=UP, at=beat["beat"], says="It starts each job of your schedule on time.")

    watch = {"key": "watch", "name": "The watch", "beat": "Passed", "rule": rule("schedule.yml", "limits.watch")}
    if down or watched is None:
        watch.update(state=WAITING, at=None, says="It has not passed yet.")
    elif now - watched > limits.watch:
        watch.update(state=STOPPED, at=watched.isoformat(),
                     says=f"Its last pass is more than {_minutes(limits.watch)} minutes old.")
    else:
        watch.update(state=UP, at=watched.isoformat(), says="It reads your board and git, and records what happened.")

    dash = {"key": "dashboards", "name": "The dashboards writer", "beat": "Wrote",
            "rule": rule("schedule.yml", "limits.silent")}
    wrote = kept.get("dashboards") or {}
    last = _at(wrote.get("at"))
    after = timedelta(seconds=dash_every) + limits.silent
    if down or last is None:
        dash.update(state=WAITING, at=None, says="No write is kept yet.")
    elif now - last > after:
        dash.update(state=STOPPED, at=last.isoformat(),
                    says=f"Its last write is more than {_minutes(after)} minutes old.")
    else:
        n, h = int(wrote.get("numbers") or 0), int(wrote.get("health") or 0)
        dash.update(state=UP, at=last.isoformat(),
                    says=f"It wrote {n} {'number' if n == 1 else 'numbers'} and {h} health "
                         f"{'line' if h == 1 else 'lines'} for Grafana.")

    grafana = {"key": "grafana", "name": "Grafana", "beat": "", "at": None, "address": links.get("grafana") or None,
               "rule": rule("cli/signin.py", "team_from")}
    if grafana["address"]:
        grafana.update(state=ADDRESS, says="It draws your dashboards from what the writer wrote.")
    else:
        grafana.update(state=UNNAMED, says="GRAFANA_URL names no address for it, so this page links to none.")
    services = [pg, hatchet, watch, dash, grafana]
    return {"services": services, "up": sum(1 for x in services if x["state"] == UP),
            "stopped": [x["key"] for x in services if x["state"] == STOPPED], "start": START, "stop": STOP,
            "rules": {"services": rule("cli/up.py", "SERVICES"), "start": rule("cli/up.py", "cmd_up"),
                      "stop": rule("cli/up.py", "stop")}}


WATCH_PASSED = timedelta(minutes=15)    # at least, whatever schedule.yml's watch cadence: a pass may take minutes


def watch_passed(led) -> datetime | None:
    """When the watch last finished a pass on the ledger `led`: its cursors move only at the end of a pass that read
    every source (core.watch). Each reader of the last pass takes it here: `mand health` (core.health `_watch`), the
    header (core.overview_reads `header`), Integrations (cli/integrations.py) and the stack's healthcheck (cli/up.py
    `stale`)."""
    passes = [c for c in (led.cursor("watch:board"), led.cursor("watch:git")) if c is not None]
    return max(passes) if passes else None


def watch_after(every: float) -> timedelta:
    """How long after its last pass the stack's healthcheck counts the watch stopped (`mand ledger --watched`, cli/up.py
    `stale`): three of its intervals of `every` seconds, and at least WATCH_PASSED."""
    return max(timedelta(seconds=3 * every), WATCH_PASSED)

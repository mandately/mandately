# SPDX-License-Identifier: BUSL-1.1
"""Settings > You, Setup check, Upgrade and Files on the stack's page (STK-3735; the canvas's AppSetup and the You line of
AppSettings): four reads, each row with the rule and file that decide it (UI31) and each value with where it comes from
(UI30). Nothing here writes but a person's own sign-out.

- `setup_check`: the setup check's pieces in `mand ready`'s order (cli/ready.py `check`), each machine's newest
  reading read as one, as Integrations reads them (core.setup_check `setup`): "N of M pieces" and the first one
  missing with its fix. The page stores it by the rules' version (`KEY`), from the ledger's `ready:` marks, with how
  much the ledger holds (`held`, counted on the snapshot as `mand ledger` counts its tables). The wake hook and
  Mandately's tools say where they run and the command there (`RUNS_ON`). Under the pieces, `stack`: each service of
  `mand up` up or stopped by the beat the stack keeps (core.reads `readings`) and the rule that decides it, read in the
  request at the page's clock, with `mand up` and `mand up --stop` named, never run; and `ledger`, where the ledger is
  (the SQLite file, or the Postgres ledger by host and database, never a password) and how much it holds (STK-4498).
- `upgrade`: what this version of Mandately changes in the ledger and in the rules merged on main, as `mand upgrade`
  says it before --apply (cli/upgrade.py): the ledger's schema move (core.migrations) and each rules file it rewrites,
  with its diff, made on a copy of the folder by the same functions --apply runs, in the same order, and the notes it
  gives without a rewrite. Read-only: the apply is a person's step on the server.
- `files`: every rules file the page lists (cli/admin.py `Admin.state`), with whose it is (the team's or the default
  pack's), its schema or none yet, its versions from one git log of the folder, its docs page (`RULES_DOCS`), the
  screens that hold its keys and how many keys only Files changes (`placed`, STK-4074).
- `file_keys`: a file's keys as Files' form draws them: each top-level key with where its value comes from, the screens
  that hold it, and the keys under it no screen holds (Files only, with why). `placed` is guard 5.4's complement: every
  key of every schema is held by a screen's field (cli/admin.py `FIELDS`, two screens' maybe) or Files only,
  never both.
- `you`: the signed-in person's sessions (cli/signin.py `Team.sessions_of`), what reaches them (their rights in
  people.yml, the team chat's rules in connections.yml `notify`), and their own settings, kept on the stack for them
  alone (core.prefs, UI20): theme, asks only and quiet hours, each saying it comes from them (UI30).

Its calls (cli/page.py): `/api/setup-check`, `/api/upgrade`, `/api/files` and `/api/you` are Settings > Setup check,
Upgrade, Files and You (STK-3735): each piece of the setup check in order with its fix, what this version changes in the
ledger and the rules (nothing applied), every rules file with its schema, versions and docs, and the signed-in person's
own sessions, notices and settings; `/api/files/keys` is a file's own page under Files (STK-4074); `/api/you/sign-out` ends one of their own sessions, and `/api/you/own` changes their
own settings (STK-3904).

For a change here: Setup check is Integrations' readings (core.setup_check `setup`) in the newest whole check's order
with each piece's rule (`PIECE_RULES`), stored by the rules' version; Run the check is `/api/ready` with `screen:
setup-check` (cli/integrations.py `api_ready`), which answers that screen read fresh. Upgrade runs `mand upgrade`'s own
rewrites (cli/upgrade.py) on a copy of the folder, in --apply's order, and changes nothing; a test of its diff patches
`policy.RULES_FORMAT` and `RULES_STEPS` (and `migrations.STEPS` with `ledger.SCHEMA_VERSION`). Files is one screen and
one menu item: the menu lists no file any more, so a browser test opens a file from that screen
(`[data-open-file=<path>]`, tests/test_library.py `_file`), and an open file marks Files as current (settings.js fills
shell.js `UNDER.file`). You lists a person's own sessions by a handle that is no cookie (signin `sessions_of`, `end`);
their own settings are core.prefs' row for the email they signed in with (`Call.actor`): `/api/you` reads it,
`/api/you/own` writes it behind the session's check like every write (cli/admin.py `_api_allowed`, X-Mand-Token), and
neither takes a person, so no call reads or writes another's. /api/session gives the theme too (cli/admin.py
`_whoami`), which admin.js applies on load in any browser. A store that does not answer leaves them read only, and the
screen says so (`own.problem`). `mand admin` on a laptop has no person: there the theme stays in the browser
(`mand-own` in localStorage) and the screen says so. A person's quiet hours hold the team-chat asks that wait for them
until they end (core.notify `own_quiet`, STK-3956); asks only is kept and holds nothing back, as no notice goes to one
person alone (core.prefs). Its docs are two parts of docs/workspace-management/the-app.md: Setup check, Upgrade and You among the screens,
Files after the draft.
"""
from __future__ import annotations

import shutil
import tempfile
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from pathlib import Path

from mandately.cli import local, page
from mandately.cli.local import CliError
from mandately.core import setup_check as core_setup_check

KEY = "setup-check"         # the stored screen's key (core.reads `Keeper`)
HAVE = ("ok", "note")       # a piece in place: there and working, or there with a note
APPLY = "mand upgrade --apply"
# The rule each piece of the setup check is decided by (UI31): the rules file and key it reads, or where `mand ready`
# decides it itself (cli/ready.py, the piece's key). A piece a later check adds and this table lacks reads as the latter.
PIECE_RULES = {
    "multica": ("connections.yml", "board"), "account": ("connections.yml", "board"),
    "push": ("connections.yml", "git"), "rules": ("cli/local.py", "merged_rules"),
    "github": ("connections.yml", "git.repos"), "permissions": ("connections.yml", "git"),
    "fetch": ("connections.yml", "git"), "repos": ("connections.yml", "git.repos"),
    "schedule": ("schedule.yml", "jobs"), "blocks": ("playbooks.yml", "projects"), "zones": ("zones.yml", "zones"),
    "statuses": ("connections.yml", "git"), "protection": ("connections.yml", "git.repos"),
    "wake": ("cli/wake.py", "install"), "keys": ("keys.yml", "keys"), "cloud": ("connections.yml", "cloud"),
    "chat": ("connections.yml", "notify"),
}
# The pieces that run on another machine than the stack (STK-4498): where, and the command that puts each in place
# there, as `mand ready` names it (cli/ready.py `_wake`, `_tools`). The wake hook runs on the machine that runs the
# agents' daemon; Mandately's tools are `mand mcp`, which the agents' runtime starts for each run.
RUNS_ON = {"wake": {"on": "daemon", "command": "mand wake install"},
           "tools": {"on": "runtime", "command": "mand agents push", "runs": "mand mcp"}}


def _rule(file: str, key: str) -> dict:
    return {"file": file, "key": key}


# --- Setup check ---------------------------------------------------------------------------------------------------
def setup_check(readings: list[dict]) -> dict:
    """The Setup check: each piece in the order of the newest whole check, with when and where it was read, its rule,
    "N of M" in place and the first one missing, else the first it could not read where the machine could have
    (`unread`, as `mand ready` ends, core.setup_check `unread`: A connection down's silent board reads "Nothing is
    missing" no more). `readings` is `ready.readings` (a snapshot's marks on the stack)."""
    s = core_setup_check.setup(readings)
    whole = next((r for r in readings if not r.get("part")), None)
    order = {p.get("key"): i for i, p in enumerate((whole or {}).get("pieces") or [])}
    pieces = sorted(s["pieces"], key=lambda p: order.get(p["key"], len(order)))       # mand ready's order
    out = [{"key": p["key"], "label": p["label"], "state": p["state"], "detail": p.get("detail") or "",
            "fix": p.get("fix") or "", "command": p.get("command") or "", "at": p["at"], "where": p["where"],
            "rule": _rule(*PIECE_RULES.get(p["key"], ("cli/ready.py", p["key"]))),
            "runs_on": RUNS_ON.get(p["key"])} for p in pieces]
    first = next((p for p in out if p["state"] == "missing"), None)
    silent = {p["key"] for p in core_setup_check.unread(pieces)}
    unread = None if first else next((p for p in out if p["key"] in silent), None)
    return {"at": s["at"], "where": s["where"], "pieces": out, "have": sum(1 for p in out if p["state"] in HAVE),
            "of": len(out), "missing": s["missing"], "first": first, "unread": unread, "says": s["says"],
            "rules": {"order": _rule("cli/ready.py", "check"), "kept": _rule("cli/ready.py", "record")}}


# --- the stack and the ledger (STK-4498) ----------------------------------------------------------------------------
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
    pg = {"key": "postgres", "name": "Postgres", "beat": "Answered", "rule": _rule("cli/local.py", "open_ledger")}
    if down:
        pg.update(state=STOPPED, at=None, says="Your ledger did not answer this page.")
    elif store == "postgres":
        pg.update(state=UP, at=now.isoformat(), says="Your ledger answers from it.")
    else:
        pg.update(state=UNUSED, at=None, says="Your ledger is a SQLite file, so no Postgres holds it.")

    hatchet = {"key": "hatchet", "name": "Hatchet", "beat": "A job started", "rule": _rule("core/notify.py", "beat"),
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

    watch = {"key": "watch", "name": "The watch", "beat": "Passed", "rule": _rule("schedule.yml", "limits.watch")}
    if down or watched is None:
        watch.update(state=WAITING, at=None, says="It has not passed yet.")
    elif now - watched > limits.watch:
        watch.update(state=STOPPED, at=watched.isoformat(),
                     says=f"Its last pass is more than {_minutes(limits.watch)} minutes old.")
    else:
        watch.update(state=UP, at=watched.isoformat(), says="It reads your board and git, and records what happened.")

    dash = {"key": "dashboards", "name": "The dashboards writer", "beat": "Wrote",
            "rule": _rule("schedule.yml", "limits.silent")}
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
               "rule": _rule("cli/signin.py", "team_from")}
    if grafana["address"]:
        grafana.update(state=ADDRESS, says="It draws your dashboards from what the writer wrote.")
    else:
        grafana.update(state=UNNAMED, says="GRAFANA_URL names no address for it, so this page links to none.")
    services = [pg, hatchet, watch, dash, grafana]
    return {"services": services, "up": sum(1 for x in services if x["state"] == UP),
            "stopped": [x["key"] for x in services if x["state"] == STOPPED], "start": START, "stop": STOP,
            "rules": {"services": _rule("cli/up.py", "SERVICES"), "start": _rule("cli/up.py", "cmd_up"),
                      "stop": _rule("cli/up.py", "stop")}}


def held(led) -> dict:
    """How much the ledger holds, as `mand ledger` counts it (cli/report.py `cmd_ledger`): its rows and transitions,
    and when the last transition by its place in the chain was recorded. A screen's snapshot counts what it read, and
    reads that one entry by seq from its store; a store counts its tables."""
    from mandately.core import reads
    if isinstance(led, reads.Snapshot):
        rows, transitions = len(led), sum(1 for _ in led.transitions())
        led = led.live
        if getattr(led, "db", None) is None and getattr(led, "live", None) is not None:
            led = led.live
    else:
        rows = transitions = None
    db = getattr(led, "db", None)
    if db is None:
        return {"rows": rows, "transitions": transitions, "last": None}
    if rows is None:
        rows, transitions = (db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("rows", "transitions"))
    last = db.execute("SELECT at FROM transitions ORDER BY seq DESC LIMIT 1").fetchone()
    at = last[0] if last else None
    return {"rows": int(rows), "transitions": int(transitions),
            "last": (at if isinstance(at, str) else at.isoformat()) if at is not None else None}


def _postgres_at(url: str) -> dict:
    """The Postgres ledger by host, port and database, from a libpq URL or a `key=value` string: never its user or
    password (evidence.redact leaves a password in the second form as it is)."""
    import shlex
    from urllib.parse import parse_qs, urlsplit
    if "://" in url:
        u = urlsplit(url)
        q = parse_qs(u.query)
        try:
            port = u.port
        except ValueError:
            port = None
        host = u.hostname or (q.get("host") or [None])[0]
        db = u.path.lstrip("/") or (q.get("dbname") or [None])[0]
    else:
        try:
            words = shlex.split(url)
        except ValueError:
            words = url.split()
        kv = dict(w.split("=", 1) for w in words if "=" in w)
        host, port, db = kv.get("host") or kv.get("hostaddr"), kv.get("port"), kv.get("dbname")
    return {"host": host or "localhost", "port": int(port) if str(port or "").isdigit() else None,
            "database": db or None}


def ledger(state: Path | None, store: str | None, counts: dict) -> dict:
    """Your ledger: where it is (the SQLite file in the watch's state folder, or the Postgres ledger
    MANDATELY_LEDGER_URL names, by host and database) and how much it holds (`held`), as `mand ledger` says."""
    from mandately.cli import local
    url = local.ledger_url()
    where = {"store": "postgres", **_postgres_at(url)} if url else \
        {"store": "sqlite", "file": str(local.ledger_file(state))} if state is not None else {"store": store}
    return {**where, **counts, "rule": _rule("cli/report.py", "cmd_ledger"), "from": _rule("cli/local.py", "open_ledger")}


def _watched(led) -> datetime | None:
    """The watch's last whole pass: its cursors move only at the end of a pass that read every source (core.health
    `_watch`, cli/up.py `watch_passed`)."""
    seen = [c for c in (led.cursor("watch:board"), led.cursor("watch:git")) if c is not None]
    return max(seen) if seen else None


def now_reading(pg, out: dict, led=None, down: bool = False) -> dict:
    """The stored Setup check with the stack read now, at the page's clock: the marks the stack keeps change with every
    beat, and a stopped service keeps no mark that would move the stored read. Reads three marks, one aside entry and
    two cursors by name (core.reads `readings`)."""
    from mandately.core import reads
    links = pg.team.links if pg.team is not None else {}
    now = pg.keeper.clock() if pg.keeper is not None else datetime.now(timezone.utc)
    kept = None if down else reads.readings(led)
    st = stack(kept, None if down else _watched(led), links, pg.folder, now, down=down)
    counts = out.get("held") or {"rows": None, "transitions": None, "last": None}
    return {**out, "stack": st, "ledger": ledger(pg.state, None if down else kept.get("ledger"), counts)}


# --- Upgrade -------------------------------------------------------------------------------------------------------
def schema_of(led) -> str | None:
    """The schema the ledger is at, from its `meta`, as `mand upgrade` reads it; None where it cannot be read."""
    try:
        r = led.db.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()
    except Exception:  # noqa: BLE001 - a snapshot, or a store with no meta yet: the screen says it was not read
        return None
    return r[0] if r else None


def _rewrites(folder: Path) -> tuple[list[dict], str]:
    """Each rules file `mand upgrade --apply` rewrites, with what changes, the rule that asks it and its diff, made on a
    copy of `folder` by --apply's own functions in --apply's order; and why it could not be read ("" when it was)."""
    from mandately.cli import admin, upgrade as up, yamledit
    from mandately.core import playbooks, policy
    if not folder.is_dir():
        return [], ""
    said: dict[str, list[tuple[str, dict]]] = {}
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "rules"
        shutil.copytree(folder, copy)

        def wrote(name: str, text: str, what: str, rule: dict) -> None:
            (copy / name).write_text(text)
            said.setdefault(name, []).append((what, rule))
        try:
            fmt = policy.RULES_FORMAT
            for name, f in up.rules_formats(copy).items():
                if f < fmt:
                    wrote(name, policy.upgrade_text(name, (copy / name).read_text(), yamledit.put,
                                                 yamledit.remove),
                          f"written in rules format {fmt}, from format {f}", _rule("core/policy.py", "RULES_STEPS"))
            epic = up.playbook_rename(copy)
            if epic and "epic" in epic[2]:
                wrote(playbooks.FILE, epic[1], "the playbook `feature` is called `epic`", _rule(playbooks.FILE, "playbooks"))
            if epic and "projects" in epic[2]:
                wrote(playbooks.FILE, epic[1], "`stages` becomes `projects`, a path of stages", _rule(playbooks.FILE, "projects"))
            whens = up.ship_when(copy)
            if whens:
                wrote(up.SHIP, whens[1], f"`when` in one word becomes a list, on {whens[2]} {'row' if whens[2] == 1 else 'rows'}",
                      _rule(up.SHIP, "deploy.steps"))
            writes = up.board_writes(copy)
            if writes:
                wrote(local.CONNECTIONS, writes[1], "`writes: true` becomes one key for each write, each true",
                      _rule(local.CONNECTIONS, "board.writes"))
            rows = up.notify_rows(copy)
            if rows:
                wrote(local.CONNECTIONS, rows[1], f"{rows[2]} notice {'rule' if rows[2] == 1 else 'rules'} in the first "
                      "form becomes rows, `when` and `then`", _rule(local.CONNECTIONS, "notify.rules"))
        except (CliError, policy.PolicyError, yamledit.EditError) as e:
            return [], str(e)
        out = []
        for name, what in said.items():
            before, after = (folder / name).read_text(), (copy / name).read_text()
            out.append({"file": name, "what": [w for w, _ in what], "rules": [r for _, r in what],
                        "diff": admin.diff(before, after, f"{local.DIR}/{name} now", f"{local.DIR}/{name} upgraded")})
    return sorted(out, key=lambda r: r["file"]), ""


def _notes(folder: Path) -> list[dict]:
    """What `mand upgrade` says without rewriting a file: lifecycle.yml's old `asks.quiet`, and each path the default
    pack's sensitive.yml always asks the owner's go for that the team's lacks. Each with its rule."""
    from mandately.cli import upgrade as up
    out = []
    quiet = up.quiet_rows(folder)
    if quiet:
        out.append({"text": quiet, "rule": _rule("lifecycle.yml", "asks.reach")})
    for pat, why in up.missing_go_paths(folder):
        out.append({"text": f"The default pack always asks the owner's go for `{pat}`, and your sensitive.yml lacks "
                            "it." + (f" In the pack's words: {why.rstrip('.')}." if why else "") + " Applying leaves "
                            "sensitive.yml as it is: to add it, open a pull request.",
                    "rule": _rule("sensitive.yml", "go_paths")})
    return out


def upgrade(folder: Path, schema: str | None) -> dict:
    """The Upgrade screen: this version, the ledger's move from `schema` (None: not read here) to this version's, the
    rules files it rewrites with their diffs, and the notes. Nothing is applied."""
    from mandately import __version__
    from mandately.core import ledger as core_ledger
    from mandately.core import migrations, policy
    target = core_ledger.SCHEMA_VERSION
    n = migrations.version_of(schema)
    steps = int(target) - n if n is not None and n < int(target) else 0
    rewrites, problem = _rewrites(folder)
    try:
        notes = _notes(folder)
    except (CliError, OSError, ValueError) as e:
        notes, problem = [], problem or str(e)
    return {"version": __version__, "format": policy.RULES_FORMAT,
            "ledger": {"schema": schema, "to": target, "steps": steps, "newer": n is not None and n > int(target),
                       "rule": _rule("core/migrations.py", "STEPS")},
            "rewrites": rewrites, "notes": notes, "problem": problem, "apply": APPLY,
            "rules": {"version": _rule("__init__.py", "__version__"), "schema": _rule("core/ledger.py", "SCHEMA_VERSION"),
                      "format": _rule("core/policy.py", "RULES_FORMAT"), "apply": _rule("cli/upgrade.py", "cmd_upgrade")}}


# --- Files ---------------------------------------------------------------------------------------------------------
MAX_LOG = 500               # commits of the folder's history read for the counts: an old folder shows "500 or more"


def _log(root: Path, rev: str) -> tuple[dict[str, dict], bool]:
    """{path inside .mandately/: {count, last}} from one `git log` of the folder, newest first; and whether the log was
    cut at MAX_LOG."""
    from mandately.cli import admin
    out = admin._git(root, "log", f"-n{MAX_LOG}", "--format=\x1e%H\x1f%h\x1f%aI\x1f%an\x1f%s", "--name-only", rev, "--",
                     local.DIR) or ""
    keys = ("sha", "short", "at", "author", "subject")
    found: dict[str, dict] = {}
    commits = [c for c in out.split("\x1e") if c.strip()]
    prefix = f"{local.DIR}/"
    for c in commits:
        head, *names = c.strip("\n").split("\n")
        if head.count("\x1f") != 4:
            continue
        last = dict(zip(keys, head.split("\x1f")))
        for name in names:
            if name.startswith(prefix):
                f = found.setdefault(name[len(prefix):], {"count": 0, "last": last})
                f["count"] += 1
    return found, len(commits) >= MAX_LOG


def files(adm) -> dict:
    """The Files screen: each rules file in the list's order, with its title, whose it is, its schema or none yet, its
    versions and its docs page. `adm` is cli/admin.py's `Admin`."""
    from mandately.cli import admin
    from mandately.core import policy
    from mandately.core import schema as core_schema
    st = adm.state()
    log, cut = _log(adm.root, adm.rev) if adm.git else ({}, False)
    rows = []
    for f in st["files"]:
        p = f["path"]
        name = admin.schema_name(p)
        has = core_schema.schema(name) is not None
        pack = f"packs/default/{p}" if f["in_pack"] else None
        layer = "team" if f["in_folder"] else "default pack" if f["in_pack"] else "not set"
        where = placed(p) if has else {}
        screens = list({x["place"]: {k: x[k] for k in ("place", "screen", "view", "section")}
                        for x in where.get("held", [])}.values())
        rows.append({"path": p, "title": f["title"], "section": f["section"], "in_folder": f["in_folder"],
                     "in_pack": f["in_pack"], "new": f["new"], "differs": f["differs_from_pack"],
                     "uncommitted": f["uncommitted"], "docs": f["docs"],
                     "schema": f"admin/schemas/{name}.json" if has else None,
                     "versions": log.get(p, {"count": 0, "last": None}),
                     "screens": screens, "files_only": len(where.get("files_only", [])),
                     "from": {"layer": layer, "file": f"{local.DIR}/{p}" if f["in_folder"] else pack or f"{local.DIR}/{p}",
                              "key": p, "set": f["in_folder"] or f["in_pack"]}})
    return {"files": rows, "sections": st["sections"], "git": adm.git, "cut": cut, "max": MAX_LOG,
            "pack": str(Path("packs") / policy.DEFAULT_PACK.name),
            "rules": {"list": _rule("cli/admin.py", "Admin.state"), "schema": _rule("core/schema.py", "schema"),
                      "docs": _rule("cli/admin.py", "RULES_DOCS"), "held": _rule("cli/page.py", "Screen.fields"),
                      "files_only": _rule("cli/admin.py", "FILES_ONLY")}}


# --- Files: where each key of a file is changed (STK-4074) ---------------------------------------------------------
YET = "no screen holds it yet, so it is changed here"      # the why of a key no screen names (cli/admin.py `FILES_ONLY`)
UNSHOWN = ("format",)       # the keys the form shows no field for: `format` is mand upgrade's (admin.js `UNSHOWN`)


def placed(name: str) -> dict:
    """Where each key of `name`'s schema is changed (guard 5.4's complement, read as it reads them): `held`, the
    settings the screens draw as fields (cli/admin.py `FIELDS`), and `files_only`, every other key, the fewest that cover
    the rest, each with why. A key is by its place in the schema (cli/admin.py `canonical` and `schema_kids`), so a field
    of a row registered as `*` holds that row's key, a list's one row written alone as a mapping (connections.yml
    `alerts` as one source) is its row, and a role's, an agent's or a skill's file reads the fields of every such file
    (`KIND_FILES`). A key no field reaches is Files only whole (`FILES_ONLY`'s why where a screen names it, else
    `YET`), and a key a field reaches below it is read key by key, and the deepest key that reaches a part decides it:
    under a key a field draws whole, the parts its screen names Files only are; a key a screen names Files only with
    fields below it (a new row, `shift.yml` `triggers.[]`) is the key alone. {} for a file with no schema."""
    from mandately.cli import admin
    from mandately.core import schema as core_schema
    schema = admin.schema_name(name)
    sch = core_schema.expanded(schema)
    if sch is None:
        return {}
    file = admin.KIND_FILES.get(schema, name)
    fields = [(s, f) for s, f in admin.FIELDS if f.file == file]
    named: dict[tuple[str, ...], str] = {}
    for (f, k), why in admin.FILES_ONLY.items():
        if f == file:
            named.setdefault(admin.canonical(schema, k.split(".")), why)
    held_at = {admin.canonical(schema, f.key) for _, f in fields}
    claimed = held_at | set(named)
    files_only: list[dict] = []

    def walk(node: dict, at: tuple[str, ...]) -> None:
        kids = admin.schema_kids(node)
        for k in [*kids, *dict.fromkeys(c[len(at)] for c in claimed if len(c) > len(at) and c[:len(at)] == at)]:
            here = (*at, k)
            if here in held_at:                 # a field draws it whole, but for the parts its screen names Files only
                files_only.extend({"key": ".".join(c), "path": list(c), "why": why} for c, why in named.items()
                                  if len(c) > len(here) and c[:len(here)] == here)
                continue
            deeper = any(c[:len(here)] == here and c != here for c in claimed)
            if here in named or not deeper:     # named: the key itself (a new row, `triggers.[]`), its fields below
                files_only.append({"key": ".".join(here), "path": list(here), "why": named.get(here, YET)})
            if deeper:
                walk(kids.get(k) or {}, here)
    walk(sch, ())
    seen: set[str] = set()
    files_only = [f for f in files_only if not (f["key"] in seen or seen.add(f["key"]))]
    return {"held": [{"key": ".".join(f.key), "path": list(f.key), "screen": s.name, "view": f.view,
                      "section": f.section, "place": f.place} for s, f in fields], "files_only": files_only}


def _front_layers(folder: Path, name: str) -> dict:
    """page.layers for a role's or an agent's file: its front matter, the team's and the default pack's."""
    from mandately.cli import admin
    from mandately.core import policy

    def front(text: str | None) -> dict | None:
        return None if text is None else page.yaml_of(admin.split_md(text)[0] or "") or {}
    team, pack = front(page.text_of(folder, name)), front(page.text_of(policy.DEFAULT_PACK, name))
    return {"team": team or {}, "own": team is not None, "pack": pack,
            "counts": page.TEAM if team is not None else page.PACK if pack is not None else None}


def file_keys(folder: Path, name: str) -> dict:
    """GET /api/files/keys: a rules file's keys as Files' form draws them (STK-4074): each top-level key of its schema
    with its title, where its value comes from (cli/page.py `origin`, one line as the setting pattern says it, cli/admin.py
    `layer_line`), the screens that hold it or a key under it, and the keys under it changed in Files only; the keys the
    form shows no field for (`format`, mand upgrade's) the same; and the rule each part is read by."""
    from mandately.cli import admin
    from mandately.core import schema as core_schema
    sch = core_schema.expanded(admin.schema_name(name))
    if sch is None:
        raise page.Refused(f"{name} has no schema yet, so Files shows it as text.", HTTPStatus.NOT_FOUND)
    where = placed(name)
    md = name.endswith(".md")
    layers = _front_layers(folder, name) if md else page.layers(folder, name)
    keys = []
    for k, node in (sch.get("properties") or {}).items():
        found = page.origin(name, layers, [k])
        held = [x for x in where["held"] if x["path"][0] == k]
        keys.append({"key": k, "title": str(node.get("title") or k),
                     "line": admin.layer_line(name, k, found), "counts": found["counts"],
                     "held": [dict(t) for t in dict.fromkeys(tuple(sorted((p, x[p]) for p in ("place", "screen", "view",
                                                                                                   "section")))
                                                              for x in held)],
                     "whole": any(x["path"] == [k] for x in held),
                     "files_only": [x for x in where["files_only"] if x["path"][0] == k],
                     "shown": k not in UNSHOWN})
    return {"path": name, "schema": f"admin/schemas/{admin.schema_name(name)}.json", "keys": keys,
            "files_only": where["files_only"],
            "rules": {"held": _rule("cli/page.py", "Screen.fields"), "files_only": _rule("cli/admin.py", "FILES_ONLY"),
                      "from": _rule("cli/page.py", "origin"), "schema": _rule(f"admin/schemas/{admin.schema_name(name)}.json",
                                                                               "properties")}}


# --- You -----------------------------------------------------------------------------------------------------------
def _clock(t) -> str:
    return t.strftime("%H:%M")


def _people_key(folder: Path, key: str) -> dict:
    """Where a people.yml key's value comes from (UI30): the team's file when it sets it, else the default pack's. The
    file is read as core.policy reads it (`document`), so a key with nothing after it is unset there too."""
    from mandately.core import policy as core_policy
    try:
        doc = core_policy.document("people.yml", (folder / "people.yml").read_text()) \
            if (folder / "people.yml").is_file() else {}
    except (OSError, core_policy.PolicyError):
        doc = {}
    mine = key in doc
    return {"layer": "team" if mine else "default pack", "file": "people.yml" if mine else "packs/default/people.yml",
            "key": key, "set": True}


def own(prefs=None, problem: str = "", tz: str = "") -> dict:
    """A person's own settings as You shows them: `prefs` (core.prefs `Prefs`) with where each comes from (UI30), or
    `problem` when the store did not answer, read only then; None for both on a laptop, which has no person and keeps the
    theme in the browser. `tz` is the team's time zone their quiet hours are read in (people.yml `timezone`)."""
    if prefs is None and not problem:
        return {"kept": "browser", "prefs": None, "problem": "", "from": None, "tz": tz}
    mine = prefs is not None and prefs.updated is not None
    return {"kept": "stack", "prefs": prefs.json() if prefs is not None else None, "problem": problem, "tz": tz,
            # what each holds back: quiet hours the team-chat asks that wait for them, until they end (core.notify
            # `own_quiet`); asks only nothing, until a notice goes to one person alone (core.prefs)
            "holds": {"quiet": "asks", "asks_only": None},
            "from": {k: {"layer": "you", "file": "your stack", "key": k, "set": mine}
                     for k in ("theme", "asks_only", "quiet")}}


def you(policy, conns: dict, folder: Path, person=None, sessions: list[dict] | None = None,
        keeps: str = "memory", mine: dict | None = None) -> dict:
    """The You screen for `person` (cli/signin.py `Person`, None on a laptop): their sessions (`Team.sessions_of`),
    what reaches them and from which rule, and their own settings (`mine`, `own`). `folder` holds the rules the values
    are read from."""
    from mandately.core import notify
    asks = []
    if person is not None:
        if person.owner:
            asks.append({"says": "You are an owner: asks for the owner's word come to your Inbox.",
                         "rule": _rule("people.yml", "owner")})
        for right in person.rights:
            asks.append({"says": f"You hold {right}: asks for `{right}` come to your Inbox.",
                         "rule": _rule("people.yml", f"roles.{right}")})
        if not asks:
            asks.append({"says": "You hold no right, so no ask waits for your word.", "rule": _rule("people.yml", "roles")})
    section = conns.get("notify") if isinstance(conns.get("notify"), dict) else None
    chat = None
    if section is not None:
        try:
            s = notify.settings(section)
            chat = {"kind": section.get("kind"), "quiet": [_clock(t) for t in s.quiet] if s.quiet else None,
                    "rules": [{"id": r.id, "then": r.route, "when": [str(w) for w in (r.when or ())], "why": r.why}
                              for r in s.rules],
                    "other_every_h": s.other_every_h, "problem": ""}
        except ValueError as e:
            chat = {"kind": section.get("kind"), "quiet": None, "rules": [], "other_every_h": None,
                    "problem": f"connections.yml {e}"}
    return {"signed_in": person is not None, "person": person.json() if person is not None else None,
            "sessions": sessions or [], "keeps": keeps,
            "hours": int(policy.session_hours), "recheck_min": int(policy.session_recheck_min),
            "asks": asks, "chat": chat, "own": mine or own(tz=policy.timezone),
            "from": {"hours": _people_key(folder, "session_hours"), "recheck": _people_key(folder, "session_recheck_min"),
                     "chat": {"layer": "team" if section is not None else "not set", "file": local.CONNECTIONS,
                              "key": "notify", "set": section is not None}},
            "rules": {"sessions": _rule("cli/signin.py", "Team.session"), "chat": _rule(local.CONNECTIONS, "notify.rules"),
                      "quiet": _rule(local.CONNECTIONS, "notify.quiet"), "own": _rule("core/prefs.py", "Prefs"),
                      "tz": _rule("people.yml", "timezone"), "holds": _rule("core/notify.py", "own_quiet")},
            "at": datetime.now(timezone.utc).isoformat()}


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
def kept(pg, policy):
    """Settings > Setup check as the page keeps it (core.reads), with the rules' version alone: the pieces and how much
    the ledger holds (`held`, counted on the snapshot)."""
    from mandately.cli import ready as ready_cli
    return KEY, lambda snap, now: {**setup_check(ready_cli.readings(snap)), "held": held(snap)}


def api_setup_check(call) -> dict:
    """GET /api/setup-check: Settings > Setup check (`setup_check`), each piece in mand ready's order with its fix, from
    the readings each machine keeps on the ledger, stored by the rules' version. Run the check is Integrations'
    `/api/ready` with `screen` this one's key, which answers this read after the run."""
    pg = call.page
    if pg.team is None:
        raise page.Refused("The setup check is on your stack's page. Here, run mand ready in a terminal.",
                           HTTPStatus.NOT_FOUND)
    policy = pg.team.rules()
    mine = kept(pg, policy)
    try:
        with pg.opened() as led:
            out, at = call.screen(led, mine, policy.version)
            out = now_reading(pg, out, led)
    except page.Refused as e:
        if e.status != HTTPStatus.SERVICE_UNAVAILABLE:
            raise
        return {**down(pg, str(e)), "can_run": False}       # the ledger did not answer: Postgres stopped, said so
    return {**out, "can_run": not call.person.read_only, "as_of": at, "reading": pg.keeper.reading(mine[0])}


def down(pg, why: str) -> dict:
    """Setup check when the page could not open the ledger: no piece read, Postgres stopped, and why."""
    out = {**setup_check([]), "held": None, "problem": why}
    return {**now_reading(pg, out, down=True), "as_of": datetime.now(timezone.utc).isoformat(), "reading": False}


def after_run(pg, led) -> dict:
    """Setup check as Run the check answers it (cli/integrations.py `api_ready`): read now from the ledger the check
    was kept on, its counts from the store (`held`)."""
    from mandately.cli import ready as ready_cli
    return now_reading(pg, {**setup_check(ready_cli.readings(led)), "held": held(led)}, led)


def api_upgrade(call) -> dict:
    """GET /api/upgrade: Settings > Upgrade (`upgrade`), what this version changes in the ledger and in the rules merged
    on main, as mand upgrade says it before --apply. It changes nothing."""
    pg = call.page
    schema = None
    if pg.team is not None:
        with pg.opened() as led:
            schema = schema_of(led)
    return upgrade(pg.folder, schema)


def api_files(call) -> dict:
    """GET /api/files: Settings > Files (`files`), every rules file with its schema, versions and docs."""
    return files(call.page.admin)


def api_file_keys(call) -> dict:
    """GET /api/files/keys?path=: a rules file's keys as Files' form draws them (`file_keys`): where each value comes
    from, the screens that hold each key and the keys changed in Files only, read from the rules this page serves."""
    from mandately.cli import admin
    return file_keys(call.page.folder, admin.rel(call.query.get("path", "")))


# The store did not answer (its database's own words stay off the page: they may name its server)
UNANSWERED = "Your stack did not answer, so your own settings are read only for now. Reload the page in a minute."
UNANSWERED_PUT = "Your stack did not answer, so nothing was changed. Try again in a minute."


def read_own(pg, email: str):
    """The person's own settings from the stack's store (core.prefs): (prefs, "") or (None, why it did not answer)."""
    from mandately.core import prefs
    try:
        with pg.opened() as led:
            return prefs.get(led, email), ""
    except Exception:                       # noqa: BLE001 - any store that does not answer leaves them read only
        return None, UNANSWERED


def api_you(call) -> dict:
    """GET /api/you: Settings > You (`you`), the signed-in person's sessions, what reaches them and from which rule, and
    their own settings. `mand admin` on a laptop has no person: the rules' notices alone."""
    pg = call.page
    conns = pg.connections()
    if pg.team is None:
        return you(pg.rules_here(), conns, pg.folder)
    policy = pg.team.rules()
    return you(policy, conns, pg.folder, call.person, pg.team.sessions_of(call.session.email, call.sid),
               pg.team.keeps(), own(*read_own(pg, call.actor), tz=policy.timezone))


def api_own(call, body: dict) -> dict:
    """POST /api/you/own {theme, asks_only, quiet: {from, until}}, any of them: change the signed-in person's own
    settings (core.prefs `put`), theirs alone, as the session names them; then You as it reads now. Behind the session's
    check like every write; a person with no right in people.yml changes their own too."""
    from mandately.core import prefs
    pg = call.page
    if pg.team is None:
        raise page.Refused("Here your theme is kept in this browser. Your stack's page keeps your own settings for you.",
                           HTTPStatus.FORBIDDEN)
    try:
        with pg.opened() as led:
            prefs.put(led, call.actor, body)
    except page.Refused as e:               # no ledger opened: nothing was kept
        raise page.Refused(UNANSWERED_PUT, HTTPStatus.SERVICE_UNAVAILABLE) from e
    except ValueError as e:
        raise page.Refused(f"Nothing was changed. {e}", HTTPStatus.UNPROCESSABLE_ENTITY) from e
    except Exception as e:                  # noqa: BLE001 - the store did not answer: nothing was kept
        raise page.Refused(UNANSWERED_PUT, HTTPStatus.SERVICE_UNAVAILABLE) from e
    return api_you(call)


def api_sign_out(call, body: dict) -> dict:
    """POST /api/you/sign-out {session}: sign out one of the person's own sessions by its handle (Settings > You); then
    You as it reads now. The session this page is in signs out through /api/sign-out."""
    pg = call.page
    if pg.team is None:
        raise page.Refused("Sessions are on your stack's page, where you sign in with Multica.", HTTPStatus.FORBIDDEN)
    if not pg.team.end(call.session.email, body.get("session")):
        raise page.Refused("That session has ended already.", HTTPStatus.NOT_FOUND)
    return api_you(call)


SCREEN = page.Screen("settings", paths={"area:you": "/settings/you", "area:setup-check": "/settings/setup-check", "area:upgrade": "/settings/upgrade", "area:files": "/settings/files", "file:<path>": "/settings/files/<path>"},
                     views=("area:you", "area:setup-check", "area:upgrade", "area:files"),
                     get={"/api/setup-check": api_setup_check, "/api/upgrade": api_upgrade, "/api/files": api_files,
                          "/api/files/keys": api_file_keys, "/api/you": api_you},
                     post={"/api/you/sign-out": api_sign_out, "/api/you/own": api_own},
                     kept=(page.Kept(kept, "/api/setup-check"),),
                     verbs={"ready": "area:setup-check", "ledger": "area:setup-check", "wake check": "area:setup-check",
                            "upgrade": "area:upgrade"})

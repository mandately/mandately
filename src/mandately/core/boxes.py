# SPDX-License-Identifier: BUSL-1.1
"""Test boxes: the template a box is made from, generated from the team's compose file, and the settings in the
`cloud:` section of connections.yml. The Minter (core.minter) starts a box from it for each change that asks for a
check; this module only reads and decides.

The compose file is read at the change's head: `cloud.compose`, else the first of COMPOSE_FILES. The template is:
- the box's startup script: Docker and Compose installed, nothing else;
- an override that binds every published port to the box's loopback address, so nothing on the box is reachable from
  outside it;
- the services to wait for, and which of them have a health check (`docker compose up --wait` waits for both);
- the port the shots read: `cloud.web` (`<service>:<port>`), else the first port a service publishes on a fixed host
  port.

The compose file is read as Compose reads it: YAML 1.2 (`3000:3000` is text), each value's `$VAR`, `${VAR}`,
`${VAR:-default}` (and `-`, `:?`, `?`, `:+`, `+`) and `$$` from the env file (`cloud.env_file`, else the `.env`
beside the compose file), and a service's `extends` of another service in the file merged in. What it cannot read is
refused, never passed through: a top-level `include`, an `extends` of another file, a variable it cannot read, a
required one that is not set, a port that is not `[<host ip>:][<host port>:]<port>[/<protocol>]` or the long form, and a
service, network, volume or config whose name YAML reads as something other than text (`1:` is a number). It reads
within fixed bounds, so no compose file can stall a pass: at most MAX_BYTES, MAX_VALUES values once its aliases are
expanded, nested at most MAX_DEPTH levels, and `${...}` inside `${...}` at most MAX_NESTED deep.

The same compose file always gives the same template, byte for byte: `Template.text()` prints it for a person to read
and diff, and its hash is what a box row keeps. A compose file a box cannot run is refused with one line naming the
file, the service and the key (`Refused`): an `external` network, volume or config, an `env_file` missing at the head,
a `secrets:` entry, or `network_mode: host`, which would publish every port on the box's public address. A box gets
only what the repository holds, plus the test env file `cloud.env_file` names in it, which may hold no secret: secrets
never go to a box.

A team whose services are already on its own machine image (a cloud's `image`, such as a golden image with the images
built and the data loaded) names `cloud.setup` instead (`own`, STK-3042 B29): no compose file is read, and the box runs
that command in the commit's folder before `verify`, which then runs in `cloud.folder` when it names one. With
`cloud.merged`, the files a box gets are the change merged onto its base branch, as the git connection's merge holds
them, rather than its head alone. With `cloud.carry`, on unless a team turns it off, a pass carries over a clean
update of its change: the Minter (core.minter `own_of`) reads it.

A box readies only the repositories `cloud.repos` names (STK-4628; every repository `git.repos` lists without it): a
change in another repository is asked no box check, gets no box and waits for none at the merge (`readies`), since its
commit holds nothing `setup` or the compose file can run. Read by the Minter here and, through core.policy `boxed`, by
intake and the merge check.

A change that touches a path a row of `cloud.parts` names runs the own part of each issue the row names, as if its
issue's `verify_with` named them, but never what their own `verify_with` names (STK-4783): read through core.policy
`box_parts`, by the Minter, intake and the merge check alike, and nothing in a repository no box readies. A change that
touches only paths `cloud.unboxed` names (docs, say) adds no part by its paths, and its paths ask no other issue's
check (core.policy `boxless`, STK-5021); its issue's own `verify`, `fixture` or `shots` still runs (STK-6196).

A failed check that is the box's, not the change's, runs again (`cloud.reruns`, STK-3459; none unless the team names
them): each row is a `name`, a `match` (a regular expression over `verify`'s output, read line by line as Python's
`re.M` does; a list means every one of them) and, optionally, `unless` (none of these may match), `after_min` (the
re-run waits this many minutes), `times` (how many re-runs before the FAIL stands: 1 without it, `every` for no limit),
`then` (a sentence the FAIL carries once the re-runs ran out) and `only` (`candidate`: only a release candidate's
check; `change`: only a change's; both without it. Not `on`, which YAML reads as true). A `match` that names a group `at`, a UTC time
written `2026-12-07 10:30`, makes the re-run wait until then, and at least `after_min`. The first row that matches
decides. `times: every` needs an `after_min`, the least wait between two runs.

A person's look at a box (`ready` on its issue, core.minter): `cloud.hold_hours` is how long the box is theirs from
when it is up, `cloud.grace_hours` how long after the reminder it goes down, and `cloud.look` a sentence the note
carries on how to reach the box (`{name}`, `{id}`, `{address}` and `{issue}` are filled in).

Shots (`parse_shots`) use the grammar `<route>[#<selector>] @ <w1,w2,...>`, `;`-separated, widths 200 to 4000 px,
default WIDTHS.

What the shots measure for a person's look (the look kit, STK-4844; core.minter `MEASURE_JS`): on each frame, text
under WCAG AA contrast, spacing off `cloud.grid` (a whole number of pixels, GRID unless the team names another) and, with
`cloud.tokens`, the path in the repository of the team's design tokens, each colour its file does not hold. With
`cloud.before`, off unless the team turns it on, a visual change's box (core.gate `visual`) also frames its shots at
its base commit first, readied the same way, so its look sees each frame beside the frame before: about one more
`setup` or `up` and one more round of shots on each such check. A `setup` then runs on a box it readied before.
"""
from __future__ import annotations

import hashlib
import posixpath
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Callable, Mapping

import yaml

from mandately.adapters.base import LABEL
from mandately.evidence import redact

COMPOSE_FILES = ("compose.yml", "compose.yaml", "docker-compose.yml", "docker-compose.yaml")
# The `cloud:` settings the core reads; every other key is the cloud connection's own.
SETTINGS = ("compose", "web", "env_file", "idle_hours", "max_hours", "max_boxes", "cost", "setup", "folder",
            "setup_timeout", "merged", "carry", "reruns", "hold_hours", "grace_hours", "look", "repos", "parts",
            "unboxed", "before", "tokens", "grid")
IDLE_HOURS, MAX_HOURS, MAX_BOXES = 1.0, 48.0, 2
HOLD_HOURS, GRACE_HOURS = 4.0, 1.0      # a person's `ready`: the control plane's hold_hours and CLAIM_GRACE_H
RERUN_KEYS = ("name", "match", "unless", "after_min", "times", "then", "only")
RERUN_ONLY = ("candidate", "change")
EVERY = "every"                 # `times: every`: a re-run each time the row matches, with no limit
SETUP_SECONDS, MIN_SETUP_SECONDS, MAX_SETUP_SECONDS = 1800, 60, 7200     # how long `cloud.setup` may run
COST = "mandately-test-boxes"   # the cost tag on every box unless `cloud.cost` names another
WIDTHS = (390, 768, 1280)
GRID = 4                        # the spacing unit, in pixels, the shots measure against unless `cloud.grid` names one
MIN_WIDTH, MAX_WIDTH = 200, 4000
WAIT_SECONDS = 600              # how long `docker compose up --wait` waits for the services to be healthy
# The bounds the template reads a compose file within, so a crafted one cannot stall a pass: its size, its values once
# its anchors' aliases are expanded (a file under MAX_BYTES without aliases holds far fewer), how deep they nest, and
# how deep `${...}` nests in a value.
MAX_BYTES, MAX_VALUES, MAX_DEPTH, MAX_NESTED = 256_000, 200_000, 50, 10
NAMED = (("services", "service"), ("networks", "network"), ("volumes", "volume"), ("configs", "config"))


class Refused(ValueError):
    """A compose file, or a `cloud:` setting, a box cannot run: the message names the file, the service and the key."""


@dataclass(frozen=True)
class Rerun:
    """A row of `cloud.reruns`: a failed `verify` whose output matches runs again, and is no FAIL until its re-runs
    ran out."""
    name: str
    match: tuple[re.Pattern, ...]
    unless: tuple[re.Pattern, ...] = ()
    after_min: float = 0
    times: int | None = 1               # None: every time it matches
    then: str = ""
    only: str | None = None             # one of RERUN_ONLY: the checks the row is for; None: every check

    def hit(self, output: str) -> re.Match | None:
        """The first `match`'s match when every `match` is in `output` and no `unless` is; else None."""
        found = [p.search(output) for p in self.match]
        if not all(found) or any(p.search(output) for p in self.unless):
            return None
        return next((m for m in found if "at" in m.re.groupindex and m.group("at")), found[0])


@dataclass(frozen=True)
class Settings:
    compose: str | None = None          # the compose file's path in the repository; else the first of COMPOSE_FILES
    web: str | None = None              # `<service>:<port>`, the port the shots read
    env_file: str | None = None         # a test env file in the repository, with no secret in it
    idle_hours: float = IDLE_HOURS      # a box unused this long is deleted
    max_hours: float = MAX_HOURS        # a box this old is deleted, used or not
    max_boxes: int = MAX_BOXES          # at most this many boxes at once
    cost: str = COST                    # the cost tag every box carries, which the cloud's bill groups boxes by
    setup: str | None = None            # the command that readies a box of the team's own image, in place of compose
    folder: str | None = None           # where `verify` runs on such a box, when not in the commit's folder
    setup_timeout: int = SETUP_SECONDS  # how long `setup` may run, in seconds
    merged: bool = False                # a box gets the change merged onto its base branch, not its head alone
    carry: bool = True                  # a pass at a head counts at a clean update of it: its own files unchanged
    reruns: tuple[Rerun, ...] = ()      # failed checks that run again: the box's failure, not the change's
    hold_hours: float = HOLD_HOURS      # a person's `ready` holds the box this long from when it is up
    grace_hours: float = GRACE_HOURS    # and it goes down this long after the reminder that the hold ran out
    look: str | None = None             # how a person reaches a box, said when it is theirs
    repos: tuple[str, ...] | None = None    # the repositories a box readies; None: every one `git.repos` lists
    parts: tuple = ()                   # the rows of `cloud.parts`, as given: read through core.policy `box_parts`
    unboxed: tuple = ()                 # `cloud.unboxed`, as given: read through core.policy `boxless`
    before: bool = False                # a visual change's shots are framed at its base commit too, for its look
    tokens: str | None = None           # the design tokens' file in the repository, whose colours the shots know
    grid: int = GRID                    # the spacing unit, in pixels, the shots measure against


def settings(section: dict) -> tuple[Settings, dict]:
    """The core's settings from the `cloud:` section, and the rest for the cloud connection. Raises ValueError naming
    the key of a setting that is wrong."""
    mine = {k: section[k] for k in SETTINGS if section.get(k) is not None}
    rest = {k: v for k, v in section.items() if k not in SETTINGS}
    for key in ("compose", "web", "env_file"):
        if key in mine and (not isinstance(mine[key], str) or not mine[key].strip()):
            raise ValueError(f"connections.yml: `cloud.{key}` must be a path or a name, as text")
    _own_settings(mine)
    if "web" in mine and not re.fullmatch(r"[\w.-]+:\d+", mine["web"]):
        raise ValueError(f"connections.yml: `cloud.web` is {mine['web']!r}; write it as <service>:<port>, "
                         "like web:3000")
    for key in ("idle_hours", "max_hours", "hold_hours", "grace_hours"):
        if key in mine:
            v = mine[key]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
                raise ValueError(f"connections.yml: `cloud.{key}` must be a number of hours above 0")
            mine[key] = float(v)
    if "tokens" in mine and (not isinstance(mine["tokens"], str) or not mine["tokens"].strip()
                             or mine["tokens"].startswith("/") or ".." in mine["tokens"].split("/")):
        raise ValueError("connections.yml: `cloud.tokens` is the path of your design tokens' file in the repository, "
                         "such as design/tokens.json")
    if "grid" in mine and (isinstance(mine["grid"], bool) or not isinstance(mine["grid"], int)
                           or not 1 <= mine["grid"] <= 64):
        raise ValueError("connections.yml: `cloud.grid` is your spacing unit, a whole number of pixels from 1 to 64")
    if "look" in mine and (not isinstance(mine["look"], str) or not mine["look"].strip()):
        raise ValueError("connections.yml: `cloud.look` is a sentence on how a person reaches a box, as text")
    if "reruns" in mine:
        mine["reruns"] = _reruns(mine["reruns"])
    if "repos" in mine:
        mine["repos"] = repos_of(mine["repos"])
    if "parts" in mine:
        mine["parts"] = tuple(mine["parts"])
    if "unboxed" in mine:
        mine["unboxed"] = tuple(mine["unboxed"])
    if "max_boxes" in mine and (isinstance(mine["max_boxes"], bool) or not isinstance(mine["max_boxes"], int)
                                or mine["max_boxes"] < 1):
        raise ValueError("connections.yml: `cloud.max_boxes` must be a whole number, 1 or more")
    if "cost" in mine and (not isinstance(mine["cost"], str) or not LABEL.fullmatch(mine["cost"])):
        raise ValueError("connections.yml: `cloud.cost` is the cost tag on every box, such as acme-test-boxes: "
                         "letters, digits, '-', '_' and '.', starting and ending with a letter or a digit, at most 63 "
                         "characters")
    return Settings(**mine), rest


def repos_of(value) -> tuple[str, ...]:
    """`cloud.repos`, checked: the repositories the box's setup readies, as owner/name."""
    if not isinstance(value, list) or not value or \
            not all(isinstance(r, str) and re.fullmatch(r"[\w.-]+/[\w.-]+", r) for r in value):
        raise ValueError("connections.yml: `cloud.repos` lists the repositories a box readies, as owner/name, such as "
                         "acme/api")
    return tuple(value)


def readies(repos: tuple[str, ...] | None, repo: str) -> bool:
    """Does a box ready `repo`: one of `repos` (`cloud.repos`, None for every repository), by owner/name, or by its
    short name where one side has no owner, as a consent line names a repository (core.consent `covers`)?"""
    if repos is None:
        return True
    return any(r.lower() == repo.lower() if "/" in repo else r.rsplit("/", 1)[-1].lower() == repo.lower()
               for r in repos)


def unready_line(ref: str, repos: tuple[str, ...]) -> str:
    """Why change `ref` gets no box check: the line its issue and its merge check carry."""
    names = repos[0] if len(repos) == 1 else f"{', '.join(repos[:-1])} and {repos[-1]}"
    return f"No box check for {ref}: the box's setup readies only {names} (`cloud.repos`)."


def _reruns(rows) -> tuple[Rerun, ...]:
    """The rows of `cloud.reruns`, checked; a mistake names its row and key."""
    if not isinstance(rows, list):
        raise ValueError("connections.yml: `cloud.reruns` is a list of rows, each with a `name` and a `match`")
    out = []
    for i, row in enumerate(rows, 1):
        at = f"connections.yml: `cloud.reruns` row {i}"
        if not isinstance(row, dict) or set(row) - set(RERUN_KEYS):
            extra = sorted(set(row) - set(RERUN_KEYS))[0] if isinstance(row, dict) else None
            raise ValueError(f"{at} takes {', '.join(RERUN_KEYS)}" + (f"; `{extra}` is not one" if extra else ""))
        name = row.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{at} needs a `name`, as text: what failed, such as a network error")
        if not row.get("match"):
            raise ValueError(f"{at} needs a `match`: a regular expression over the check's output")
        after, times, then = row.get("after_min", 0), row.get("times", 1), row.get("then", "")
        if isinstance(after, bool) or not isinstance(after, (int, float)) or after < 0:
            raise ValueError(f"{at}: `after_min` is a number of minutes, 0 or more")
        if times != EVERY and (isinstance(times, bool) or not isinstance(times, int) or times < 1):
            raise ValueError(f"{at}: `times` is a whole number, 1 or more, or `{EVERY}`")
        if not isinstance(then, str):
            raise ValueError(f"{at}: `then` is a sentence, as text")
        if times == EVERY and not after:
            raise ValueError(f"{at}: `times: {EVERY}` needs an `after_min` of 1 or more, the least wait between two "
                             "runs, so a check that always fails this way does not run back to back")
        if row.get("only") is not None and row["only"] not in RERUN_ONLY:
            raise ValueError(f"{at}: `only` is `candidate` or `change`")
        out.append(Rerun(name.strip(), _patterns(row["match"], f"{at}: `match`"),
                         _patterns(row.get("unless") or [], f"{at}: `unless`"), float(after),
                         None if times == EVERY else times, then.strip(), row.get("only")))
    return tuple(out)


def _patterns(value, at: str) -> tuple[re.Pattern, ...]:
    out = []
    for text in value if isinstance(value, list) else [value]:
        if not isinstance(text, str) or not text:
            raise ValueError(f"{at} is a regular expression, as text, or a list of them")
        try:
            out.append(re.compile(text, re.M))
        except re.error as e:
            raise ValueError(f"{at} is not a regular expression ({e}): {text}") from e
    return tuple(out)


def _own_settings(mine: dict) -> None:
    """Check the settings of a box made from the team's own image (`setup`, `folder`, `setup_timeout`), `merged` and
    `carry`."""
    own = "setup" in mine
    if own and (not isinstance(mine["setup"], str) or not mine["setup"].strip()):
        raise ValueError("connections.yml: `cloud.setup` is a shell command, as text, that readies a box made from "
                         "your own image")
    for key in ("compose", "env_file"):
        if own and key in mine:
            raise ValueError(f"connections.yml: `cloud.{key}` is not read with `cloud.setup`: a box made from your own "
                             "image runs `setup`, never a compose file. Take one of them out")
    for key in ("folder", "setup_timeout"):
        if key in mine and not own:
            raise ValueError(f"connections.yml: `cloud.{key}` is read only with `cloud.setup`")
    if "folder" in mine:
        f = mine["folder"]
        if (not isinstance(f, str) or not f.startswith("/") or ".." in f.split("/")
                or not re.fullmatch(r"[\w./@+-]+", f)):
            raise ValueError("connections.yml: `cloud.folder` is an absolute path on the box, such as /srv/app, "
                             "where `verify` runs")
        mine["folder"] = posixpath.normpath(f)
    if "setup_timeout" in mine:
        t = mine["setup_timeout"]
        if isinstance(t, bool) or not isinstance(t, int) or not MIN_SETUP_SECONDS <= t <= MAX_SETUP_SECONDS:
            raise ValueError(f"connections.yml: `cloud.setup_timeout` is a whole number of seconds, from "
                             f"{MIN_SETUP_SECONDS} to {MAX_SETUP_SECONDS:,}")
    for key in ("merged", "carry", "before"):
        if key in mine and not isinstance(mine[key], bool):
            raise ValueError(f"connections.yml: `cloud.{key}` is true or false")


# --- the template ------------------------------------------------------------------------------------------------
STARTUP = """\
#!/bin/sh
# A Mandately test box: Docker and Compose, nothing else.
set -eu
if ! command -v docker >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com | sh
fi
docker compose version
"""


@dataclass(frozen=True)
class Template:
    compose: str | None                 # the compose file's path in the repository; None on a box of the team's image
    env_file: str | None                # the test env file's path, when `cloud.env_file` names one
    startup: str                        # the box's startup script
    override: str                       # the compose override: every published port on loopback
    services: tuple[str, ...]           # the services `up` starts and waits for
    healthy: tuple[str, ...]            # those with a health check
    web: tuple[str, str, int] | None    # (service, its port, the loopback port the shots read)
    setup: str | None = None            # the command that readies a box of the team's own image (`own`)
    folder: str | None = None           # where `verify` runs on it, when not in the commit's folder
    setup_timeout: int = SETUP_SECONDS  # how long `setup` may run

    def text(self) -> str:
        """The template as a person reads it, the same bytes for the same compose file, or the same `setup`."""
        def names(xs) -> str:
            return ", ".join(xs) or "none"
        if self.setup is not None:
            where = self.folder or "the commit's folder"
            head = ["# The test box template for a box made from your own machine image: no compose file is read.",
                    "# setup: " + self.setup.strip().replace("\n", "\n#   "),
                    f"# verify runs in: {where}",
                    "# shots read: " + (f"127.0.0.1:{self.web[2]}" if self.web else "none")]
            return "\n".join([*head, "", "--- startup.sh", self.startup.rstrip("\n"), ""])
        head = [f"# The test box template Mandately generates from {self.compose}.",
                f"# compose file: {self.compose}",
                f"# env file: {self.env_file or 'none'}",
                f"# services: {names(self.services)}",
                f"# with a health check: {names(self.healthy)}",
                "# shots read: " + (f"{self.web[0]}:{self.web[1]} on 127.0.0.1:{self.web[2]}" if self.web else "none")]
        return "\n".join([*head, "", "--- startup.sh", self.startup.rstrip("\n"), "", "--- override.yml",
                          self.override.rstrip("\n"), ""])

    @property
    def hash(self) -> str:
        return hashlib.sha256(self.text().encode()).hexdigest()[:16]


def own(cfg: Settings) -> Template:
    """The template of a box made from the team's own machine image (`cloud.setup`): no compose file is read. The box
    runs `setup` in the commit's folder, then `verify` in `cloud.folder` (else the commit's folder), and the shots read
    the loopback port `cloud.web` names."""
    if cfg.setup is None:
        raise ValueError("a box of your own image needs `cloud.setup`")
    web = None
    if cfg.web:
        service, port = cfg.web.rsplit(":", 1)
        web = (service, port, int(port))
    return Template(compose=None, env_file=None, startup=STARTUP, override="", services=(), healthy=(), web=web,
                    setup=cfg.setup, folder=cfg.folder, setup_timeout=cfg.setup_timeout)


def find_compose(paths: set[str] | Callable[[str], bool], cfg: Settings) -> str:
    """The compose file's path: `cloud.compose`, else the first of COMPOSE_FILES at the top of the repository."""
    has = paths if callable(paths) else paths.__contains__
    if cfg.compose:
        if not has(_clean(cfg.compose) or ""):
            raise Refused(f"connections.yml: `cloud.compose` names {cfg.compose}, which is not in the repository at "
                          "this commit")
        return _clean(cfg.compose) or cfg.compose
    found = next((n for n in COMPOSE_FILES if has(n)), None)
    if found is None:
        raise Refused(f"no compose file at this commit: looked for {', '.join(COMPOSE_FILES)}. Name yours in "
                      "`cloud.compose`")
    return found


def template(path: str, files: Mapping[str, bytes], cfg: Settings) -> Template:
    """The box template for the compose file at `path`, `files` the repository at this commit by path. Raises Refused
    for what a box cannot run, and for what the template cannot read."""
    if len(files[path]) > MAX_BYTES:
        raise Refused(f"{path}: {len(files[path]):,} bytes, over the {MAX_BYTES:,} Mandately reads in a compose file. "
                      "Name a smaller one in `cloud.compose`")
    try:
        doc = yaml.load(files[path].decode("utf-8", "replace"), Loader=_Loader)    # noqa: S506 - a safe loader
    except yaml.YAMLError as e:
        raise Refused(f"{path}: not valid YAML ({str(e).splitlines()[0]})") from e
    except RecursionError:
        raise Refused(f"{path}: it nests deeper than the {MAX_DEPTH} levels Mandately reads") from None
    if not isinstance(doc, dict) or not isinstance(doc.get("services"), dict) or not doc["services"]:
        raise Refused(f"{path}: `services` lists no service")
    _bounded(path, doc)
    _text_names(path, doc)
    where = posixpath.dirname(path)
    if cfg.env_file:
        env_name = _clean(cfg.env_file)
        env_text = files.get(env_name) if env_name else None
        _check_env(cfg.env_file, env_text.decode("utf-8", "replace") if env_text is not None else None)
    else:
        env_text = files.get(posixpath.join(where, ".env") if where else ".env")
    unset: dict[tuple, list[str]] = {}
    doc = _interpolate(path, doc, dotenv(env_text.decode("utf-8", "replace")) if env_text is not None else {}, (),
                       unset)
    if doc.get("include"):
        first = doc["include"][0] if isinstance(doc["include"], list) and doc["include"] else doc["include"]
        name = first.get("path") if isinstance(first, dict) else first
        raise Refused(f"{path}: `include`: {name}: Mandately reads one compose file, so it cannot check what an "
                      "included one adds. Name a compose file without `include` in `cloud.compose`")
    services = _extended(path, doc["services"])
    _refuse_outside(path, doc, services)
    for name, svc in services.items():
        for env in _env_files(svc.get("env_file")):
            p = _clean(posixpath.join(where, env))
            if p is None or p not in files:
                raise Refused(f"{path}: service {name}, `env_file`: {env} is not in the repository at this commit. "
                              "A box gets only what the repository holds")
    started = tuple(n for n, s in services.items() if not s.get("profiles"))
    healthy = tuple(n for n in started if _health(services[n]))
    ports = {}
    for n, svc in services.items():
        spec = svc.get("ports") or []
        if not isinstance(spec, list):
            raise Refused(f"{path}: service {n}, `ports`: must be a list")
        ports[n] = [_port(path, n, p, unset.get(("services", n, "ports", i), [])) for i, p in enumerate(spec)]
    override = _override(ports)
    return Template(compose=path, env_file=_clean(cfg.env_file) if cfg.env_file else None, startup=STARTUP,
                    override=override, services=started, healthy=healthy, web=_web(path, ports, started, cfg.web))


def _bounded(path: str, doc: dict) -> None:
    """Refuse a compose file past the bounds: more than MAX_VALUES values once its aliases are expanded (an alias is
    one node to YAML, but every pass over the file reads it again where it is used), or nested more than MAX_DEPTH
    levels. It counts without recursing, and stops at the first value past a bound."""
    count, stack = 0, [(doc, (), 0)]
    while stack:
        node, at, depth = stack.pop()
        count += 1
        if count > MAX_VALUES:
            raise Refused(f"{path}: {_where(at)}: with its aliases expanded, the file holds over {MAX_VALUES:,} values, "
                          "more than Mandately reads in a compose file. Use fewer aliases, or name another compose "
                          "file in `cloud.compose`")
        if depth > MAX_DEPTH:
            raise Refused(f"{path}: {_where(at)}: it nests deeper than the {MAX_DEPTH} levels Mandately reads")
        if isinstance(node, dict):
            stack.extend((v, (*at, k) if len(at) < 3 else at, depth + 1) for k, v in node.items())
        elif isinstance(node, list):
            stack.extend((v, (*at, i) if len(at) < 3 else at, depth + 1) for i, v in enumerate(node))


def _text_names(path: str, doc: dict) -> None:
    """Refuse a service, network, volume or config whose name YAML reads as something other than text: Compose
    names are text, and the template writes them."""
    for key, what in NAMED:
        made = doc.get(key)
        for name in made if isinstance(made, dict) else ():
            if name is None:
                raise Refused(f"{path}: `{key}`: a {what} has no name. Give it one")
            if not isinstance(name, str):
                kind = ("true or false value" if isinstance(name, bool) else "number" if isinstance(name, (int, float))
                        else "date" if isinstance(name, (date, datetime)) else "value that is not text")
                raise Refused(f"{path}: `{key}.{name}`: YAML reads this {what} name as a {kind}, and a name is text. "
                              "Put it in quotes")


class _Loader(yaml.SafeLoader):
    """YAML as Compose reads it (YAML 1.2): `3000:3000` is text, not the base-60 number YAML 1.1 makes of it."""


def _no_base60(tag: str):
    plain = yaml.SafeLoader.yaml_constructors[tag]

    def construct(loader, node):
        value = loader.construct_scalar(node)
        return value if ":" in value else plain(loader, node)
    return construct


for _tag in ("tag:yaml.org,2002:int", "tag:yaml.org,2002:float"):
    _Loader.add_constructor(_tag, _no_base60(_tag))


# --- what Compose reads before the file: its variables -----------------------------------------------------------
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_OPS = (":-", ":?", ":+", "-", "?", "+")


class _Unread(ValueError):
    """A value the template cannot read as Compose would."""


def dotenv(text: str) -> dict[str, str]:
    """The variables of an env file as Compose reads it: `KEY=value` lines, `export ` allowed, quotes taken off, a `#`
    after a space ending an unquoted value, and `${VAR}` in an unquoted or double-quoted value read from the lines
    above."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.removeprefix("export ").partition("=")
        key, value = key.strip(), value.strip()
        if not sep or not _NAME.fullmatch(key):
            continue
        if len(value) >= 2 and value[0] == value[-1] == "'":
            out[key] = value[1:-1]
            continue
        if len(value) >= 2 and value[0] == value[-1] == '"':
            value = value[1:-1].replace("\\n", "\n")
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
        try:
            out[key] = _subst(value, out, [])
        except _Unread:
            out[key] = value
    return out


def _interpolate(path: str, node, env: dict[str, str], at: tuple, unset: dict[tuple, list[str]]):
    """The document with each value's `$VAR`, `${VAR}`, `${VAR:-default}` (and `-`, `:?`, `?`, `:+`, `+`) and `$$`
    read as Compose reads them, from the env file. A variable used and not set is kept in `unset` by where it is."""
    if isinstance(node, dict):
        return {k: _interpolate(path, v, env, (*at, k), unset) for k, v in node.items()}
    if isinstance(node, list):
        return [_interpolate(path, v, env, (*at, i), unset) for i, v in enumerate(node)]
    if not isinstance(node, str) or "$" not in node:
        return node
    missing: list[str] = []
    try:
        value = _subst(node, env, missing)
    except _Unread as e:
        raise Refused(f"{path}: {_where(at)}: {e}") from None
    if missing:
        unset[at[:4]] = [*unset.get(at[:4], []), *missing]
    return value


def _where(at: tuple) -> str:
    """Where in the compose file a value is, as the refusals name it: the service, then the key."""
    if len(at) >= 3 and at[0] == "services":
        return f"service {at[1]}, `{at[2]}`"
    return "`" + ".".join(str(k) for k in at) + "`"


def _subst(s: str, env: dict[str, str], missing: list[str], depth: int = 0) -> str:
    if depth > MAX_NESTED:
        raise _Unread(f"`${{...}}` nests inside `${{...}}` more than {MAX_NESTED} deep")
    out, i = [], 0
    while i < len(s):
        if s[i] != "$":
            out.append(s[i])
            i += 1
        elif s[i + 1:i + 2] == "$":
            out.append("$")
            i += 2
        elif s[i + 1:i + 2] == "{":
            end = _closing(s, i + 2)
            if end < 0:
                raise _Unread(f"`{s[i:]}` has no closing brace")
            out.append(_braced(s[i + 2:end], env, missing, depth))
            i = end + 1
        else:
            m = _NAME.match(s, i + 1)
            if not m:
                raise _Unread(f"`{s[i:i + 2]}` in {s!r} is not a variable. Write a lone $ as $$")
            if m.group() not in env:
                missing.append(m.group())
            out.append(env.get(m.group(), ""))
            i = m.end()
    return "".join(out)


def _closing(s: str, j: int) -> int:
    depth = 1
    while j < len(s):
        if s.startswith("${", j):
            depth, j = depth + 1, j + 2
            continue
        if s[j] == "}":
            depth -= 1
            if depth == 0:
                return j
        j += 1
    return -1


def _braced(inner: str, env: dict[str, str], missing: list[str], depth: int) -> str:
    m = _NAME.match(inner)
    if not m:
        raise _Unread(f"`${{{inner}}}` is not a variable Compose reads")
    name, rest = m.group(), inner[m.end():]
    value, is_set = env.get(name), name in env
    if not rest:
        if not is_set:
            missing.append(name)
        return value or ""
    op = next((o for o in _OPS if rest.startswith(o)), None)
    if op is None:
        raise _Unread(f"`${{{inner}}}` is not a variable Compose reads")
    def word() -> str:
        return _subst(rest[len(op):], env, missing, depth + 1)
    if op == ":-":
        return value if value else word()
    if op == "-":
        return value if is_set else word()
    if op == ":+":
        return word() if value else ""
    if op == "+":
        return word() if is_set else ""
    if (op == ":?" and not value) or (op == "?" and not is_set):
        raise _Unread(f"`{name}` is required (`${{{inner}}}`) and not set. Set it in the env file `cloud.env_file` "
                      "names")
    return value or ""


# --- what one service takes from another: `extends` -------------------------------------------------------------
def _extended(path: str, services: dict) -> dict[str, dict]:
    """Each service with what it `extends` from another service in this file merged in: lists joined, mappings
    merged, the service's own value first. `extends` naming another file is refused: the template reads one file."""
    for name, svc in services.items():
        if svc is not None and not isinstance(svc, dict):
            raise Refused(f"{path}: service {name}: must be a mapping")
    done: dict[str, dict] = {}

    def resolve(name: str, chain: tuple[str, ...]) -> dict:
        if name in done:
            return done[name]
        svc = dict(services[name] or {})
        ext = svc.pop("extends", None)
        if ext is not None:
            if isinstance(ext, dict) and ext.get("file"):
                raise Refused(f"{path}: service {name}, `extends.file`: {ext['file']}: Mandately reads one compose file, "
                              f"so it cannot check what another adds. Put service {ext.get('service') or name} in "
                              f"{path}, or name a compose file in `cloud.compose`")
            base = ext.get("service") if isinstance(ext, dict) else ext
            if not isinstance(base, str) or base not in services:
                raise Refused(f"{path}: service {name}, `extends`: {path} has no service {base}")
            if base in chain:
                raise Refused(f"{path}: service {name}, `extends`: the services extend each other "
                              f"({' -> '.join((*chain, base))})")
            svc = _merge(resolve(base, (*chain, base)), svc)
        done[name] = svc
        return svc
    return {name: resolve(name, (name,)) for name in services}


def _merge(base: dict, own: dict) -> dict:
    out = dict(base)
    for k, v in own.items():
        b = out.get(k)
        if isinstance(b, list) and isinstance(v, list):
            out[k] = b + [x for x in v if x not in b]
        else:
            out[k] = {**b, **v} if isinstance(b, dict) and isinstance(v, dict) else v
    return out


def _clean(p: str) -> str | None:
    """A repository path made plain (`./a/../b` is `b`); None when it leaves the repository."""
    n = posixpath.normpath(p.strip())
    return None if n.startswith(("../", "/")) or n in ("..", ".") else n


def _refuse_outside(path: str, doc: dict, services: dict) -> None:
    """Refuse what reaches outside the repository or the box: an external network or volume, a secret, the host's
    network."""
    def users(key: str, name: str) -> str:
        for s, svc in services.items():
            used = (svc or {}).get(key) or {}
            if name in _named(used):
                return f"service {s}, "
        return ""
    for key in ("networks", "volumes", "configs"):
        made = doc.get(key) or {}
        if not isinstance(made, dict):
            raise Refused(f"{path}: `{key}`: must be a mapping")
        for name, spec in made.items():
            if isinstance(spec, dict) and spec.get("external"):
                what = key.removesuffix("s")
                raise Refused(f"{path}: {users(key, name)}`{key}.{name}.external`: a box has no {what} made outside "
                              "it. Let Compose make it, or name another compose file in `cloud.compose`")
    if doc.get("secrets"):
        name = next(iter(doc["secrets"])) if isinstance(doc["secrets"], dict) else None
        where = f"{users('secrets', name)}`secrets.{name}`" if name is not None else "`secrets`"
        raise Refused(f"{path}: {where}: secrets never go to a test box. Name a compose file without them in "
                      "`cloud.compose`")
    for s, svc in services.items():
        if svc.get("secrets"):
            raise Refused(f"{path}: service {s}, `secrets`: secrets never go to a test box. Name a compose file "
                          "without them in `cloud.compose`")
        if str(svc.get("network_mode") or "") == "host":
            raise Refused(f"{path}: service {s}, `network_mode: host`: it would publish every port on the box's "
                          "public address. Publish its ports instead")


def _named(used) -> set[str]:
    """The networks, volumes or secrets a service uses, by name: a mapping's keys, or a list of names, of
    `<name>:<path>` volumes, or of entries with a `source`."""
    if isinstance(used, dict):
        return {str(k) for k in used}
    out = set()
    for u in used if isinstance(used, list) else []:
        out.add(str(u.get("source") or "") if isinstance(u, dict) else str(u).split(":", 1)[0])
    return out


def _env_files(spec) -> list[str]:
    """The env files a service needs: a path, a list of paths, or entries with `path` and `required`."""
    items = spec if isinstance(spec, list) else [spec] if spec else []
    out = []
    for e in items:
        if isinstance(e, dict):
            if e.get("required", True) is not False and e.get("path"):
                out.append(str(e["path"]))
        else:
            out.append(str(e))
    return out


def _check_env(name: str, text: str | None) -> None:
    if text is None:
        raise Refused(f"connections.yml: `cloud.env_file` names {name}, which is not in the repository at this commit")
    for n, line in enumerate(text.splitlines(), 1):
        key, sep, value = line.strip().removeprefix("export ").partition("=")
        if sep and not key.startswith("#") and value.strip().strip("'\"") and redact.SECRET_KEY.match(key.strip()):
            raise Refused(f"{name}: line {n}, `{key.strip()}`: it looks like a secret, and secrets never go to a test "
                          "box. Give the box a test value of its own, outside this file")


def _health(svc) -> bool:
    h = (svc or {}).get("healthcheck")
    return isinstance(h, dict) and not h.get("disable") and bool(h.get("test"))


@dataclass(frozen=True)
class _Port:
    published: str              # the host port or range as written; "" when Docker picks one
    target: str                 # the container port or range
    protocol: str               # tcp or udp


_SHORT = re.compile(r"(?:(?:(?P<ip>\[[0-9A-Fa-f:.]+\]|\d{1,3}(?:\.\d{1,3}){3}):)?(?P<pub>\d+(?:-\d+)?)?:)?"
                    r"(?P<target>\d+(?:-\d+)?)(?:/(?P<proto>tcp|udp|sctp))?")
_NUMBER = re.compile(r"\d+(?:-\d+)?")


def _port(path: str, service: str, spec, unset: list[str]) -> _Port:
    """One entry of a service's `ports`, short or long form, as Compose reads it. Raises Refused for an entry it
    cannot read, naming a variable it uses that is not set."""
    def refuse(what: str) -> Refused:
        hint = (f". `{unset[0]}` is not set: give it a default, like ${{{unset[0]}:-8080}}, or set it in the env file "
                "`cloud.env_file` names") if unset else ". Write it as [<host port>:]<port>[/tcp]"
        return Refused(f"{path}: service {service}, `ports`: {what}{hint}")
    if isinstance(spec, dict):
        target, published = spec.get("target"), spec.get("published")
        proto = str(spec.get("protocol") or "tcp")
        if target is None or not _NUMBER.fullmatch(str(target)):
            raise refuse(f"the long form needs `target`, a port, and has {target!r}")
        if published not in (None, "") and not _NUMBER.fullmatch(str(published)):
            raise refuse(f"`published` is {published!r}, which is not a port")
        if proto not in ("tcp", "udp", "sctp"):
            raise refuse(f"`protocol` is {proto!r}; it is tcp, udp or sctp")
        return _Port(str(published or ""), str(target), proto)
    if isinstance(spec, bool) or not isinstance(spec, (str, int)):
        raise refuse(f"{spec!r} is not a port")
    m = _SHORT.fullmatch(str(spec).strip())
    if not m or (m.group("pub") is None and m.group("ip") is None and ":" in str(spec)):
        raise refuse(f"{str(spec)!r} is not a port Mandately can read")
    return _Port(m.group("pub") or "", m.group("target"), m.group("proto") or "tcp")


def _override(ports: dict[str, list[_Port]]) -> str:
    """The compose override that puts every published port on 127.0.0.1. `!override` replaces the service's list (a
    plain list would be added to it); it needs Compose 2.24.4 or later, which the startup script installs."""
    lines = ["# Every published port on the box's loopback address only.", "services:"]
    shown = False
    for name in sorted(ports):
        if not ports[name]:
            continue
        shown = True
        lines.append(f"  {_yaml_key(name)}:")
        lines.append("    ports: !override")
        for p in ports[name]:
            lines.append(f'      - "127.0.0.1:{p.published}:{p.target}/{p.protocol}"')
    return "\n".join(lines if shown else [lines[0], "services: {}"]) + "\n"


def _yaml_key(name: str) -> str:
    return name if re.fullmatch(r"[A-Za-z0-9_.-]+", name) else '"' + name.replace('"', '\\"') + '"'


def _web(path: str, ports: dict[str, list[_Port]], started: tuple[str, ...],
         named: str | None) -> tuple[str, str, int] | None:
    """The service and port the shots read, with the loopback port they are on: `cloud.web`, else the first fixed
    tcp port in the file's order."""
    def fixed(p: _Port) -> bool:
        return p.protocol == "tcp" and p.published.isdigit()
    if named:
        service, port = named.rsplit(":", 1)
        if service not in ports:
            raise Refused(f"connections.yml: `cloud.web` names service {service}, which {path} does not have")
        for p in ports[service]:
            if fixed(p) and port in (p.target, p.published):
                return service, port, int(p.published)
        raise Refused(f"connections.yml: `cloud.web` names {named}, which {path} does not publish on a fixed host "
                      "port. Publish it as <host port>:<port>")
    for service in started:
        for p in ports[service]:
            if fixed(p):
                return service, p.target, int(p.published)
    return None


# --- shots -------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Shot:
    route: str                          # the page's path, from /
    selector: str                       # a CSS selector to frame, "" for the whole page
    widths: tuple[int, ...]


def parse_shots(spec: str) -> list[Shot]:
    """`<route>[#<selector>] @ <w1,w2,...>`, `;`-separated. Raises ValueError naming the part that is wrong."""
    out = []
    for part in (p.strip() for p in str(spec).split(";")):
        if not part:
            continue
        where, at, widths = part.partition("@")
        route, _, selector = where.strip().partition("#")
        route = route.strip()
        if not route.startswith("/"):
            raise ValueError(f"`shots`: {part!r} must start with a route, like /login")
        ws = WIDTHS
        if at:
            try:
                ws = tuple(int(w) for w in widths.split(",") if w.strip())
            except ValueError:
                raise ValueError(f"`shots`: {part!r} has a width that is not a number") from None
            if not ws or any(not MIN_WIDTH <= w <= MAX_WIDTH for w in ws):
                raise ValueError(f"`shots`: {part!r} needs widths from {MIN_WIDTH} to {MAX_WIDTH}")
        out.append(Shot(route, selector.strip(), tuple(dict.fromkeys(ws))))
    if not out:
        raise ValueError("`shots` names no page")
    return out


def pages(spec: str) -> list[tuple[str, str, int]] | None:
    """What `shots` `spec` frames (`parse_shots`), as (route, selector, width), each once, in the order it first
    comes: a page without `@` at each of WIDTHS. None where it does not parse. Two values frame the same pages when
    these are the same, whatever their order, spacing or repeats (STK-5737)."""
    try:
        return list(dict.fromkeys((s.route, s.selector, w) for s in parse_shots(spec) for w in s.widths))
    except ValueError:
        return None

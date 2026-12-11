# SPDX-License-Identifier: Apache-2.0
"""What each connection needs on the machine that runs it, declared by the connection itself (STK-3224): the
permissions its API calls use, the variables its settings name and the files it reads. `mand ready` reads the
declaration and checks each need against the credential the watch uses; `mand up` reads it to carry what the stack's
watch needs. So a stack never passes the setup check and then fails every pass.

A connection's module names its needs in a module-level `NEEDS`, beside `ADAPTER` and `SETTINGS`: a tuple of
    Permission  a permission of a GitHub App at a level (read, write), with the API calls that use it: `GET /repos/
                {repo}/deployments` (a path, its parts in braces) or `graphql repository.deployments` (a field of the
                repository in a GraphQL query). A permission named "" is a call that needs none (the App's own token).
                `tests/test_needs.py` reads the adapter's source and fails on a call no Permission names, or a call
                named that the source no longer makes.
    Variable    an environment variable the connection reads: its name, or the variable a setting names in its place
                (`setting`), which must start with `prefix`; `also` the names it reads in its place.
    File        a file whose path a variable names (`variable`), else `default`, and the file beside it (`pair`, a
                suffix such as `.pub`).
Each has `when`, a test of the connection's section in connections.yml (its settings, with the core's), true when the
need applies: a write permission only with `writes: true`, a deploy source's only when the section reads it. `by` says
which credential a Permission is for: "app" (a GitHub App's installation), "token" (a token's), or "" both. A need with
`required` false is declared, so the stack carries it and a guard knows its calls, but the connection works without it
(it reads around a refusal, or a person's action uses it): `mand ready` never names it missing.

GitHub shows no fine-grained token's permissions, so a token's are read one by one (STK-5447): for each permission the
rules need, one GET that uses it (`probes`: a Permission's `probe`, else its first GET with no part but the repository
and a branch), in each repository (`tried`). `mand ready` and the Integrations page's token test both read them so, and
the page lists the same permissions (`rows`). A refused pass names its permission the same way (`refusal`).

The one way a connection's secrets reach the stack (STK-3225), by the keys' registry (STK-3321, keys.yml's rows): `mand
up` reads the rules on main and, for each connection they turn on (`carrying`), puts each Variable the tokens file holds
whose row the service holds in that service's env file (the watch's connections.env) as MANDATELY_<KIND>_<NAME>
(`carried`), and each File's path there under its own variable, the file mounted read-only at that path (`files`).
While the team's keys.yml names no holders of its own, the watch holds every one. The watch hands each connection its own variables under their plain names (`kind_env`), so two
connections that read one name each keep their own value. A need with `stack` true is the stack's own (the board's and
git's credentials, and `STACK`'s), carried by its row in the default pack's keys.yml under its plain name, into each
service the row names (STK-3321, cli/up.py `carry`). A File with `many` names several files, `:`-separated full paths,
`folder` folders; `what` names one in a sentence, `without` says what the watch does not do without it, `make` is the
command that makes a missing `pair`, `goes_with` the variables carried only beside it (the App's ID and installation
beside its key), `unread` what fails while the stack cannot read it, and `said` what `mand up` says when it carries a
new one.

This module only reads the declaration; it reads no machine and no credential, save `tried`, which reads with the
client it is given.
"""
from __future__ import annotations

import importlib
import pkgutil
import re
from dataclasses import dataclass
from typing import Callable, Mapping

LEVELS = {"read": 1, "write": 2, "admin": 3}
# A GitHub App's permissions as its settings page names them, for a fix a person follows there
LABELS = {"actions": "Actions", "administration": "Administration", "checks": "Checks", "contents": "Contents",
          "deployments": "Deployments", "issues": "Issues", "metadata": "Metadata", "pull_requests": "Pull requests",
          "statuses": "Commit statuses", "workflows": "Workflows"}
SETTING_LEVELS = {"read": "Read-only", "write": "Read and write", "admin": "Admin"}


def always(_section: Mapping) -> bool:
    return True


def writes(section: Mapping) -> bool:
    """With `writes: true`, the rules-on week."""
    return section.get("writes") is True


@dataclass(frozen=True)
class Permission:
    name: str                               # GitHub's key in an installation's permissions; "" for none
    level: str                              # read or write
    calls: tuple[str, ...]                  # the API calls that use it
    when: Callable[[Mapping], bool] = always
    by: str = ""                            # app, token, or "" for both
    required: bool = True
    probe: str = ""                         # a GET that needs this permission alone, when none of `calls` does


@dataclass(frozen=True)
class Variable:
    name: str
    when: Callable[[Mapping], bool] = always
    setting: str = ""                       # a setting that names another variable in its place
    prefix: str = ""                        # the start that named variable must have
    also: tuple[str, ...] = ()              # read in its place
    required: bool = True
    stack: bool = False                     # the stack's own: mand up sets it for every service, never carried


@dataclass(frozen=True)
class File:
    variable: str                           # the variable that names its path
    default: str                            # its path when the variable is unset
    pair: str = ""                          # a file beside it, by suffix
    when: Callable[[Mapping], bool] = always
    required: bool = True
    stack: bool = False                     # the stack's own, not a connection's: carried by its keys.yml row
    many: bool = False                      # the variable names several files, `:`-separated full paths
    what: str = "the file"                  # one of them in a sentence, before its path
    without: str = "the watch goes without it"     # what does not happen without it
    make: str = ""                          # the command that makes a missing `pair`, {path} the file's
    folder: bool = False                    # a folder, mounted with its group, so a pack its group alone reads is read
    goes_with: tuple[str, ...] = ()         # variables carried only with it, the first of them needed for it to go
    unread: str = ""                        # what does not happen while the stack's services cannot read it
    said: str = ""                          # what mand up says when it carries a new one: {paths}, and goes_with's


def of(kind: str) -> tuple:
    """The needs the connection of `kind` declares (`mandately.adapters.<kind>` NEEDS); () when it declares none."""
    try:
        mod = importlib.import_module(f"mandately.adapters.{kind}")
    except ModuleNotFoundError as e:
        if e.name != f"mandately.adapters.{kind}":
            raise                               # the connection's own import is broken: say so, never "needs nothing"
        return ()
    return tuple(getattr(mod, "NEEDS", ()))


def applying(kind: str, section: Mapping, by: str = "") -> list:
    """The required needs of the connection `section` names (its `kind`) that apply to it; `by` keeps the Permissions
    for that credential (app or token) and those for both."""
    return [n for n in of(kind) if n.required and n.when(section)
            and not (isinstance(n, Permission) and by and n.by not in ("", by))]


def variable(need: Variable, section: Mapping) -> str:
    """The variable `need` reads for this section: the one its setting names, when it starts with the prefix the
    connection allows, else its own."""
    named = section.get(need.setting) if need.setting else None
    return named if isinstance(named, str) and named.startswith(need.prefix) else need.name


def permissions(kind: str, section: Mapping, by: str = "") -> dict[str, str]:
    """{permission: the level the connection needs} for every required Permission that applies, the highest level
    when several calls use one; the permission "" (none) left out."""
    out: dict[str, str] = {}
    for n in applying(kind, section, by):
        if isinstance(n, Permission) and n.name and LEVELS[n.level] > LEVELS.get(out.get(n.name, ""), 0):
            out[n.name] = n.level
    return out


def lacking(needed: Mapping[str, str], granted: Mapping[str, str]) -> dict[str, str]:
    """Of `needed` ({permission: level}), each that `granted` (an installation's permissions, as GitHub gives them
    with its token) does not hold at that level or above."""
    return {k: v for k, v in needed.items() if LEVELS.get(str(granted.get(k) or ""), 0) < LEVELS[v]}


def rows(kind: str, section: Mapping, by: str = "") -> list[dict]:
    """The permissions the connection needs for this section, as a page lists them: {key, name, level, needs}, `needs`
    as GitHub's settings name the level (`Read-only`)."""
    return [{"key": k, "name": LABELS.get(k, k), "level": v, "needs": SETTING_LEVELS[v]}
            for k, v in permissions(kind, section, by).items()]


def label(name: str, level: str) -> str:
    """As a line of `mand ready` names it: `Deployments: read`."""
    return f"{LABELS.get(name, name)}: {level}"


def setting(name: str, level: str) -> str:
    """As the App's settings page sets it: `Deployments: Read-only`."""
    return f"{LABELS.get(name, name)}: {SETTING_LEVELS[level]}"


def fix(names: Mapping[str, str], app: bool) -> str:
    """Where a person adds the permissions `names` ({permission: level}): on the App's settings page, or on the token's."""
    many = len(names) > 1
    said = _and([setting(*p) for p in names.items()])
    if app:
        return (f"On GitHub, open the App's settings, set {said}, then accept the new permission{'s' * many} on its "
                "installation.")
    return f"On GitHub, open the token in Settings, Developer settings, set {said}, and save it."


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


# --- a token's permissions, read one by one (STK-5447) ---------------------------------------------------------------
PROBE_PARTS = re.compile(r"\{(repo|branch|sha)\}")


def probe(need: Permission) -> str:
    """The path of a GET that shows `need` held: its `probe`, else its first GET call with no part but the repository
    and a branch or commit; "" when it has none."""
    for call in ((f"GET {need.probe}",) if need.probe else need.calls):
        method, _, path = call.partition(" ")
        if method == "GET" and "{" not in PROBE_PARTS.sub("", path):
            return path
    return ""


def probes(kind: str, section: Mapping, by: str = "") -> dict[str, str]:
    """{permission: the path a test reads to see it} for each permission the connection needs here (`permissions`),
    from the first Permission of that name with a read (a write is proven only by the write)."""
    out: dict[str, str] = {}
    for name in permissions(kind, section, by):
        out[name] = next((probe(n) for n in of(kind) if isinstance(n, Permission) and n.name == name and probe(n)), "")
    return out


def tried(get, kind: str, section: Mapping, branches: Mapping[str, str], by: str = "token") -> dict[str, tuple]:
    """Each permission the connection needs here, read with `get` (a client's: path, params -> its answer) in each
    repository of `branches` ({repo: its default branch}): {permission: (state, why)}, state `ok`, `missing` (GitHub
    refused it: 401, 403 or 404), `unread` (no answer, a rate limit, another status, or no read shows it), `why` the
    first refusal, as `owner/name (HTTP 403)`, "" when no read shows it."""
    import urllib.parse
    from mandately.adapters.http import HttpError, TransportError
    out = {k: ("ok", "") for k in permissions(kind, section, by)}
    for name, path in probes(kind, section, by).items():
        if not path:
            out[name] = ("unread", "")
            continue
        for repo, branch in branches.items():
            ref = urllib.parse.quote(branch, safe="")
            try:
                get(path.replace("{repo}", repo).replace("{branch}", ref).replace("{sha}", ref), {"per_page": 1})
            except HttpError as e:
                state = "missing" if e.status in (401, 403, 404) and not e.limited else "unread"
                if out[name][0] == "ok" or (out[name][0], state) == ("unread", "missing"):
                    out[name] = (state, f"{repo} (HTTP {e.status})")
            except TransportError as e:
                if out[name][0] == "ok":
                    out[name] = ("unread", f"{repo} ({e})")
    return out


def refusal(kind: str, call: str) -> tuple[str, str] | None:
    """The permission (name, level) the connection declares for a call GitHub refused: `GET /repos/a/b/deployments`, or
    `graphql repository.deployments`; None for a call it names none for. Of several, the lowest level: a refused read
    lacks read."""
    found = []
    for n in of(kind):
        if isinstance(n, Permission) and n.name and any(_matches(c, call) for c in n.calls):
            found.append((n.name, n.level))
    return min(found, key=lambda p: LEVELS[p[1]]) if found else None


def _matches(declared: str, call: str) -> bool:
    """Whether `call` is one the declared call names: each part in braces one path segment, {repo} two."""
    pattern = re.sub(r"\\\{(\w+)\\\}", lambda m: "[^/]+/[^/]+" if m.group(1) == "repo" else "[^/]+",
                     re.escape(declared))
    return re.fullmatch(pattern, call) is not None


# --- what the stack carries (STK-3225) ---------------------------------------------------------------------------------
# The connections whose credentials `mand up` sets in the stack itself (the board's sign-in, the git connection's token
# or App): never carried from the tokens file, where another value would change whose identity the watch acts as.
ENV_PREFIX = "MANDATELY_"


def env_name(kind: str, name: str) -> str:
    """A variable of the connection `kind` as the stack's connections.env holds it: MANDATELY_<KIND>_<NAME>, so two
    connections that read one name (the cloud's AWS keys and the AWS bill's) each keep their own value."""
    return f"{ENV_PREFIX}{re.sub(r'[^A-Za-z0-9]', '_', kind).upper()}_{name}"


def carrying(kind: str, section: Mapping) -> list:
    """The Variables and Files of the connection `section` names (its `kind`) that apply to it, required or not, and
    are not the stack's own: what `mand up` carries for it."""
    return [n for n in of(kind) if isinstance(n, (Variable, File)) and not n.stack and n.when(section)]


def carried(available: Mapping[str, str], sections: list[tuple[str, Mapping]],
            held: Callable[[str], bool] = lambda name: True) -> tuple[dict[str, str], list[str]]:
    """What a service's env file holds of the connections `sections` names ((kind, its section), as the rules turn them
    on), and what they lack: {MANDATELY_<KIND>_<NAME>: value} for each Variable `available` (the tokens file) holds,
    under that name there, else its plain name or one it reads in its place; and the plain name of each required one it
    lacks. Only the names `held` says the service holds (its keys.yml rows, STK-3321). The variable a setting names is
    carried only when it starts with its connection's prefix (`variable`), so a rules change cannot carry another of
    the machine's variables."""
    out: dict[str, str] = {}
    lacking: list[str] = []
    for kind, section in sections:
        for n in carrying(kind, section):
            if not isinstance(n, Variable):
                continue
            for name in [v for v in variables(n, section) if held(v)]:
                value = next((available[k] for k in (env_name(kind, name), name, *n.also) if available.get(k)), "")
                if value:
                    out[env_name(kind, name)] = value
                elif n.required and name not in lacking:
                    lacking.append(name)
    return out, lacking


def variables(need: Variable, section: Mapping) -> list[str]:
    """Every variable `need` reads for this section: its own without its setting; with it, the name the setting gives,
    or each name of a mapping (hetzner_costs `tokens`: a project's), each only when it is the need's own or starts
    with the prefix the connection allows. A name outside it is none: the connection refuses it, and nothing is
    carried in its place."""
    if not need.setting or section.get(need.setting) is None:
        return [need.name]
    named = section[need.setting]
    given = [named] if isinstance(named, str) else list(named.values()) if isinstance(named, Mapping) else []
    return sorted({v for v in given if isinstance(v, str) and (v == need.name or (need.prefix and
                                                                                 v.startswith(need.prefix)))})


def files(sections: list[tuple[str, Mapping]]) -> list[File]:
    """The Files the connections `sections` names read, each once."""
    out: list[File] = []
    for kind, section in sections:
        out += [n for n in carrying(kind, section) if isinstance(n, File) and n not in out]
    return out


def named(sections: list[tuple[str, Mapping]]) -> dict[str, str]:
    """{each variable and file variable the connections `sections` names carry (`carrying`): the first connection that
    reads it}, for keys.yml's check that each has a row (evidence.rotation `check`, STK-3321)."""
    out: dict[str, str] = {}
    for kind, section in sections:
        for n in carrying(kind, section):
            for name in (variables(n, section) if isinstance(n, Variable) else [n.variable]):
                out.setdefault(name, f"the {kind} connection")
    return out


def declared_files() -> list[File]:
    """Every File any connection declares, whatever its section, and the stack's own (`STACK`): the variables of the
    stack's env files that name files or folders."""
    out: list[File] = []
    for kind in kinds():
        out += [n for n in of(kind) if isinstance(n, File) and n not in out]
    return out + [n for n in STACK if n not in out]


def own() -> set[str]:
    """The names that are the stack's own, not a connection's (`stack`): carried by their keys.yml rows under their
    plain names, whichever connection also reads one (a spend source's GITHUB_TOKEN is MANDATELY_<KIND>_GITHUB_TOKEN)."""
    out = {n.name if isinstance(n, Variable) else n.variable for k in kinds() for n in of(k)
           if isinstance(n, (Variable, File)) and n.stack}
    return out | {n.variable for n in STACK}


# The stack's own needs that no connection declares (STK-3321): the folders of the zones' clones the watch lands work
# from (runner/clones.py SETTING, core.lander `run_clones`) and the files of the seats' keys a lend moves agents with
# (core.seats SETTING, STK-3623), each carried by its keys.yml row.
STACK = (
    File("MANDATELY_ZONE_CLONES", "", required=False, stack=True, many=True, folder=True, what="the agents' clones in",
         without="the watch lands nothing from it",
         said="The watch lands what the Reviewer passes from the agents' clones in {paths}, which it reads only."),
    File("MANDATELY_SEAT_TOKENS", "", required=False, stack=True, many=True, what="the seat's key in",
         without="the watch lends no seat with it"),
)


def kinds() -> list[str]:
    """Every connection that declares what it needs, by its kind."""
    from mandately import adapters
    return sorted(m for _, m, _ in pkgutil.iter_modules(adapters.__path__) if m != "needs" and of(m))


def names(kind: str, available) -> list[str]:
    """The variables of the connection `kind` that `available` (names) may hold: each Variable's name and `also`, and,
    for a variable a setting names, each name there that starts with the connection's own prefix."""
    out: set[str] = set()
    for n in of(kind):
        if isinstance(n, Variable):
            out |= {n.name, *n.also}
            if n.prefix:
                out |= {k for k in available if k.startswith(n.prefix)}
    return sorted(out)


def kind_env(kind: str, environ: Mapping[str, str]) -> dict[str, str]:
    """The environment the connection `kind` reads: `environ`, with each of its declared variables held as
    MANDATELY_<KIND>_<NAME> there put under its plain name. In the stack each connection so reads its own values and none
    clashes with the stack's own: the page's GRAFANA_URL is the stack's Grafana, the alerts connection's is yours."""
    head = env_name(kind, "")
    held = [k[len(head):] for k in environ if k.startswith(head)]
    own = {n: environ[env_name(kind, n)] for n in names(kind, held) if environ.get(env_name(kind, n))}
    return {**environ, **own} if own else dict(environ)

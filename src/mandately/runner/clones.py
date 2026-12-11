# SPDX-License-Identifier: BUSL-1.1
"""The zones' clones: where agents that a board's own daemon starts leave their commits, read by the Lander
(STK-3042 B23, core.lander `run_clones`).

A team whose board starts the agents' runs itself (a self-hosted Multica's daemon, one container per zone) runs no
Mandately runner, so no run hands work in through the outbox (runner.outbox). Each agent commits on its own branch,
`agent/<agent>/<issue>` (or the branch a board's runtime gives one run, `agent/<agent>/<issue>-<12 hex>`), in its
zone's clone of the repository, and never pushes. Those clones sit on the runner's
machine in folders of clones, one per repository and named for it (`api` for `wexby/api`): MANDATELY_ZONE_CLONES names
the folders, `:`-separated, each by its full path (a team's workers: `~/agents/data/repos`).

The Lander reads them as data. It runs no git command in a clone, whose config, hooks and helpers are the agent's to
write: it asks git for the clone's branches (`ls-remote`) and fetches the issue's branches (`fetch`) from its own bare
repository, one per repository under the state folder (`git/lands/<owner>-<name>.git`, which the backup leaves out),
so the clone only answers git's own reading of a repository (`upload-pack`, which runs none of them). The push then goes
from that repository, never the clone (core.lander, the git connection's `land`).

The clones belong to the agents' user, not the watch's, and git refuses another user's repository unless it is named in
`safe.directory`. git's local transport drops `-c` settings before it starts `upload-pack` in the clone, so the Lander's
git reads a config file of its own (`GIT_CONFIG_GLOBAL`, `git/lands/gitconfig`) that names the one clone it reads and its
own repository, and nothing else: never the user's own global config, which may name more.

A commit lands only from the issue's own branches: `agent/<agent>/<issue>` and `agent/<agent>/<issue>-<12 hex>`
(`_issue_of`), the issue's key in any case, and only when it is on one of them and not on the default branch already
(the clone's `origin/HEAD`), since a branch holds main's history too. A commit is on the default branch when it is in
its history, or when main reached its tree another way (`landed`): a board runtime's commit that replays main onto a
branch whose change merged carries nothing (STK-5012, K39).
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator

from mandately.adapters import gitwork

SETTING = "MANDATELY_ZONE_CLONES"
PREFIX = "refs/heads/agent/"
BASE = "refs/remotes/origin/HEAD"   # the default branch, as the clone last fetched it
OWN = "refs/clones"                 # where the Lander's repository keeps what it fetched, per clone
RUNTIME = "chore(agent):"           # a board runtime's own commits on an agent's branch open so (`Clones.strays`)
DEPTH = 300                         # how many of main's newest commits `landed` compares trees with (the control plane's)


def folders(setting: str | None) -> list[Path]:
    """The folders of clones MANDATELY_ZONE_CLONES names: `:`-separated full paths. Raises ValueError for a path that
    is not one."""
    out = []
    for part in (setting or "").split(":"):
        part = part.strip()
        if not part:
            continue
        if not part.startswith("/"):
            raise ValueError(f"{SETTING} names folders by their full path, `:`-separated, not {part!r}")
        out.append(Path(part))
    return out


@dataclass
class Found:
    """Where a reviewed commit is: its repository and the Lander's own copy (`source`) with the agent's branch
    (`branch`), or why it is not on any (`branches`: the issue's branches read; `on_main`: it is on main already)."""
    repo: str | None = None
    source: Path | None = None
    branch: str | None = None
    branches: list[str] = field(default_factory=list)
    on_main: bool = False
    author: str | None = None       # the commit's author address: a person's is their work, never landed (core.lander)
    base: str | None = None         # the clone's default branch, as fetched into `source` (`strays` compares with it)


class Clones:
    """The zones' clones under `folders`, read into the Lander's own repositories under `into`."""

    def __init__(self, folders: list[Path], into: Path) -> None:
        self.folders = [Path(f) for f in folders]
        self.into = Path(into)

    def __bool__(self) -> bool:
        return bool(self.folders)

    def find(self, issue: str, sha: str, repos: list[str]) -> Found:
        """Is commit `sha` on one of `issue`'s agent branches in a clone of one of `repos`? Its branches are fetched
        into the Lander's own repository first. Raises RuntimeError when git cannot read a clone that has them."""
        found = Found()
        for repo, clone, own, cfg, ns in self._clones(repos):
            refs = {ref: head for head, ref in _listed(own, clone, cfg)}
            mine = sorted(r for r in refs if _issue_of(r) == issue.upper())
            if not mine:
                continue
            found.branches += [r.removeprefix("refs/heads/") for r in mine]
            specs = [f"+{r}:{ns}/{r.removeprefix('refs/')}" for r in mine]
            specs += [f"+{BASE}:{ns}/base"] if BASE in refs else []
            _fetch(own, clone, specs, cfg)
            if not _has(own, sha, cfg):
                continue                                # not in this clone
            if BASE in refs and landed(own, sha, f"{ns}/base", cfg):
                found.on_main = True
                return found
            for r in mine:
                if _ancestor(own, sha, f"{ns}/{r.removeprefix('refs/')}", cfg):
                    found.repo, found.source, found.branch = repo, own, r.removeprefix("refs/heads/")
                    found.base = f"{ns}/base" if BASE in refs else None
                    found.author = _git(own, "log", "-1", "--format=%ae", sha, config=cfg).stdout.strip() or None
                    return found
        return found

    def heads(self, issue: str, repos: list[str], agent: str) -> dict[str, dict[str, str]]:
        """The heads of `issue`'s branches of the agent named `agent` on the board (`agent/<agent>/<issue>`, its name as
        a branch writes it: `branch_name`) in a clone of each of `repos`, by repository and branch, as the clones' refs
        name them now (`_listed`). What a worker's run ended with (core.reactions `run.committed`); another agent's
        branch of the issue is that agent's work, never the worker's. A branch at the default branch's tip (the clone's
        `origin/HEAD`) holds no commit of its own, as a board runtime's branch for a run that committed nothing: it is
        left out, and so is one whose head main has already (`landed`: a runtime commit with main's tree, STK-5012 K39),
        for which the branch and the default branch are fetched into the Lander's own repository when it lacks either.
        Raises RuntimeError when git cannot read a clone."""
        out: dict[str, dict[str, str]] = {}
        mine = branch_name(agent)
        for repo, clone, own, cfg, ns in self._clones(repos):
            listed = _listed(own, clone, cfg)
            base = next((head for head, ref in listed if ref == BASE), None)
            theirs = [(head, ref) for head, ref in listed
                      if _issue_of(ref) == issue.upper() and _agent_of(ref) == mine and head != base]
            if base and theirs and not all(_has(own, h, cfg) for h in (base, *(h for h, _ in theirs))):
                _fetch(own, clone, [f"+{BASE}:{ns}/base", *(f"+{r}:{ns}/{r.removeprefix('refs/')}"
                                                            for _, r in theirs)], cfg)
            for head, ref in theirs:
                if not (base and landed(own, head, base, cfg)):
                    out.setdefault(repo, {})[ref.removeprefix("refs/heads/")] = head
        return out

    def strays(self, found: Found, sha: str, covers: Callable[[str], bool] | None) -> list[str]:
        """The files to set to main's version (core.lander SET_TO_MAIN) on the branch `found` holds `sha` on (`find`):
        each file a board runtime's own commit in `<base>..<sha>` changed (its subject opens with RUNTIME: Multica's
        baseline and its carry of what a run left uncommitted, the control plane's tools/runtime_commits.py:4-25, matched
        as a prefix) whose content at `sha` differs from the base's, that no other commit of the range changes (the
        builder's own), and that `covers` (the issue's consent, core.consent `covers`; None without a `scope:` line)
        does not. A file whose content is main's at one of its newest DEPTH commits is an echo of main (`echoes_main`):
        the runtime copied main's file, so it is never named. A runtime commit carried another session's files into two
        workers' branches on 2026-11-17 (STK-3548), and the control plane only asked the worker to name them in its
        report (agents/_base.md:39). [] without the base, and nothing is fetched: `find` fetched the branch and the
        base.

        Why the builder's own files are left out with a scope too: a runtime commit that carried a file the builder
        had also changed named it, and the builder was told to set its own edit back to main (STK-4531, 4614, 4620,
        4532, 4603, STK-2862 twice, 4621; recovering the lost lines cost STK-4664, STK-4717 and STK-4765). Before, the
        range's other commits counted only without a scope. New: the control plane had no stray check. Why an older
        main counts: main changed a copied file again before the check read it, and the copy was named (STK-4862)."""
        named = sorted(p for p in self._runtime_only(found, sha) if not (covers is not None and covers(p)))
        echo = echoes_main(found.source, sha, found.base, named, self.into / "gitconfig") if named else set()
        return [p for p in named if p not in echo]

    def main_echoes(self, found: Found, sha: str) -> list[str]:
        """The files a board runtime's own commits in `<base>..<sha>` changed and no other commit there did, on the
        branch `found` holds `sha` on (`find`), whose content at `sha` differs from the base's and is main's at one of its
        newest DEPTH commits (`echoes_main`): copies of main the runtime made, which the merge takes nothing new from. A
        file the builder's own commits changed, a revert to an older main included, is the change's. core.lander keeps
        them on the change it lands, and the look's fingerprint leaves them out (core.engine `change_of`). [] without the
        base; nothing is fetched."""
        paths = sorted(self._runtime_only(found, sha))
        return sorted(echoes_main(found.source, sha, found.base, paths, self.into / "gitconfig")) if paths else []

    def without_echoes(self, found: Found, sha: str, echoes: list[str]) -> tuple[str, list[str]]:
        """(the head, the commits taken out) of the branch `found` holds `sha` on (`find`) without its commits in
        `<base>..<sha>` that change only `echoes` (`main_echoes`), made in the Lander's own repository
        (adapters.gitwork `drop`): (`sha`, []) when there are none, or without the base. Nothing is fetched."""
        if found.source is None or found.base is None or not echoes:
            return sha, []
        cfg, src = self.into / "gitconfig", found.source      # as `find` wrote it: it names `src`
        return gitwork.drop(lambda *a, input=None, env=None: _git(src, *a, check=False, config=cfg, input=input,
                                                                  env=env), sha, found.base, echoes)

    def echoes(self, found: Found, sha: str, earlier: list[str]) -> str | None:
        """The first of `earlier` (commits a review saw, in the order to try) that makes the same change as `sha` on
        the branch `found` holds it on (`find`), once echoes of main are left out: each commit's own files are those it
        changed against where it parted from the base whose content differs from the base's, with their content, as
        core.minter `net` reads a pull request's. When they differ, and every commit from the earlier one to `sha` is a
        board runtime's own (RUNTIME), a file only one of the two changes must be an echo there (its content main's at
        one of its newest DEPTH commits, `echoes_main`), and a file both change must have the same content, or `sha`'s
        must be what a clean three-way merge of the earlier commit and the base makes of it. So `sha` only
        adds main to it: a board runtime's commit of main's files, which asks for no new review (STK-4049: one such
        commit on STK-4028 woke the Conductor, whose pass moved the change and dropped its box check). A file the
        commit's own change had edited and the runtime set back to main's is no echo: the change lost it, and the two
        differ. None without the base, or when none of `earlier` is in the branch's history; nothing is fetched.

        Why the older main and the merge: a run's head an older review saw wanted a new one when its runtime copy was of
        main a few commits back (STK-3800), or a copy of a file the change had also edited, with main's lines merged in
        (STK-4049, STK-4268). The control plane read an echo as main's content at any of its last 300 commits
        (tools/runtime_commits.py:37-61 `main_echo`, tools/land.py:150-159 `echoes_main`); its re-approvals were of a
        land head (policy/lifecycle.yml:165, :178), never of a run's head, so the merge is new."""
        if found.source is None or found.base is None:
            return None
        cfg, src, base = self.into / "gitconfig", found.source, found.base   # as `find` wrote it: it names `src`

        def own(c: str) -> dict[str, str]:   # {path: its blob at `c`, zeros when removed}: changed since it parted
            raw = _git(src, "diff", "--no-renames", "--raw", "--no-abbrev", "-z", base, c, config=cfg).stdout
            parted = set(_git(src, "diff", "--no-renames", "--name-only", "-z", f"{base}...{c}",
                              config=cfg).stdout.split("\0"))
            p = raw.split("\0")                # pairs of ":<modes> <blobs> <status>" and the path
            return {p[i + 1]: p[i].split()[3] for i in range(0, len(p) - 1, 2) if p[i + 1] in parted}

        mine = own(sha)

        def same(e: str) -> bool:
            theirs = own(e)
            if theirs == mine:
                return True
            subjects = _git(src, "log", "--format=%s", f"{e}..{sha}", config=cfg).stdout.splitlines()
            if not all(t.startswith(RUNTIME) for t in subjects):
                return False                    # the builder's own commit since: its change, read as such
            only = {p for p in mine.keys() ^ theirs.keys()}
            both = {p for p in mine.keys() & theirs.keys() if mine[p] != theirs[p]}
            if only - echoes_main(src, sha, base, sorted(only & mine.keys()), cfg) - \
                    echoes_main(src, e, base, sorted(only & theirs.keys()), cfg):
                return False
            return not both or all(merged(src, e, base, cfg).get(p) == mine[p] for p in both)
        # an earlier commit outside the branch's history is never named
        return next((e for e in earlier if e != sha and not _git(src, "merge-base", "--is-ancestor", e, sha,
                                                                  check=False, config=cfg).returncode and same(e)),
                    None)

    def behind(self, found: Found, sha: str, heads: list[str]) -> str | None:
        """The first of `heads` (commits of the issue's open change) that descends from `sha`, on the branch `found`
        holds `sha` on (`find`): a run's branch left behind a head the change moved to (core.reactions `_behind`, K19).
        A head the Lander's repository lacks (an update the forge made) is passed by. None without `found`'s copy;
        nothing is fetched."""
        cfg = self.into / "gitconfig"         # as `find` wrote it: it names `found.source`
        return next((h for h in self._held(found, sha, heads) if _ancestor(found.source, sha, h, cfg)), None)

    def carried_past(self, found: Found, sha: str, heads: list[str]) -> str | None:
        """The first of `heads` (commits of the issue's open change) that `sha` descends from by a board runtime's own
        commits alone (RUNTIME), on the branch `found` holds `sha` on (`find`): a branch a runtime commit moved past the
        change's head, whose change is still that head's (core.reactions `_stray_heads`, K35). A commit of the
        builder's own since (its fix after a `changes` round, its merge of main after a conflict) makes `sha` the
        builder's new head, and None. A head the Lander's repository lacks is passed by. None without `found`'s copy;
        nothing is fetched."""
        cfg = self.into / "gitconfig"         # as `find` wrote it: it names `found.source`
        return next((h for h in self._held(found, sha, heads) if _ancestor(found.source, h, sha, cfg)
                     and all(t.startswith(RUNTIME) for t in _git(found.source, "log", "--format=%s", f"{h}..{sha}",
                                                                 config=cfg).stdout.splitlines())), None)

    def _clones(self, repos: list[str]) -> Iterator[tuple[str, Path, Path, Path, str]]:
        """(repo, the clone, the Lander's own repository for it, the git config that trusts both, the clone's own refs'
        namespace there) for each clone of `repos` under `folders`, in turn: `find`'s and `heads`' walk."""
        for folder in self.folders:
            for repo in repos:
                clone = folder / repo.rsplit("/", 1)[-1]
                if not ((clone / ".git").exists() or (clone / "HEAD").is_file()):
                    continue
                own = self._own(repo)
                yield (repo, clone, own, self._trust(own, clone, clone / ".git"),
                       f"{OWN}/{hashlib.sha1(str(clone).encode()).hexdigest()[:12]}")

    def _held(self, found: Found, sha: str, heads: list[str]) -> Iterator[str]:
        """Each of `heads` but `sha` that the Lander's repository holds, on the branch `found` holds `sha` on (`find`),
        in turn: none without `found`'s copy (`behind`, `carried_past`)."""
        cfg = self.into / "gitconfig"
        return (h for h in heads if found.source is not None and h != sha and _has(found.source, h, cfg))

    def _runtime_only(self, found: Found, sha: str) -> set[str]:
        """The files a board runtime's own commits in `<base>..<sha>` changed and no other commit there did, whose
        content at `sha` differs from the base's, on the branch `found` holds `sha` on (`find`): none without the base
        (`strays`, `main_echoes`)."""
        if found.source is None or found.base is None:
            return set()
        cfg = self.into / "gitconfig"         # as `find` wrote it: it names `found.source`
        runtime, other = _carried(found.source, f"{found.base}..{sha}", cfg)
        if not runtime - other:
            return set()
        return (runtime - other) & set(_git(found.source, "diff", "--no-renames", "--name-only", found.base, sha,
                                            config=cfg).stdout.splitlines())

    def _own(self, repo: str) -> Path:
        """The Lander's own bare repository for `repo`, made on first use: no hooks, nothing of an agent's."""
        d = self.into / (repo.replace("/", "-") + ".git")
        if not (d / "HEAD").is_file():
            d.mkdir(parents=True, exist_ok=True)
            _git(d, "init", "--quiet", "--bare", ".")
        return d

    def _trust(self, *repos: Path) -> Path:
        """The Lander's own git config, naming `repos` in `safe.directory` and nothing else: what its git trusts for
        this read (GIT_CONFIG_GLOBAL)."""
        f = self.into / "gitconfig"
        quoted = (str(r).replace("\\", "\\\\").replace('"', '\\"') for r in repos)
        f.write_text("[safe]\n" + "".join(f'\tdirectory = "{q}"\n' for q in quoted))
        return f


SUFFIX = re.compile(r"^(?P<issue>.*-\d+)-[0-9a-f]{12}$", re.I)    # a board runtime's branch of its own for one run


def _issue_of(ref: str) -> str | None:
    """The issue an agent's branch is for, in upper case: `agent/<agent>/<issue>`, or `agent/<agent>/<issue>-<12 hex>`,
    the form a board's runtime gives a run its own branch in (Multica: the end of the run's id; STK-3381: a commit
    passed on `agent/lander/stk-3195-df39cee78676` was refused as on none of the issue's branches). None for any other
    branch: more parts, or a suffix that is not 12 hex digits after an issue's number."""
    parts = ref.removeprefix(PREFIX).split("/") if ref.startswith(PREFIX) else []
    if len(parts) != 2 or not all(parts):
        return None
    m = SUFFIX.match(parts[1])
    return (m["issue"] if m else parts[1]).upper()


def _agent_of(ref: str) -> str:
    """The `<agent>` of an agent's branch `agent/<agent>/<issue>` (`_issue_of` reads its shape)."""
    return ref.removeprefix(PREFIX).split("/", 1)[0]


def branch_name(agent: str) -> str:
    """An agent's name on the board as its branch writes it, the `<agent>` of `agent/<agent>/<issue>`: lower case, each
    run of other characters one hyphen (Builder: builder). Multica's daemon names the branches so (adapters.multica
    `_slug`, which reads a run's issue from them)."""
    return re.sub(r"[^a-z0-9]+", "-", str(agent or "").lower()).strip("-")


def _env() -> dict[str, str]:
    """git's environment for the Lander's reads: no token, no prompt, no lazy fetch from a promisor remote a clone
    names, and none of the caller's GIT_* settings."""
    keep = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR")}
    return {**keep, "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_CONFIG_NOSYSTEM": "1"}


def _git(where: Path, *args: str, check: bool = True, config: Path | None = None, input: str | None = None,
         env: dict | None = None) -> subprocess.CompletedProcess:
    """git in the Lander's own repository `where`, hooks off, with the Lander's own git config (`config`, from
    `Clones._trust`; none at all without it), `input` on its stdin and `env` added to its environment."""
    env = {**_env(), "GIT_CONFIG_GLOBAL": str(config) if config else os.devnull, **(env or {})}
    r = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "protocol.file.allow=always",
                        "-c", "core.quotePath=false", "-C", str(where), *args], capture_output=True, text=True,
                       timeout=900, env=env, input=input)
    if check and r.returncode:
        said = (r.stderr or r.stdout).strip().splitlines()
        raise RuntimeError(f"git {args[0]} failed: {said[-1] if said else f'exit {r.returncode}'}")
    return r


def _listed(own: Path, clone: Path, config: Path) -> list[tuple[str, str]]:
    """The clone's agent branches and its default branch, as (commit, ref) pairs: git asked from the Lander's own
    repository, never from the clone or the folder around it (which may sit in another repository)."""
    out = _git(own, "ls-remote", str(clone), f"{PREFIX}*", BASE, config=config).stdout
    return [tuple(line.split("\t", 1)) for line in out.splitlines() if "\t" in line]   # type: ignore[misc]


def _fetch(own: Path, clone: Path, specs: list[str], config: Path) -> None:
    _git(own, "fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules", str(clone),
         *specs, config=config)


def _has(own: Path, sha: str, config: Path) -> bool:
    """Does the repository `own` hold the commit `sha`?"""
    return not _git(own, "cat-file", "-e", f"{sha}^{{commit}}", check=False, config=config).returncode


def _ancestor(own: Path, sha: str, ref: str, config: Path) -> bool:
    return _git(own, "merge-base", "--is-ancestor", sha, ref, check=False, config=config).returncode == 0


def landed(own: Path, sha: str, main: str, config: Path, depth: int = DEPTH) -> bool:
    """Is commit `sha` on `main` (a ref or a commit of the Lander's own repository `own`) already: in its history; or
    its tree is the tree of one of main's newest `depth` commits that is not in `sha`'s own history (main reached the
    same state another way: a squash merge, or a board runtime's commit that replays main onto a branch whose change
    merged); or its tree is the tree of its merge base with main (no net change from the main it holds). A commit that
    returns to an older tree of main it descends from differs from its merge base, and is work. Ported from the control
    plane's tools/runtime_commits.py:64-93 `landed_cut` (depth 300) and gate/gatekeeper.py:977-990 `landed_on_main`
    (STK-885, STK-1208, STK-1675). False when either commit is not in `own`."""
    if _ancestor(own, sha, main, config):
        return True
    tree = _git(own, "rev-parse", "--verify", "--quiet", f"{sha}^{{tree}}", check=False, config=config).stdout.strip()
    if not tree:
        return False
    log = _git(own, "log", f"--max-count={depth}", "--format=%T %H", main, check=False, config=config).stdout
    if any(t == tree and not _ancestor(own, m, sha, config) for t, _, m in (ln.partition(" ") for ln in log.splitlines())):
        return True
    base = _git(own, "merge-base", sha, main, check=False, config=config).stdout.strip()
    return bool(base) and _git(own, "rev-parse", f"{base}^{{tree}}", check=False, config=config).stdout.strip() == tree


ZERO = "0" * 40                     # git's name for no blob: a path a commit does not have


def _carried(own: Path, span: str, config: Path) -> tuple[set[str], set[str]]:
    """(the files a board runtime's own commits in `span` changed, the files its other commits changed): a commit is
    the runtime's when its subject opens with RUNTIME, and a merge counts what it changed against its first parent."""
    log = _git(own, "log", "--no-renames", "--name-only", "--diff-merges=first-parent", "--format=%x01%s", span,
               config=config).stdout
    runtime: set[str] = set()
    other: set[str] = set()
    for one in log.split("\x01")[1:]:
        subject, _, names = one.partition("\n")
        (runtime if subject.startswith(RUNTIME) else other).update(n for n in names.splitlines() if n)
    return runtime, other


def _blobs(own: Path, commit: str, paths: list[str], config: Path) -> dict[str, str]:
    """{path: its blob at `commit`, ZERO where it has none} for each of `paths`."""
    out = dict.fromkeys(paths, ZERO)
    raw = _git(own, "ls-tree", "-r", "-z", "--full-tree", commit, "--", *paths, config=config).stdout
    for entry in raw.split("\0"):
        meta, _, path = entry.partition("\t")
        if path in out and meta:
            out[path] = meta.split()[2]
    return out


def echoes_main(own: Path, sha: str, main: str, paths: list[str], config: Path, depth: int = DEPTH) -> set[str]:
    """The `paths` whose content at `sha` is main's at one of main's newest `depth` first-parent commits, a removal
    included (main had no such file then): an echo of main, a copy a board runtime's commit made of main's file at the
    turn it read, though main may have changed it since. Read from the blobs at the oldest of those commits and every
    blob main's later commits wrote to them. Ported from the control plane's tools/runtime_commits.py:37-61 `main_echo`
    (depth 300), which matched a whole commit's patch against a span of main's own; read here a file at a time, as
    tools/land.py:150-159 `echoes_main` read a file against main's tip. Empty when `main` is not in `own`."""
    if not paths:
        return set()
    chain = _git(own, "rev-list", "--first-parent", f"--max-count={depth}", main, check=False,
                 config=config).stdout.split()
    if not chain:
        return set()
    seen = {p: {b} for p, b in _blobs(own, chain[-1], paths, config).items()}
    raw = _git(own, "log", "--first-parent", "--diff-merges=first-parent", "--raw", "--no-abbrev", "--no-renames",
               "-z", "--format=", f"{chain[-1]}..{main}", "--", *paths, config=config).stdout.split("\0")
    for i, token in enumerate(raw[:-1]):
        meta = token.lstrip("\n")
        if meta.startswith(":") and raw[i + 1] in seen:
            seen[raw[i + 1]].add(meta.split()[3])
    mine = _blobs(own, sha, paths, config)
    return {p for p in paths if mine[p] in seen[p]}


def merged(own: Path, ours: str, theirs: str, config: Path) -> dict[str, str]:
    """{path: its blob} in the tree a three-way merge of commits `ours` and `theirs` makes, without the paths that
    conflict there: git's own merge (`merge-tree --write-tree`), which writes no ref and touches no work tree. {} when
    git cannot merge them."""
    r = _git(own, "merge-tree", "--write-tree", "--name-only", "-z", ours, theirs, check=False, config=config)
    if r.returncode not in (0, 1):
        return {}
    tree, _, rest = r.stdout.partition("\0")
    conflicted = set(rest.split("\0\0", 1)[0].split("\0")) if r.returncode == 1 else set()
    raw = _git(own, "ls-tree", "-r", "-z", "--full-tree", tree, config=config).stdout
    out = {}
    for entry in raw.split("\0"):
        meta, _, path = entry.partition("\t")
        if meta and path not in conflicted:
            out[path] = meta.split()[2]
    return out

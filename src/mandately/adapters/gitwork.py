# SPDX-License-Identifier: Apache-2.0
"""Two rewrites of a change over a board runtime's copies of main's files (K36, STK-5115), shared by the Lander's land
(runner.clones `Clones.without_echoes`) and the git connection's update (github.py `update_echoes`).

An echo is a file a board runtime's own commit copied from main (runner.clones `main_echoes`): its content is main's at
one of main's recent commits, and no commit of the builder's changed it, so the change takes nothing from it. A copy of
an older main conflicts with main once main changed that file again, and a copy that merges cleanly can still put back
lines main took out since.
- `drop`: the first-parent commits of a range that change echoes only, taken out. Each later commit is made again on
  the one before it, its tree with those files as they were before the first commit taken out, or, from a merge of
  main on, as a three-way merge of that and the merged commit makes them, and its author, committer, dates and message
  kept, so the same range always makes the same commits. Each file taken out must end as the new head's merge-base
  with the base holds it, or nothing is taken out: a copy dropped before a merge of a newer main would otherwise put
  back main's older lines, which then merge cleanly (STK-5115's review). Ported from the control plane's
  tools/land.py:262-266, whose pick skipped each commit `echoes_main` (:150-159, tools/runtime_commits.py:37-61
  `main_echo`) read as one; it had no merges in a worker's range to carry a file through, so that part is new.
- `merge`: the base's tip merged into a head, each echo at the tip's version, unless a file that is no echo conflicts.
  New: the control plane's restack was a rebase, and a conflict went to its Integrator (tools/land.py:442-494).

Each runs git's plumbing alone, in a repository that needs no work tree: `merge-tree --write-tree` (git 2.38),
`read-tree`, `update-index` and `write-tree` on an index file of its own, and `commit-tree`. Neither writes a ref.
`git` runs one git command in that repository: git(*args, input=None, env=None) -> a CompletedProcess with text, never
raising on its exit code; `env` is added to its environment.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from typing import Callable, Sequence

Git = Callable[..., "subprocess.CompletedProcess[str]"]
ZERO = "0" * 40                     # git's name for no blob: a path a commit does not have


def _out(git: Git, *args: str, **kw) -> str:
    r = git(*args, **kw)
    if r.returncode:
        said = (r.stderr or r.stdout).strip().splitlines()
        raise RuntimeError(f"git {args[0]} failed: {said[-1] if said else f'exit {r.returncode}'}")
    return r.stdout


def drop(git: Git, sha: str, base: str, echoes: Sequence[str]) -> tuple[str, list[str]]:
    """(the new head, the commits taken out, oldest first) of the first-parent commits of `base..sha` without each one
    that changes nothing but `echoes`: (`sha`, []) when there is none. A commit stays when a file it changes is also
    changed by a commit that stays (a merge of main counted against its first parent), since its version would then be
    another commit's to keep. Nothing is taken out when a merge in the range cannot carry a file taken out cleanly, or
    a file taken out would not end as the new head's merge-base with `base` holds it."""
    lines = _out(git, "rev-list", "--reverse", "--first-parent", "--parents", f"{base}..{sha}").splitlines()
    chain = [(c, ps) for c, *ps in (ln.split() for ln in lines)]
    files = {c: set(filter(None, _out(git, "diff-tree", "-r", "--name-only", "--no-renames", "-z",
                                      *([ps[0], c] if ps else ["--root", c])).split("\0"))) for c, ps in chain}
    echo = set(echoes)
    out = [c for c, ps in chain if len(ps) < 2 and files[c] and files[c] <= echo]
    while out:
        kept = set().union(*(files[c] for c, _ in chain if c not in out))
        still = [c for c in out if not files[c] & kept]
        if still == out:
            break
        out = still
    if not out:
        return sha, []
    gone = sorted(set().union(*(files[c] for c in out)))
    first = next(i for i, (c, _) in enumerate(chain) if c == out[0])
    head = chain[first][1][0] if chain[first][1] else ""
    if not head:
        return sha, []                              # a root commit to take out: nothing to make the rest on
    want = _blobs(git, head, gone)                  # each file taken out, as the range would hold it without them
    for c, ps in chain[first:]:
        if c in out:
            continue
        for other in ps[1:]:                        # a merge brings the merged commit's version of them
            mb = git("merge-base", head, other).stdout.strip()
            want = _three(want, _blobs(git, mb, gone), _blobs(git, other, gone)) if mb else None
            if want is None:
                return sha, []
        head = _again(git, c, _tree_with(git, c, gone, want), [head, *ps[1:]])
    mb = git("merge-base", head, base).stdout.strip()
    return (head, out) if mb and _blobs(git, mb, gone) == want else (sha, [])


def merge(git: Git, head: str, tip: str, echoes: Sequence[str], who: dict[str, str]) -> tuple[str | None, list[str]]:
    """(the merge commit, []) of the base's tip `tip` into `head`, each of `echoes` as `tip` holds it, written by `who`
    (git's GIT_AUTHOR_* and GIT_COMMITTER_* settings); (None, the files that conflict and are no echo) when there are
    any."""
    r = git("merge-tree", "--write-tree", "--name-only", "-z", "--no-messages", head, tip)
    if r.returncode not in (0, 1):
        raise RuntimeError(f"git merge-tree failed: {(r.stderr or r.stdout).strip()[-200:] or f'exit {r.returncode}'}")
    tree, _, rest = r.stdout.partition("\0")
    others = sorted({p for p in rest.split("\0") if p} - set(echoes)) if r.returncode else []
    if others:
        return None, others
    tree = with_files(git, tree, sorted(echoes), tip) if echoes else tree
    msg = f"Merge {tip[:12]} into {head[:12]}, each copy of main's files at main's version\n"
    return _out(git, "commit-tree", "--no-gpg-sign", tree, "-p", head, "-p", tip, input=msg, env=who).strip(), []


def with_files(git: Git, tree: str, paths: Sequence[str], at: str) -> str:
    """The tree of `tree` (a tree or a commit) with each of `paths` as commit `at` holds it, and without those `at`
    does not have."""
    return _tree_with(git, tree, paths, _blobs(git, at, paths))


def _blobs(git: Git, at: str, paths: Sequence[str]) -> dict[str, tuple[str, str]]:
    """{path: (its mode, its blob)} of each of `paths` commit `at` has."""
    listed = _out(git, "ls-tree", "-r", "-z", "--full-tree", at, "--", *paths, env={"GIT_LITERAL_PATHSPECS": "1"})
    return {p: (meta.split()[0], meta.split()[2]) for meta, _, p in (e.partition("\t") for e in listed.split("\0")) if p}


def _three(ours: dict, base: dict, theirs: dict) -> dict | None:
    """What a three-way merge makes of each path's (mode, blob) in `ours` and `theirs` from `base`, a path absent from
    one being removed there: None when a path changed on both sides to different versions."""
    out = {}
    for p in set(ours) | set(base) | set(theirs):
        o, b, t = ours.get(p), base.get(p), theirs.get(p)
        if o != b and t != b and o != t:
            return None
        got = t if o == b else o
        if got is not None:
            out[p] = got
    return out


def _tree_with(git: Git, tree: str, paths: Sequence[str], blobs: dict[str, tuple[str, str]]) -> str:
    """The tree of `tree` (a tree or a commit) with each of `paths` as `blobs` holds it (`_blobs`), and without those
    it does not have."""
    rows = [f"{blobs[p][0]} {blobs[p][1]}\t{p}" if p in blobs else f"0 {ZERO}\t{p}" for p in paths]
    with tempfile.TemporaryDirectory() as d:
        env = {"GIT_INDEX_FILE": os.path.join(d, "index")}
        _out(git, "read-tree", tree, env=env)
        _out(git, "update-index", "-z", "--index-info", input="".join(f"{r}\0" for r in rows), env=env)
        return _out(git, "write-tree", env=env).strip()


def _again(git: Git, commit: str, tree: str, parents: list[str]) -> str:
    """Commit `commit` made again with `tree` on `parents`: its author, committer, their dates and its message kept."""
    an, ae, ad, cn, ce, cd, msg = _out(git, "log", "-1", "--date=raw",
                                       "--format=%an%x00%ae%x00%ad%x00%cn%x00%ce%x00%cd%x00%B", commit).split("\0", 6)
    env = {"GIT_AUTHOR_NAME": an, "GIT_AUTHOR_EMAIL": ae, "GIT_AUTHOR_DATE": ad, "GIT_COMMITTER_NAME": cn,
           "GIT_COMMITTER_EMAIL": ce, "GIT_COMMITTER_DATE": cd}
    return _out(git, "commit-tree", "--no-gpg-sign", tree, *(a for p in parents for a in ("-p", p)), input=msg,
                env=env).strip()

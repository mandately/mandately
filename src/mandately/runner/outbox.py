# SPDX-License-Identifier: BUSL-1.1
"""The outbox: where an agent that may not push leaves its commits on the runner's machine, until the Lander pushes
the one the Reviewer passed (STK-3029, core.lander).

The runner gives each job a folder of its own, `<outbox>/jobs/<job id>`: in the agent's environment as
`MANDATELY_LAND`, and in the runner's command as the word `{land}`, so a container can mount it at the same path (`-v
{land}:{land}`). Before it ends, the agent writes its branch there as one git bundle, `work.bundle`:

    git bundle create "$MANDATELY_LAND/work.bundle" HEAD

Once the run has ended, the runner reads the bundle into its own bare repository, `<outbox>/outbox.git`, as
`refs/mandately/<issue>/<job id>`, and the run row records the commit (`head`) and its repository (`repo`). The runner
reads a bundle as data and runs no git command in the folder the agent wrote, so nothing the agent left there (a hook,
a config) runs on the runner's machine. A bundle that is a link, or that git does not read, is not taken, and the run
row says why (`bundle`). A bundle that leaves out the history it builds on (`git bundle create ... main..HEAD`) is not
taken either: the outbox holds only what agents handed in, so write the whole branch.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

BUNDLE = "work.bundle"
REFS = "refs/mandately"


class Outbox:
    """The outbox under `folder`: each job's folder and the runner's own bare repository."""

    def __init__(self, folder: str | Path) -> None:
        self.folder = Path(folder)
        self.repo = self.folder / "outbox.git"

    def hand_off(self, job: str) -> Path:
        """The job's own folder, made empty for its agent."""
        d = self.folder / "jobs" / job
        d.mkdir(parents=True, exist_ok=True)
        return d

    def take(self, issue: str, job: str) -> tuple[str | None, str | None]:
        """Read the bundle the job's agent left: (the commit it holds, None), (None, why it was not taken), or (None,
        None) when the agent left none."""
        bundle = self.folder / "jobs" / job / BUNDLE
        if bundle.is_symlink():
            return None, f"{BUNDLE} is a link, so the runner did not read it"
        if not bundle.is_file():
            return None, None
        self._init()
        try:
            heads = [ln.split() for ln in self._git("bundle", "list-heads", str(bundle)).splitlines() if ln.strip()]
            self._git("bundle", "verify", "--quiet", str(bundle))
        except RuntimeError as err:
            return None, f"{BUNDLE} does not read as a whole git bundle: {err}"
        heads = [h for h in heads if len(h) == 2]
        pick = next((h for h in heads if h[1] == "HEAD"), heads[0] if len(heads) == 1 else None)
        if pick is None:
            return None, f"{BUNDLE} holds {len(heads)} branches and no HEAD, so it names no one commit"
        ref = f"{REFS}/{issue}/{job}"
        try:
            self._git("fetch", "--quiet", "--no-tags", "--no-write-fetch-head", str(bundle), f"+{pick[1]}:{ref}")
            sha = self._git("rev-parse", "--verify", f"{ref}^{{commit}}").strip()
        except RuntimeError as err:
            return None, f"{BUNDLE} could not be read into the outbox: {err}"
        return sha, None

    def _init(self) -> None:
        if not (self.repo / "HEAD").is_file():
            self.repo.mkdir(parents=True, exist_ok=True)
            self._git("init", "--quiet", "--bare")

    def _git(self, *args: str) -> str:
        r = subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True, timeout=900,
                           env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        if r.returncode:
            said = (r.stderr or r.stdout).strip().splitlines()
            raise RuntimeError(said[-1] if said else f"exit {r.returncode}")
        return r.stdout

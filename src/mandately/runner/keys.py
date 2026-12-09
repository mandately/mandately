# SPDX-License-Identifier: BUSL-1.1
"""Keys on the runner's machine (STK-3009): where the runner reads the values of the keys it hands an agent.

A key's name is in the team's rules: a zone lists the keys it may hold (zones.yml `keys`), and a job names the ones it
needs. Its value never is. The runner reads it from its own machine: first from the job's zone's file, then from its
own environment. The files are one per zone, in the runner's keys folder:

    ~/.config/mandately/keys/worker.env      # $MANDATELY_KEYS_DIR, else ~/.config/mandately/keys
    STRIPE_TEST_KEY=sk_test_...              # KEY=value lines, as systemd's EnvironmentFile reads them

A zone's file reaches only the agents of that zone: a job in another zone, or in none, never reads it. A file other
users may read is never read, and every job of its zone is refused until it is made private (`chmod 600`).
"""
from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Mapping

DIR = Path("~/.config/mandately/keys")


class Open(Exception):
    """A zone's key file that other users on the machine may read."""

    def __init__(self, path: Path) -> None:
        super().__init__(f"{path} can be read by other users on this machine")
        self.path = path


def folder(environ: Mapping[str, str] | None = None) -> Path:
    """The runner's keys folder: $MANDATELY_KEYS_DIR, else ~/.config/mandately/keys."""
    environ = os.environ if environ is None else environ
    return Path(environ.get("MANDATELY_KEYS_DIR") or DIR).expanduser()


def path(directory: Path, zone: str) -> Path:
    return directory / f"{zone}.env"


def zone_file(directory: Path, zone: str | None) -> dict[str, str]:
    """The values in `zone`'s file; {} for no zone or no file. Raises Open when group or others may read it."""
    if not zone:
        return {}
    p = path(directory, zone)
    try:
        mode = p.stat().st_mode
    except OSError:
        return {}
    if not stat.S_ISREG(mode):
        return {}
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise Open(p)
    from mandately.cli.local import read_env_file      # the one KEY=value reader, as the tokens file is read
    return read_env_file(p)


def held(environ: Mapping[str, str], directory: Path, zone: str | None) -> dict[str, str]:
    """Every key the runner holds for a job in `zone`: its own environment, with the zone's file over it."""
    return {**environ, **zone_file(directory, zone)}

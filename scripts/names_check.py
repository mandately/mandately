#!/usr/bin/env python3
"""No published file names what the private names list holds (scripts/check.sh's lint lane).

Published is every tracked file `.publish-exclude` leaves in, as scripts/publish.sh publishes a tree. The list is
`.publish-names` at the repository's root: one regular expression a line, matched in any case, and after `allow:` the
published files (a path, or a folder ending in `/`) where it may stand. `#` starts a comment. The list must itself be
excluded from the publish, so the public tree never shows it; there it is absent, and this checks nothing. A binary
file is read byte for byte.

    python3 scripts/names_check.py      # exit 0 clean, 1 with each `path:line: pattern` and how many
    python3 scripts/names_check.py --published DIR --names FILE

The second form is scripts/publish.sh's, on the tree it is about to publish: every file under DIR is published, and
the list is FILE (the tag's `.publish-names`), since the published tree holds none.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

NAMES = ".publish-names"
EXCLUDE = ".publish-exclude"


def published(root: Path) -> list[str]:
    """The tracked files a publish keeps: `git ls-files` with each `.publish-exclude` line excluded."""
    specs = []
    ex = root / EXCLUDE
    if ex.is_file():
        for line in ex.read_text().splitlines():
            spec = line.split("#", 1)[0].strip()
            if spec:
                specs.append(f":(exclude){spec}")
    out = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", ".", *specs], check=True,
                         capture_output=True).stdout
    return sorted(p for p in out.decode().split("\0") if p)


def names(text: str) -> list[tuple[str, re.Pattern, tuple[str, ...]]]:
    """(the pattern as written, compiled in any case, the files it may stand in) for each line of the list."""
    out = []
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        m = re.match(r"^(.*?)(?:\s+allow:\s*(.*))?$", line)
        pattern = m.group(1).strip()
        out.append((pattern, re.compile(pattern, re.I), tuple((m.group(2) or "").split())))
    return out


def allowed(path: str, files: tuple[str, ...]) -> bool:
    return any(path == f or (f.endswith("/") and path.startswith(f)) for f in files)


def on_disk(root: Path) -> list[str]:
    """Every file under `root`, a published tree written out, by its path from there."""
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def main(argv: list[str]) -> int:
    if argv:
        if len(argv) != 4 or argv[0] != "--published" or argv[2] != "--names":
            print("usage: names_check.py [--published DIR --names FILE]", file=sys.stderr)
            return 2
        root, listed = Path(argv[1]), Path(argv[3])
        files = on_disk(root)
    else:
        root = Path(subprocess.run(["git", "rev-parse", "--show-toplevel"], check=True, capture_output=True,
                                   text=True).stdout.strip())
        listed = root / NAMES
        if not listed.is_file():
            print(f"no {NAMES} here: nothing to check (the public tree has none)")
            return 0
        files = published(root)
    if NAMES in files:
        print(f"{NAMES} is published: list it in {EXCLUDE}, so the public tree never shows it")
        return 1
    rules = names(listed.read_text())
    hits = []
    for path in files:
        try:
            raw = (root / path).read_bytes()
        except OSError:
            continue                            # one the checkout lacks
        try:
            text = raw.decode()
        except UnicodeDecodeError:              # a binary file: read byte for byte, a hit named by the file alone
            hits += [f"{path}: {written} (binary)" for written, rx, ok in rules
                     if rx.search(raw.decode("latin-1")) and not allowed(path, ok)]
            continue
        for n, line in enumerate(text.splitlines(), 1):
            hits += [f"{path}:{n}: {written}" for written, rx, ok in rules if rx.search(line) and not allowed(path, ok)]
    for hit in hits:
        print(hit)
    if hits:
        print(f"{len(hits)} lines in published files name what {NAMES} lists: reword each, or allow the file on its "
              "line of the list.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

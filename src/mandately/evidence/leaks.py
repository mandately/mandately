# SPDX-License-Identifier: BUSL-1.1
"""The leak check (STK-2973): a standing look for credentials in what agents leave on the team's machine, their
transcripts and their runs' output. It finds what redaction finds (evidence.redact: the same shapes and places), so the
check and the ledger's redaction never drift apart. A finding names the kind and the place, never the value: the file,
its line, and inside a line of JSON the field.

`scan(paths, seen)` reads each file under `paths` (a folder whole, its files in name order; `~` and wildcards are
expanded) from where the last scan stopped. `seen` maps a file to how far it was read, as `mand leaks` keeps it on the
ledger (the marks `leaks:<file>`), so a leak is named once, by the scan that first reads it. A last line with no line
end may still be being written: the mark stops at its start, and it is read once it ends, or once the file has stopped
growing (the same size as at the last scan, or not written for `QUIET` seconds), and then the mark moves past it. A line
read in part that way and written on later goes on under its own number. A file that got shorter was replaced, and is
read again from its start. A line that is JSON (a transcript's) is searched field by field, so an escaped quote hides
nothing; any other line is searched as text. A file with a NUL byte in its first block is not text, and is passed over.

`mand leaks` keeps each scan as the mark `SCAN` beside the files' marks (`kept`: when, how many files it read, and what
it found by kind and place, never a value), which the stack's page reads (core.reads `readings`, STK-4492) rather than
running the scan where the transcripts are not.
"""
from __future__ import annotations

import glob
import json
import os
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from mandately.evidence import redact

MARK = "leaks:"             # a file's ledger mark: how far it was read, {"bytes", "lines"} (its line ends), as JSON,
                            # and "held", the file's size, while a last line with no line end waits at "bytes"
PROBE = 8192                # the first bytes that say whether a file is text
QUIET = 60                  # seconds unwritten after which a last line with no line end is read as it is
SCAN = "leak-scan"          # the last scan's mark (`kept`), its name outside MARK's, so no file's mark is read as it
FOUND_MOST = 200            # the findings a scan's mark names, the most; the rest it counts


@dataclass(frozen=True)
class Leak:
    kind: str               # what it looked like: model-api-key, url-password, ...
    file: str
    line: int               # from 1
    field: str = ""         # in a line of JSON: where in it, such as message.content[0].text

    @property
    def where(self) -> str:
        return f"{self.file}:{self.line}" + (f" {self.field}" if self.field else "")


def line(text: str) -> list[tuple[str, str]]:
    """The credentials in one line, as (kind, field): the field is "" for a line read as text."""
    s = text.strip()
    if s.startswith(("{", "[")):
        try:
            doc = json.loads(s)
        except ValueError:
            doc = None
        if isinstance(doc, (dict, list)):
            _, found = redact.data(doc, "")
            return [(f.kind, f.where.lstrip(".")) for f in found]
    return [(k, "") for k in redact.text(text)[1]]


def files(paths) -> list[Path]:
    """Every file under `paths`, each once, in the order given and then by name."""
    out: list[Path] = []
    for p in paths:
        expanded = str(Path(p).expanduser())
        for hit in sorted(glob.glob(expanded, recursive=True)) if glob.has_magic(expanded) else [expanded]:
            q = Path(hit)
            out += sorted(f for f in q.rglob("*") if f.is_file()) if q.is_dir() else [q] if q.is_file() else []
    return list(dict.fromkeys(f.resolve() for f in out))


def scan(paths, seen: dict[str, dict] | None = None, quiet: float = QUIET) -> tuple[list[Leak], dict[str, dict]]:
    """The leaks in what was added to each file since `seen`, and how far each file was read now."""
    seen, found, now = dict(seen or {}), [], {}
    for f in files(paths):
        mine: list[Leak] = []
        try:
            with f.open("rb") as fh:
                if b"\0" in fh.read(PROBE):
                    continue
                was = seen.get(str(f)) or {}
                if max(was.get("bytes", 0), was.get("held", 0)) > fh.seek(0, 2):
                    was = {}                    # shorter: replaced
                at, ends, held = was.get("bytes", 0), was.get("lines", 0), {}
                fh.seek(at)
                for raw in fh:                  # a line read in part last time goes on under its own number
                    if not raw.endswith(b"\n") and not _stopped(fh, at + len(raw), was.get("held"), quiet):
                        held = {"held": at + len(raw)}      # still being written: read it whole next time
                        break
                    mine += [Leak(kind, str(f), ends + 1, field)
                             for kind, field in line(raw.decode("utf-8", "replace"))]
                    ends += raw.endswith(b"\n")
                    at += len(raw)
                now[str(f)] = {"bytes": at, "lines": ends, **held}
        except OSError:
            continue
        found += mine
    return found, now


def _stopped(fh, end: int, held: int | None, quiet: float) -> bool:
    """Whether a file whose last line has no line end has stopped growing at `end`: the same size as the last scan
    held it at, or not written for `quiet` seconds."""
    st = os.fstat(fh.fileno())
    return st.st_size == end and (end == held or time.time() - st.st_mtime >= quiet)


def kept(found: list[Leak], read: dict[str, dict], at: datetime, again: bool = False) -> dict:
    """A scan as `mand leaks` keeps it in the mark `SCAN`: {at, files (read now), again (read from their start), count
    (the findings), found ([kind, file, line, field], at most FOUND_MOST)}. Kind and place only, never a value."""
    return {"at": at.isoformat(), "files": len(read), "again": again, "count": len(found),
            "found": [[x.kind, x.file, x.line, x.field] for x in found[:FOUND_MOST]]}

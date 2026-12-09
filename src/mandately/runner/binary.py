# SPDX-License-Identifier: BUSL-1.1
"""The one-file `mand` (STK-3009): the runner, and every other command, as one file to copy onto a machine where
Mandately is not installed.

    python -m mandately.runner.binary            # writes dist/mand from the Mandately this Python has installed

It is a Python zip application: Mandately and PyYAML, its one dependency, in pure Python, behind a few lines that
unpack them once into a cache folder of their own ($MANDATELY_CACHE, else ~/.cache/mandately, one folder per build)
and start `mand` from there. The machine needs Python 3.11 or later and nothing else; no pip, no package. The files go
in as the installed package has them, data included (the packs, the admin page, the central stack), so the one file
does what an installed `mand` does; built in the private repository, it leaves out what `.publish-exclude` keeps there.
It builds with the standard library alone, and the same package always gives the same file.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import importlib.util
import io
import os
import sys
import zipfile
from importlib import metadata
from pathlib import Path

import mandately

SHEBANG = b"#!/usr/bin/env python3\n"
STAMP = "STAMP"                     # in the archive: the build's hash, which names its cache folder
LIB = "lib/"                        # in the archive: the packages, as they unpack
SKIP_DIRS = {"__pycache__"}
SKIP_SUFFIXES = (".pyc", ".pyo", ".so", ".pyd")   # compiled for one Python: the pure-Python files run on any
WHEN = (1980, 1, 1, 0, 0, 0)        # every entry's date, so the same package gives the same file

# Runs on the machine with only the standard library, before Mandately is importable.
MAIN = '''\
import os, sys, zipfile
if sys.version_info < (3, 11):
    sys.exit("mand needs Python 3.11 or later, and this is " + sys.version.split()[0] + ".")
here = os.path.dirname(os.path.abspath(__file__))
with zipfile.ZipFile(here) as z:
    stamp = z.read("{stamp_file}").decode().strip()
    cache = os.environ.get("MANDATELY_CACHE") or os.path.join(
        os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "mandately")
    lib = os.path.join(cache, "mand-" + stamp)
    if not os.path.isdir(lib):
        os.makedirs(cache, mode=0o700, exist_ok=True)
        part = lib + ".part-" + str(os.getpid())
        z.extractall(part, [n for n in z.namelist() if n.startswith("{lib}")])
        try:
            os.rename(os.path.join(part, "{lib}"), lib)
        except OSError:
            if not os.path.isdir(lib):
                raise
        import shutil
        shutil.rmtree(part, ignore_errors=True)
sys.path.insert(0, lib)
from mandately.cli import main
sys.exit(main())
'''


def _files(top: Path, under: str):
    """(name in the archive, path) for every file under `top` but caches and compiled ones."""
    for d, dirs, names in os.walk(top):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for n in sorted(names):
            if not n.endswith(SKIP_SUFFIXES):
                p = Path(d) / n
                yield f"{under}/{p.relative_to(top).as_posix()}", p


def _package(name: str) -> Path:
    spec = importlib.util.find_spec(name)
    if spec is None or not spec.submodule_search_locations:
        raise SystemExit(f"{name} is not installed in this Python, so it cannot go into the one file.")
    return Path(next(iter(spec.submodule_search_locations)))


def contents() -> dict[str, bytes]:
    """Every file the one file carries, by its name in the archive, from what this Python has installed."""
    from mandately.cli import local, up
    top = Path(mandately.__file__).resolve().parent
    found = {n: p for n, p in _files(top, LIB + "mandately") if not n.startswith(f"{LIB}mandately/stack/")}
    stack = local.source(top)            # the central stack's files as `mand up` writes them, never a stray .env
    for name in sorted({*up.FILES, *up.IMAGE_FILES}):
        found[f"{LIB}mandately/stack/{name}"] = stack / name
    for tree in up.TREES:
        found.update(_files(stack / tree, f"{LIB}mandately/stack/{tree}"))
    found.update(_files(_package("yaml"), LIB + "yaml"))
    for dist, licence in (("mandately", "mandately"), ("PyYAML", "PyYAML")):
        try:
            files = metadata.distribution(dist).files or []
        except metadata.PackageNotFoundError:
            continue
        for f in files:
            if f.name.upper().startswith(("LICENSE", "LICENCE", "COPYING")) and ".dist-info" in str(f):
                found[f"{LIB}licences/{licence}-{f.name}"] = Path(f.locate())
    for f in ("LICENSE",):                                 # a checkout's licence, which its editable install lacks
        p = top.parent.parent / f
        if p.is_file() and f"{LIB}licences/mandately-{f}" not in found:
            found[f"{LIB}licences/mandately-{f}"] = p
    private = _private(top.parent.parent)
    return {name: Path(p).read_bytes() for name, p in sorted(found.items()) if not private(name)}


def _private(checkout: Path):
    """Whether a file of the archive is one that never leaves the private repository (`.publish-exclude`, read in a
    checkout that has it), so a one file built there carries what the published package does."""
    try:
        lines = (checkout / ".publish-exclude").read_text().splitlines()
    except OSError:
        return lambda name: False
    specs = [x.strip() for x in lines if x.strip() and not x.lstrip().startswith("#")]

    def private(name: str) -> bool:
        if not name.startswith(LIB + "mandately/"):
            return False
        path = "src/" + name[len(LIB):]
        return any(fnmatch.fnmatchcase(path, s + "*" if s.endswith("/") else s) for s in specs)
    return private


def build(out: Path) -> Path:
    """Write the one file to `out`, executable; returns it."""
    files = contents()
    digest = hashlib.sha256()
    for name, data in files.items():
        digest.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
    stamp = f"{mandately.__version__}-{digest.hexdigest()[:16]}"
    buf = io.BytesIO()
    buf.write(SHEBANG)
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        entries = {"__main__.py": MAIN.format(stamp_file=STAMP, lib=LIB).encode(), STAMP: stamp.encode(), **files}
        for name, data in entries.items():
            info = zipfile.ZipInfo(name, WHEN)
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(buf.getvalue())
    out.chmod(0o755)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m mandately.runner.binary",
                                 description="Build the one-file mand from the Mandately this Python has installed.")
    ap.add_argument("--out", default="dist/mand", help="where to write it (default: dist/mand)")
    out = build(Path(ap.parse_args(argv).out))
    print(f"Wrote {out}, Mandately {mandately.__version__}. Copy it onto a machine with Python 3.11 or later and run "
          f"{out.name} --version.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

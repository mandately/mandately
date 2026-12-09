#!/usr/bin/env python3
"""The app on the kit is built from ui/ into src/mandately/admin/app/ and committed (the UI kit's plan, STK-4284, rule 7), so a machine
with no Node serves it and CI stays Python only. Its manifest says what it was built from:

    python3 scripts/ui_build.py --write    after `vite build` (`npm run build` runs it): each .js and .css under
                                           app/assets/ gzipped beside it (`<name>.gz`), then app/manifest.json
    python3 scripts/ui_build.py --check    exit 1, naming why, when ui/ or the built files moved since the build

`source` is one hash of every file under ui/ that a build reads (its sources, config and package-lock.json; not
node_modules/ or storybook-static/), `files` each built file's hash. tests/test_ui_kit.py runs the check, so a change to
ui/ committed without its build, or a built file changed by hand, fails CI without Node. `npm run build` in ui/ is the
fix; a rebuild of the same sources writes the same files.

The page serves a script or stylesheet's `.gz` to a browser that takes gzip (cli/admin.py `_asset`): about a third of
its bytes, compressed once here, never per request. Each is written with no time and no name in its header, so the same
file always gives the same `.gz`; the check names a file whose `.gz` is missing or holds other bytes.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"
APP = ROOT / "src" / "mandately" / "admin" / "app"
MANIFEST = APP / "manifest.json"
SKIP = {"node_modules", "storybook-static"}
ZIPPED = (".js", ".css")            # the files served gzipped (cli/admin.py `_asset`)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sources(ui: Path = UI) -> list[Path]:
    """The files of ui/ a build reads, in a fixed order."""
    return sorted(p for p in ui.rglob("*") if p.is_file() and not SKIP & set(p.relative_to(ui).parts)
                  and not p.name.endswith(".tsbuildinfo"))


def source_hash(ui: Path = UI) -> str:
    h = hashlib.sha256()
    for p in sources(ui):
        h.update(p.relative_to(ui).as_posix().encode() + b"\0" + p.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def built(app: Path = APP) -> dict[str, str]:
    """Each built file but the manifest, by its path under app/, with its hash."""
    return {p.relative_to(app).as_posix(): _sha(p.read_bytes()) for p in sorted(app.rglob("*"))
            if p.is_file() and p != app / MANIFEST.name}


def zipped(data: bytes) -> bytes:
    """A file's `.gz`: the same bytes for the same file (no time, no name in its header)."""
    return gzip.compress(data, compresslevel=9, mtime=0)


def write_zipped(app: Path = APP) -> None:
    """Each script and stylesheet under app/assets/ gzipped beside it, where that is smaller (a chunk of a few bytes is
    not: it goes as it is); a `.gz` whose file is gone, or that saves nothing, goes."""
    assets = app / "assets"
    for gz in assets.glob("*.gz"):
        if not gz.with_suffix("").is_file():
            gz.unlink()
    for f in sorted(assets.iterdir()):
        if f.suffix in ZIPPED:
            data, gz = f.read_bytes(), f.with_name(f.name + ".gz")
            if len(zipped(data)) < len(data):
                gz.write_bytes(zipped(data))
            elif gz.exists():
                gz.unlink()


def problems(ui: Path = UI, app: Path = APP) -> list[str]:
    path = app / MANIFEST.name
    if not path.is_file():
        return [f"{path.relative_to(ROOT)} is missing: run `npm run build` in ui/"]
    m = json.loads(path.read_text())
    out = []
    if m.get("source") != source_hash(ui):
        out.append("ui/ changed since src/mandately/admin/app/ was built: run `npm run build` in ui/ and commit it")
    have = built(app)
    for name in sorted(set(m.get("files", {})) | set(have)):
        if m.get("files", {}).get(name) != have.get(name):
            out.append(f"src/mandately/admin/app/{name} is not the file the build wrote: run `npm run build` in ui/")
    for f in sorted((app / "assets").glob("*")) if (app / "assets").is_dir() else []:
        gz, data = f.with_name(f.name + ".gz"), f.read_bytes()
        wanted = f.suffix in ZIPPED and len(zipped(data)) < len(data)
        if wanted != gz.is_file() or (gz.is_file() and gzip.decompress(gz.read_bytes()) != data):
            out.append(f"src/mandately/admin/app/assets/{gz.name} is not {f.name} gzipped: run `npm run build` in ui/")
    return out


def main(argv: list[str]) -> int:
    if "--write" in argv:
        write_zipped()
        MANIFEST.write_text(json.dumps({"source": source_hash(), "files": built()}, indent=1) + "\n")
        print(f"wrote {MANIFEST.relative_to(ROOT)}: {len(built())} files")
        return 0
    found = problems()
    for p in found:
        print(p)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

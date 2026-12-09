"""The licences a published release carries (STK-2624, decided 2026-11-03): the core under the Business Source License
1.1, the adapters under Apache-2.0, the starter packs under 0BSD, and each source file saying which."""
from __future__ import annotations

import fnmatch
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUTHOR = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["authors"][0]["name"]     # the licensor
SRC = ROOT / "src" / "mandately"


def _published(path: str) -> bool:
    if not (ROOT / ".publish-exclude").exists():     # the published copy leaves the list out: what it holds is published
        return (ROOT / path).exists()
    rules = [ln.strip() for ln in (ROOT / ".publish-exclude").read_text().splitlines()
             if ln.strip() and not ln.startswith("#")]
    return not any(path == r.rstrip("/") or path.startswith(r if r.endswith("/") else r + "/") or fnmatch.fnmatch(path, r)
                   for r in rules)


def test_each_licence_file_is_whole_and_published():
    core = (ROOT / "LICENSE").read_text()
    assert "Business Source License 1.1" in core and f"Licensor:             {AUTHOR}" in core
    assert "Change License:       Apache License, Version 2.0" in core and "Competing" in core
    assert "set by a legal read" not in core and "repository is private" not in core   # the placeholder is gone
    assert "Version 2.0, January 2004" in (SRC / "adapters" / "LICENSE").read_text()
    assert "Permission to use, copy, modify, and/or distribute" in (SRC / "packs" / "LICENSE").read_text()
    for f in ("LICENSE", "LICENSING.md", "TRADEMARKS.md", "src/mandately/adapters/LICENSE", "src/mandately/packs/LICENSE"):
        assert _published(f), f


def test_every_source_file_names_its_licence():
    for f in sorted(SRC.rglob("*.py")):
        rel = f.relative_to(SRC).as_posix()
        want = "Apache-2.0" if rel.startswith("adapters/") else "BUSL-1.1"
        head = "\n".join(f.read_text().splitlines()[:3])
        assert f"SPDX-License-Identifier: {want}" in head, rel


def test_the_package_declares_the_three_licences():
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert meta["license"] == "BUSL-1.1 AND Apache-2.0 AND 0BSD"
    assert all((ROOT / f).is_file() for f in meta["license-files"])

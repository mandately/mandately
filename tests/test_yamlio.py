"""core.yamlio (STK-4288): YAML read with libyaml's loader where PyYAML has it, else PyYAML's own, the same objects
either way. Every YAML file this repository tracks, and the front matter of every Markdown file in the packs and the
own rules, is read with both loaders and must come out equal: a timestamp, a merge key, a tag or a number one of them
reads otherwise fails here before any reader uses it."""
from __future__ import annotations

import importlib
import subprocess

import pytest
import yaml

from conftest import ROOT
from mandately.core import yamlio

LIBYAML = getattr(yaml, "__with_libyaml__", False)


def _tracked(*patterns: str) -> list[str]:
    """Each tracked file `patterns` match. publish.sh tests the published copy as files written by checkout-index, with
    no git, and every file there is a published one: it globs them (STK-4339, main red at 3164de12)."""
    if not (ROOT / ".git").exists():
        return sorted({p.relative_to(ROOT).as_posix() for pat in patterns
                       for p in ROOT.glob(pat if "/" in pat else f"**/{pat}") if p.is_file()})
    return subprocess.run(["git", "-C", str(ROOT), "ls-files", *patterns], check=True, capture_output=True,
                          text=True).stdout.split()


def _documents() -> list[tuple[str, str]]:
    """(name, YAML text): each tracked YAML file, and each front matter of a Markdown file in the packs and own rules."""
    out = [(p, (ROOT / p).read_text(encoding="utf-8")) for p in _tracked("*.yml", "*.yaml")]
    for p in _tracked("src/mandately/packs/**/*.md", "tests/own/rules/**/*.md"):
        text = (ROOT / p).read_text(encoding="utf-8")
        if text.startswith("---\n") and "\n---" in text[4:]:
            out.append((f"{p} (front matter)", text[4:text.index("\n---", 4)]))
    return out


def _typed(x):
    """`x` with every value's type beside it, all the way down: 1 and 1.0, or a date and its text, are not equal here."""
    if isinstance(x, dict):
        return {_typed(k): _typed(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_typed(v) for v in x]
    return (type(x).__name__, x)


def _both(text: str):
    """What each loader makes of every document in `text`: its documents, or the kind of error it raised."""
    def read(loader):
        try:
            return _typed(list(yaml.load_all(text, Loader=loader)))  # noqa: S506 - safe loaders only
        except yaml.YAMLError as e:
            return f"error: {type(e).__name__}"
    return read(yaml.SafeLoader), read(yaml.CSafeLoader)


@pytest.mark.skipif(not LIBYAML, reason="PyYAML here has no libyaml: there is one loader to compare")
def test_every_yaml_file_and_front_matter_reads_the_same_with_both_loaders():
    docs = _documents()
    # The packs, the own rules, the fixtures and the repository's: 83 here at STK-4339, 39 in the published copy, which
    # leaves out tests/own/ and the recorded weeks (.publish-exclude), so its floor is its own.
    floor = 50 if (ROOT / "tests" / "own" / "rules").is_dir() else 30
    assert len(docs) > floor, len(docs)
    differ = [name for name, text in docs if (got := _both(text))[0] != got[1]]
    assert differ == []


def test_yaml_load_uses_libyaml_where_pyyaml_has_it_and_reads_without_it(monkeypatch):
    assert yamlio.LOADER is (yaml.CSafeLoader if LIBYAML else yaml.SafeLoader)
    sample = "a: 1\nb: [x, 2026-11-27, 2.5]\nc: {d: null, e: yes}\n"
    fast = yamlio.yaml_load(sample)
    monkeypatch.setattr(yaml, "__with_libyaml__", False)
    try:
        plain = importlib.reload(yamlio)
        assert plain.LOADER is yaml.SafeLoader
        assert plain.yaml_load(sample) == fast == yaml.safe_load(sample)
    finally:
        monkeypatch.undo()
        importlib.reload(yamlio)
    assert yamlio.LOADER is (yaml.CSafeLoader if LIBYAML else yaml.SafeLoader)


def test_the_code_reads_yaml_through_yaml_load_alone():
    """No module of src/mandately calls `yaml.safe_load` or `yaml.safe_load_all` itself: each read goes through
    core.yamlio's `yaml_load`, libyaml's loader where PyYAML has it (STK-4288). A file that does is named."""
    import ast
    bare = []
    for path in sorted((ROOT / "src" / "mandately").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) \
                    and node.func.value.id == "yaml" and node.func.attr in ("safe_load", "safe_load_all"):
                bare.append(f"{path.relative_to(ROOT).as_posix()}:{node.lineno}")
    assert bare == [], f"read YAML with core.yamlio's yaml_load instead: {bare}"

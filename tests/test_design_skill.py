"""The design skill (skills/mandately-design, STK-2734) points at the design and copy files and never copies them, so
it can drift only if a name it gives stops existing. These tests hold it to the files: every code span in the skill is
a repo path that exists, a token name in design/tokens.json or a skill, and the Design System link is the one
design/README.md gives. The skill reaches the public repo, so it names no private path and no banned word."""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import yaml

from conftest import private

ROOT = Path(__file__).resolve().parents[1]
SKILL = Path("skills/mandately-design/SKILL.md")
SPAN = re.compile(r"`([^`\n]+)`")
URL = re.compile(r"https://[^\s)>\]]+")
SKILL_NAME = re.compile(r"mandately-[a-z]+(?:-[a-z]+)*")
VALUE = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b\d+(?:\.\d+)?(?:px|rem|em)\b")   # a colour or size copied from a token


def frontmatter(text: str) -> dict:
    head, sep, _ = text.partition("\n---\n")
    assert text.startswith("---\n") and sep, "the skill opens with a --- frontmatter block"
    return yaml.safe_load(head[4:]) or {}


def token_names(root: Path) -> set[str]:
    """Every name the skill may use for a token: the groups, the colour, spacing and radius tokens, the type families
    and the type styles."""
    t = json.loads((root / "design/tokens.json").read_text())
    names = {"color", "type", "spacing", "radius"} & set(t)
    for group in ("color", "spacing", "radius"):
        names |= {tok["name"] for tok in t.get(group, {}).get("tokens", [])}
    names |= set(t.get("type", {}).get("families", {}))
    names |= {s["name"] for g in t.get("type", {}).get("groups", []) for s in g.get("styles", [])}
    return names


def skill_exists(root: Path, name: str) -> bool:
    # mandately-writing lives in .claude/skills/, which never reaches the public repo: there it cannot be checked
    if (root / "skills" / name / "SKILL.md").is_file() or (root / ".claude/skills" / name / "SKILL.md").is_file():
        return True
    return not (root / ".claude").is_dir()


def private_paths(root: Path) -> list[str]:
    if not (root / ".publish-exclude").exists():     # the published copy: the list is left out, and so is every path on it
        return []
    lines = (root / ".publish-exclude").read_text().splitlines()
    return [s for s in (ln.split("#")[0].strip() for ln in lines) if s]


def banned_words(root: Path) -> list[tuple[str, re.Pattern]]:
    words = [w.strip() for w in (root / "copy/banned.txt").read_text().splitlines()
             if w.strip() and not w.startswith("#")]
    return [(w, re.compile(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", re.I)) for w in words]


def design_system_url(root: Path) -> str:
    readme = (root / "design/README.md").read_text()
    line = next(ln for ln in readme.splitlines() if "Design System artifact" in ln)
    return URL.search(line).group(0).rstrip(".")


def problems(root: Path) -> list[str]:
    """What is wrong with the skill at root/SKILL against the files under root; empty when it holds."""
    text = (root / SKILL).read_text()
    out = []
    meta = frontmatter(text)
    if meta.get("name") != SKILL.parent.name:
        out.append(f"frontmatter name {meta.get('name')!r} is not the folder's, {SKILL.parent.name!r}")
    if not str(meta.get("description") or "").strip():
        out.append("frontmatter has no description")
    tokens = token_names(root)
    for span in SPAN.findall(text):
        if "/" in span or re.search(r"\.[a-z]+$", span):
            if not (root / span).exists():
                out.append(f"path {span} does not exist")
        elif SKILL_NAME.fullmatch(span) and span not in tokens:
            if not skill_exists(root, span):
                out.append(f"skill {span} does not exist")
        elif span not in tokens:
            out.append(f"{span} is not a token in design/tokens.json")
    known = set(URL.findall((root / "design/README.md").read_text()))
    urls = {u.rstrip(".") for u in URL.findall(text)}
    out += [f"link {u} is not one design/README.md gives" for u in sorted(urls - {k.rstrip('.') for k in known})]
    if design_system_url(root) not in urls:
        out.append(f"the Design System link is not design/README.md's, {design_system_url(root)}")
    out += [f"names the private path {p} (.publish-exclude)" for p in private_paths(root) if p in text]
    out += [f"banned word {w!r} (copy/banned.txt)" for w, rx in banned_words(root) if rx.search(text)]
    if "\u2014" in text:
        out.append("an em-dash")
    if "\u2013" in text:
        out.append("an en-dash")
    if any(" - " in re.sub(r"^\s*- ", "", ln) for ln in text.splitlines()):    # a list item's leading "- " is fine
        out.append("a spaced hyphen as a dash")
    out += [f"copies the value {v} instead of naming its token" for v in VALUE.findall(text)]
    return list(dict.fromkeys(out))     # a name used twice is one problem


def test_the_skill_holds_to_the_design_and_copy_files():
    assert problems(ROOT) == []


def test_the_skill_names_the_files_and_tokens_a_brief_relies_on():
    text = (ROOT / SKILL).read_text()
    for name in ("design/tokens.json", "design/README.md", "copy/voice.md", "copy/glossary.md", "copy/banned.txt",
                 "mandately-writing", "surface", "ink", "pine", "signal-warn", "signal-critical", "serif", "sans",
                 "mono", "radius-md"):
        assert f"`{name}`" in text, name


def _tree(tmp_path: Path) -> Path:
    """A scratch copy of what the skill names, to break without touching the real files."""
    for part in ("skills", "design", "copy", "site", "docs", "scripts", ".claude/skills"):
        if (ROOT / part).exists():
            shutil.copytree(ROOT / part, tmp_path / part)
    if (ROOT / ".publish-exclude").exists():
        shutil.copy(ROOT / ".publish-exclude", tmp_path / ".publish-exclude")
    assert problems(tmp_path) == []
    return tmp_path


def test_a_token_the_skill_names_going_missing_fails(tmp_path):
    root = _tree(tmp_path)
    path = root / "design/tokens.json"
    t = json.loads(path.read_text())
    t["color"]["tokens"] = [tok for tok in t["color"]["tokens"] if tok["name"] != "signal-critical"]
    path.write_text(json.dumps(t))
    assert problems(root) == ["signal-critical is not a token in design/tokens.json"]


def test_a_file_the_skill_names_going_missing_fails(tmp_path):
    root = _tree(tmp_path)
    (root / "copy/glossary.md").unlink()
    assert problems(root) == ["path copy/glossary.md does not exist"]


def test_a_copied_value_a_private_path_or_a_banned_word_fails(tmp_path):
    private(ROOT / ".publish-exclude")
    root = _tree(tmp_path)
    skill = root / SKILL
    skill.write_text(skill.read_text() + "\nUse #1f5243 at 10px, as AGENTS.md says, for a seamless look.\n"
                     "- A list item stays allowed, pages 1\u20132 do not - nor does this.\n")
    assert sorted(problems(root)) == sorted([
        "names the private path AGENTS.md (.publish-exclude)", "banned word 'seamless' (copy/banned.txt)",
        "copies the value #1f5243 instead of naming its token", "copies the value 10px instead of naming its token",
        "an en-dash", "a spaced hyphen as a dash"])

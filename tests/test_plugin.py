"""The plugin for the sessions people start by hand (STK-2883): `plugin/`, its marketplace at the repository's root,
the Cursor manifest beside the Claude Code one, the skills-only archive for OpenAI's directory, and the skills-only
folder `plugin/directory/` for Anthropic's, which takes no hook, local server or script from an organisation it has not
verified.

The plugin carries what `mand init` writes into a repository, so it is held to the same code: the hook is
cli/check.py's `HOOKS`, the server cli/mcp.py's `SERVER`, the version pyproject.toml's, and the skill names every tool
core/tools.py lists. The skill is one text for every directory (STK-2625, finding F4): it names no
provider, and it follows the copy rules, as the other published words do."""
from __future__ import annotations

import json
import re
import subprocess
import tomllib
import zipfile
from pathlib import Path

import pytest
import yaml

from conftest import private, private_names

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugin"
DIRECTORY = PLUGIN / "directory"
SKILL = PLUGIN / "skills" / "mandately" / "SKILL.md"
MARKETPLACE = ROOT / ".claude-plugin" / "marketplace.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def frontmatter(text: str) -> dict:
    head, sep, _ = text.partition("\n---\n")
    assert text.startswith("---\n") and sep, "the skill opens with a --- frontmatter block"
    return yaml.safe_load(head[4:]) or {}


def banned_words() -> list[tuple[str, re.Pattern]]:
    words = [w.strip() for w in (ROOT / "copy/banned.txt").read_text().splitlines()
             if w.strip() and not w.startswith("#")]
    return [(w, re.compile(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", re.I)) for w in words]


def test_the_manifests_carry_mand_s_name_and_version():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    claude, cursor = load(PLUGIN / ".claude-plugin/plugin.json"), load(PLUGIN / ".cursor-plugin/plugin.json")
    assert (claude["name"], claude["version"]) == ("mandately", version)
    assert (cursor["name"], cursor["version"]) == ("mandately", version)
    assert (load(DIRECTORY / ".claude-plugin/plugin.json")["version"]) == version
    listed = load(MARKETPLACE)
    assert listed["name"] == "mandately"
    assert [(p["name"], p["source"]) for p in listed["plugins"]] == [("mandately", "./plugin")]


def test_the_hook_and_the_server_are_the_ones_mand_init_writes():
    from mandately.cli import check, mcp
    claude = load(PLUGIN / ".claude-plugin/plugin.json")
    assert load(PLUGIN / claude["hooks"])["hooks"] == check.HOOKS
    assert load(PLUGIN / ".mcp.json") == {"mcpServers": {mcp.NAME: mcp.SERVER}}


def test_cursor_reads_the_server_and_the_skill_and_no_claude_code_hook():
    """Cursor finds `hooks/hooks.json` and `mcp.json` by default, in its own formats: the Claude Code hook sits apart,
    and the manifest names the server's file and the skills."""
    cursor = load(PLUGIN / ".cursor-plugin/plugin.json")
    assert "hooks" not in cursor and not (PLUGIN / "hooks/hooks.json").exists()
    for key in ("skills", "mcpServers"):
        assert cursor[key].startswith("./") and ".." not in cursor[key] and (PLUGIN / cursor[key]).exists(), key


def test_the_skill_names_every_tool_and_no_provider():
    from mandately.core import tools
    text = SKILL.read_text()
    meta = frontmatter(text)
    assert meta["name"] == SKILL.parent.name and str(meta.get("description") or "").strip()
    assert [t.name for t in tools.TOOLS if f"`{t.name}`" not in text] == []
    assert re.findall(r"\b(?:Claude|Anthropic|Codex|OpenAI|ChatGPT|Cursor)\b", text) == []


@pytest.mark.parametrize("path", ["plugin/skills/mandately/SKILL.md", "plugin/README.md", "plugin/listings.md",
                                  "plugin/.claude-plugin/plugin.json", "plugin/.cursor-plugin/plugin.json",
                                  "plugin/directory/README.md", "plugin/directory/.claude-plugin/plugin.json",
                                  "plugin/hooks/claude-code.json", ".claude-plugin/marketplace.json"],
                         ids=lambda p: p)
def test_the_published_words_follow_the_copy_rules(path):
    text = (ROOT / path).read_text()
    assert [w for w, rx in banned_words() if rx.search(text)] == []
    assert "\u2014" not in text and "\u2013" not in text
    assert private_names(text) == []


def test_the_plugin_is_published():
    """`.publish-exclude` keeps no part of the plugin or its marketplace out of the public repository."""
    excluded = [ln.split("#", 1)[0].strip() for ln in private(ROOT / ".publish-exclude").read_text().splitlines()]
    for spec in filter(None, excluded):
        for path in ("plugin/", "plugin/skills/mandately/SKILL.md", ".claude-plugin/marketplace.json"):
            assert not (path.startswith(spec) or spec.rstrip("/") == path.rstrip("/")), (spec, path)


def test_the_archive_and_the_folder_for_the_directories_hold_the_skill_only(tmp_path):
    """OpenAI's archive and Anthropic's folder: the full manifest less the hook, with the skills-only description,
    and the same skills; the folder adds its README and the listing's icon (square PNG, 512 to 2048 px, under 2 MB)."""
    out = subprocess.run(["bash", str(PLUGIN / "scripts/codex_archive.sh"), str(tmp_path)], check=True,
                         capture_output=True, text=True).stdout.strip()
    version = load(PLUGIN / ".claude-plugin/plugin.json")["version"]
    assert Path(out) == tmp_path / f"mandately-{version}-skills.zip"
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        manifest = json.loads(z.read("mandately/.claude-plugin/plugin.json"))
        skill = z.read("mandately/skills/mandately/SKILL.md").decode()
    skills = sorted(f"mandately/{p.relative_to(PLUGIN).as_posix()}" for p in (PLUGIN / "skills").rglob("*")
                    if p.is_file())
    assert sorted(names) == sorted(["mandately/.claude-plugin/plugin.json", *skills])
    assert "hooks" not in manifest and "mcpServers" not in manifest and manifest["description"].strip()
    assert (manifest["name"], manifest["version"]) == ("mandately", version)
    assert skill == SKILL.read_text()
    folder = load(DIRECTORY / ".claude-plugin/plugin.json")
    full = {k: v for k, v in load(PLUGIN / ".claude-plugin/plugin.json").items() if k != "hooks"}
    assert folder == {**full, "description": manifest["description"], "icon": "./.claude-plugin/icon.png"}
    files = sorted(p.relative_to(DIRECTORY).as_posix() for p in DIRECTORY.rglob("*") if p.is_file())
    assert files == sorted([".claude-plugin/plugin.json", ".claude-plugin/icon.png", "README.md",
                            *(n.removeprefix("mandately/") for n in skills)])
    assert all((DIRECTORY / n.removeprefix("mandately/")).read_bytes() == (PLUGIN / n.removeprefix("mandately/"))
               .read_bytes() for n in skills)
    icon = (DIRECTORY / ".claude-plugin/icon.png").read_bytes()
    width, height = int.from_bytes(icon[16:20], "big"), int.from_bytes(icon[20:24], "big")
    assert icon[:8] == b"\x89PNG\r\n\x1a\n" and width == height and 512 <= width <= 2048 and len(icon) < 2 << 20


def test_the_folder_for_anthropics_directory_tells_nobody_to_add_a_server():
    """Anthropic's policy check refuses text that tells the user or the model to add a server the plugin does not
    declare (its review of 0.1.2, 16 December 2026): the folder names the full plugin, never its install command or
    the server's command."""
    for path in (p for p in DIRECTORY.rglob("*") if p.suffix in (".md", ".json")):
        text = path.read_text()
        for words in ("mand mcp", "mcpServers", "plugin install", "marketplace add", "pipx install", "pip install"):
            assert words not in text, (path.relative_to(DIRECTORY).as_posix(), words)

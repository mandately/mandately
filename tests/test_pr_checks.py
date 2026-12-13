"""scripts/pr_checks.py, the public repository's checks on a pull request (.github/workflows/pull-request.yml) and the
pull requests a version's notes name (.github/workflows/released.yml), on throwaway git repositories (STK-5616)."""
import importlib.util
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("pr_checks", ROOT / "scripts/pr_checks.py")
checks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checks)

ANN = ("Ann Lee", "ann@example.com")
CO = "Co-Authored" "-By"        # in two parts: publish.sh refuses a published file with an AI co-author line


def _git(repo: Path, *args: str, who=ANN) -> str:
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "GIT_CONFIG_NOSYSTEM": "1",
           "HOME": str(repo), "GIT_AUTHOR_NAME": who[0], "GIT_AUTHOR_EMAIL": who[1],
           "GIT_COMMITTER_NAME": who[0], "GIT_COMMITTER_EMAIL": who[1]}
    return subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A public main with one commit, and a contributor's branch off it; the checks run inside it."""
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "README.md").write_text("readme\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "Mandately v0.1.1")
    _git(tmp_path, "checkout", "-q", "-b", "change")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _commit(repo: Path, files: dict, message: str, who=ANN) -> str:
    for path, text in files.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message, who=who)
    return _git(repo, "rev-parse", "HEAD").strip()


SIGNOFFS = [
    ("the author's own", "Signed-off-by: Ann Lee <ann@example.com>", ANN, True),
    ("a GitHub noreply address", "Signed-off-by: Ann Lee <123+ann@users.noreply.github.com>", ANN, True),
    ("the author's address in capitals", "Signed-off-by: Ann Lee <ANN@example.com>", ANN, True),
    ("none", "", ANN, False),
    ("another name", "Signed-off-by: Bo Chen <ann@example.com>", ANN, False),
    ("another address", "Signed-off-by: Ann Lee <ann@elsewhere.example>", ANN, False),
    ("someone else's", "Signed-off-by: Bo Chen <bo@example.com>", ANN, False),
]


@pytest.mark.parametrize("trailer, who, passes", [s[1:] for s in SIGNOFFS], ids=[s[0] for s in SIGNOFFS])
def test_each_commit_is_signed_off_by_its_author(repo, trailer, who, passes):
    sha = _commit(repo, {"a.txt": "a\n"}, f"Fix the board read\n\n{trailer}".strip(), who=who)
    found = checks.signoff("main", "HEAD")
    if passes:
        assert found == []
    else:
        assert found[0].startswith(f"{sha[:12]} Fix the board read: no Signed-off-by line for its author, Ann Lee")
        assert "git commit -s --amend" in found[-1]


def test_a_merge_of_main_needs_no_sign_off_and_each_other_commit_is_named(repo):
    good = _commit(repo, {"a.txt": "a\n"}, "One\n\nSigned-off-by: Ann Lee <ann@example.com>")
    bad = _commit(repo, {"b.txt": "b\n"}, "Two")
    _git(repo, "checkout", "-q", "main")
    _commit(repo, {"c.txt": "c\n"}, "Mandately v0.1.2")
    _git(repo, "checkout", "-q", "change")
    _git(repo, "merge", "-q", "--no-edit", "main")
    found = checks.signoff("main", "HEAD")
    assert len(found) == 2 and found[0].startswith(f"{bad[:12]} Two:") and good[:12] not in "".join(found)
    assert checks.main(["signoff", "main", "HEAD"]) == 1


TRAVEL = [
    ("a clean change", {"src/a.py": "x = 1\n"}, "Fix it", []),
    ("a co-author line", {"src/a.py": "x = 1\n"}, "Fix it\n\nCo-authored-by: Bo Chen <bo@example.com>",
     ["its message carries a co-author or 'Generated with' line"]),
    ("a 'Generated with' line", {"src/a.py": "x = 1\n"}, "Fix it\n\nGenerated with Claude Code",
     ["its message carries a co-author or 'Generated with' line"]),
    ("an AI co-author line in a file", {"docs/a.md": f"{CO}: Claude <noreply@anthropic.com>\n"}, "Docs",
     ["docs/a.md: carries an AI co-author line"]),
    ("AGENTS.md", {"AGENTS.md": "notes\n"}, "Notes", ["AGENTS.md: an agent's file"]),
    ("a CLAUDE.md in a folder", {"src/CLAUDE.md": "notes\n"}, "Notes", ["src/CLAUDE.md: an agent's file"]),
    ("a file under .claude/", {".claude/settings.json": "{}\n"}, "Settings", [".claude/settings.json: an agent's file"]),
    ("a file under .mandately/", {".mandately/people.yml": "x: 1\n"}, "Rules", [".mandately/people.yml: an agent's file"]),
    (".mcp.json at the root", {".mcp.json": "{}\n"}, "Server", [".mcp.json: an agent's file"]),
    ("the plugin's .mcp.json", {"plugin/.mcp.json": "{}\n"}, "Plugin", []),
    ("a workflow", {".github/workflows/x.yml": "on: push\n"}, "CI",
     [".github/workflows/x.yml: of .github/, a pull request changes the templates only"]),
    ("the templates", {".github/pull_request_template.md": "t\n", ".github/ISSUE_TEMPLATE/bug.md": "b\n"}, "Templates",
     []),
]


@pytest.mark.parametrize("files, message, want", [t[1:] for t in TRAVEL], ids=[t[0] for t in TRAVEL])
def test_nothing_travels_that_may_not(repo, files, message, want):
    _commit(repo, files, message)
    found = checks.travel("main", "HEAD")
    assert len(found) == len(want) and all(w in f for w, f in zip(want, found)), found


def test_the_checks_are_the_lines_the_publish_step_refuses():
    """publish.sh is private: its tests hold the same two patterns to its lines (tests/publish_test.sh)."""
    line, file_line = checks.ere(checks.AI_LINE), checks.ere(checks.AI_FILE)
    assert line.search("  Co-Authored-By: Bo <bo@example.com>") and line.search("Generated with ChatGPT today")
    assert not line.search("Reviewed-by: Bo <bo@example.com>")
    assert file_line.search(f"{CO}: x[bot] <x@example.com>") and not file_line.search("Co-authored-by: Bo")


def test_notes_name_each_pull_request_of_the_version_once(repo):
    (repo / "docs/reference").mkdir(parents=True)
    (repo / "docs/reference/changelog.md").write_text(
        "# Changelog\n\n## 0.1.1\n\n- Older (mandately/mandately#2).\n\n## 0.1.2\n\n"
        "- A fix (mandately/mandately#3), by Ann Lee.\n- Two more: mandately/mandately#12 and mandately/mandately#3.\n"
        "- Not ours: other/mandately/mandately#4, and #5.\n\n## 0.1.3\n\n- Later (mandately/mandately#9).\n")
    assert checks.notes("0.1.2") == ["3", "12"]
    assert checks.notes("0.2.0") == []

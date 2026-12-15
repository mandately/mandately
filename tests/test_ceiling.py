"""The code gate (scripts/ceiling.py, ceilings.yml, STK-3758, STK-5845): each area of src/mandately against its target
in statements, every file in exactly one area, and the tests' functions against theirs. An area or the tests over
target fails, as does a broken ceilings.yml; the app on the kit stays a report. Against a repository made in a
temporary folder; both files are private (.publish-exclude), so these skip in the published tree."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from conftest import ROOT, private

SCRIPT = ROOT / "scripts" / "ceiling.py"
RULES = """areas:
  core:
    target: {core}
    paths: [src/mandately/core/**]
  screens:
    target: 10
    paths: [src/mandately/cli/inbox.py]
  commands:
    target: 10
    paths: [src/mandately/cli/*.py]
"""
TESTS = "tests:\n  target: {tests}\n"
TEST_FILE = '''def test_a():
    pass


class TestB:
    async def test_c(self):
        return "def test_d(): a string counts nothing"


def helper():
    pass
'''
CODE = '''"""A module docstring counts nothing."""
import os


def f(a,
      b):
    """Nor a function's."""
    # nor a comment
    return (a +
            b)
'''


def repo(tmp_path: Path, core: int, extra: dict[str, str] | None = None) -> Path:
    d = tmp_path / "repo"
    files = {"ceilings.yml": RULES.format(core=core), "src/mandately/core/a.py": CODE,
             "src/mandately/cli/inbox.py": "x = 1\n", "src/mandately/cli/up.py": "y = 2\nz = 3\n",
             **(extra or {})}
    for name, text in files.items():
        (d / name).parent.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(text)
    (d / "scripts").mkdir(exist_ok=True)
    shutil.copy(private(SCRIPT), d / "scripts" / "ceiling.py")
    return d


def run(d: Path, *args: str, summary: Path | None = None) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k != "GITHUB_STEP_SUMMARY"}
    if summary:
        env["GITHUB_STEP_SUMMARY"] = str(summary)
    return subprocess.run([sys.executable, str(d / "scripts" / "ceiling.py"), *args], cwd=d, capture_output=True,
                          text=True, env=env)


def test_statements_leave_out_docstrings_comments_and_line_breaks(tmp_path):
    got = run(repo(tmp_path, core=3))
    assert got.returncode == 0, got.stdout
    assert got.stdout.splitlines()[:3] == ["core           3 of      3", "screens        1 of     10",
                                           "commands       2 of     10"]
    assert "WARNING" not in got.stdout


def test_an_area_or_the_tests_over_its_target_fails_and_names_it(tmp_path):
    d = repo(tmp_path, core=3, extra={"tests/test_a.py": TEST_FILE})
    (d / "ceilings.yml").write_text(RULES.format(core=3) + TESTS.format(tests=2))
    got = run(d)
    assert got.returncode == 0 and "tests          2 of      2 test functions" in got.stdout
    assert "FAIL" not in got.stdout
    summary = tmp_path / "summary.md"
    (d / "ceilings.yml").write_text(RULES.format(core=2) + TESTS.format(tests=1))
    got = run(d, summary=summary)
    assert got.returncode == 1
    assert "FAIL: core is 1 over its target: 3 statements of 2" in got.stdout
    assert "FAIL: tests is 1 over its target: 2 test functions of 1" in got.stdout
    table = summary.read_text()
    assert "| core (over) | 3 | 2 |" in table and "| tests (functions) (over) | 2 | 1 |" in table
    assert "**FAIL:** core is 1 over its target" in table and "A gate:" in table


def test_the_change_against_a_base_is_reported(tmp_path):
    d = repo(tmp_path, core=3, extra={"tests/test_a.py": TEST_FILE})
    (d / "ceilings.yml").write_text(RULES.format(core=3) + TESTS.format(tests=2))
    for args in (["init", "-q"], ["add", "-A"], ["-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-qm",
                                                 "base"]):
        subprocess.run(["git", "-C", str(d), *args], check=True)
    (d / "src/mandately/core/b.py").write_text("a = 1\nb = 2\n")
    (d / "tests/test_b.py").write_text("def test_e():\n    pass\n")
    summary = tmp_path / "summary.md"
    got = run(d, "--base", "HEAD", summary=summary)
    assert got.returncode == 1
    assert got.stdout.splitlines()[0].startswith("core           5 of      3, +2 on ")
    assert next(x for x in got.stdout.splitlines() if x.startswith("tests ")).startswith(
        "tests          3 of      2 test functions, +1 on ")
    assert "| core (over) | 5 | 3 | +2 |" in summary.read_text()
    assert run(d, "--at", "HEAD").stdout.splitlines()[-1] == "tests (functions)\t2"


def test_a_broken_ceilings_file_fails_a_file_in_no_area_or_in_two(tmp_path):
    got = run(repo(tmp_path, 3, {"src/mandately/runner/zones.py": "a = 1\n"}))
    assert got.returncode == 1 and "src/mandately/runner/zones.py is in no area" in got.stdout
    # cli/inbox.py is named by `screens` and covered by `commands`' glob: it counts in screens only
    assert "screens        1 of     10" in got.stdout and "commands       2 of     10" in got.stdout
    d = repo(tmp_path / "two", core=3)
    (d / "ceilings.yml").write_text(RULES.format(core=3) + "  more:\n    target: 5\n    paths: [src/mandately/core/*.py]\n")
    got = run(d)
    assert got.returncode == 1 and "src/mandately/core/a.py is in the areas core, more" in got.stdout


def test_every_file_of_this_tree_is_in_one_area():
    sys.path.insert(0, str(private(SCRIPT).parent))
    try:
        import ceiling
    finally:
        sys.path.pop(0)
    counts, problems = ceiling.count(ceiling.tree(None), ceiling.areas())
    assert problems == [] and all(counts.values())
    assert ceiling.tests_target() is not None and ceiling.tests_count(None) > 0


KIT = """kit:
  target: {target}
  paths: [ui/src/**/*.ts, ui/src/**/*.tsx, ui/src/**/*.css]
  leave_out: [ui/src/**/*.stories.tsx]
"""
SCREEN = '''// A comment heading the file counts nothing.
import * as React from "react";

/* Nor a block comment. */
export function A({ to }: { to: string }) {
  const re = /https?:\\/\\//;          // a regex's slashes are code, this comment is not
  return <a href={"http://x.test/" + to}>{/* nor a comment in markup */}Go{re.source}</a>;
}
'''


def test_the_apps_characters_leave_out_comments_and_whitespace_but_not_a_url_or_a_regex():
    sys.path.insert(0, str(private(SCRIPT).parent))
    try:
        import ceiling
    finally:
        sys.path.pop(0)
    code = ('import*as React from"react";exportfunctionA({to}:{to:string}){constre=/https?:\\/\\//;'
            'return<ahref={"http://x.test/"+to}>{}Go{re.source}</a>;}')
    assert ceiling.characters(SCREEN, "a.tsx") == len(code.replace(" ", ""))
    assert ceiling.characters("/* a note */\n.a { color: red; } /* more */\n", "a.css") == len(".a{color:red;}")


def test_the_app_on_the_kit_is_counted_in_characters_against_its_target_its_stories_left_out(tmp_path):
    n = len("exportconsta=1;")
    d = repo(tmp_path, 3, {"ui/src/a.ts": "// note\nexport const a = 1;\n", "ui/src/a.stories.tsx": "export const s = 2;\n",
                           "ui/node_modules/x/b.ts": "export const b = 3;\n"})
    (d / "ceilings.yml").write_text(RULES.format(core=3) + KIT.format(target=n))
    got = run(d)
    assert got.returncode == 0 and f"kit           {n} of     {n} characters in 1 files" in got.stdout
    assert "WARNING: kit" not in got.stdout
    (d / "ceilings.yml").write_text(RULES.format(core=3) + KIT.format(target=n - 1))
    summary = tmp_path / "summary.md"
    got = run(d, summary=summary)
    assert got.returncode == 0 and f"WARNING: kit is 1 over its target: {n} characters of code of {n - 1}" in got.stdout
    assert f"| kit (characters) (over) | {n} | {n - 1} |" in summary.read_text()


def test_the_apps_change_against_a_base_is_reported(tmp_path):
    d = repo(tmp_path, 3, {"ui/src/a.ts": "export const a = 1;\n"})
    (d / "ceilings.yml").write_text(RULES.format(core=3) + KIT.format(target=100))
    for args in (["init", "-q"], ["add", "-A"], ["-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-qm",
                                                 "base"]):
        subprocess.run(["git", "-C", str(d), *args], check=True)
    (d / "ui/src/b.tsx").write_text("export const b = <p>Hi</p>;\n")
    got = run(d, "--base", "HEAD")
    assert got.returncode == 0
    line = next(x for x in got.stdout.splitlines() if x.startswith("kit "))
    assert line.endswith(f"characters in 2 files, +{len('exportconstb=<p>Hi</p>;')} on " + line.rsplit(" on ", 1)[1])
    assert run(d, "--at", "HEAD").stdout.splitlines()[-1] == f"kit (characters)\t{len('exportconsta=1;')}"


def test_this_trees_app_is_counted_against_a_target():
    sys.path.insert(0, str(private(SCRIPT).parent))
    try:
        import ceiling
    finally:
        sys.path.pop(0)
    rule = ceiling.kit_rule()
    assert rule is not None and ceiling.kit_count(rule, None)[1] > 0

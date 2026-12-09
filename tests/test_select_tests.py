"""The tests a change reaches (scripts/select_tests.py, STK-3758): what CI's `tests` lane runs on a pull request. Against
a repository made in a temporary folder; the script is private (.publish-exclude), so these skip in the published tree."""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

from conftest import ROOT, private

SCRIPT = ROOT / "scripts" / "select_tests.py"
FILES = {
    "pyproject.toml": "",
    "src/mandately/__init__.py": "",
    "src/mandately/core/__init__.py": "",
    "src/mandately/core/policy.py": "LIMIT = 1\n",
    "src/mandately/core/watch.py": "from mandately.core import policy\n",
    "src/mandately/core/base.py": "class Board: ...\n",
    "src/mandately/adapters/__init__.py": "",
    "src/mandately/adapters/github.py": "NAME = 'github'\n",
    "src/mandately/cli/__init__.py": "def main(): ...\n",
    "src/mandately/cli/local.py": "import importlib\n\ndef adapter(kind):\n"
                                  "    return importlib.import_module(f'mandately.adapters.{kind}')\n",
    "src/mandately/cli/admin.py": "PAGE = 'admin/app.js'\n",
    "src/mandately/admin/app.js": "draw()\n",
    "src/mandately/packs/default/policy.yml": "a: 1\n",
    "tests/conftest.py": "from mandately.core.base import Board\n",
    "tests/test_policy.py": "from mandately.core.policy import LIMIT\n",
    "tests/test_watch.py": "from mandately.core import watch\nfrom test_policy import LIMIT\n",
    "tests/test_local.py": "from mandately.cli import local\n",
    "tests/test_cli.py": "import subprocess\nsubprocess.run(['python', '-m', 'mandately.cli'])\n",
    "tests/test_admin.py": "from mandately.cli import admin\n",
    "tests/test_docs.py": "from pathlib import Path\nPAGES = sorted(Path('.').glob('docs/*.md'))\n",
    "docs/install.md": "# Install\n",
    "LICENSING.md": "terms\n",
}


def graph(tmp_path: Path, extra: dict[str, str] | None = None):
    d = tmp_path / "repo"
    for name, text in {**FILES, **(extra or {})}.items():
        (d / name).parent.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(text)
    subprocess.run(["git", "-C", str(d), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(d), "add", "-A"], check=True)
    spec = importlib.util.spec_from_file_location("select_tests", private(SCRIPT))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, mod.Graph(d)


def test_a_changed_test_runs_itself_and_the_tests_that_import_it(tmp_path):
    mod, g = graph(tmp_path)
    assert mod.select(["tests/test_policy.py"], g) == ["tests/test_policy.py", "tests/test_watch.py"]
    assert mod.select(["tests/test_admin.py"], g) == ["tests/test_admin.py"]


def test_a_changed_module_runs_the_tests_that_import_it_directly_or_through_other_modules(tmp_path):
    mod, g = graph(tmp_path)
    assert mod.select(["src/mandately/core/policy.py"], g) == ["tests/test_policy.py", "tests/test_watch.py"]
    # `f"mandately.adapters.{kind}"` imports each module of the package; a module's name in a string is an import
    assert mod.select(["src/mandately/adapters/github.py"], g) == ["tests/test_local.py"]
    assert mod.select(["src/mandately/cli/__init__.py"], g) == ["tests/test_cli.py"]


def test_another_file_runs_the_tests_that_name_it_or_read_it_through_a_module(tmp_path):
    mod, g = graph(tmp_path)
    assert mod.select(["docs/install.md"], g) == ["tests/test_docs.py"]
    assert mod.select(["src/mandately/admin/app.js"], g) == ["tests/test_admin.py"]


def test_everything_runs_for_what_the_whole_suite_reads_and_for_what_the_graph_cannot_place(tmp_path):
    mod, g = graph(tmp_path)
    for changed in ("tests/conftest.py", "pyproject.toml", "src/mandately/packs/default/policy.yml",
                    "src/mandately/core/base.py",          # conftest imports it: every test loads it
                    "src/mandately/core/gone.py",          # deleted: the graph cannot place it
                    "LICENSING.md"):                       # nothing names it
        assert mod.select([changed], g) == "all", changed


def test_a_module_conftest_imports_only_to_patch_it_runs_the_tests_that_import_it(tmp_path):
    """An autouse fixture that patches a name imports its module in its body: every test loads that module, but only the
    tests that import it run its code, so a change to it runs those (STK-3765). What conftest imports as it loads runs
    everything."""
    conftest = ("from mandately.core.base import Board\n\n"
                "def no_tokens(monkeypatch):\n    from mandately.cli import local\n    monkeypatch.setattr(local, 'X', 1)\n")
    mod, g = graph(tmp_path, {"tests/conftest.py": conftest})
    assert mod.select(["src/mandately/cli/local.py"], g) == ["tests/test_local.py"]
    assert mod.select(["src/mandately/core/base.py"], g) == "all"


def test_a_verb_named_in_a_module_of_the_package_is_no_call_of_it(tmp_path):
    """The verb rule reads the tests only (STK-3765): a module that starts `mand` in a process of its own and holds a
    word that is a verb's name (cli/start.py's Multica role `"admin"`) does not reach that verb's module."""
    mod, g = graph(tmp_path, {"src/mandately/cli/__init__.py": "HOMES = {'admin': 'admin'}\ndef main(): ...\n",
                              "src/mandately/cli/start.py": "ROLE = 'admin'\nRUN = ['python', '-m', 'mandately.cli']\n",
                              "tests/test_start.py": "from mandately.cli import start\n",
                              "tests/test_main.py": "from mandately import cli\ncli.main(['admin'])\n"})
    assert mod.select(["src/mandately/cli/admin.py"], g) == ["tests/test_admin.py", "tests/test_main.py"]


def test_this_trees_test_files_run_themselves():
    spec = importlib.util.spec_from_file_location("select_tests", private(SCRIPT))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.select(["tests/test_names_check.py"], mod.Graph()) == ["tests/test_names_check.py"]


def test_a_verbs_module_runs_the_tests_that_call_the_verb_by_name():
    """cli/__init__.py imports a verb's module only when the verb runs (STK-3765), so a test that calls
    `cli.main([..., "departure", ...])` reaches cli/departure.py through the verb's name, not an import."""
    spec = importlib.util.spec_from_file_location("select_tests", private(SCRIPT))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert "tests/test_departure.py" in mod.select(["src/mandately/cli/departure.py"], mod.Graph())


def test_a_test_in_a_package_is_imported_by_its_packages_name(tmp_path):
    """pytest imports tests/screens/test_x.py as `screens.test_x` (the folder holds an `__init__.py`), so `from test_x
    import` names tests/test_x.py alone: a change to the screen's test file runs no test of the other's (STK-3954:
    tests/screens/test_overview.py reached 76 test files through tests/test_overview.py's importers)."""
    mod, g = graph(tmp_path, {"tests/test_made.py": "X = 1\n", "tests/test_user.py": "from test_made import X\n",
                              "tests/screens/__init__.py": "", "tests/screens/test_made.py": "Y = 2\n"})
    assert mod.select(["tests/test_made.py"], g) == ["tests/test_made.py", "tests/test_user.py"]
    assert mod.select(["tests/screens/test_made.py"], g) == ["tests/screens/test_made.py"]


SCREEN = {
    "src/mandately/cli/admin.py": "PAGE = 'ui/src/screens'\n",        # names the folder: every screen's, not one's
    "ui/src/shell/Shell.tsx": "menu()\n",                           # the shell, no screen's
    "ui/src/screens/made/index.tsx": "export default function Made() {}\n",
    "ui/src/screens/made/screen.json": '{"name": "made"}\n',
    "src/mandately/admin/made.md": "## Made\n",
    "src/mandately/cli/made.py": "from mandately.cli import page\nSCREEN = page.Screen('made')\n",
    "src/mandately/cli/page.py": "STATIC = 'admin'\n",
    "tests/screens/__init__.py": "",
    "tests/screens/test_made.py": "PLACES = {}\n",
    "tests/test_made_reads.py": "from mandately.cli import made\n",
    "tests/test_made_script.py": "SCREEN = 'screens/made/index.tsx'\n",
    "tests/test_other_script.py": "SCREEN = 'screens/other/index.tsx'\n",     # another screen's: not made's
    "tests/test_folder.py": "SCREENS = 'ui/src/screens'\n",
    "tests/test_shell.py": "SHELL = 'ui/src/shell'\n",
    "tests/test_ui_kit.py": "SRC = 'ui/src'\n",
    "scripts/build_web.py": "PARTS = 'admin'\n",
    "tests/test_site.py": "BUILD = 'scripts/build_web.py'\n",
}


def test_a_screens_own_files_run_its_tests_the_guards_and_its_modules_tests_not_what_names_its_folder(tmp_path):
    """A screen's files (cli/page.py, STK-3954) run its test file, the guards (tests/test_admin.py, tests/test_ui_kit.py),
    the tests that import its module of cli/ and the tests that name the file itself; its `.md` also the tests of
    scripts/build_web.py. A test that names only ui/src/screens/ runs for none of a screen's files; the shell's run the
    tests that name its folder."""
    mod, g = graph(tmp_path, SCREEN)
    own = ["tests/screens/test_made.py", "tests/test_admin.py", "tests/test_made_reads.py", "tests/test_ui_kit.py"]
    assert mod.select(["ui/src/screens/made/index.tsx"], g) == sorted([*own, "tests/test_made_script.py"])
    for changed in ("ui/src/screens/made/screen.json", "tests/screens/test_made.py", "src/mandately/cli/made.py"):
        assert mod.select([changed], g) == own, changed
    assert mod.select(["src/mandately/admin/made.md"], g) == sorted([*own, "tests/test_site.py"])
    shell = mod.select(["ui/src/shell/Shell.tsx"], g)
    assert "tests/test_shell.py" in shell and "tests/test_made_script.py" not in shell


def test_a_made_up_screen_of_new_files_alone_runs_its_own_tests_and_the_guards(tmp_path):
    """The made-up screen of tests/test_admin.py (`MADE_UP`), added to a copy of this tree: its files run its own test
    file and the guards, and its part of the docs the tests of scripts/build_web.py too, never the whole suite."""
    import shutil
    from test_admin import MADE_UP, MADE_UP_NAME
    spec = importlib.util.spec_from_file_location("select_tests", private(SCRIPT))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    copy = tmp_path / "copy"
    for part in ("src", "tests", "scripts"):
        shutil.copytree(ROOT / part, copy / part, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    made = []
    for path, text in MADE_UP.items():
        path = path.replace("@N@", MADE_UP_NAME)
        (copy / path).parent.mkdir(parents=True, exist_ok=True)       # its folder of the app is new too
        (copy / path).write_text(text.replace("@N@", MADE_UP_NAME))
        made.append(path)
    subprocess.run(["git", "-C", str(copy), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(copy), "add", "-A"], check=True)
    g = mod.Graph(copy)
    got = mod.select(made, g)
    assert got == sorted({f"tests/screens/test_{MADE_UP_NAME}.py", "tests/test_admin.py", "tests/test_ui_kit.py",
                          *mod.select(["scripts/build_web.py"], g)}), got

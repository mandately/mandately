"""The names check (scripts/names_check.py, in scripts/check.sh's lint lane): no published file holds a name the private
names list holds, but in the files its line allows. Published is every tracked file `.publish-exclude` leaves in, as
scripts/publish.sh publishes them. Against a repository made in a temporary folder: made-up names only."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "names_check.py"


def repo(tmp_path: Path, files: dict[str, str]) -> Path:
    d = tmp_path / "repo"
    d.mkdir(parents=True)
    for name, text in files.items():
        (d / name).parent.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(text)
    for args in (["init", "-q"], ["add", "-A"]):
        subprocess.run(["git", "-C", str(d), *args], check=True)
    return d


def check(d: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(SCRIPT)], cwd=d, capture_output=True, text=True)


LIST = ("# names the public tree never holds\n"
        "orbitco\n"
        "jane doe        allow: LICENSE\n"
        r"/srv/orbit\b" "\n")


def test_a_published_file_that_names_a_listed_name_fails_with_where(tmp_path):
    d = repo(tmp_path, {".publish-names": LIST, ".publish-exclude": ".publish-names\n.publish-exclude\nprivate/\n",
                        "src/a.py": "x = 1\n# mined from OrbitCo's tool\n", "docs/b.md": "Run it in /srv/orbit on the box.\n",
                        "LICENSE": "Licensor: Jane Doe\n", "README.md": "Thanks, Jane Doe.\n",
                        "private/notes.md": "OrbitCo, Jane Doe, /srv/orbit\n"})
    got = check(d)
    assert got.returncode == 1
    assert got.stdout.splitlines()[:3] == ["README.md:1: jane doe", "docs/b.md:1: /srv/orbit\\b", "src/a.py:2: orbitco"]
    assert "3 lines in published files name what .publish-names lists" in got.stdout
    assert "LICENSE" not in got.stdout and "private/" not in got.stdout       # allowed there, and not published


def test_a_clean_tree_passes_and_the_public_tree_with_no_list_checks_nothing(tmp_path):
    d = repo(tmp_path, {".publish-names": LIST, ".publish-exclude": ".publish-names\n", "src/a.py": "x = 1\n",
                        "LICENSE": "Licensor: Jane Doe\n"})
    assert check(d).returncode == 0
    public = repo(tmp_path / "public", {"src/a.py": "# OrbitCo\n"})
    got = check(public)
    assert got.returncode == 0 and "no .publish-names here" in got.stdout


def test_the_publish_step_checks_a_tree_on_disk_against_the_tags_list(tmp_path):
    """scripts/publish.sh writes the tree it is about to publish out and hands it the tag's list: every file under the
    folder is published, so a name there fails with where, and the list there itself is refused."""
    tree = tmp_path / "published"
    for name, text in {"src/a.py": "x = 1\n", "docs/b.md": "Built at OrbitCo.\n", "LICENSE": "Jane Doe\n"}.items():
        (tree / name).parent.mkdir(parents=True, exist_ok=True)
        (tree / name).write_text(text)
    (tmp_path / "names").write_text(LIST)
    run = [sys.executable, "-I", str(SCRIPT), "--published", str(tree), "--names", str(tmp_path / "names")]
    got = subprocess.run(run, capture_output=True, text=True)
    assert got.returncode == 1 and got.stdout.splitlines()[0] == "docs/b.md:1: orbitco"
    (tree / "docs/b.md").write_text("Built for a team.\n")
    assert subprocess.run(run, capture_output=True, text=True).returncode == 0
    (tree / ".publish-names").write_text(LIST)
    got = subprocess.run(run, capture_output=True, text=True)
    assert got.returncode == 1 and ".publish-names is published" in got.stdout
    assert subprocess.run(run[:4], capture_output=True, text=True).returncode == 2       # a list is required


def test_a_list_that_is_published_is_refused(tmp_path):
    """The list itself must stay private: a tree that would publish it fails, since the check would print nothing of
    it and the public tree would show every name."""
    d = repo(tmp_path, {".publish-names": LIST, ".publish-exclude": "private/\n", "src/a.py": "x = 1\n"})
    got = check(d)
    assert got.returncode == 1 and ".publish-names is published: list it in .publish-exclude" in got.stdout


def test_a_binary_file_that_holds_a_listed_name_fails_too(tmp_path):
    """A published binary file is read byte for byte: a test's stored ledger once held the old example team's name
    where no text check looked (STK-3042)."""
    d = repo(tmp_path, {".publish-names": LIST, ".publish-exclude": ".publish-names\n", "src/a.py": "x = 1\n"})
    (d / "tests").mkdir()
    (d / "tests" / "ledger.db").write_bytes(b"SQLite format 3\x00\xff\xfe" + b"repo orbitco/web" + b"\x00" * 8)
    subprocess.run(["git", "-C", str(d), "add", "-A"], check=True)
    got = check(d)
    assert got.returncode == 1 and got.stdout.splitlines()[0] == "tests/ledger.db: orbitco (binary)"


def test_no_file_of_the_package_names_a_listed_name_published_or_not():
    """Mandately ships no team's own rules (STK-3325: the operating team's pack left `src/`, its tests read a fixture
    under tests/own/). Every tracked file under src/mandately/ is held to the list, those .publish-exclude keeps
    private included (each pack's standards.yml), and no exclude line hides a folder of src/: a team's own pack never
    comes back behind an exclude line."""
    import importlib.util

    from conftest import private
    listed = private(ROOT / ".publish-names")
    spec = importlib.util.spec_from_file_location("names_check", SCRIPT)
    nc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nc)
    rules = nc.names(listed.read_text())
    files = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--", "src/mandately"], check=True,
                           capture_output=True).stdout.decode().split("\0")
    hits = [f"{path}: {written}" for path in files if path and (ROOT / path).is_file()
            for written, rx, ok in rules if rx.search((ROOT / path).read_bytes().decode("latin-1"))
            and not nc.allowed(path, ok)]
    assert hits == []
    spec_lines = [ln.split("#", 1)[0].strip() for ln in (ROOT / ".publish-exclude").read_text().splitlines()]
    assert not [ln for ln in spec_lines if ln.startswith("src/") and "*" not in ln]

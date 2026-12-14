"""CI's parts by time and the suite run once (STK-5449): tests/conftest.py `parts` splits the units of a lane by a record
of their seconds, every part reading the same record; scripts/check.sh's tests lane with CHECK_PUBLISHED=1 runs the
published tree's tests and then, in this tree, only what that run could not settle (each case that skipped there or
read a private path, and each it did not collect); scripts/durations.py folds what a run measured into the next
record."""
from __future__ import annotations

import json
import os
import random
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT, parts, private

def _word(rng: random.Random, low: int, high: int, letters: str = "abcdefghijklmnopqrstuvwxyz") -> str:
    return "".join(rng.choice(letters) for _ in range(rng.randint(low, high)))


def _seconds(rng: random.Random) -> float:
    return rng.choice((0.0, 1.0, 900.0, rng.uniform(0, 900)))   # ties and the ends as well as any time between


def test_every_unit_lands_in_exactly_one_part_whatever_the_record_holds():
    """Every part reads the same record, so together the parts hold each unit once, a unit the record lacks included.
    Seeded cases of the standard library's `random`, not a property library: the test extra declares none (STK-5449)."""
    for seed in range(200):
        rng = random.Random(seed)
        units = list(dict.fromkeys(
            f"tests/test_{_word(rng, 1, 6)}.py" if rng.random() < 0.5 else
            f"tests/test_{_word(rng, 1, 3)}.py::test_{_word(rng, 1, 4)}[{_word(rng, 1, 5, 'abcdefghijklmnopqrstuvwxyz0123456789-')}]"
            for _ in range(rng.randint(0, 40))))
        n = rng.randint(1, 7)
        record = {u: _seconds(rng) for u in rng.sample(units, rng.randint(0, len(units)))}
        record |= {f"tests/test_gone{_word(rng, 1, 3)}.py": _seconds(rng) for _ in range(rng.randint(0, 3))}   # units no longer there
        split = parts(units, n, record)
        assert len(split) == n, seed
        assert sorted(u for p in split for u in p) == sorted(units), seed
        assert split == parts(list(reversed(units)), n, dict(reversed(list(record.items())))), seed   # the order read is no matter


def test_without_a_record_a_part_is_every_nth_unit_in_sorted_order_as_before():
    units = [f"tests/test_{c}.py" for c in "qwertyuiopasdfg"]
    for n in (1, 2, 3, 6):
        assert [sorted(p) for p in parts(units, n)] == [sorted(units)[k::n] for k in range(n)]


def test_with_a_record_the_parts_are_balanced_by_time():
    """Round robin by name put the two long files in one part; by time, the part with the most is the longest file."""
    record = {"tests/test_a.py": 300, "tests/test_b.py": 20, "tests/test_c.py": 290, "tests/test_d.py": 10,
              "tests/test_e.py": 30, "tests/test_f.py": 25}
    by_name = parts(record, 2)
    assert max(sum(record[u] for u in p) for p in by_name) == 620
    by_time = parts(record, 2, record)
    assert [sum(record[u] for u in p) for p in by_time] == [335, 340]
    assert parts(list(record) + ["tests/test_new.py"], 2, record)[0] == [      # the new file counts the median, 27.5 s
        "tests/test_a.py", "tests/test_new.py", "tests/test_b.py"]


def _project(tmp_path: Path) -> Path:
    """A project of three test files with this repo's conftest: a pass, a skip, an xfail, and a file of its own."""
    root = tmp_path / "proj"
    (root / "tests").mkdir(parents=True)
    (root / "tests" / "conftest.py").write_text((ROOT / "tests" / "conftest.py").read_text())
    (root / "pyproject.toml").write_text('[tool.pytest.ini_options]\ntestpaths = ["tests"]\n')
    (root / "tests" / "test_a.py").write_text(
        "import pytest\n\ndef test_pass():\n    pass\n\ndef test_skip():\n    pytest.skip('not in this copy')\n\n"
        "@pytest.mark.xfail(strict=True)\ndef test_xfail():\n    assert False\n")
    (root / "tests" / "test_b.py").write_text("def test_b():\n    pass\n")
    (root / "tests" / "test_c.py").write_text("def test_c():\n    pass\n")
    return root


def _env(**extra: str) -> dict[str, str]:
    """This process's environment for a run inside a test, without the lane's own settings: the tests lane on CI runs
    with CHECK_PUBLISHED and DURATIONS_* set, and a run here must not take them, nor write into the lane's folder; nor
    an xdist worker's marks, which this process holds when it is one."""
    keep = {k: v for k, v in os.environ.items()
            if k not in ("CHECK_PUBLISHED", "DURATIONS_FROM", "DURATIONS_DIR", "MANDATELY_TEST_HATCHET")
            and not k.startswith("PYTEST_XDIST_")}
    return {**keep, "PYTEST_ADDOPTS": "", **extra}


def _pytest(root: Path, *args: str) -> subprocess.CompletedProcess:
    env = _env(PYTHONPATH=str(ROOT / "src"))
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args], cwd=root, env=env,
                          capture_output=True, text=True, timeout=300)


def test_a_run_writes_each_units_seconds_what_skipped_and_what_it_collected_under_xdist(tmp_path):
    root = _project(tmp_path)
    done = _pytest(root, "-n", "2", f"--durations-to={tmp_path / 'seconds.json'}", f"--again-to={tmp_path / 'again'}",
                   f"--collected-to={tmp_path / 'collected'}", "--shard=1/2")
    assert done.returncode == 0, done.stdout + done.stderr
    seconds = json.loads((tmp_path / "seconds.json").read_text())
    assert sorted(seconds) == ["tests/test_a.py", "tests/test_c.py"]                  # its part
    assert (tmp_path / "again").read_text() == "tests/test_a.py::test_skip\n"         # an xfail is no skip
    assert (tmp_path / "collected").read_text().split() == [                         # all of it, before the part
        "tests/test_a.py::test_pass", "tests/test_a.py::test_skip", "tests/test_a.py::test_xfail",
        "tests/test_b.py::test_b", "tests/test_c.py::test_c"]


def test_after_the_published_tree_only_what_it_ran_again_and_what_it_did_not_collect_run_here(tmp_path):
    """tests/test_c.py was not collected there (a file the tree lacks, or skips whole at collection): it runs here, in
    its part; of tests/test_a.py only the case that skipped there; tests/test_b.py ran there and is not run again."""
    root = _project(tmp_path)
    there = tmp_path / "there"
    there.mkdir()
    (there / "collected").write_text("tests/test_a.py::test_pass\ntests/test_a.py::test_skip\n"
                                     "tests/test_a.py::test_xfail\ntests/test_b.py::test_b\n")
    (there / "again").write_text("tests/test_a.py::test_skip\n")
    ignored = root / "tests" / "integration" / "test_hatchet_made_up.py"     # ignored without its rehearsal stack
    ignored.parent.mkdir()
    ignored.write_text("def test_made_up():\n    pass\n")
    ran = {}
    for k in (1, 2):
        done = _pytest(root, "--collect-only", f"--shard={k}/2", f"--after-published={there}", "tests",
                       str(ignored.relative_to(root)))         # check.sh names each file the tree collected none of
        ran[k] = sorted(line for line in done.stdout.splitlines() if "::" in line)
    # a part reads what its own run there ran again (one file here for both): each takes it, and the rest once
    assert ran == {1: ["tests/test_a.py::test_skip", "tests/test_c.py::test_c"], 2: ["tests/test_a.py::test_skip"]}


# A published tree's project: `private/` and `.git` are what its .publish-exclude keeps out, so neither is here. Each
# case reads in one way; those named `test_reads_*` read a private path and go on without it, and must run again in
# the checkout; those named `test_keeps_*` read nothing private.
READS = {
    "tests/test_reads.py": """\
import glob
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHECKED = []


@pytest.fixture(scope="session")
def own_rows():
    return (ROOT / "private" / "rows.yml").read_text() if (ROOT / "private" / "rows.yml").exists() else ""


def test_reads_by_exists():
    if (ROOT / "private" / "rules").exists():
        CHECKED.append(1)


def test_reads_by_is_dir():
    assert 16 if (ROOT / "private").is_dir() else 10


def test_reads_by_os_path():
    assert not os.path.isfile(str(ROOT / "private" / "rows.yml")) or True


def test_reads_by_an_open_it_forgives():
    try:
        (ROOT / "private" / "claims.md").read_text()
    except FileNotFoundError:
        pass


def test_reads_by_a_listing():
    assert len(list(ROOT.glob("*.md"))) >= 0          # the tree's root holds private/: what it lists is less


def test_reads_git():
    subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True)


def test_reads_git_as_its_own_folder():
    subprocess.run(["git", "-C", str(ROOT), "log", "-1"], capture_output=True)


def test_reads_a_script_of_the_tree(tmp_path):
    subprocess.run(["true", str(ROOT / "scripts" / "x.sh")], cwd=tmp_path)


def test_reads_through_a_session_fixture_first(own_rows):
    assert own_rows == ""


def test_reads_through_a_session_fixture_set_up_already(own_rows):
    assert own_rows == ""


def test_keeps_a_missing_public_path_and_a_listing_of_its_own(tmp_path):
    assert not (ROOT / "docs" / "none.md").exists() and list(tmp_path.iterdir()) == []


def test_keeps_git_in_a_folder_of_its_own(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "status", "--short", "private/rows.yml"], check=True)


def test_keeps_an_open_of_a_public_file():
    assert (ROOT / "pyproject.toml").read_text()


def test_keeps_the_import_systems_listing_of_each_folder_on_its_path():
    import importlib.metadata
    os.utime(ROOT, (1, 1))                  # a new time: the import system lists the root again, not from its cache
    assert list(importlib.metadata.distributions())     # `python -m pytest` puts the tree's root on sys.path


def test_keeps_a_clone_by_its_address(tmp_path):
    subprocess.run(["git", "-c", "user.name=A", "clone", "-q", "file:///nowhere/x", str(tmp_path / "x")],
                   capture_output=True)
""",
    "tests/test_reads_at_import.py": """\
from pathlib import Path

ROWS = Path(__file__).resolve().parents[1] / "private" / "rows.yml"
PACK = ROWS.read_text() if ROWS.exists() else ""


def test_reads_at_import_one():
    assert PACK == ""


def test_reads_at_import_two():
    assert PACK == ""
""",
    "tests/test_lists_at_import.py": """\
from pathlib import Path

DOCS = sorted(p.name for p in Path(__file__).resolve().parents[1].iterdir())     # the root holds private/


def test_reads_by_a_listing_at_import():
    assert DOCS
""",
    "tests/test_keeps_at_import.py": """\
from pathlib import Path

DOCS = sorted(Path(__file__).resolve().parents[1].glob("docs/*.md"))


def test_keeps_a_listing_of_a_public_folder_at_import():
    assert DOCS == []
""",
}


def test_a_case_that_reads_a_private_path_in_the_published_tree_runs_again_in_the_checkout(tmp_path):
    """The class STK-5449's review found: a case that branches on a private path, not skipping through `private()`,
    passes in the published tree checking less. Whatever way it reads (a stat, an open it forgives, a listing, git, a
    script of the tree, a session fixture, at import), `--private-from` puts it among the cases the checkout runs
    again; a case that reads nothing private stays out, under xdist and without it."""
    root = _project(tmp_path)
    (root / "tests" / "conftest.py").write_text((ROOT / "tests" / "conftest.py").read_text())
    for name, text in READS.items():
        (root / name).write_text(text)
    (root / "docs").mkdir()
    listed = tmp_path / "publish-exclude"
    listed.write_text("# what the checkout keeps\nprivate/\nscripts/x.sh\n")
    want = sorted(f"{f}::{t}" for f, text in READS.items() if f.startswith("tests/test_")
                  for t in (line[4:].split("(")[0] for line in text.splitlines() if line.startswith("def test_reads_")))
    for xdist in ([], ["-n", "2"]):
        again = tmp_path / f"again{len(xdist)}"
        done = _pytest(root, *xdist, f"--private-from={listed}", f"--again-to={again}", *(f for f in READS))
        assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-2000:]
        assert sorted(again.read_text().split()) == want, xdist


def test_a_test_file_skipped_whole_at_collection_there_runs_whole_here(tmp_path):
    """A file that skips at collection in the published tree (`pytest.skip(allow_module_level=True)`, a module-level
    `importorskip`) leaves no case in that run's reports, and none of its ids among what it collected: the checkout
    runs each of its cases, in their part."""
    root = _project(tmp_path)
    (root / "tests" / "test_whole.py").write_text(
        "import os\nimport pytest\n\nif os.environ.get('PUBLISHED'):\n"
        "    pytest.skip('a private path is absent', allow_module_level=True)\n\n"
        "def test_one():\n    pass\n\ndef test_two():\n    pass\n")
    there = tmp_path / "there"
    there.mkdir()
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-n", "2",
                           f"--again-to={there / 'again'}", f"--collected-to={there / 'collected'}"], cwd=root,
                          env=_env(PYTHONPATH=str(ROOT / "src"), PUBLISHED="1"), capture_output=True, text=True,
                          timeout=300)
    assert done.returncode == 0 and "test_whole" not in (there / "collected").read_text(), done.stdout[-2000:]
    ran = set()
    for k in (1, 2):
        done = _pytest(root, "--collect-only", f"--shard={k}/2", f"--after-published={there}")
        ran |= {line for line in done.stdout.splitlines() if "::" in line} & {
            "tests/test_whole.py::test_one", "tests/test_whole.py::test_two"}
    assert ran == {"tests/test_whole.py::test_one", "tests/test_whole.py::test_two"}


def test_a_record_reaches_every_part_and_each_part_runs_its_own_share(tmp_path):
    root = _project(tmp_path)
    (tmp_path / "record.json").write_text(json.dumps({"tests/test_a.py": 50, "tests/test_b.py": 40,
                                                      "tests/test_c.py": 5}))
    got = []
    for k in (1, 2):
        done = _pytest(root, "--collect-only", f"--shard={k}/2", f"--durations-from={tmp_path / 'record.json'}")
        got.append(sorted({line.split("::")[0] for line in done.stdout.splitlines() if "::" in line}))
    assert got == [["tests/test_a.py"], ["tests/test_b.py", "tests/test_c.py"]]


def test_durations_folds_what_a_run_measured_into_the_record(tmp_path):
    script = private(ROOT / "scripts" / "durations.py")
    import importlib.util
    spec = importlib.util.spec_from_file_location("durations", script)
    durations = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(durations)
    (tmp_path / "tests").mkdir()
    for name in ("test_a.py", "test_b.py", "test_c.py"):
        (tmp_path / "tests" / name).write_text("")
    record = {"tests/test_a.py": 9.0, "tests/test_b.py": 4.0, "tests/test_gone.py": 7.0}
    published, here = {"tests/test_a.py": 2.5, "tests/test_c.py": 1.0}, {"tests/test_a.py": 0.5}
    assert durations.merged(record, [published, here], tmp_path) == {
        "tests/test_a.py": 3.0, "tests/test_b.py": 4.0, "tests/test_c.py": 1.0}


def test_the_tests_lane_runs_the_published_tree_then_here_only_what_skipped_there_and_the_files_it_lacks(tmp_path):
    """CHECK_PUBLISHED=1 on a public file and a private one: the public one runs in the published tree of HEAD (its
    seconds in `tests-1of1-published.json`), the private one here (`tests-1of1-here.json`), each once."""
    check = private(ROOT / "scripts" / "check.sh")
    public, own = "tests/test_names_check.py", "tests/own/test_people_own.py"
    private(ROOT / own)
    env = _env(CHECK_PUBLISHED="1", DURATIONS_DIR=str(tmp_path / "seconds"))
    done = subprocess.run(["bash", str(check), "tests", "1/1", public, own], cwd=ROOT, env=env, capture_output=True,
                          text=True, timeout=600)
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-2000:]
    assert "== the published tree's tests" in done.stdout and "== here: the" in done.stdout
    there = json.loads((tmp_path / "seconds" / "tests-1of1-published.json").read_text())
    here = json.loads((tmp_path / "seconds" / "tests-1of1-here.json").read_text())
    assert public in there and own not in there and own in here


def _clone_with(tmp_path: Path, files: dict[str, str]) -> Path:
    """A clone of this repository's HEAD with `files` committed: scripts/check.sh publishes the committed HEAD."""
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{ROOT}", str(clone)], check=True, timeout=300)
    for name, text in files.items():
        (clone / name).write_text(text)
    git = ["git", "-C", str(clone), "-c", "user.name=Test Person", "-c", "user.email=person@example.com"]
    subprocess.run([*git, "add", *files], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "the cases under test"], check=True)
    return clone


def test_the_tests_lane_runs_again_here_a_case_that_read_a_private_path_there_and_a_file_skipped_there_whole(tmp_path):
    """End to end, CHECK_PUBLISHED=1: a case that branches on a private path runs in the published tree and again here;
    a file that skips at collection where a private path is absent runs here; a case that reads nothing private, there
    only."""
    private(ROOT / "scripts" / "check.sh")
    log = tmp_path / "ran"
    where = "import os\nfrom pathlib import Path\n\nROOT = Path(__file__).resolve().parents[1]\n\n\n" \
            "def ran(name):\n    with open(os.environ['RAN_LOG'], 'a') as f:\n" \
            "        f.write(f\"{name} {'here' if (ROOT / '.publish-exclude').is_file() else 'there'}\\n\")\n"
    clone = _clone_with(tmp_path, {
        "tests/test_branches.py": where + "\n\ndef test_branches():\n    ran('branches')\n\n\n"
                                          "def test_plain():\n    assert 1 + 1 == 2\n",
        "tests/test_whole_there.py": where + "\n\nif not (ROOT / 'AGENTS.md').exists():\n    import pytest\n"
                                             "    pytest.skip('private', allow_module_level=True)\n\n\n"
                                             "def test_whole():\n    ran('whole')\n"})
    done = subprocess.run(["bash", "scripts/check.sh", "tests", "1/1", "tests/test_branches.py",
                           "tests/test_whole_there.py"], cwd=clone, capture_output=True, text=True, timeout=600,
                          env=_env(PYTHONPATH=str(clone / "src"), CHECK_PUBLISHED="1", RAN_LOG=str(log)))
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-2000:]
    # test_branches stats .publish-exclude, which the tree leaves out; test_plain reads nothing and runs there alone
    assert sorted(log.read_text().splitlines()) == ["branches here", "branches there", "whole here"]
    assert "2 passed" in done.stdout.split("== here:")[0] and "2 passed" in done.stdout.split("== here:")[1]


def test_a_published_tree_whose_test_fails_turns_the_tests_lane_red(tmp_path):
    """A case that passes here and fails in the published tree (it asks git, which the published tree has none of, as
    test_yamlio did on 2026-11-28, STK-4339) fails the lane with CHECK_PUBLISHED=1, and only then."""
    private(ROOT / "scripts" / "check.sh")
    clone = _clone_with(tmp_path, {"tests/test_asks_git.py": "from pathlib import Path\n\ndef test_asks_git():\n"
                                   "    assert (Path(__file__).resolve().parents[1] / '.git').exists()\n"})
    env = _env(PYTHONPATH=str(clone / "src"))
    run = ["bash", "scripts/check.sh", "tests", "1/1", "tests/test_asks_git.py"]
    here = subprocess.run(run, cwd=clone, env=env, capture_output=True, text=True, timeout=600)
    assert here.returncode == 0, here.stdout[-2000:]
    published = subprocess.run(run, cwd=clone, env={**env, "CHECK_PUBLISHED": "1"}, capture_output=True, text=True,
                               timeout=600)
    assert published.returncode == 1 and "test_asks_git" in published.stdout, published.stdout[-2000:]


def test_a_red_in_the_published_tree_is_named_at_the_lanes_end_after_the_run_here(tmp_path):
    """The run here prints after the published tree's, so the merge check's quote of the log's end (adapters/github.py
    `log_tail`) showed only its green count and named no case (main at 93d54347, STK-5683): the lane says the published
    tree's failures again, last."""
    from mandately.adapters.github import log_tail
    private(ROOT / "scripts" / "check.sh")
    clone = _clone_with(tmp_path, {
        "tests/test_asks_git.py": "from pathlib import Path\n\ndef test_asks_git():\n"
                                  "    assert (Path(__file__).resolve().parents[1] / '.git').exists()\n",
        "tests/test_skips_there.py": "from pathlib import Path\nimport pytest\n\n\n"   # as many as a part runs here
                                     "@pytest.mark.parametrize('n', range(1000))\ndef test_skips_there(n):\n"
                                     "    if not (Path(__file__).resolve().parents[1] / '.git').exists():\n"
                                     "        pytest.skip('no git')\n"})
    done = subprocess.run(["bash", "scripts/check.sh", "tests", "1/1", "tests/test_asks_git.py",
                           "tests/test_skips_there.py"], cwd=clone, capture_output=True, text=True, timeout=600,
                          env=_env(PYTHONPATH=str(clone / "src"), CHECK_PUBLISHED="1"))
    assert done.returncode == 1 and "== here:" in done.stdout, done.stdout[-3000:] + done.stderr[-2000:]
    tail = log_tail(done.stdout)
    assert "FAILED tests/test_asks_git.py::test_asks_git" in tail and "1 failed, 1000 skipped" in tail, tail


def test_every_part_of_a_run_reads_the_one_record_the_run_chose():
    """ci.yml: the `changes` job restores the record from the cache (or none) and hands it on as one artifact; every
    part of the tests and pages lanes balances by that file, and writes what it measured; the run on main folds them into
    the record and saves it under the path the next run restores."""
    import yaml
    ci = yaml.safe_load(private(ROOT / ".github" / "workflows" / "ci.yml").read_text())
    jobs = ci["jobs"]

    def uses(job, action):
        return [s for s in jobs[job]["steps"] if s.get("uses", "").startswith(action)]
    restore, = uses("changes", "actions/cache/restore@")
    handed, = uses("changes", "actions/upload-artifact@")
    assert handed["with"]["name"] == "durations"
    for lane in ("tests", "pages"):
        got, = uses(lane, "actions/download-artifact@")
        assert got["with"]["name"] == "durations"
        run = next(s for s in jobs[lane]["steps"] if "scripts/check.sh" in s.get("run", ""))
        assert run["env"]["DURATIONS_FROM"] == f"{got['with']['path']}/record.json" and run["env"]["DURATIONS_DIR"]
        sent, = uses(lane, "actions/upload-artifact@")
        assert sent["with"]["path"] == run["env"]["DURATIONS_DIR"]
    saved, = uses("durations", "actions/cache/save@")
    assert saved["with"]["path"] == restore["with"]["path"] and saved["with"]["key"].startswith(
        restore["with"]["restore-keys"].strip())
    assert jobs["durations"]["if"].count("push") == 1                  # main's run alone writes the record


def test_a_frame_is_taken_only_where_someone_reads_it(tmp_path, monkeypatch):
    """tests/stack_page.py `kept`: off CI a test's tmp_path keeps its frames for a person; on CI only MAND_SHOTS_DIR does,
    and a frame for any other folder is not taken."""
    from stack_page import kept
    collect = tmp_path / "shots"
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("MAND_SHOTS_DIR", raising=False)
    assert kept(tmp_path / "frames")
    monkeypatch.setenv("CI", "true")
    assert not kept(tmp_path / "frames")
    monkeypatch.setenv("MAND_SHOTS_DIR", str(collect))
    assert kept(collect) and not kept(tmp_path / "frames")

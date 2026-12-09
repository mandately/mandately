"""conftest's hang guard (`_hung`, STK-4349): a case that runs past HUNG seconds under xdist fails with its stack on its
short summary line, which the merge check's 800-character log tail keeps (adapters/github.py `log_tail`), a browser case
or any other (STK-4968: the publish lane's half of the suite was cancelled at its limit and its log named no case)."""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

HANGS = '''
import time

import pytest


def waits_for_a_page_that_never_answers():
    time.sleep(60)


@pytest.mark.MARK
def test_hangs():
    waits_for_a_page_that_never_answers()


@pytest.mark.MARK
def test_runs():
    pass
'''


@pytest.mark.parametrize("mark", ["pages", "plain"])     # a browser case, and one that is not (`plain` is no marker)
def test_a_hung_case_names_where_it_waits_on_its_short_summary_line(tmp_path, mark):
    pytest.importorskip("xdist")
    (tmp_path / "test_hangs.py").write_text(textwrap.dedent(HANGS).replace("MARK", mark))
    env = {**os.environ, "MANDATELY_TEST_HUNG_AFTER": "2", "PYTHONPATH": f"{ROOT / 'src'}{os.pathsep}{ROOT / 'tests'}",
           "CI": "true"}                                     # as on CI: the summary line's words are not cut to a width
    env.pop("PYTEST_ADDOPTS", None)
    run = subprocess.run([sys.executable, "-m", "pytest", "-p", "conftest", "-p", "no:cacheprovider", "-n", "1", "-q",
                          "-W", "ignore::pytest.PytestUnknownMarkWarning", "test_hangs.py"],
                         cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
    out = run.stdout
    assert run.returncode == 1, out + run.stderr
    summary = [ln for ln in out.splitlines() if ln.startswith("FAILED ")]
    assert len(summary) == 1, out
    assert summary[0].startswith("FAILED test_hangs.py::test_hangs - hung, still running after 2 s, at "), summary
    assert summary[0].endswith("test_hangs.py:13 test_hangs > test_hangs.py:8 waits_for_a_page_that_never_answers"), \
        summary
    assert "1 failed, 1 passed" in out.splitlines()[-1], out
    # under FAILURES, xdist's own words and every stack, the hung case's whole
    assert "worker 'gw0' crashed while running 'test_hangs.py::test_hangs': still running after 2 s" in out, out
    assert 'in waits_for_a_page_that_never_answers\n' in out and "--- the main thread" in out, out
    # the worker's stderr, the CI log's other copy
    assert "test_hangs.py::test_hangs is still running after 2 s: taken as hung." in run.stderr, run.stderr
    assert "test_hangs.py::test_hangs waits at: " in run.stderr, run.stderr

"""Which lanes a push to main runs (scripts/main_reuse.py): a lane its pull request ran in full and green on the same tree
is taken from there, and whatever it cannot tell runs every lane. Against GitHub's answers made here; the script is
private (.publish-exclude), so this skips in the published tree."""
from __future__ import annotations

import importlib.util

import pytest

from conftest import ROOT, private

SCRIPT = ROOT / "scripts" / "main_reuse.py"
SHA, HEAD, BEFORE = "a" * 40, "b" * 40, "c" * 40
LANES = ["changes", "lint", "tests (1/3)", "tests (2/3)", "tests (3/3)", "publish",
         *(f"pages ({k}/6)" for k in range(1, 7)), "ui", "pass", "check"]
EVERY = {"tests": "all", "publish": "true", "pages": "true", "ui": "true"}
TAKEN = {"tests": "none", "publish": "false", "pages": "false", "ui": "false"}


def job(name: str, conclusion: str = "success", at: str = "10:00") -> dict:
    return {"name": name, "conclusion": conclusion, "started_at": f"2026-12-16T{at}:00Z"}


GREEN = [job(name) for name in LANES]


def answers(*, tree: str = "t1", behind: int = 0, merged: str = SHA, jobs: list[dict] = GREEN) -> dict:
    """GitHub's answers by path. The other workflow's run holds a red `tests`: read, it would fail the tests lane."""
    return {
        f"commits/{SHA}/pulls": [{"number": 7, "merge_commit_sha": merged, "head": {"sha": HEAD}}],
        f"git/commits/{SHA}": {"tree": {"sha": "t1"}, "parents": [{"sha": BEFORE}]},
        f"git/commits/{HEAD}": {"tree": {"sha": tree}},
        f"compare/{BEFORE}...{HEAD}": {"behind_by": behind},
        f"actions/runs?head_sha={HEAD}&event=pull_request&per_page=100": {"workflow_runs": [
            {"id": 1, "path": ".github/workflows/ci.yml"}, {"id": 2, "path": ".github/workflows/pull-request.yml"}]},
        "actions/runs/1/jobs?filter=all&per_page=100": {"jobs": jobs},
        "actions/runs/2/jobs?filter=all&per_page=100": {"jobs": [job("tests", "failure")]},
    }


CASES = {
    "every lane green in full": ({}, TAKEN),
    "no publish lane, so the published tree's tests did not run": (
        {"jobs": [j for j in GREEN if j["name"] != "publish"]}, {**TAKEN, "tests": "all", "publish": "true"}),
    "no browser lane on the pull request": (
        {"jobs": [j for j in GREEN if not j["name"].startswith("pages")]}, {**TAKEN, "pages": "true"}),
    "five of the six browser parts": ({"jobs": [j for j in GREEN if j["name"] != "pages (6/6)"]}, {**TAKEN, "pages": "true"}),
    "a part red, then green on its re-run": ({"jobs": [*GREEN, job("tests (2/3)", "failure", "09:00")]}, TAKEN),
    "a part and the check red in their latest attempt": (
        {"jobs": [*GREEN, job("pages (3/6)", "failure", "11:00"), job("check", "failure", "11:00")]}, EVERY),
    "a title edit's run, which skips every lane": (
        {"jobs": [*GREEN, *(job(j["name"], "skipped", "12:00") for j in GREEN), job("check (title or body edit)", at="12:00")]},
        TAKEN),
    "the head holds another tree": ({"tree": "t2"}, EVERY),
    "the head lacks main's commit before it": ({"behind": 1}, EVERY),
    "no pull request merged as this commit": ({"merged": "d" * 40}, EVERY),
    "GitHub answers with an error": (None, EVERY),
}


@pytest.mark.parametrize("case", CASES)
def test_main_takes_a_lane_from_its_pull_request_only_when_it_ran_in_full_and_green_on_this_tree(case, monkeypatch,
                                                                                               capsys):
    spec = importlib.util.spec_from_file_location("main_reuse", private(SCRIPT))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    given, want = CASES[case]

    def get(path):
        if given is None:
            raise OSError("HTTP Error 502: Bad Gateway")
        return answers(**given)[path]

    monkeypatch.setattr(mod, "get", get)
    monkeypatch.setenv("GITHUB_SHA", SHA)
    assert mod.main() == 0
    out = dict(line.split("=", 1) for line in capsys.readouterr().out.splitlines())
    assert {k: out[k] for k in want} == want
    assert out["files"] == "" and out["parts"] == '["1/3","2/3","3/3"]'

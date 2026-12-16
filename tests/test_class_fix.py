"""A change for a repeat request names its class fix (STK-5622, core.review `class_fix`): a repeated class becomes a
rule row, and engine code only for a new kind, an adapter, a reply binding or a verifier (AGENTS.md, "Keeping the
engine general and lean", item 2; the control plane's docs/clean-sweep/review-2026-10-29/design.md:539-547). The
`review` tool refuses a pass of one that adds engine code (lifecycle.yml `repeats.engine`) until its builder's end note
says which, in a line `Class fix:`, and refuses `rule row` beside engine code; tests and docs alone need no line, nor
does a change that leaves the engine shorter, read net (STK-5854: STK-5800 was refused at +10 and -37). Of the
39 repeat requests not cancelled from 3 to 12 December 2026, 29 were fixed with engine code and nothing checked which
fix each was. Every name here is made up for the test."""
from __future__ import annotations

import dataclasses
import subprocess
from pathlib import Path

import pytest

from mandately.core import mcp, review, schema, tools
from fake_http import entry, issue
from test_mcp import DESCRIPTION, RUN, call, connect, posts, timeline
from test_review_check import claude_reviews  # noqa: F401 - the fixture: claude, the run's agent, reviews

SIGNATURE = {"signature": "repeat:src/mandately/core/asks.py: relayed"}
COVERS = "verifier: every ask relayed from a sub-issue, not only the two listed"
LISTED = ("Escape lines named `src/mandately/core/asks.py: relayed` 2 times in the last 14 days.\n\nEach escape:\n"
          "- board:WX-1: at 10:00 UTC on 18 November 2026.\n- board:WX-2: at 11:00 UTC on 18 November 2026.\n\n")
PLANNED = (LISTED + "## The class\nAn ask relayed from a sub-issue loses its reach.\n\n## Done when\n"
           "- A made-up ask relayed from a sub-issue reaches its person.\n\n" + DESCRIPTION.split("\n\n", 1)[1])


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> dict[str, Path | str]:
    """A repository whose main holds two engine files, and two commits on a branch: one adds 3 lines of engine code
    with a test and a doc, the other a test and a doc alone; and two more on branches of the second: one takes 4 lines
    out of the engine and edits one (+1, -5: `shorter`), one edits a line and adds one (+2, -1: `longer`)."""
    r = tmp_path / "mandately"
    (r / "src" / "mandately" / "core").mkdir(parents=True)
    git(tmp_path, "init", "-q", "-b", "main", str(r))
    git(r, "config", "user.email", "t@wexby.example")
    git(r, "config", "user.name", "T")
    (r / "src" / "mandately" / "core" / "asks.py").write_text("A = 1\n")
    (r / "src" / "mandately" / "core" / "gives.py").write_text("".join(f"G{i} = {i}\n" for i in range(6)))
    git(r, "add", ".")
    git(r, "commit", "-q", "-m", "main")
    git(r, "checkout", "-q", "-b", "agent/claude/wx-7")
    (r / "tests").mkdir()
    (r / "docs").mkdir()
    (r / "tests" / "test_asks.py").write_text("def test_a():\n    assert True\n")
    (r / "docs" / "asks.md").write_text("# Asks\n")
    git(r, "add", ".")
    git(r, "commit", "-q", "-m", "tests and docs")
    plain = git(r, "rev-parse", "HEAD")
    (r / "src" / "mandately" / "core" / "asks.py").write_text("A = 1\nB = 2\nC = 3\nD = 4\n")
    git(r, "commit", "-q", "-am", "engine")
    engine = git(r, "rev-parse", "HEAD")
    out = {"path": r, "plain": plain, "engine": engine}
    for name, text in (("shorter", "G0 = 0\nG5 = 'five'\n"), ("longer", "G0 = 'zero'\n" + "".join(
            f"G{i} = {i}\n" for i in range(1, 7)))):
        git(r, "checkout", "-q", "-b", f"agent/claude/wx-7-{name}", plain)
        (r / "src" / "mandately" / "core" / "gives.py").write_text(text)
        git(r, "commit", "-q", "-am", name)
        out[name] = git(r, "rev-parse", "HEAD")
    return out


def server(pol, repo, said: str = "", metadata: dict | None = SIGNATURE, folders=None, by: str = "a-bob",
           more: tuple = (), description: str = PLANNED):
    """claude's review run on WX-7, which Ann gave to bob to build, with the end note `said` on it from `by` (bob, the
    builder), then the comments `more` (actor type, id, text), the repeat request's signature in `metadata`, and its
    `description`, its plan's two sections filled (core.repeats `unplanned`)."""
    tl = [*timeline(), entry("g4", 15, "member", "u-ann", "assignee_changed",
                             details={"to_id": "a-bob", "to_type": "agent"}),
          *([entry("n1", 20, "agent", by, content=said)] if said else []),
          *(entry(f"m{i}", 30 + i, t, a, content=c) for i, (t, a, c) in enumerate(more))]
    one = issue("WX-7", 10, created=0, labels=[{"name": "impact-d"}], description=description,
                metadata=metadata or {})
    b, fake = connect(tl, extra={"/api/issues/WX-7": one, "/api/issues": lambda q: {"issues": [one]}},
                      description=description)
    ctx = tools.Context(policy=pol, board=b, env=RUN, repo="wexby/api", on=True,
                        folders=(repo["path"],) if folders is None else folders)
    return mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0"), fake


def said(out: dict) -> str:
    return out["content"][0]["text"]


def test_the_line_reads_back_its_fix_and_what_it_covers():
    assert review.fix_of(f"Note from claude: done.\n\nClass fix: {COVERS}") == (
        "verifier", "every ask relayed from a sub-issue, not only the two listed")
    assert review.fix_of("**Class fix:** `rule row`") == ("rule row", "")
    assert review.fix_of("Class fix: a new heal") is None                     # none of the five
    assert review.fix_of("The class fix: verifier, said mid-line.") is None
    assert review.fix_of("Class fix: adapter: Sentry\n\nClass fix: new kind: `waits`") == ("new kind", "waits")


def test_engine_lines_counts_what_a_commit_adds_to_engine_code_against_its_base_net(repo):
    """Net since STK-5854: STK-5800 took `give_work` out of the engine at f2546065 and edited the lines around it, +10
    and -37, and the gate read its 10 alone."""
    engine = ["src/mandately/*.py"]
    assert review.engine_lines([repo["path"]], repo["engine"], engine) == 3
    assert review.engine_lines([repo["path"]], repo["plain"], engine) == 0
    assert review.engine_lines([repo["path"].parent / "elsewhere", repo["path"]], repo["engine"], engine) == 3
    assert review.engine_lines([repo["path"].parent], repo["engine"], engine) is None     # no folder holds it
    assert review.engine_lines([repo["path"]], repo["shorter"], engine) == -4
    assert review.engine_lines([repo["path"]], repo["longer"], engine) == 1
    assert review.class_fix("WX-7", "WX-7", repo["shorter"], -4, ("rule row", "")) == ""
    assert review.class_fix("WX-7", "WX-7", repo["shorter"], -4, None) == ""
    assert "it adds 1 line of engine code, net of what it deletes there" in review.class_fix(
        "WX-7", "WX-7", repo["longer"], 1, ("rule row", ""))


def test_a_repeat_fix_with_engine_code_and_no_class_fix_line_is_refused(claude_reviews, repo):
    s, fake = server(claude_reviews, repo, said="Note from claude: done.")
    out = call(s, "review", {"issue": "WX-7", "sha": repo["engine"], "verdict": "pass"})
    assert out["isError"] and said(out).startswith(
        "Refused, nothing posted: WX-7 is work for the repeat request WX-7, it adds 3 lines of engine code, net of "
        "what it deletes there, and no line of its builder names its class fix. Its builder adds one line to its end note: `Class fix:")
    assert posts(fake, "/api/issues/WX-7/comments") == []
    out = call(s, "review", {"issue": "WX-7", "sha": repo["engine"], "verdict": "changes", "findings": ["Name it."]})
    assert not out.get("isError")                                       # only a pass is held
    s, _ = server(claude_reviews, repo, said="Note from bob: done.")    # one that leaves the engine shorter needs none
    assert not call(s, "review", {"issue": "WX-7", "sha": repo["shorter"], "verdict": "pass"}).get("isError")
    s, fake = server(claude_reviews, repo, said="Note from bob: done.\n\nClass fix: rule row: the gives' rows")
    assert not call(s, "review", {"issue": "WX-7", "sha": repo["shorter"], "verdict": "pass"}).get("isError")
    assert posts(fake, "/api/issues/WX-7/comments")[-1]["content"] == f"Review passed at `{repo['shorter']}`."
    s, fake = server(claude_reviews, repo, said="Class fix: rule row: the gives' rows")     # net +1 is still refused
    out = call(s, "review", {"issue": "WX-7", "sha": repo["longer"], "verdict": "pass"})
    assert out["isError"] and said(out).startswith(
        "Refused, nothing posted: WX-7 is work for the repeat request WX-7, it adds 1 line of engine code, net of what "
        "it deletes there, and its line says `rule row`, and a rule row adds no engine code.")
    assert posts(fake, "/api/issues/WX-7/comments") == []


def test_it_passes_with_a_class_fix_line_and_refuses_rule_row_beside_engine_code(claude_reviews, repo):
    s, fake = server(claude_reviews, repo, said=f"Note from claude: done.\n\nClass fix: {COVERS}")
    assert not call(s, "review", {"issue": "WX-7", "sha": repo["engine"], "verdict": "pass"}).get("isError")
    assert posts(fake, "/api/issues/WX-7/comments")[-1]["content"] == f"Review passed at `{repo['engine']}`."
    s, _ = server(claude_reviews, repo, said="Class fix: rule row: the asks' rows")
    out = call(s, "review", {"issue": "WX-7", "sha": repo["engine"], "verdict": "pass"})
    assert out["isError"] and "its line says `rule row`, and a rule row adds no engine code" in said(out)
    s, _ = server(claude_reviews, repo, said="Class fix: verifier")
    out = call(s, "review", {"issue": "WX-7", "sha": repo["engine"], "verdict": "pass"})
    assert out["isError"] and "its line says `verifier` and not what it covers beyond the times WX-7 listed" in said(out)


def test_only_the_builders_line_counts_never_the_reviewers_own_or_a_later_comment(claude_reviews, repo):
    """STK-5624's review: the Reviewer could pass its own gate by writing the line itself, and any later comment that
    a bot did not write overrode the builder's."""
    s, fake = server(claude_reviews, repo, said=f"Class fix: {COVERS}", by="a-claude")       # the Reviewer's own
    out = call(s, "review", {"issue": "WX-7", "sha": repo["engine"], "verdict": "pass"})
    assert out["isError"] and "no line of its builder names its class fix" in said(out)
    assert posts(fake, "/api/issues/WX-7/comments") == []
    s, _ = server(claude_reviews, repo, said=f"Class fix: {COVERS}")                          # the builder's
    assert not call(s, "review", {"issue": "WX-7", "sha": repo["engine"], "verdict": "pass"}).get("isError")
    s, _ = server(claude_reviews, repo, said=f"Class fix: {COVERS}",
                  more=(("member", "u-ann", "Class fix: rule row: the asks' rows"),
                        ("agent", "a-claude", "Class fix: rule row: the asks' rows")))
    assert not call(s, "review", {"issue": "WX-7", "sha": repo["engine"], "verdict": "pass"}).get("isError")
    s, _ = server(claude_reviews, repo, said="Note from bob: done.",
                  more=(("member", "u-ann", f"Class fix: {COVERS}"),))                          # nor a person's
    assert call(s, "review", {"issue": "WX-7", "sha": repo["engine"], "verdict": "pass"})["isError"]


def test_tests_and_docs_alone_or_other_work_need_no_line(claude_reviews, repo):
    s, _ = server(claude_reviews, repo)
    assert not call(s, "review", {"issue": "WX-7", "sha": repo["plain"], "verdict": "pass"}).get("isError")
    s, _ = server(claude_reviews, repo, metadata={"signature": "consent-parse"})   # no repeat request's work
    assert not call(s, "review", {"issue": "WX-7", "sha": repo["engine"], "verdict": "pass"}).get("isError")


def test_a_commit_in_no_repository_the_server_reads_needs_a_line_that_names_a_fix(claude_reviews, repo):
    s, _ = server(claude_reviews, repo, folders=())
    out = call(s, "review", {"issue": "WX-7", "sha": repo["engine"], "verdict": "pass"})
    assert out["isError"] and f"its engine code is unread here: {repo['engine'][:7]} is in no repository" in said(out)
    s, _ = server(claude_reviews, repo, said=f"Class fix: {COVERS}", folders=())
    assert not call(s, "review", {"issue": "WX-7", "sha": repo["engine"], "verdict": "pass"}).get("isError")


def test_a_pass_waits_for_the_requests_plan_to_name_its_class_and_a_done_when_beyond_the_listed_issues(
        claude_reviews, repo):
    """STK-5744: a repeat request's plan fills `## The class` and `## Done when` before any build, and the review sends
    back a change whose done-when names only the issues the request lists, with engine code or without."""
    filed = LISTED + "## The class\nWhat its times share.\n\n## Done when\nA check.\n"
    words = rules_of(claude_reviews, {"class": {"heading": "The class", "asks": "What its times share."},
                                      "done_when": {"heading": "Done when", "asks": "A check."}})
    s, fake = server(words, repo, said=f"Class fix: {COVERS}", description=filed)
    out = call(s, "review", {"issue": "WX-7", "sha": repo["plain"], "verdict": "pass"})
    assert out["isError"] and "its request's `## The class` and `## Done when` hold only the words it was filed " \
                              "with" in said(out)
    only = PLANNED.replace("- A made-up ask relayed from a sub-issue reaches its person.",
                           "- WX-1's ask reaches its person.\n- WX-2's ask reaches its person.")
    for sha in (repo["plain"], repo["engine"]):
        s, fake = server(claude_reviews, repo, said=f"Class fix: {COVERS}", description=only)
        out = call(s, "review", {"issue": "WX-7", "sha": sha, "verdict": "pass"})
        assert out["isError"] and said(out).startswith(
            "Refused, nothing posted: WX-7 is work for the repeat request WX-7, and each line of its request's "
            "`## Done when` names only issues it lists (WX-1, WX-2). Its plan writes under `## The class`")
        assert posts(fake, "/api/issues/WX-7/comments") == []
        assert not call(s, "review", {"issue": "WX-7", "sha": sha, "verdict": "changes",
                                      "findings": ["The done-when names only WX-1 and WX-2."]}).get("isError")
    s, _ = server(claude_reviews, repo, said=f"Class fix: {COVERS}")
    assert not call(s, "review", {"issue": "WX-7", "sha": repo["engine"], "verdict": "pass"}).get("isError")
    s, _ = server(claude_reviews, repo, metadata={"signature": "consent-parse"}, description=only)   # other work
    assert not call(s, "review", {"issue": "WX-7", "sha": repo["engine"], "verdict": "pass"}).get("isError")


def rules_of(pol, sections: dict):
    """`pol` with lifecycle.yml `repeats.sections` as `sections`."""
    return dataclasses.replace(pol, repeats=schema.over(pol.repeats, sections=sections))


def test_the_note_writes_the_class_fix_on_its_own_line(claude_reviews, repo):
    s, fake = server(claude_reviews, repo)
    out = call(s, "note", {"issue": "WX-7", "summary": "Done.", "class_fix": "a heal of its own"})
    assert out["isError"] and said(out).startswith("Refused, nothing posted: `class_fix` opens with one of rule row")
    assert not call(s, "note", {"issue": "WX-7", "summary": "Done.", "class_fix": COVERS}).get("isError")
    body = posts(fake, "/api/issues/WX-7/comments")[-1]["content"]
    assert body == f"Note from claude: Done.\n\nClass fix: {COVERS}"
    assert review.fix_of(body) == ("verifier", "every ask relayed from a sub-issue, not only the two listed")


def test_mand_mcp_reads_a_commit_in_its_own_repository_those_below_it_and_the_clones_beside_its_own(tmp_path):
    """An agent's run starts in a worktree of one clone, its other clones beside that clone (STK-5622: the Conductor
    reviews one repository's commits from a worktree of another's clone)."""
    from mandately.cli import mcp as mcp_cli
    clones = tmp_path / "repos"
    for name in ("product", "mandately"):
        git(tmp_path, "init", "-q", "-b", "main", str(clones / name))
        git(clones / name, "-c", "user.email=t@x", "-c", "user.name=T", "commit", "-q", "--allow-empty", "-m", "m")
    run = tmp_path / "run"
    git(clones / "product", "worktree", "add", "-q", str(run / "worktree"), "-b", "agent/claude/wx-7")
    got = mcp_cli.folders(run, run / "worktree")
    assert got[0] == run / "worktree" and {clones / "product", clones / "mandately"} <= {p.resolve() for p in got}

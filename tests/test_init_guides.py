"""`mand init`'s guides (STK-2735): which guides the team's agents follow, each taken from the team (a path or a
link) or written as a starter to fill in, and pointed at by a skill in `skills/<name>/SKILL.md`. The list is data in
the pack (`guides.yml`), so a pack can offer its own."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest
import yaml

from conftest import private_pack
from mandately import cli
from mandately.cli import init
from mandately.cli.local import CliError
from test_cli import fake_sources, repo, sh  # noqa: F401 - fixtures, used by name

ROOT = Path(__file__).resolve().parents[1]
PACKS = ROOT / "src" / "mandately" / "packs"
DEFAULT = init.load_guides(PACKS / "default")

def run_init(repo: Path, guides: str) -> None:
    """`mand init` in repo from an answers file for git only, with `guides` as its `guides` line."""
    f = repo.parent / "answers.yml"
    f.write_text(f"workspace: none\nrepos: [wexby/api]\nowner: [annsmith]\nguides: {guides}\n")
    assert cli.main(["-C", str(repo), "init", "--answers", str(f)]) == 0


def branch_files(repo: Path, rev: str) -> list[str]:
    return sh(repo, "git", "diff", "--name-only", f"{rev}~1", rev).split()


def from_file(tmp_path: Path, text: str, guides=DEFAULT, on_base=lambda p: False):
    f = tmp_path / "a.yml"
    f.write_text("repos: [wexby/api]\nowner: [ann]\n" + text)
    return init.Answers.from_file(f, guides, on_base, "main")


# --- the done-when, end to end ----------------------------------------------------------------------------------
def test_picking_design_system_and_testing_puts_both_starters_in_the_pull_request(repo, fake_sources, capsys):
    run_init(repo, "[design-system, testing]")
    out = capsys.readouterr().out
    log = sh(repo, "git", "log", "--format=%s", "origin/main..origin/mandately/init").splitlines()
    assert log[0] == "Mandately: the guides your agents follow" and len(log) == 4      # after the pack, answers, hook
    assert branch_files(repo, "origin/mandately/init") == [
        "design/tokens.json", "guides/testing.md", "skills/design-system/SKILL.md", "skills/testing/SKILL.md"]
    tokens = sh(repo, "git", "show", "origin/mandately/init:design/tokens.json")
    assert yaml.safe_load(tokens).keys() >= {"color", "type", "spacing"}
    skill = sh(repo, "git", "show", "origin/mandately/init:skills/design-system/SKILL.md")
    assert "- `design/tokens.json`" in skill and '"usage"' not in skill               # it points, never copies
    assert out.rstrip("\n").splitlines()[-1] == init.STARTERS                           # the last line


def test_a_path_gives_a_skill_that_points_at_it_and_no_starter(repo, fake_sources, capsys):
    (repo / "docs").mkdir()
    (repo / "docs/testing.md").write_text("# How we test\n")
    sh(repo, "git", "add", "docs")
    sh(repo, "git", "commit", "--quiet", "-m", "testing guide")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    run_init(repo, "{testing: ./docs/testing.md}")
    assert branch_files(repo, "origin/mandately/init") == ["skills/testing/SKILL.md"]
    skill = sh(repo, "git", "show", "origin/mandately/init:skills/testing/SKILL.md")
    assert "- `docs/testing.md`" in skill and "How we test" not in skill
    assert init.STARTERS not in capsys.readouterr().out


def test_with_no_guides_init_writes_none_and_no_extra_commit(repo, fake_sources, capsys):
    """STK-3080: guides are a default of none: the interview does not ask."""
    run_init(repo, "{}")
    log = sh(repo, "git", "log", "--format=%s", "origin/main..origin/mandately/init").splitlines()
    assert len(log) == 3 and log[0].startswith("Mandately: Claude Code's hook")
    assert not sh(repo, "git", "ls-tree", "-r", "--name-only", "origin/mandately/init", "skills", "guides", "design")
    assert init.STARTERS not in capsys.readouterr().out


def test_an_answers_file_takes_guides_and_refuses_one_the_pack_does_not_offer(repo, fake_sources, capsys):
    f = repo.parent / "answers.yml"
    f.write_text("workspace: none\nrepos: [wexby/api]\nowner: [annsmith]\n"
                 "guides: {testing: https://wiki.wexby.test/testing, copy-and-voice: }\n")
    assert cli.main(["-C", str(repo), "init", "--answers", str(f)]) == 0
    assert branch_files(repo, "origin/mandately/init") == [
        "copy/glossary.md", "copy/voice.md", "skills/copy-and-voice/SKILL.md", "skills/testing/SKILL.md"]
    assert "- https://wiki.wexby.test/testing" in sh(repo, "git", "show",
                                                    "origin/mandately/init:skills/testing/SKILL.md")
    assert capsys.readouterr().out.rstrip("\n").endswith(init.STARTERS)
    f.write_text("workspace: none\nrepos: [wexby/api]\nowner: [annsmith]\nguides: {style: docs/style.md}\n")
    assert cli.main(["-C", str(repo), "init", "--answers", str(f), "--branch", "again"]) == 1
    assert "`guides` names style, which is not a guide this pack offers" in capsys.readouterr().err
    f.write_text("workspace: none\nrepos: [wexby/api]\nowner: [annsmith]\nguides: {testing: docs/nope.md}\n")
    assert cli.main(["-C", str(repo), "init", "--answers", str(f), "--branch", "again"]) == 1
    assert "`guides.testing`: There is no docs/nope.md on main." in capsys.readouterr().err


# --- the answers file ------------------------------------------------------------------------------------------
def test_a_link_is_taken_as_given(tmp_path):
    a = from_file(tmp_path, "guides: {copy-and-voice: https://wiki.wexby.test/voice}\n")
    assert a.guides == {"copy-and-voice": "https://wiki.wexby.test/voice"}
    assert init.guide_files(DEFAULT, a) == {"skills/copy-and-voice/SKILL.md": init.skill_text(DEFAULT[1], a.guides[
        "copy-and-voice"])}
    assert "- https://wiki.wexby.test/voice\n" in init.skill_text(DEFAULT[1], "https://wiki.wexby.test/voice")


def test_a_path_that_is_not_there_is_named():
    g = DEFAULT[4]
    base = lambda p: p == "docs/testing.md"  # noqa: E731
    assert [init.guide_source(g, typed, base, "main")[1] for typed in (
        "docs/nope.md", "/home/ann/api/docs/testing.md", "../docs/testing.md")] == [
        "    There is no docs/nope.md on main. Give a path that is there, or a link.",
        "    /home/ann/api/docs/testing.md is a path on this machine. Give it from the top of this "
        "repository, such as docs/testing.md, or a link.",
        "    ../docs/testing.md leads outside this repository. Give a path inside it, or a link."]
    assert init.guide_source(g, "docs/testing.md", base, "main") == ("docs/testing.md", "")


def test_a_guide_already_on_the_base_is_refused_and_a_starter_never_replaces_a_file(tmp_path):
    there = {"skills/testing/SKILL.md", "copy/voice.md"}
    with pytest.raises(CliError, match="skills/testing/SKILL.md is already on main"):
        from_file(tmp_path, "guides: [testing]\n", on_base=there.__contains__)
    with pytest.raises(CliError, match="copy/voice.md is already on main"):
        from_file(tmp_path, "guides: [copy-and-voice]\n", on_base=there.__contains__)
    a = from_file(tmp_path, "guides: {copy-and-voice: copy/voice.md}\n", on_base=there.__contains__)
    assert a.guides == {"copy-and-voice": "copy/voice.md"}


def test_a_pack_that_adds_a_guide_is_offered_it(tmp_path):
    pack = tmp_path / "ours"
    shutil.copytree(PACKS / "default", pack)
    doc = yaml.safe_load((pack / "guides.yml").read_text())
    doc["guides"].append({"name": "on-call", "title": "on-call runbook", "description": "Load when something breaks.",
                          "starter": {"guides/on-call.md": "# On call\n\nWho is called, and how.\n\n_Fill in._\n"}})
    (pack / "guides.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    guides = init.load_guides(pack)
    a = from_file(tmp_path, "guides: [on-call]\n", guides=guides)
    assert set(init.guide_files(guides, a)) == {"guides/on-call.md", "skills/on-call/SKILL.md"}


def test_a_pack_without_a_guides_list_offers_the_default_one():
    pack = private_pack()
    assert not (pack / "guides.yml").exists()
    assert init.load_guides(pack) == DEFAULT


@pytest.mark.parametrize("guide,why", [
    ({"name": "Testing", "title": "t", "description": "d", "starter": {"t.md": "x"}}, "`name` takes lowercase"),
    ({"name": "t", "title": "", "description": "d", "starter": {"t.md": "x"}}, "`title` is empty"),
    ({"name": "t", "title": "t", "description": "d", "starter": {}}, "`starter` maps each file"),
    ({"name": "t", "title": "t", "description": "d", "starter": {"../t.md": "x"}}, "not a plain path"),
    ({"name": "t", "title": "t", "description": "d", "starter": {"skills/t/SKILL.md": "x"}}, "not a plain path"),
    ({"name": "t", "title": "t", "description": "d", "starter": {".mandately/people.yml": "x"}},
     "guide 1: the starter file .mandately/people.yml is in .mandately/, which holds your team's rules."),
    ({"name": "t", "title": "t", "description": "d", "starter": {"./.mandately/rules.yml": "x"}}, "not a plain path"),
    ({"name": "t", "title": "t", "description": "d", "starter": {".claude/settings.json": "{}"}},
     "guide 1: the starter file .claude/settings.json is where init adds the hook."),
    ([{"name": "a", "title": "a", "description": "d", "starter": {"guides/a.md": "x", "guides/shared.md": "x"}},
      {"name": "b", "title": "b", "description": "d", "starter": {"guides/shared.md": "y"}}],
     "guide 2: the starter file guides/shared.md is in the starter of a too. Give each guide its own files."),
])
def test_a_guides_list_init_cannot_offer_is_named(tmp_path, guide, why):
    (tmp_path / "guides.yml").write_text(yaml.safe_dump({"guides": guide if isinstance(guide, list) else [guide]}))
    with pytest.raises(CliError, match=re.escape(why)):
        init.load_guides(tmp_path)


# --- the pull request -------------------------------------------------------------------------------------------
def test_the_pull_request_counts_the_guides_commit_and_lists_each_guide():
    a = init.Answers(owner=["ann"], repos=["wexby/api"],
                     guides={"design-system": "", "testing": "docs/testing.md", "architecture": "https://w.dev/a"})
    body = init.pr_body(a, init.BoardFacts(), "default", True, DEFAULT)
    assert "This pull request has 4 commits:" in body
    assert "4. The guides your agents follow, as skills in `skills/`, with starters to fill in before you merge." in body
    assert ("| Guides | design system: a starter to fill in, testing guide: `docs/testing.md`, architecture guide: "
            "https://w.dev/a |") in body
    a.guides = {}
    assert "| Guides | none |" in init.pr_body(a, init.BoardFacts(), "default", True, DEFAULT)
    assert "has 3 commits:" in init.pr_body(a, init.BoardFacts(), "default", True, DEFAULT)


# --- the shipped lists ------------------------------------------------------------------------------------------
SPAN = re.compile(r"`([^`\n]+)`")
DASHES = ("—", "–")


def shipped() -> list[tuple[str, init.Guide]]:
    return [(p.parent.name, g) for p in sorted(PACKS.glob("*/guides.yml")) for g in init.load_guides(p.parent)]


def test_the_default_list_is_the_six_guides_in_order():
    assert [g.name for g in DEFAULT] == ["design-system", "copy-and-voice", "code-conventions", "architecture",
                                         "testing", "security-and-privacy"]
    assert set(DEFAULT[0].starter) == {"design/tokens.json"}
    assert set(DEFAULT[1].starter) == {"copy/voice.md", "copy/glossary.md"}
    assert all(set(g.starter) == {f"guides/{g.name}.md"} for g in DEFAULT[2:])


def test_every_shipped_guide_is_valid_and_its_starter_skill_names_only_the_files_it_writes():
    assert shipped()
    for pack, g in shipped():
        text = init.skill_text(g, "")
        head = yaml.safe_load(text.split("---\n")[1])
        assert head == {"name": g.name, "description": g.description}, (pack, g.name)
        assert g.title == g.title.lower(), (pack, g.name)      # its name: load_guides holds it to the schema
        assert set(SPAN.findall(text)) == set(g.starter), (pack, g.name)
        for path, body in g.starter.items():
            if path.endswith(".json"):
                yaml.safe_load(body)                                    # JSON parses as YAML
            else:
                assert "_Fill in._" in body, (pack, path)               # a blank to fill in


def words_a_person_reads() -> list[tuple[str, str]]:
    out = [(f"{pack}/{g.name}/{part}", t) for pack, g in shipped()
           for part, t in [("title", g.title), ("description", g.description), ("skill", init.skill_text(g, "")),
                           *g.starter.items()]]
    g = DEFAULT[4]
    out += [("starters line", init.STARTERS),
            *[(f"asked again: {typed}", init.guide_source(g, typed, lambda p: p == "guides/testing.md", "main")[1])
              for typed in ("", "/x.md", "../x.md", ".", "docs/nope.md")]]
    return out


def test_the_guides_words_have_no_dash_and_no_banned_word():
    """scripts/copy_lint.py reads no src/, so the words init writes and says are held to copy/ here."""
    banned = [w.strip() for w in (ROOT / "copy/banned.txt").read_text().splitlines()
              if w.strip() and not w.startswith("#")]
    rules = [(w, re.compile(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", re.I)) for w in banned]
    problems = []
    for where, text in words_a_person_reads():
        assert text, where
        problems += [f"{where}: a dash" for d in DASHES if d in text]
        if any(" - " in re.sub(r"^\s*- ", "", ln) for ln in text.splitlines()):
            problems.append(f"{where}: a spaced hyphen as a dash")
        problems += [f"{where}: {w}" for w, rx in rules if rx.search(text)]
    assert problems == []


def test_the_install_guide_names_the_default_list_and_how_to_add_a_guide():
    text = "".join((ROOT / "docs/getting-started" / f"{p}.md").read_text()      # its Set up, and its guides' page
                   for p in ("on-a-multica-you-run", "your-teams-machines"))
    assert "::: step Answer 3 questions" in text and "Answer 8 questions" not in text
    assert "8/8" not in text and "guides:" in text
    assert "`skills/<name>/SKILL.md` by pull request" in text and "pack's `guides.yml`" in text
    assert f"The pack lists {len(DEFAULT)}" in text

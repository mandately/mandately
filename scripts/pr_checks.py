#!/usr/bin/env python3
"""The public repository's checks on a pull request (.github/workflows/pull-request.yml, STK-5616), and the pull
requests a version's notes name (.github/workflows/released.yml). Standard library only, git on the PATH.

  python3 scripts/pr_checks.py signoff <base> <head>   each commit of base..head (merges aside) signed off by its author
  python3 scripts/pr_checks.py travel <base> <head>    nothing that may not reach public main: no AI line in a commit
                                                       message or a changed file, no agent's file, no workflow
  python3 scripts/pr_checks.py notes <version>         the numbers of the pull requests docs/reference/changelog.md's
                                                       section `## <version>` names as mandately/mandately#N, one a line

The squash message of a public merge is its commits' messages, so a line in any commit reaches public main; the
publish step refuses the same lines (the private repo's scripts/publish.sh, AI_LINE and AI_FILE below, held equal to
it by its tests). Exit 1 with each finding named, and a `::error::` line for GitHub's summary.
"""
import re
import subprocess
import sys
from pathlib import Path

# As scripts/publish.sh writes them (POSIX ERE, matched on each line, case aside): a message's co-author or
# "Generated with" line, and a file's AI co-author line. Each is written in two parts, so this file carries no line
# that publish.sh's own check of the published files refuses.
AI_LINE = r"^[[:space:]]*co-authored" r"-by:|generated with .*(claude|codex|copilot|chatgpt)"
AI_FILE = r"co-authored" r"-by:.*(claude|anthropic|codex|copilot|openai|\[bot\])"
# What an agent loads, which never travels: .claude/ and .mandately/ anywhere, CLAUDE.md and AGENTS.md anywhere,
# .mcp.json at the root; and of .github/ only the templates a contributor writes (the workflows are ours).
AGENT_FILE = re.compile(r"(^|/)(\.claude|\.mandately)/|(^|/)(CLAUDE|AGENTS)\.md$|^\.mcp\.json$")
GITHUB_OK = re.compile(r"^\.github/(pull_request_template\.md|ISSUE_TEMPLATE/[^/]+)$")
NOREPLY = "@users.noreply.github.com"
SIGNED = re.compile(r"^\s*signed-off-by:\s*(.*?)\s*<([^<>]+)>\s*$", re.I | re.M)
CHANGELOG = Path("docs/reference/changelog.md")


def ere(pattern: str) -> re.Pattern:
    return re.compile(pattern.replace("[[:space:]]", r"\s"), re.I)


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def commits(base: str, head: str, merges: bool) -> list[str]:
    return git("rev-list", "--reverse", *([] if merges else ["--no-merges"]), f"{base}..{head}").split()


def said(sha: str, fmt: str) -> str:
    return git("log", "-1", f"--format={fmt}", sha)


def name(sha: str) -> str:
    return f"{sha[:12]} {said(sha, '%s').strip()}"


def signoff(base: str, head: str) -> list[str]:
    """Each commit but a merge carries `Signed-off-by:` with its author's name and address, or that name with a
    GitHub noreply address."""
    found = []
    for sha in commits(base, head, merges=False):
        author, address = said(sha, "%an").strip(), said(sha, "%ae").strip().lower()
        ok = any(n == author and (a.lower() == address or a.lower().endswith(NOREPLY))
                 for n, a in SIGNED.findall(said(sha, "%B")))
        if not ok:
            found.append(f"{name(sha)}: no Signed-off-by line for its author, {author} <{address}>")
    if found:
        found.append("Sign off the last commit with `git commit -s --amend` (every commit: `git rebase --signoff "
                     f"{base[:12]}`), then push again with `git push --force-with-lease`.")
    return found


def travel(base: str, head: str) -> list[str]:
    """No commit message with a line publish.sh refuses, no changed file that carries one, no change to an agent's file
    and no change to .github/ but its templates."""
    found = []
    line, file_line = ere(AI_LINE), ere(AI_FILE)
    for sha in commits(base, head, merges=True):
        if any(line.search(ln) for ln in said(sha, "%B").splitlines()):
            found.append(f"{name(sha)}: its message carries a co-author or 'Generated with' line. Remove it with "
                         "`git commit --amend` (an older commit: `git rebase -i`), then push again: every public "
                         "commit is one person's")
    changed = git("diff", "--name-only", "--no-renames", f"{base}...{head}").split("\n")
    for path in filter(None, changed):
        if AGENT_FILE.search(path):
            found.append(f"{path}: an agent's file, which stays out of the public repository. Leave it out of the "
                         "pull request")
        elif path.startswith(".github/") and not GITHUB_OK.match(path):
            found.append(f"{path}: of .github/, a pull request changes the templates only. Open an issue for a "
                         "change to a workflow")
    added = git("diff", "--name-only", "--no-renames", "--diff-filter=AM", f"{base}...{head}").split("\n")
    for path in filter(None, added):
        data = subprocess.run(["git", "show", f"{head}:{path}"], check=True, capture_output=True).stdout
        if b"\0" in data:
            continue                                            # a binary file, as git grep -I leaves it
        if any(file_line.search(ln) for ln in data.decode("utf-8", "replace").splitlines()):
            found.append(f"{path}: carries an AI co-author line. Remove the line, then push again")
    return found


def notes(version: str) -> list[str]:
    """The pull requests the version's section of the changelog names, each once, in order."""
    text = CHANGELOG.read_text() if CHANGELOG.is_file() else ""
    match = re.search(rf"^## {re.escape(version)}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    numbers = re.findall(r"(?<![\w/.-])mandately/mandately#([1-9][0-9]*)(?![0-9])", match.group(1) if match else "")
    return list(dict.fromkeys(numbers))


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[0] in ("signoff", "travel"):
        found = (signoff if argv[0] == "signoff" else travel)(argv[1], argv[2])
        for f in found:
            print(f"::error::{f}")
        if not found:
            print(f"{argv[0]}: clean")
        return 1 if found else 0
    if len(argv) == 2 and argv[0] == "notes":
        print("\n".join(notes(argv[1])))
        return 0
    print(__doc__.split("\n\n")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

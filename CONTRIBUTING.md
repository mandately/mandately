# Contributing

Thank you for helping. These changes help most:

- A bug report with the command you ran, what it printed, what you expected and the output of `mand --version`.
  The bug template asks for each.
- A connection for another board or git provider. Read [src/mandately/adapters/README.md](src/mandately/adapters/README.md)
  first: it says what a connection must do and how to check it.
- A fix to the docs, where they say something the code does not do.

For a larger change, open an issue first, so we can agree on the approach before you write it.

## Set up

```bash
git clone https://github.com/mandately/mandately.git
cd mandately
python3 -m venv .venv
.venv/bin/pip install -e '.[test]'
.venv/bin/python -m pytest
```

Python 3.11 or newer, on Linux: GitHub runs the tests there, and on macOS many of them fail before you change
anything. Before you open a pull request, run the tests and the copy lint:

```bash
.venv/bin/python -m pytest
python3 scripts/copy_lint.py
```

On GitHub, each pull request runs the same checks: "How a change lands", below, says what each one reads and how to
fix it.

## Where things are

| path | what | licence |
|---|---|---|
| `src/mandately/core/` | events, rules, the ledger and the decisions: the contracts every other part builds on | Business Source License 1.1 |
| `src/mandately/adapters/` | the connections to a board and a git provider | Apache-2.0 |
| `src/mandately/cli/` | the `mand` command | Business Source License 1.1 |
| `src/mandately/evidence/` | removing credentials before anything is recorded, and the ledger's hash chain | Business Source License 1.1 |
| `src/mandately/baseline.py` | measuring a team's history once, before the watch | Business Source License 1.1 |
| `src/mandately/packs/` | the rules files a team starts from | Zero-Clause BSD (0BSD): your copy owes nothing |
| `tests/` | the tests | Business Source License 1.1 |

The core reads only its own events. It never imports a connection, and a connection never reaches into the core's
internals: each meets the other through `src/mandately/adapters/base.py` and `src/mandately/core/events.py`.

## What a change needs

- A test that fails without it and passes with it.
- Words a person reads follow [copy/voice.md](copy/voice.md) and [copy/glossary.md](copy/glossary.md). The copy lint
  checks the words in [copy/banned.txt](copy/banned.txt) and that there is no em-dash.
- One change per pull request, with a description of what it changes and why.

## How a change lands

1. **The checks.** Each pull request runs the checks in the table below, and each push runs them again. Until a pull
   request of yours has merged here, its runs start once the owner approves them.
2. **The trial.** We try your pull request's latest head against our private main: our review reads it, and when the
   review passes, our CI runs it. Our GitHub App then posts the review's findings and the CI result as one comment,
   and sets the check `mandately/trial` on that head. Until a pull request of yours has merged here, its trial starts
   once the owner has read the change.
3. **The review.** The owner reviews pull requests in a weekly sitting.
4. **The merge.** We merge with a squash, reading its message first. The commit on main is yours, with your sign-off,
   and it stays yours in every version after it.
5. **Main.** Our own work is published to main each night, so main is about a day behind it. A clash with our
   unpublished work is rare, and when one happens, we resolve it on our side. We rebuild the generated pages
   (`docs/**/*.html`, `site/*.html`) on our side too, so they can stay as they are in your pull request.
6. **The version.** Each version is built on top of main, then published to PyPI. Its notes in the
   [changelog](docs/reference/changelog.md) name each pull request it carries and its author. Each of those pull
   requests gets a comment, "Published in Mandately <version>", with a link to the notes.

| check | what it reads | how to fix it |
|---|---|---|
| tests | the tests on Python 3.11 and 3.15, without the browser cases and the 4 that hold a generated page to its source | run `.venv/bin/python -m pytest` on Linux, fix what fails, then push |
| copy | `scripts/copy_lint.py`: no em-dash and no banned word in public copy | run `python3 scripts/copy_lint.py`: it names the file, the line and the word |
| signoff | each commit signed off by its author, with the commit's address or your GitHub noreply address | `git rebase --signoff origin/main`, then `git push --force-with-lease` |
| travel | no co-author line in a commit message, no AI co-author line in a changed file, and no change to an agent's file (`AGENTS.md`, `CLAUDE.md`, `.claude/`, `.mandately/`, `.mcp.json`) or to `.github/` beyond the templates | reword the commit, or take the file out of the pull request, then push |

Each check's log names the commit or the file, and what to change. Each version's Change Date (`LICENSE`) is three
years from the day that version is first published.

Sign off each commit with `git commit -s`. The sign-off certifies the Developer Certificate of Origin
(https://developercertificate.org): you wrote the change, or have the right to submit it. By contributing, you license
your contribution to Qasim Khan, trading as Mandately, under the Apache License 2.0, and agree that it may be
distributed under the licence of the folder it changes, a later release's licence or a commercial licence. A pull
request whose commits are not signed off waits until they are.

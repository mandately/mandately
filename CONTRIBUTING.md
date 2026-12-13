# Contributing

Thank you for helping. These changes help most:

- A bug report with the command you ran, what it printed, what you expected and the output of `mand --version`.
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

On GitHub, each pull request runs the same tests on Python 3.11 and 3.15, and the copy lint. Two more checks read
its commits. Each commit is signed off by its author, with the commit's address or your GitHub noreply address. No
commit carries a co-author line or changes an agent's file (`AGENTS.md`, `CLAUDE.md`, `.claude/`, `.mandately/`,
`.mcp.json`) or a workflow. Each check's log names the commit and what to change. The generated pages
(`docs/**/*.html`, `site/*.html`) can stay as they are: we rebuild them when we carry your change into a version.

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

We merge a pull request with a squash, so the commit on main is yours, with your sign-off. Each version is built on
top of main. Its notes in the [changelog](docs/reference/changelog.md) name each pull request it carries and its author,
and each of those pull requests gets a comment with a link to the notes. Each version's Change Date (`LICENSE`) is
three years from the day that version is first published.

Sign off each commit with `git commit -s`. The sign-off certifies the Developer Certificate of Origin
(https://developercertificate.org): you wrote the change, or have the right to submit it. By contributing, you license
your contribution to Qasim Khan, trading as Mandately, under the Apache License 2.0, and agree that it may be
distributed under the licence of the folder it changes, a later release's licence or a commercial licence. A pull
request whose commits are not signed off waits until they are.

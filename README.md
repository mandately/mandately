# Mandately

Write down what your agents may decide.

Mandately keeps your team's rules for who may decide what, per kind of work, as files in your repository. We call
these rules the mandate. Your agents work inside it, and every decision is recorded on one ledger. The reports are
read from that ledger and nothing else.

## What it does today

- It reads a Multica board and GitHub repositories.
- The setup, `mand init`, asks 3 questions, then opens a pull request with your rules. Nothing runs until you merge
  it.
- In the watch week, Mandately records what your rules would decide, beside what your team decided. It changes
  nothing on the board or in git.
- The report, `mand report`, shows the week beside last week and your own baseline, measured from your history before
  Mandately.
- It runs on your machine and sends your code nowhere. It uses your own agent and model accounts.

## How it works

Your rules live in `.mandately/` and change by pull request, like code.

| file | what it holds |
|---|---|
| `people.yml` | who is accountable, who may say `release`, `go` and `ship`, which accounts are agents |
| `classes.yml` | the impact classes, from A (irreversible or external) to E (reading and reporting), and whose word each needs to start and to merge |
| `sensitive.yml` | paths that always need the owner's go |
| `lifecycle.yml` | the states a piece of work moves through, and which board status means which state |
| `connections.yml` | the board and the repositories Mandately reads, with no credentials |

Connections read your board and git and turn what happened into events. For each event, the rules give a verdict:
it may proceed, it needs a person's word, or it is refused. The verdict lands on the ledger with the rule and the
version it came from. In the watch week, the ledger also records whether what your team did agrees with the verdict.

## Install

```bash
pipx install mandately
```

This installs the latest version from PyPI. Main, here on GitHub, is published each night from our own work, ahead of
the next version: install a version to run Mandately, and build on main to contribute.

Then run the 4 steps below in the repository that will hold your rules. Read the install guide
([docs/getting-started/](docs/getting-started/index.md)) for what the machine needs, the access to give it and how to
keep the watch running.

```bash
mand init        # 3 questions, then a pull request with your rules
mand baseline    # after the merge: your history from git and the board
mand watch       # records each new event with what your rules say, changes nothing
mand report      # this week beside last week and your baseline
```

## Licence

Mandately is open core. The core is source available under the Business Source License 1.1: use it in production for
your own organisation and your clients, and each release becomes Apache-2.0 three years after it is published. The
connections in `src/mandately/adapters/` are open source under Apache-2.0, and the starter rules in
`src/mandately/packs/` are under the Zero-Clause BSD licence, so the rules you copy from them are yours. See
[LICENSE](LICENSE), [LICENSING.md](LICENSING.md) for common questions, and [TRADEMARKS.md](TRADEMARKS.md).

## Contributing and security

Read [CONTRIBUTING.md](CONTRIBUTING.md) to propose a change: it says how a change lands, from the checks to the version
that carries it. Read [SECURITY.md](SECURITY.md) to report a vulnerability in private.

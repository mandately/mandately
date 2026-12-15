# Mandately skill

Mandately lets a team write down who decides what, per kind of work, in rules files in `.mandately/`. This plugin is
one skill that shows the model how to work inside those rules, the mandate: alone where the rules allow, and with a
person at their edge.

## What it does

- Reads the brief for the issue it works on: the issue's state, its consent (the paths and keys the work may use), and
  the paths that always need the owner's go.
- Checks a path against the consent before it changes it.
- Asks a person only at the edge, in one shape: the question, why it is theirs, each reply and what it does, the one it
  recommends, and what happens with no answer.
- Files a step for what only a person can do, such as giving a secret, and never puts the secret in it.
- Ends with a note: what changed, what was checked and what stays unchecked.

## Who it is for

Small software teams who build with coding agents. They want their agents to go on alone inside written rules, and to
ask a person at the edge.

## Limits

- This plugin holds the skill only. Mandately's hook and its server, `mand mcp`, are in the full plugin, which installs
  from the repository:

  ```bash
  claude plugin marketplace add mandately/mandately
  claude plugin install mandately@mandately
  ```

- With `mand` on your machine (`pipx install mandately`), the skill reads the brief with `mand brief`. Without it, the
  model reads `.mandately/` and the issue itself, and asks on the issue.
- Mandately reads Multica boards and GitHub. It runs on your machine or on a server of yours, and sends your code
  nowhere.

## What it reads and sends

The plugin runs nothing and stores nothing: it is text the model reads. Where `mand` is installed, the skill runs it on
your machine, and `mand` reaches only the connections you set up, such as your board and GitHub, with the access you
gave it. Nothing goes to Mandately the company: no telemetry, no copy of your code or your ledger.

## Licence

The plugin is part of Mandately's source, under the Business Source License 1.1: read the
[licence](https://github.com/mandately/mandately/blob/main/LICENSE), and the
[licensing questions](https://github.com/mandately/mandately/blob/main/LICENSING.md) in plain words.

Read more on [mandately.dev](https://mandately.dev).

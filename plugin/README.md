# Mandately plugin

Mandately for the sessions people start by hand: the brief for the issue you work on, Mandately's tools, and a skill
that says how to work inside your team's mandate. The brief reads the rules merged on your repository's main branch
and the issue on your board.

## Install

You need `mand` on your PATH:

```bash
pipx install mandately
```

Then add the plugin to Claude Code:

```bash
claude plugin marketplace add mandately/mandately
claude plugin install mandately@mandately
```

It starts in your next session.

## What it adds

- A hook. After Claude Code compacts a conversation, it runs `mand brief` and puts the brief back: the issue the branch
  names, its state and consent, and the paths that always need the owner's go. On a machine without `mand`, it does
  nothing.
- Mandately's server, `mand mcp`: the tools `brief`, `bounds`, `ask`, `step`, `note` and `propose`, and the tools of
  the roles your rules name.
- The skill `mandately`: when to read the brief, check a path, ask a person or file a step.

In the watch week, the hook stays silent and each tool says your rules are not on yet. `mand init` writes the same hook
and server into a repository's `.claude/settings.json` and `.mcp.json`. In a repository that has them, the plugin adds
only the skill, and the brief comes twice after a compaction.

## What it reads and sends

The plugin runs nothing of its own: its hook and its server start `mand`, on your machine. `mand` reads your rules in
`.mandately/` and the connections you set up, such as your board and GitHub, with the access you gave it at setup. It
writes nothing in the watch week. After that, it writes only what your rules turn on in `connections.yml`, such as an
ask or a note on the issue, or the pull request `propose` opens. Nothing goes to Mandately the company: no telemetry, no
copy of your code or your ledger.

## Licence

The plugin is part of Mandately's source, under the Business Source License 1.1: read the
[licence](https://github.com/mandately/mandately/blob/main/LICENSE), and the
[licensing questions](https://github.com/mandately/mandately/blob/main/LICENSING.md) in plain words.

## Cursor

Cursor reads the same folder through `.cursor-plugin/plugin.json`: the server and the skill. It has no hook, so the
skill says to call `brief` again after a compaction.

## The skills-only archive

OpenAI's plugin directory, shared by Codex and ChatGPT, takes skills only: no hook and no local server. This writes
the archive for it:

```bash
plugin/scripts/codex_archive.sh
```

It writes `mandately-<version>-skills.zip` in the current folder: the manifest without the hook, and `skills/`.

Anthropic's directory takes the skill alone too, from a folder in the repository: `directory/` holds the manifest
without the hook, the listing's icon, the same skill and its own README. `tests/test_plugin.py` keeps them the same as
this folder's.

Read more on [mandately.dev](https://mandately.dev).

# Mandately plugin

Mandately for the sessions people start by hand: the brief for the issue you work on, Mandately's tools, and a skill
that says how to work inside your team's mandate. It reads the rules merged on your repository's main branch and the
issue on your board.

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

Read more on [mandately.dev](https://mandately.dev).

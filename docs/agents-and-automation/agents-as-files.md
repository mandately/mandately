# Agents as files

Each agent of your team is one file in your repository, `.mandately/agents/<agent>.md`, changed by pull request like
any other rule. A push makes your board's agents match those files. The accounts your agents act through are
`people.yml` `agents`, and another name your board uses for one of them is `people.yml` `aliases`.

<!-- figure: agents | Agents, Agents: each agent once, from its file, your register and your board, with its runs and cost. -->

## Three layers

1. **The system.** Each run starts on one issue, and the issue carries its consent and your rules. Your board records
   who took the work, when each run started and ended, and what it cost, and the watch reads those records. Your rules
   decide at the release and at the merge check.
2. **Mandately's tools.** An MCP server gives each agent tools for what only the agent can do: read its brief, check
   a path, ask a person, file a step for a person, leave a note, propose a change to a skill or a doc, read what waits
   on a person, review a change (for the Reviewer), file a plan, explain a difference the watch judged, sort a
   finding no heal fixed (for the doctor), and run a red change's failed jobs again. An agent decides whether to call a tool, so the tools remind and the merge
   check enforces.
3. **Short instructions.** Each agent's definition is a file in your repository, changed by pull request. It points
   the agent at the tools, and it is never the only guard.

## Your agents' definitions

Each agent has one file in `.mandately/agents/`, named in lower case:

```markdown title=".mandately/agents/builder.md"
---
name: Builder
role: Builds what an issue asks, inside its consent.
model: claude-sonnet-5
skills: [testing]
zone: build
---
You work on the issue your board gives you. Start with `brief`, naming your issue.
```

| key | what it sets |
|---|---|
| `name` | the agent on your board, by its name |
| `role` | one line, the agent's description on the board |
| `model` | the model the board runs it on; without it, the board's default |
| `skills` | the skills it gets, by name; without it, it keeps the skills it has, except your team's own: read [Which agents hold a skill](skills.md#which-agents-hold-a-skill) |
| `zone` | where it runs, a zone of `zones.yml` |

The text after the second `---` is the agent's instructions, sent as written. `mand init` writes a short one for each
agent you name, on your board or to be made there. A change to a file is a change to your rules, so it needs the
owner's go.

After a change merges:

```bash
mand agents check
mand agents push
```

The check lists each agent as up to date or says what differs, and changes nothing. It also names an agent your board
lacks, and one without Mandately's server. The push updates the agents of the same name on your board. It gives each one
Mandately's server and the skills in `skills/` that its file names. It needs `writes: true` for the board, and the
rights [Mandately's tools](mandatelys-tools.md#add-mandately-s-tools-to-multica) names.

An agent your board lacks, the push makes on the Claude Code runtime of your workspace that is online. Every member
of your workspace may give it work. When more than one is online, name the one with `--runtime`: it must run Claude
Code and be online. `mand init` writes a file for each agent you name that your board lacks yet, so a new workspace
gets its agents this way.

An agent your board has under another name is never made a second time. When `people.yml`'s `aliases` give the file's
name that agent's id, or the board's name is the file's name with a note in brackets after it, such as
`Conductor (Claude Opus 5.5)`, the check and the push name it and leave it as it is. Rename it on your board, or name
it the same in its file, then push again.

The push sends only the files merged on main, so each change has its pull request and the owner's go. To check the
files in `.mandately/` before they merge, run `mand agents check --unmerged`.

Each push goes on the ledger with its version, 12 characters that change when anything the board gets changes, and the
commit it came from. Each agent's run then records the version its agent had when the run started.

## Push from the app

On your stack's page, Agents shows each agent once: from its file, from a role of your register that names it, or from
your board. An agent that differs from its file says so. Push to the board does for that one agent what
`mand agents push` does, and asks first, as a word does. The ledger records the push as yours. It needs
`writes: true` under `board` in `connections.yml`, and a right in `people.yml`. Read [The app](../workspace-management/the-app.md#agents-2).

## Read more

- [Roles](roles/index.md): the roles your agents act as, and how many items each takes at once.
- [Skills](skills.md): what your agents hold, given by their files.
- [Mandately's tools](mandatelys-tools.md): add the tools to each agent, by hand before your rules are on.
- [`agents`](../workspace-management/people-and-rights.md#agents) and [`aliases`](../workspace-management/people-and-rights.md#aliases): the accounts in `people.yml`.

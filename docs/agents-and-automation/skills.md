# Skills

A skill tells your agents how your team does one kind of work. Each is a folder in your repository,
`skills/<name>/SKILL.md`, and an agent holds it while its file in `.mandately/agents/` names it under `skills`. A skill
changes by pull request, and the default pack's `go_paths` in `sensitive.yml` make every change wait for the owner's go.

<!-- figure: skills | Agents, Skills: each skill of your team, the agents whose file names it, and the version your board holds. -->

## Your team's skills

A skill tells an agent how your team does one kind of work, such as how you test or where your design system lives.
Your skills live in your repository, one folder each, in the open Agent Skills format that Claude Code and Codex
read:

```markdown title="skills/testing/SKILL.md"
---
name: testing
description: Load before you change code. Says how this team tests a change before it merges.
---
Run the tests for what you touched. The full suite runs in CI.
```

The `name` is the folder's name, in lower case letters, digits and single hyphens. The `description` tells an agent
when to load the skill. The other text files in the folder go with it, except those whose name starts with a dot. The
guides `mand init` writes are skills like this one.

Mandately also reads the skills in `.claude/skills/`, where Claude Code loads a repository's skills, in the same
format. Keep each skill where your sessions load it: a change to one is a pull request in its own folder. A name in
both folders is a mistake, which `mand skills check` names. A file directly in either folder, outside a skill's own
folder, is no skill.

### How a skill reaches your agents

1. A skill changes by pull request. In the default pack, `skills/*` and `.claude/skills/*` always need the owner's
   go: a skill is an instruction to every agent that holds it.
2. After it merges, `mand skills push` makes each skill a skill of your Multica workspace, or updates it.
3. The same push gives each skill to the agents whose definition names it under `skills`, and to no other agent.

Your schedule runs the push every 10 minutes, as the Mandately account. A pass that finds nothing changed writes
nothing. Multica lets only an agent's owner or a workspace admin change which skills the agent holds, so what one pass
carries depends on that account:

- **An admin of your workspace**, as the [install guide](../getting-started/on-a-multica-you-run.md#a-multica-account-for-mandately) recommends: a
  merged skill, and who holds it, is in an agent's next run within one pass. The owner's go on the pull request is the
  consent, so the pass carries out only what merged.
- **A plain member**: the content of every skill still reaches the board on each pass. Who holds a skill waits for a
  push by an admin or the agent's owner: `mand skills push` or `mand agents push`, signed in as one of them. The pass
  names the agents that wait once, and again only when they change.

To check or push by hand:

```bash
mand skills check
mand skills push
```

The check lists each skill as up to date or says what differs, and changes nothing. The push sends only the skills
merged on main, and names each agent it gave a skill to or took one off:

```text title="Output"
testing: pushed version 3f2a9c1b7d40.
testing: given to builder, taken off scout.
```

The push needs `writes: true` for the board, like `mand agents push`. With writes off, it lists what it would send
and pushes nothing. To check the files in `skills/` before they merge, run `mand skills check --unmerged`.

On your stack's page, Agents pushes one agent with Push to the board, and changes a skill's text as a pull request with
Change its text: read [The app](../workspace-management/the-app.md#agents).

### Which agents hold a skill

Your agents' definitions decide. An agent holds one of your skills only while its file names it under `skills`.

- An agent whose file has no `skills` key, or that has no file, holds none of your skills. It keeps your workspace's
  other skills.
- A skill given by hand in Multica to any other agent is taken off at the next push.
- When a skill leaves `skills/`, the push takes it off every agent. It stays in your workspace until someone deletes it
  in Multica.
- `mand agents push` gives your skills by the same files, so a change to an agent's file and its push carry who holds a
  skill. A skill merged in `skills/` that is not on your board yet goes there in the same push. It refuses a file that
  names a skill that is in neither your workspace nor `skills/`.

Each push goes on the ledger with each skill's version, the commit it came from and the agents holding it on the board.
An agent that waits for a skill is not among them until it holds it. Each agent's run then records the version of each
skill its agent held when the run started.

### Why not `.claude/skills`

Multica starts each run in its own folder, with your repository beneath it, so a run never loads your repository's
`.claude/skills`. The push puts your skills where Multica gives them to each run. Sessions people start by hand in your
repository keep reading the skill files there, as before: the push changes nothing in git.

## Skills and docs come in through one door

An agent, or a person in their own session, may learn something a skill or a doc should say. The `propose` tool turns
it into a pull request. Nothing writes a skill or a doc on main directly.

The merge check decides that pull request like any other change, with your rules. The default pack lists `skills/*`
and `.claude/skills/*` under `go_paths` in `.mandately/sensitive.yml`, so every skill waits for the owner's go. An install made before that
line lacks it, and `mand upgrade` names it for you to add by pull request. A doc merges as its issue's class says.
The file must also be inside the issue's consent. A file outside it fails the merge check until a person adds a scope
line for it to the issue's consent.

The `propose` tool refuses, with the reason, and changes nothing when:

- the path is outside `skills/` and `docs/`, or leaves your repository's folders with `..` or a leading `/`
- the path is `.mandately/heals.yml` and the run's agent acts as no role that may `heal`: only the doctor proposes a
  heal row this way
- the text or the why looks like it holds a credential
- your rules name no git connection, or its writes are off
- the run is on another issue

It needs `writes: true` for your git connection, and a token that may write contents and pull requests. The pull
request is opened as the git login on the machine that runs the server. A second proposal of the same text for the
same file is refused while the first one's branch is there.

## Read more

- [Agents as files](agents-as-files.md): an agent's `skills` key, and its push.
- [Mandately's tools](mandatelys-tools.md): `propose`, which turns what an agent learned into a pull request.
- [`go_paths`](../reviews/the-owners-paths.md): the owner's paths, where every skill sits.

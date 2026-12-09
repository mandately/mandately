# Your team's machines

Mandately runs on your server, and your agents run where the daemon runs them. Two things reach further. A step
only a person can do runs on that person's own machine. Guides and skills reach your agents on every run.

The rules this page reads:

- `steps` in [`connections.yml`](../integrations/multica.md#its-settings): the metadata that marks a step only a person can
  do.
- `guides` in the pack's `guides.yml`: the guides `mand init` offers.
- `skills` in [each agent's file](../agents-and-automation/agents-as-files.md#your-agents-definitions): the skills that agent gets.

Each person who does a step only a person can do, such as signing in to a service, needs Mandately on their own
machine. On each person's machine:

<!-- if released -->
```bash
pipx install mandately
mand runner steps
```

The second line works through the steps that wait for that person, one at a time, each on their yes.
<!-- else -->
::: note
Mandately is not released yet. Once it is, `pipx install mandately` installs it, and `mand runner steps` works through
the steps that wait for that person.
:::
<!-- end -->

Sessions people start by hand in your repository get the same brief and tools as your agents, from two files the
setup adds: Claude Code's hook and `.mcp.json`. Each person needs only `mand` installed. [Read how they
work](../agents-and-automation/the-wake-hook-and-the-brief.md#sessions-people-start-by-hand).

## Guides for your agents

Your rules say who decides. Guides say how the work is done, such as your design system or how your team tests.
With them, your agents get the work right without asking. `mand init` does not ask about them: it assumes none, and
says so in the pull request. A team that wants some names them in an answers file (`mand init --answers`), under
`guides`, from the pack's list:

```yaml title="answers.yml"
guides:
  testing: docs/testing.md          # a path on main, or a link
  design-system: ""                 # empty: a starter to fill in
```

The pack lists 6: the design system, a copy and voice guide, code conventions, an architecture guide, a testing guide
and a security and privacy guide. Pick only the ones your team needs: a backend team may skip the design system.

- **A path or a link**: `mand init` writes `skills/testing/SKILL.md`, a skill that points at your guide and never
  copies it. A path must be on your main branch. A link is taken as you give it.
- **An empty value**: `mand init` writes a starter beside the skill: files with blanks and a line on what goes in each. The
  design system's is `design/tokens.json`, with colour, typography and spacing. The copy and voice guide's are
  `copy/voice.md` and `copy/glossary.md`. Each of the others is one file in `guides/`, such as `guides/testing.md`.
  Fill in the blanks before you merge the pull request.

The skills use the open Agent Skills format. A guide already in `skills/` on your main branch is left off the list,
and a starter never replaces a file you have. Every agent in the pull request gets each guide you pick, since a guide
is for any agent whose work it covers. `mand init` names each guide in each agent's file.

To add a guide later, add its `skills/<name>/SKILL.md` by pull request. Once it merges, the agents whose definition
names it get it on the next pass of `mand skills push`, when the Mandately account is a workspace admin. To offer a
guide in the list, add it to a pack's `guides.yml`. A guide takes a `name` and a `title`, which the list shows. Its
`description` tells an agent when to load it, and its `starter` holds each starter file by its path, with its text.

### Skills for each role

Each board agent in the pull request gets the skills of the role it acts as. Mandately's default pack holds 5,
in the same open format:

| Skill | For | What it holds |
|---|---|---|
| `ways-of-working` | every agent | The rules for every piece of work: fix the class of a defect, show the evidence, ask rarely and completely. |
| `release-gates` | the Conductor | The ship brief, and how to read a deploy's result. |
| `triage` | Ops | How to go from a symptom to its cause, and the note on the incident. |
| `testmap` | the Reviewer and builders | Which check covers which change. Fill in its map before you merge. |
| `box-check` | the Conductor, the Reviewer and builders | How to write a test box check and read its verdict. |

An agent acts as a role when it has the name your roles give that role's agent, such as Ops. An agent that acts as no
role is a builder. `mand init` names its skills under `skills` in each agent's file. It writes each skill an agent gets
to `skills/<name>/`, in the same commit as the guides. A skill already in `skills/` on your main branch stays as it is.

An agent's file lists all its skills, and `mand agents push` takes off any skill the agent holds that its file leaves
out. So `mand init` reads the skills each agent holds on your board now and names them in its file, beside its role's
skills and your guides. The first push after you merge only adds skills. When the board's agents could not be read,
the pull request names the agents whose skills are missing from their files. Add them before you merge.

Once you merge, `mand skills push` gives each skill to the agents whose file names it.

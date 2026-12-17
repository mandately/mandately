# The plugin's directory listings

The words each directory's submission form asks for, one section per directory. Each field goes by the form's own
name, with its limit where the form gives one. A text to paste is in a block. Each claim is checked against Mandately's
claims list before it changes here.

## Anthropic's directory

Page: `claude.ai/directory/manage`, from a paid claude.ai plan, with the GitHub account connected on claude.ai. Select
**Submit new**, then **Plugin bundle**.

The directory takes the skill alone, from `plugin/directory/`: from an organisation Anthropic has not verified, it
refuses hooks of any type, a server that runs on the user's machine, and scripts (its validation of `plugin/`, 15
December 2026). There is no form to ask for that status. Its policy check also refuses text that tells the user or the
model to add a server the plugin does not declare (its review of version 0.1.2, 16 December 2026): the folder names the
full plugin, never its install command or the server's command. The folder holds the manifest without the hook, its
icon, the skill and a README, and `tests/test_plugin.py` keeps them the same as the full plugin's and holds that rule.

### Source

**Repository**

```text
mandately/mandately
```

**Plugin path**

```text
plugin/directory
```

**Branch or tag**

```text
main
```

Select **Validate**. The folder carries a README of more than 40 words, the `license` field in `plugin.json`, and a
512 px square icon at `.claude-plugin/icon.png`, which becomes the listing's icon the first time the plugin is saved or
submitted.

### Listing details

Nothing to type: the form reads them from `plugin/directory/.claude-plugin/plugin.json` and
`plugin/directory/README.md`. The name is
`mandately`, the short description is the manifest's `description`, and the README is the listing's description. A
change to either is a pull request here, then a new version.

### Data handling

Four questions, each a choice to select, with no text to type (the form as read on 15 December 2026).

**Does the plugin read or store personal data (names, emails, addresses)?** Select **Reads only**. The plugin is one
skill, text the model reads. Where the team has installed `mand`, the skill runs `mand brief`, which reads the team's
issues and comments through the connections they set up, such as their board and GitHub, and these hold the team's
names. The brief writes nothing (`src/mandately/cli/check.py` `brief`).

**Does any skill send data to a service other than the declared connectors?** Select **No**. `mand` reaches only the
connections the team set up, with their own access. Nothing goes to Mandately the company: no telemetry, no copy of the
team's code or ledger.

**How long does your service retain data received from Claude?** Select **Not retained**. No service of ours receives
anything, and the plugin keeps nothing.

**Is the plugin intended for users under 18?** Select **No**.

### Compliance

**Contact email**

```text
hello@mandately.ai
```

Read and select the 4 acknowledgements.

### Review and submit

**How new versions reach the directory**: GitHub push webhook, the default. **Set up push updates** needs admin
access to the repository on GitHub.

**Auto-publish passing versions**: on, so a version that passes every check goes live with no further step.

## OpenAI's plugin directory, for Codex and ChatGPT

Closed to this plugin for now: on 15 December 2026, once the organisation was verified, the portal answered "Skills-only plugins are not accepted. We are not accepting more skills-only submissions at this time." The portal takes neither the hook nor a server that runs on the team's machine, so Mandately has nothing else to submit there until it takes skills again. The fields below stay for that day.

Page: `platform.openai.com/plugins`. First, once: the organisation's individual or business verification, at
Settings, Organization, General, and the role Apps Management write, at Settings, People, Roles. Select **Create
plugin**, then **Skills only**, and upload the archive `plugin/scripts/codex_archive.sh` writes:
`mandately-<version>-skills.zip`, with the skill and the manifest, without the hook and the server.

Then read the `.codex-plugin/plugin.json` the portal makes from it, and fill in the listing.

**Plugin name** (64 characters: lowercase letters, numbers and hyphens)

```text
mandately
```

**Display name** (30 characters)

```text
Mandately
```

**Short description** (30 characters)

```text
Work inside your team's rules
```

**Long description** (4,000 characters)

```text
Mandately lets a team write down who decides what, per kind of work, in rules files in `.mandately/`. This skill shows the model how to work inside those rules, the mandate: alone where the rules allow, and with a person at their edge.

What it does
- Reads the brief for the issue it works on: the issue's state, its consent (the paths and keys the work may use), and the paths that always need the owner's go.
- Checks a path against the consent before it changes it.
- Asks a person only at the edge, in one shape: the question, why it is theirs, each reply and what it does, the one it recommends, and what happens with no answer.
- Files a step for what only a person can do, such as giving a secret, and never puts the secret in it.
- Ends with a note: what changed, what was checked and what stays unchecked.

Who it is for
Small software teams who build with coding agents. They want their agents to go on alone inside written rules, and to ask a person at the edge.

Limits
- This listing holds the skill only. Mandately's hook and its server, `mand mcp`, stay out of it.
- With `mand` on your machine (`pipx install mandately`), the skill reads the brief with `mand brief`. Without it, the model reads `.mandately/` and the issue itself, and asks on the issue.
- Mandately reads Multica boards and GitHub. It runs on your machine or on a server of yours, and sends your code nowhere.
- The core is source available under the Business Source License 1.1. Read the licence at github.com/mandately/mandately.
```

**Developer name**: filled in from the verified identity.

**Category**: Developer tools where the list offers it, else Productivity.

**Keywords** (25 at most)

```text
mandate, rules, ledger, asks, board, agents, pull requests, merge check, consent, owner
```

**Default prompts** (3 at most, 128 characters each)

```text
Read the brief for the issue this branch names, and tell me what the rules let you change.
```

```text
Before you change .github/workflows/ci.yml, check whether it needs the owner's go.
```

```text
Write the end note for this issue: what changed, what you checked and what stays unchecked.
```

**Website URL**

```text
https://mandately.ai
```

**Support URL**

```text
https://mandately.ai/contact
```

**Privacy policy URL** and **Terms of service URL**: left empty. A skills-only plugin may leave them out, and neither
page is published yet.

**Logo** (square, 48 px at least, 5 MiB at most): `design/icon/icon-512.png`. **Composer icon**: the same file.

**Release notes**

```text
The first listing: the mandately skill, for working inside your team's rules.
```

Fix every scan result, accept the attestations and select **Submit for review**. After the approval, select
**Publish**.

## Grok Build's marketplace (Cursor's until 30 November 2026)

Page: `cursor.com/marketplace/publish`, signed in. Read the Publisher Terms linked under the form, then select
**Submit Application**. The form's fields, as others who submitted list them, are below. A field not listed here
takes the manifest's value in `plugin/.cursor-plugin/plugin.json`.

**Organization name**

```text
Mandately
```

**Organization handle**

```text
mandately
```

**Contact email**

```text
hello@mandately.ai
```

**Logotype URL**

```text
https://mandately.ai/icon-512.png
```

**Description**

```text
Work inside your team's mandate: Mandately's tools, and a skill that says when to ask a person.
```

**GitHub repository**

```text
https://github.com/mandately/mandately
```

**Owner**: set to the signed-in account. The form shows "Submitting as an individual" and offers no other.

**Website URL**

```text
https://mandately.ai
```

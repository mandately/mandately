# Glossary

The words Mandately uses, one meaning each, as the app and these docs use them. Where the industry has a word that
means the same, Mandately uses it; where its own word differs, it is here. The list is `copy/glossary.md`, read when
these docs are built, so the docs, the app and the copy lint hold to one list.

## The words

<!-- glossary -->

## How they fit together

Your team writes its [mandate](#mandate) as rules files, starting from a [pack](#pack). The
[constitution](#constitution) says who may change those files. Each piece of work has an
[impact class](../intake/impact-classes.md), and the [consent](../intake/consent.md) agreed when it was released. Agents work through the
[runner](../work-and-ships/builders-and-the-runner.md) inside both. Where the mandate ends, Mandately raises an [ask](../intake/asks.md), and a person decides. Some
steps only a person can do, on their own machine, with the [person runner](../work-and-ships/steps-for-a-person.md). Every decision lands on
the [ledger](#ledger), and every report reads it.

## Mandate

Your mandate is the rules your team writes for who may decide what, per kind of work. In these docs we mostly call it
your rules. Your agents work inside it, and a person decides wherever it ends.

### Where it lives

The mandate is a few files in `.mandately/` in your repository. Mandately reads them from your main branch, and every
decision it records names the version it read. You change a rule by pull request, like any other change.

| file | what it decides |
|---|---|
| [`people.yml`](rules/people.md) | who is accountable, who else may say `release`, `go` and `ship`, and which accounts are agents |
| [`classes.yml`](rules/classes.md) | the impact classes, and whose word starts work and merges its changes in each |
| [`sensitive.yml`](rules/sensitive.md) | the paths that always need the owner's go, whatever the class |
| [`lifecycle.yml`](rules/lifecycle.md) | the states work moves through, and how long it may wait in each |

The other files are optional. [Rules files](rules/index.md) has a page for each, and
[How rules work](../workspace-management/how-rules-work.md) says how a rule changes.

### What it decides

For each event Mandately reads, your mandate gives one of four verdicts:

- proceed: it happens without a person's word.
- ask: it needs a person's word, such as a `release` to start or a `go` to merge.
- refuse: someone said a word they do not hold the right to say.
- record: there is nothing to decide, so it is only recorded.

### The watch week and rules on

In the watch week, Mandately records what your mandate would decide beside what your team did, and changes nothing.
`mand report` shows where the two differed, rule by rule.

Rules on starts when you set `writes: true` for your connections, by pull request. Then asks reach people on your
board, and the merge check on each pull request waits for the word your mandate asks for.

### Read more

- [How rules work](../workspace-management/how-rules-work.md): every file, and how a rule changes.
- [Words and levers](words-and-levers.md): the words people use, and who may say each.
- [The app](../workspace-management/the-app.md): read and change the rules as flows.
- [Constitution](#constitution): what it takes to change the mandate itself.

## Ledger

The ledger is the one record of every unit of work and every decision on it. Every report Mandately shows is derived
from the ledger, and from nothing else.

### What it holds

The ledger holds a row for each unit of work: an issue, a change, an agent's run, a deploy, an ask, a person's step.
Each row keeps its transitions, in the order they were recorded. A transition says:

- the state the unit moved to, and when
- who made it happen: a person, an agent or Mandately itself
- what your rules said: proceed, ask, refuse or record
- the rule behind that verdict, and the version of your rules it came from

Each transition is chained to the one before it by a SHA-256 hash. So a transition changed after it was recorded
breaks the chain at that place.

### Where it lives

By default the ledger is one SQLite file on the machine that runs `mand watch`. A team that runs Mandately on a server
can keep it in Postgres instead: read [A ledger in Postgres](../workspace-management/backups-and-restore.md#a-ledger-in-postgres). Run `mand ledger` to
see where yours is and how much it holds.

### What reads it

- `mand report` and `mand headline`: the numbers for a week or a period. Read [How reports are
  derived](../insights/how-reports-are-derived.md).
- `mand health`: what needs a person now.
- `mand dashboards`: the same numbers, written where your Grafana dashboards read them.

Each number has one definition, and every report uses it. A report never counts anything again its own way.

### What it does not prove

The chain on your machine shows damage and careless edits. Anyone who can write the ledger's file can also recompute
the chain. The copy to rely on is the signed export: `mand export` writes it, signed with your team's key, and
`mand verify` checks it.

### Read more

- [Retention](../workspace-management/retention.md): how long each kind of row is kept.
- [Keep, export and verify](../workspace-management/keep-export-and-verify.md): the export and how an auditor checks it.
- [Other tools' formats](../integrations/other-tools-formats.md): the export in the Microsoft Agent Governance Toolkit's audit format.

## Constitution

The constitution is the rules about the rules: what may change them, and what always needs the owner. It keeps your
mandate in the owner's hands, however much your agents may decide alone.

### In Mandately today

Mandately keeps no separate file for it. The default pack writes it into `sensitive.yml`, the owner's paths:

<!-- pack: sensitive.yml -->

The first path, `.mandately/*`, holds your rules files. So a change to any rule, your agents' definitions included,
waits for the owner's own go, whatever its class. The other paths hold what CI runs, your infrastructure and your
team's skills, the same way.

Consent never stands in for the owner here. A change to one of these paths waits at the merge check until the owner
says `go`.

A Steward may stand in for the owner on the paths `sensitive.yml` lists under `steward`, and only there. It never merges
a change under `.mandately/`: the rules that judge a change always wait for the owner. Read
[The Steward](../reviews/the-steward.md).

### Who may change it

Because `sensitive.yml` is itself under `.mandately/`, changing the constitution also needs the owner's go. A change
the watch proposes to your rules goes the same way: it opens a pull request, and the owner decides.

### Read more

- [The owner's paths](../reviews/the-owners-paths.md): every setting in `sensitive.yml`.
- [Rules forming](../reviews/rules-forming.md): how the watch proposes a rule change.
- [Mandate](#mandate): the rules the constitution guards.

## Pack

A pack is a ready set of rules files your team starts from. You change it from there, by pull request, until the rules
are yours.

### The default pack

A team starts from the default pack, or from a starter pack that changes a few of its values: Solo founder, Small
team or Regulated team ([Pick a pack](../getting-started/on-a-multica-you-run.md#pick-a-pack)). Each file of the default pack has its page under [Rules files](rules/index.md), with the file
as the pack ships it: [`people.yml`](rules/people.md), [`classes.yml`](rules/classes.md),
[`sensitive.yml`](rules/sensitive.md), [`lifecycle.yml`](rules/lifecycle.md), [`prices.yml`](rules/prices.md),
[`playbooks.yml`](rules/playbooks.md), [`keys.yml`](rules/keys.md), [`heals.yml`](rules/heals.md),
[`selection.yml`](rules/selection.md), [`schedule.yml`](rules/schedule.md), [`shift.yml`](rules/shift.md) and
[`guides.yml`](rules/guides.md). Its roles are in [the role register](../agents-and-automation/roles/index.md).

Each rules page shows its file read from the pack itself when these docs are built, so the page and the file agree.
Where your rules leave out an optional file, such as `schedule.yml` or a role in `roles/`, Mandately reads the default
pack's.

### How a pack becomes your rules

`mand init` asks which pack to start from, then 7 more questions, then opens a pull request with your rules. The pull
request keeps the pack and your answers apart:

1. The pack you picked, as it ships, with its `roles/` folder when it has a role register of its own.
2. Your answers, as a change to it. This is the commit to read: the few lines that make the rules yours.
3. The files that give sessions people start by hand the same brief and tools as your agents.
4. The guides you picked for your agents, when you picked any.

Once it merges, the rules are yours to change.

### Read more

- [Answer 3 questions](../getting-started/on-a-multica-you-run.md#answer-3-questions): the questions `mand init` asks.
- [How rules work](../workspace-management/how-rules-work.md): every rules file.
- [Upgrades](../workspace-management/upgrades.md): what happens to your files when a new version changes their layout.

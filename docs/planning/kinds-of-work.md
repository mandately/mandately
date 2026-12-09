# Kinds of work

Each item on your board has a kind of work, which says what the work is for, and a playbook, which says how it runs.
The rules this page reads: the 4 kinds, `kinds` in [`playbooks.yml`](../reference/rules/playbooks.md#kinds), each read from the
issue's metadata key that [`marks`](../reference/rules/playbooks.md#marks) names, and the mix you intend, `mix.intent` in
[`playbooks.yml`](../reference/rules/playbooks.md#mix).

## Set the kind and the playbook

Every item has a kind: feature, defect, risk or debt. The kind says what the work is for. The playbook says how it
runs. A small feature runs the change playbook and is still a feature. A defect found in production runs the incident
playbook, and its fix runs the change playbook: both are defects.

Set both on the issue when you file it, in its metadata: the kind in `kind`, the playbook in `playbook`. A later change
gets a line of its own on the ledger, so the record shows what each item was and when it changed. Read
[Kind of work and playbook](../reference/rules/playbooks.md#kind-of-work-and-playbook) for what each kind holds.

The epic playbook was called `feature` until 9 November 2026. A pack that still says `feature` loads as `epic`, and
`mand upgrade` rewrites it. The kind of work `feature` keeps its name.

The 4 kinds are Mandately's own. Your rules name them, and never add or remove one.

## The mix you intend

In `mix.intent`, give each kind the share of agents' run cost you intend it to have, in percent. The report shows it
beside the mix it measures, in each project, and the items re-typed. The intent limits nothing. Read
[Mix by run cost](../insights/how-reports-are-derived.md#mix-by-run-cost).

## Read more

- [Playbooks](playbooks.md): the phases each playbook runs, and the words that end them.
- [The shift](../work-and-ships/the-shift.md): when defects and risks start first.

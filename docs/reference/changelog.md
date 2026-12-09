# Changelog

Each version of Mandately: what changed for your team, and what an upgrade does to your ledger and your rules. How to
upgrade is on [Upgrades](../workspace-management/upgrades.md), and `mand upgrade` shows what a new version changes
before it changes anything.

<!-- if released -->
Each version's source is tagged in the public repository, [mandately/mandately](https://github.com/mandately/mandately).
<!-- else -->
::: note
Mandately is not released yet. Its first version, 0.1.0, is the one below.
:::
<!-- end -->

| version | ledger schema | rules format |
|---|---|---|
| 0.1.0 | 5 | 5 |

A version moves the ledger's schema one step at a time, and keeps every row and every entry of the hash chain. A
version that changes the keys of `mand ledger --kind <kind> --json` names it here as a breaking change.

## 0.1.0

The first version. A ledger it creates is at schema 5, and its rules files are in format 5.

A ledger or rules written before this version, from Mandately's main branch, still read: ledger schemas 3 and 4, and
rules formats 1 to 4. A SQLite ledger moves to schema 5 when it opens, and a Postgres one when you run
`mand upgrade --apply`, which also rewrites older rules files in format 5.

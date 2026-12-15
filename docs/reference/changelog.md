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
| 0.1.1 | 5 | 5 |
| 0.1.2 | 5 | 5 |
| 0.1.3 | 6 | 5 |

A version moves the ledger's schema one step at a time, and keeps every row and every entry of the hash chain. A
version that changes the keys of `mand ledger --kind <kind> --json` names it here as a breaking change.

## 0.1.0

The first version. A ledger it creates is at schema 5, and its rules files are in format 5.

A ledger or rules written before this version, from Mandately's main branch, still read: ledger schemas 3 and 4, and
rules formats 1 to 4. A SQLite ledger moves to schema 5 when it opens, and a Postgres one when you run
`mand upgrade --apply`, which also rewrites older rules files in format 5.

## 0.1.1

The ledger stays at schema 5 and the rules at format 5, so an upgrade from 0.1.0 changes no ledger row and no rules
file.

- `mand start` on a new server waits for the watch's first pass, then ends with Overview's address.
- On your board, `mand start` turns off Multica's wake for finished sub-issues, so an ask you answer wakes no agent on
  its work. Run it again on a board it set up before to turn the wake off there.
- An ask, an Inbox row or a step about a person's work goes to that person.
- A `hold` given as the reply to an ask holds what that ask asked. A ship ask always offers a word that starts the
  deploy.
- The Doctor sorts only the finding its wake named, and is offered only the acts that clear it.
- `stuck` skips a request that waits out its class's quiet days, and an item that waits for its own request to land.
- The package's page on PyPI links its source.

## 0.1.2

The ledger stays at schema 5 and the rules at format 5, so an upgrade from 0.1.1 changes no ledger row and no rules
file.

- Each screen of the app is made of sections, each with its own read and its own address. A screen draws as its
  sections arrive, and a link can open one section.
- When the ledger changes, the app reloads only the sections that read what changed. A timer's tick no longer rebuilds
  a screen.
- Long lists load a page at a time, and an item opens on a page of its own.
- On Projects, a request counts in the project it is in now. An issue's own `serves` names its item when its plan names
  none, and when an outcome list changes, each issue's `serves` follows its item.
- An ask to a person on a request with open work keeps the request's place in progress only while that work is open.
- In a comment line that opens `Escape class:`, a key in a code span may hold spaces, so two different escapes in one
  file no longer count as one repeat. A line on a code or rules file without a key counts nothing, and Mandately says
  so once on the issue.
- On the public repository, each pull request runs the tests, the copy lint and the checks on sign-off and on what may
  be published. A publish goes ahead only once each pull request merged there since the last publish is recorded, and
  a version's notes name each one it carries. Each of those pull requests gets a comment with a link to the notes.

Fixes from Thilak Rao, each a pull request on the public repository:

- Redaction reads a long run of letters once, so a long line no longer slows it down. A setting whose name runs on into
  a non-ASCII letter, such as `authpasswordé=`, is no longer taken for a secret. (mandately/mandately#1)
- The cost per merged change counts each bill in the days it covers, not on the day it was last read.
  (mandately/mandately#2)
- `deploy/restore.sh` stops the whole stack before it replaces the data, so the app can no longer create the ledger's
  tables while a restore runs. (mandately/mandately#3)
- The merge check reads a `land_after` mark only as a day written `YYYY-MM-DD`. Any other mark, such as `Dec 20`, holds
  the change until it is written as a day. (mandately/mandately#4)
- A red row for main closes when its check can no longer pass there: the check is listed as known red, main no longer
  requires it, or `git.repos` no longer lists the repository. (mandately/mandately#5)
- A rollback no longer counts the changes it removed as shipped: a deploy ships only what its commit holds.
  (mandately/mandately#6)
- `mand runner check` names a mount that hands a container credentials or the Docker socket, such as a home folder or
  `/var/run`. (mandately/mandately#8)
- Box hours that run past midnight end on the next morning, the last working night of the week included.
  (mandately/mandately#10)
- A rules file with a day the calendar does not have, such as `until: 2026-02-30`, is refused, and the refusal names the
  row. (mandately/mandately#11)
- A run's output is redacted before it is cut to the lines Mandately keeps, so a token cut in half is no longer kept as
  it was, and nothing of a private key is kept. (mandately/mandately#12)
- The app signs a person out only when Multica refuses their sign-in, not when Multica does not answer the recheck.
  While it does not answer, the app asks again every 60 seconds. (mandately/mandately#13)
- The app refuses a post whose `Content-Length` is negative or not a number, so such a request can no longer hold one of
  its threads open. (mandately/mandately#14)

## 0.1.3

The ledger moves to schema 6 and the rules stay at format 5. A SQLite ledger moves when it opens, and a Postgres one
when you run `mand upgrade --apply`. The step changes no link of the hash chain.

- An ask that closed before it was posted, after a word given in the app, broke the chain check, so `mand export`
  refused the ledger. Such an ask is now recorded so that the chain check reads it.
- The step to schema 6 mends a ledger that holds such records. It reads what each record's id says, as the step to
  schema 4 did.
- When a pass of the watch finds that the chain breaks, `mand health` shows it, and your team chat gets one notice.

# Consent

Consent is what a person agreed to when releasing work: its scope, the keys it may use, its spend. It is written on
the issue before the work starts, so agents go on within it and nobody is asked again inside it.

## Where it is written

Consent is a `## Consent` section in the issue's description, one `kind: bound` line each:

```markdown title="An issue's description"
## Consent
scope: acme/api:src/login/*
keys: STRIPE_TEST_KEY
```

Mandately reads the section as it stood when the work was released or started. A person who may release can widen it
later, with one word in reply to the merge check's ask (read [Widen it with a reply](#widen-it-with-a-reply)), or with
a `## Consent` section in a comment. A `## Consent` comment counts on the issue, and on an ask issue filed for it. A
later section adds to an earlier one, and never narrows it. On an ask issue under your control issue, it counts for
that ask issue alone, or for the work an agent's ask there is about: never for the control issue.

Your board's editor may change what you write. Mandately reads through its escapes, and bold or italic around a kind, a
colon, a path or a key. When the editor splits a line, a kind with nothing after it takes the lines below it, up to a
blank line or the next kind:

```markdown title="A comment, as the editor stored it"
## Consent scope:

acme/api:src/login/*
```

## Widen it with a reply

When a change needs a path or a key its issue's consent does not hold, the merge check fails and asks the people who
may release, naming the exact lines. The reply is one word:

```markdown title="A reply to the merge check's ask"
widen
```

Say it on the issue the ask is about, or on the ask's own issue. Mandately writes the lines the ask names into the
consent as yours and closes the ask, and the merge check passes the change at its next pass. Nobody types or copies
the lines. With no such ask open there, `widen` is refused and widens nothing. A path in `go_paths` still waits for
the owner's `go` at the merge.

To give other lines than the ask names, write them in the reply:

```markdown title="A reply that names its own lines"
scope +acme/api:docs/setup.md
```

`scope +<repo>:<path>` adds a scope line and `keys +<NAME>` a keys line. A line can carry several entries, such as
`scope +acme/api:docs/a.md +acme/api:docs/b.md`, and a reply can hold one line after another. It counts on the issue
the ask is about, or on the ask's own issue, after the ask.

Either way the lines join the consent of the request at the top of the issue's work, which it and every issue below it
read. Each issue reads them only for a kind of line its own consent already holds, so a reply never narrows: an issue
with no `scope:` line stays unbound, the request included. The ledger records the reply on that request, as
`consent.widened`, with who said it, when, and the lines. The same reply from anyone who may not release, or with no
such ask open, widens nothing.

The [runner](../work-and-ships/builders-and-the-runner.md), the agents' tools and the issue page read the lines too, as the merge check reads them. A
job on a path a reply added runs.

## The lines

Two kinds bind:

- `scope:` the files the work may change, each as `<repo>:<path>`. A `*` covers everything under a folder. A note in
  brackets after an entry, such as `(why)`, is dropped. Brackets inside a path stay part of it:
  `acme/app:app/(tabs)/play.tsx` covers that one file.
- `keys:` the credentials the work may use, by name, or `none`. A value is never written here.

One kind holds the merge:

- `check:` how the work is judged before it merges: `auto` (the automated checks decide) or `visual` (a person looks
  too). An issue with no `check:` line takes its request's. A `visual` change waits at the merge check for a person's
  `ok` to its look, said after its latest commit or given to a look at that commit: read [What else holds a
  change](../reviews/how-a-change-merges.md#what-else-holds-a-change). With [`look_paths`](../reviews/the-owners-paths.md#look-paths) set,
  `visual` means a person looks at the changes that touch one of those paths, and the others merge without a look.
  `plan` copies this line onto every item with the rest of the consent, and the copy reads the same. When one item's
  look is owed on a change that draws nothing, set that item's own `check` metadata to `visual`: it then waits for the
  look whatever its change touches. Set it on that item alone, never on every item.

Every other kind, such as `visual:`, `copy:` or `spend:`, is kept as written, for the people who read it. Your rules
can ask each class's issues for the kinds you choose: read [`consent`](../reference/rules/classes.md#consent).

## Consent at release

The block is written when the work is filed, by whoever files it, and a person's `release` is their agreement to it.
Consent is never an ask that comes after the work is built:

- An agent files new work with its `plan` tool, which writes the block from the paths, keys and other lines the work
  will need, and files nothing while a line its class needs is missing (read [New work an agent files](write-a-request.md#new-work-an-agent-files)).
- Work filed without those lines, by hand or by an agent, waits. The lines are one part of what a filing names
  ([What a filing names](../work-and-ships/who-starts-first.md#what-a-filing-names)): Mandately names every missing part on the issue, and
  with [`consent_fix`](../reference/rules/classes.md#consent-fix) it wakes the agent of that role to add them. Until they are
  there, no release by delegation proposes it, and a person's `release` is refused, naming each part
  ([`consent_enforce`](../reference/rules/classes.md#consent-enforce)).
- Work whose block holds only lines a release by delegation may agree to is released that way, and nobody is asked
  about its consent.
- Work whose block holds what only a person agrees to, such as a path in [`go_paths`](../reviews/the-owners-paths.md#go-paths) or a
  spend, gets one release ask ([`consent_delegated`](../reference/rules/classes.md#consent-delegated)). The ask lists those
  lines, and says the rest is in the block. The person answers `release`, and the whole block is recorded with it.

Every release says what it bound, on a line such as "Consent at release (sha256 `29803238ced1`), which binds", then
each line of the block. A person's `release` on the board gets this answer on the issue, and so does a release by
delegation. A word given in the app posts nothing on the board, so its note on the issue it was given on says it,
naming each issue it released. An agent's `brief` reads that line: it keeps the block it bound when someone edits the
description after the start. A block edited since is no longer the one bound, and the brief names none.

## What checks it

- The merge check: a change that touches a path in [`go_paths`](../reviews/the-owners-paths.md#go-paths) outside its issue's
  `scope:` lines fails, whatever word was given. Another path outside the scope merges as its class says. Set
  [`consent_scope`](../reference/rules/classes.md#consent-scope) to `all` to fail any path outside the scope. A failed check asks
  the people who may release on the issue, naming the lines it needs and the reply that gives them. It passes once that
  path leaves the change, or once a person who may release adds it to the consent. The paths in [`free_paths`](../reviews/the-owners-paths.md#free-paths), such
  as an agent's `AGENTS.md`, are inside every consent. A credential name outside the `keys:` line fails it too.
- The [runner](../work-and-ships/builders-and-the-runner.md): it refuses a job that would change a path the merge check would fail as outside the scope,
  or hold a key the consent does not name, before any agent starts. It reads the consent the merge check reads: the
  issue's blocks, each parent's under [`consent_with_parent`](../reference/rules/classes.md#consent-with-parent), and every line
  a reply added. It binds a path as the merge check does, by [`consent_scope`](../reference/rules/classes.md#consent-scope).
- With `consent_stands_for_go` on, a change that stays inside its consent merges without a go. Read [Impact
  classes](../reference/rules/classes.md#consent-stands-for-go).

The owner's paths in `sensitive.yml` wait for the owner's go. With
[`consent_stands_for_owner_go`](../reference/rules/classes.md#consent-stands-for-owner-go) on, a path named as its file in the
consent the owner released, or posted or widened since, has his go already: his `release` agreed to it, so nobody asks
him again at the merge. A folder or a glob that only covers it does not give it, nor a release by someone else or by
delegation, nor an edit to the description after the release, and a path in
[`never_consent`](../reviews/the-owners-paths.md#never-consent) always waits for his own go. The owner's paths are also the paths a
`scope:` line binds by default: one outside the scope fails the merge check first.

## Read more

- [Keep, export and verify](../workspace-management/keep-export-and-verify.md#export): each row's consent goes with it into the signed export.
- [Impact classes](impact-classes.md): the classes and whose word each needs.
- [Write a request](write-a-request.md): the parts a request names, its consent among them.

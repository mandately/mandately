# Keep, export and verify

The ledger is the one record of every unit of work and every decision on it. An export gives an auditor a copy signed
with your team's key, which they check with tools they already have. On your stack, the owner exports it, as
`people.yml` `owner` says, and the export is itself a row on the ledger. How long a closed row is kept is
`lifecycle.yml` `retention`: read [Retention](retention.md).

<!-- figure: record-export | Record, Export: the signed record in one click, and the exports made before. -->

## Export

An export is a folder of 4 files:

| file | what it holds |
|---|---|
| `ledger.json` | every row, with its consent block, every entry of the chain with its hash, and the `runs:` marks: for each repository, the commit your stack runs and since when, and the first time it ran each commit, which `mand up --follow` keeps. `mand replay` reads them, so a change reads as live in a replay as it did on your stack, and a record reads no mark written after it. An older export holds no first times, and one older still no marks at all |
| `manifest.json` | the counts, the chain's first and last hash, when it was exported, who signed it, and the SHA-256 of `ledger.json` and of `agt-audit.json` |
| `manifest.json.sig` | the manifest's signature, made with your team's key |
| `agt-audit.json` | the same chain in the Microsoft Agent Governance Toolkit's audit format, for an auditor who uses it ([Other tools' formats](../integrations/other-tools-formats.md)) |

Mandately signs with `ssh-keygen` from OpenSSH, with an SSH key your team keeps for signing. The key stays yours:
Mandately passes its path to `ssh-keygen`, and never reads, copies or stores it.

```bash
mand export ledger-2026-11 --key ~/.ssh/team_signing --signer wexby-labs
```

The folder must be new. `--signer` is the name your auditor finds your public key under.

On your stack, the owner exports the same 4 files from Record's Export tab, in one click, as one zip
([The signed record](the-app.md#the-signed-record)). Each of those exports is an `export` row on the ledger, with who
exported it and when.

Give your auditor your public key as an allowed signers file: one line with the signer, the namespace
`mandately-export` and the key.

```text title="allowed_signers"
wexby-labs namespaces="mandately-export" ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI...
```

## Verify

```bash
mand verify ledger-2026-11 --allowed-signers allowed_signers
```

It checks the signature on the manifest, then each row, the chain and the SHA-256 of `ledger.json` and of
`agt-audit.json` against the manifest. It names the first thing that fails, such as the row that changed or the seq where the chain breaks. An
export changed after it was signed does not verify.

An auditor without Mandately checks the same with OpenSSH and `sha256sum`:

```bash
ssh-keygen -Y verify -f allowed_signers -I wexby-labs -n mandately-export -s manifest.json.sig < manifest.json
sha256sum ledger.json
```

The first prints a good signature for the signer. The second prints the `body_sha256` the manifest holds. Each hash in
the chain is SHA-256 over the hash before it and the transition's own fields, so an auditor can recompute it too.

A transition carries its values in `data`: the level an `autogo` set, the hours of a `box 24`, the issue a word said for
several was recorded for. Its event id is only what keeps the ledger from recording the same event twice. A
transition recorded at schema 3, before 0.1.0, held its values in its event id alone. Moving the ledger to schema 4 reads them from
the id once, into `data`, marked as filled. Its hash stays as it was, since the id it was read from is part of the
hash, and the check reads the filled values from the id again, so it notices an edit to them.

## Replay

A change to how Mandately decides can be read both ways over a copy of your ledger before it lands:

```bash
mand replay ledger-2026-11 --table loop --at 3a58d8da
```

It writes the export into a new ledger of its own, and steps over each entry retention removed, as `mand verify` does.
It reads the table twice: with Mandately at the commit `--at` names, and with the checkout you run it from. Each side
runs its own code over its own copy. For each record where the two differ, it prints the old verdict and the new, each
with the facts it read. Then it counts the records: the same and different. It exits 1 when one differs.

Run it in a checkout of Mandately's repository, or name one with `--code`. It reads your rules from `.mandately/`, or
from the folder `--rules` names; `--old-rules` gives the old side rules of its own, and without it the old side reads
today's rules too. When `--at` names an older commit, that code may not be able to read today's rules, and the replay
is refused. Pass `--old-rules` with the rules of that period. A replay of 1,340 `ship_ask` records at a commit of
3 December 2026 was refused on a key added on 9 December, and read them all once `--old-rules` held the rules of that
period. `--allowed-signers` checks the
export's signature first. It reads the [`loop` table](../work-and-ships/who-starts-first.md#loops); `ship`, the ship.yml rows each
deploy on the ledger reads ([Which deploys read a row](../work-and-ships/ships-and-the-daily-departure.md#which-deploys-read-a-row)); `shift`, `notify` and
`plan_checks`; and three that read values a transition carries: `levers`, what the control issue's words leave
standing after each of them; `box_hours`, how long the `box <hours>` words keep each box up; and `ship_ask`, the word
that answers each ask, never the one that raised it. `trains` reads [each train's record](../work-and-ships/ships-and-the-daily-departure.md#each-train-s-record):
each decision the ship path recorded, read again from the move it records, each fact with each row that reads it, and
how each train and daily ask ended. A later move of a ship step onto rows is read both ways on your real trains.

## What it covers

The chain on your machine shows damage and careless edits. Anyone who can write the ledger's file can also recompute
the chain, so the signed export is the copy to rely on: hand it over when you make it, and keep a copy where your
team cannot change it.

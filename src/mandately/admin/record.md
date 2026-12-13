<!-- area: 730 Reports Record (the ledger and its chain, the signed export, retention and keys by name, each changed in place, training records and standards checked against their schema) -->
<!-- in docs/workspace-management/the-app.md: app 110 -->
## Record

Record, the last item of Reports, shows the ledger and the evidence it gives an auditor, in 6 sections: Ledger, Export,
Retention, Keys, Training and Standards. Each is at its own address behind a row of links, such as `/record/keys`, so a
link opens it, and each reads on its own: a section opens from its own part of the ledger, never the whole of Record. It
reads your ledger, so it comes from your stack, on its page or through `mand admin`, and says when it was read: "As of
10:42", with Read again. Standards reads your rules alone, so it says no time. Every row names the rule that decides it,
with its file.

| section | what it shows | the rule |
|---|---|---|
| Ledger | the chain: the last 4 transitions, each with the start of its hash, and how many rows and transitions the ledger holds. Each row carries the hash of the one before it, so a changed row breaks every link after it. The chain's check, as of the watch's last pass: "The chain holds", or where it breaks and why, which stands until it is explained; the seqs it checked; the entries retention erased, each leaving its link, with the newest erasure records. Removed before recording: what the watch took out of what it read over all its passes, by kind and field (`github-token` in `data.text`), never a value; a rules change that holds a credential's shape is refused the same way, naming its kind. Below it, every transition, newest first, in pages of 50 with Previous 50 and Next 50, the page in the address (`?page=2`) and how many there are in all: when, the row, from and to, the rule, the verdict, who and its hash. Only the lines in view are drawn. On a keyboard, J and K move between lines. Find keeps the transitions of one issue (`WX-12`), of a rule (any part of it, such as `classes.yml`) or of one person (by name, email or `people.yml` id). | `evidence/chain.py` `link`, `core/passes.py` `recorded_in`, `core/engine.py` `apply`, `evidence/redact.py` `SHAPES`, and each row's own rule |
| Export | Export the signed record ([below](#the-signed-record)): "Signed as wexby-labs; holds the chain in the Microsoft Agent Governance Toolkit's format too." Until your stack has its signing key it says "No signing key yet" and names the 2 settings; for anyone but the owner it says "The owner exports it, as people.yml says." Below it, the exports made before, newest first: when, who, what each held and its signer. The zip holds the 4 files `mand export` writes: the ledger, its manifest, the manifest's signature and `agt-audit.json`, the chain in the Microsoft Agent Governance Toolkit's format. It says "Check it with `mand verify` on the auditor's machine": an export is checked where the stack is not, against your published key, so `mand verify` stays in the terminal. | `people.yml` `owner`, `cli/admin.py` `export.signed` |
| Retention | the days each kind is kept, as bars and a table with each kind's closed rows and how many go tonight. Preview tonight's removals lists the rows the next `mand retention` run of your schedule removes, and removes nothing. Remove now asks the schedule's job that runs `mand retention --apply` to run once, on the scheduler's next beat, and each removal is recorded on the chain; below it, who asked and when, and the job's last run. With no such job, it says the command. With no `retention` in your rules, it says your rules keep every row. Below, Days each kind is kept lists every kind `lifecycle.yml` takes, each with what it removes in words ("Closed agent run rows go 90 days after they close") or "Kept forever", and Change, which opens its number of days as a setting. | `lifecycle.yml` `retention.<kind>`, `schedule.yml` `jobs.retention`, `core/retention.py` `record_for` |
| Keys | each key by name only, never a value: its state (due, current, held and never rotated here, or retired), its due day, who holds it, and whether your `keys.yml` names it or the default pack's rows do. A key's state is the one the watch keeps on the ledger; before the watch reads a new key, what `keys.yml` says today. Each key but a retired one has Change, which opens its row as a setting: last rotated (a day), days between rotations, its own due day and who holds it. Add a key names a new one, then the same setting. Where leaks are looked for is `scan`, the files and folders `mand leaks` reads, as a list. The last leak check, as `mand leaks` kept it: when, how many files it read, and each credential it found by kind, file, line and field, never its value. Scan now asks the schedule's job that runs `mand leaks` to run once, on the scheduler's next beat. | `keys.yml` `keys.<name>` and `scan`, `lifecycle.yml` `rotation.states.<state>`, `evidence/leaks.py` `scan`, `schedule.yml` `jobs.leaks` |
| Training | each person's latest training record per topic, current until a day or due since one, and the people `people.yml` names with none. Add a record: who was trained, the topic, where the proof is, the day it was done (today where empty) and the day it is valid until (current where empty). It writes the record `mand training` writes, as you, and closes the record of the same person and topic it replaces; it shows at once. | `core/metrics.py` `literacy`, `people.yml` `roles` |
| Standards | each obligation of the EU AI Act, ISO/IEC 42001, NIST AI RMF and SOC 2 that your `standards.yml` maps: the rules file and keys that support it, or its gap, marked "to check" where it is checked against the standard's own text first, and the file each row is read from. A starter pack's file (`over: default`) shows the default pack's rows with its own in their place; with no file of your own, the default pack's, where this install has it. Read-only. Mandately checks the file against its schema each time it reads it, so a mistake shows here in words in place of the rows, naming the file and the place: "standards.yml: rows.soc2[0]: missing `note`". | `standards.yml` `rows.<standard>`, `core/standards.py` `load` |

Keys and Retention change in place (STK-4073): each field is a setting, as everywhere on the page. It names its file and
key, and says which layer's value counts: the default pack's file, the company's (empty until a second team) or your
team's. A change shows its one line in the file and what it changes in words, and opens as a pull request. The check
refuses a key due before the day it was last rotated ("Due on (1 Nov 2026) is before Last rotated (10 Nov 2026). Pick a
later day, or set Days between rotations instead.", in its fields' own words), `due` with `every`, and a number of days
below 1, each in words.
Only the owner changes them, as `people.yml` says, as only the owner exports: for anyone else each Change is switched
off and the section says why once. A key's name and how the stack makes one of its own keys (`made`) change in Files only.
Each setting's `keys.yml in Files` or `lifecycle.yml in Files` opens the whole file under Settings > Files.

Remove now, Scan now and Add a record need `release` in `people.yml` (the owner holds every right): for anyone else each
is switched off and names who may. Remove now and Scan now are Run now on a job (`POST /api/jobs/<name>/run`), refused
in words where no scheduler keeps running to take it; Add a record is `POST /api/record/training`, refused in words for
a missing person, topic or proof, a day before the training was done, or a credential's shape.

The page reads the stored sections as the watch read them after its last pass. The chain's check and the last leak check
are read when you open Record, as the watch and `mand leaks` kept them: no request checks the chain or reads a file. The Ledger's transitions and its chain
are read when you open it, by their place on the ledger, never the whole ledger, so a page of a large ledger opens in
about a second (`GET /api/record`, with `by`, `q` and `page`). How each part works is in [the ledger](../reference/ledger-kinds.md):
[Retention](retention.md), [Export](keep-export-and-verify.md#export), [Training records](training-records.md), and
keys in [keys.yml](key-rotation-and-leaks.md#when-a-key-is-due).

### The signed record

On Export, Export the signed record downloads your ledger as an auditor checks it: one zip of the 4 files
[`mand export`](keep-export-and-verify.md#export) writes, signed with your team's key. One click, and the download starts. Check it
with `mand verify`, after you unzip it.

- Only the owner exports it. For anyone else the button is off, and says so.
- Your stack signs it with the key its settings name: `MANDATELY_EXPORT_KEY`, the key's path on the server, and
  `MANDATELY_EXPORT_SIGNER`, the name your auditor finds your public key under. The key stays your file: only its path
  goes to `ssh-keygen`. Until both are set, the button is off and names them. The stack's install guide sets them up.
- Each export is one `export` row on your ledger: who exported it, when, the signer and how many rows it held.

The page makes the export with `POST /api/record`, as the signed-in owner, and keeps no copy of it on the server.

Overview's Where the detail lives opens Record from its Record · Ledger row.

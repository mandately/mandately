# standards.yml

`standards.yml` maps your rules to the obligations of the standards your team chooses: the EU AI Act, ISO/IEC 42001,
NIST AI RMF and SOC 2. Each row names one obligation and the rules files and keys that support it, or says it is a
gap. A row says how a rule supports an obligation, never that your team meets it: your team chooses its standards,
and its auditor decides. The file is optional. Record's Standards tab shows its rows, as
[The app](../../workspace-management/the-app.md) says.

## Change it in the app

No screen changes `standards.yml`: Record's Standards tab shows each row read-only, with the file it is read from.

Change it in Settings > Files, and the app opens the pull request. It waits for the owner's go, as every file in
`.mandately/` does.

## Settings

Mandately checks the file against its schema, `src/mandately/admin/schemas/standards.yml.json`, each time it reads
it. A mistake names the file and the place, such as `standards.yml: rows.soc2[0]: missing note`.

| setting | what it holds |
|---|---|
| `format` | The layout this file is written in. Leave it as it is: `mand upgrade --apply` changes it when a new version of Mandately changes the layout. |
| `over` | Optional: the pack whose mapping this file changes. With `over: default`, every row of the default pack's mapping stands, and each row here takes the place of the row with the same standard and id. |
| `rows` | Each standard's obligations, in the order Record shows them: `eu_ai_act` (the EU AI Act, by article), `iso_42001` (ISO/IEC 42001 Annex A, by control number and title only), `nist_ai_rmf` (NIST AI RMF, by category or subcategory) and `soc2` (the SOC 2 Trust Services Criteria, by criterion). |

Each obligation is one row of its standard's list:

| key | what it holds |
|---|---|
| `id` | The obligation's number, as the standard gives it. |
| `title` | Its title, as its source names it, in sentence case. |
| `source` | Where the row comes from, such as `draft`. |
| `rules` | The rules files and keys that support it, each file with its keys, dotted, such as `{people.yml: [owner, roles]}`. Or `gap`, where no rule does. |
| `note` | How the rules support it, in a sentence or two. Say supports, maps to or follows the practice of. |
| `to_check` | Optional: `true` where the row is checked against the standard's own text before anything is published. |

A row with an id the file already holds for the same standard is refused, and so is an `over` that names a pack with
no mapping.

## The default

Mandately's own mapping waits for a legal read, so it is not published yet. Until it is, an install reads only a
`standards.yml` of your own, and with none Record's Standards tab says your rules have no `standards.yml`.

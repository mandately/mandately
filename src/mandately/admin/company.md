<!-- area: 1010 Company People and rights -->
<!-- area: 1020 Company Impact classes -->
<!-- area: 1030 Company The owner's paths and keys -->
<!-- area: 1040 Company Prices and budgets -->
<!-- area: 1050 Company Zones -->
<!-- area: 1060 Company Words -->
<!-- area: 1065 Company Guides -->
<!-- area: 1070 Company Connections -->
<!-- read again: 42 Settings · Company -->
<!-- in docs/workspace-management/the-app.md: app 125 -->
## Company

Company, a section of the settings menu, shows your company's settings, a page for each section: who is accountable,
what each impact class needs, and the paths, prices, zones, words and guides your rules keep. Each value changes where it is shown, as a
setting. Each item of Company in the settings menu opens its section, and the screen keeps no menu of its own: the
settings menu, a phone's drawer, also holds Flows, Setup's Integrations, Setup check, Upgrade and Files, and You.

| section | what it shows | the rule |
|---|---|---|
| People and rights | each person with a switch for each right (`release`, `go` and `ship` a column each; any your team adds on a line under them), the ids they sign in as, and where the flows ask them; the owner holds every right. Each account that is an agent is listed apart: it never signs in, and its word never counts as a person's. Then every key of the file as a setting: the owner and the agents, what each right beyond the three lets a person do, other ids, asks and reviews, signing in and the Inbox, and each person's own test box | every key of `people.yml` |
| Impact classes | each class with what it covers, whose word starts its work, lets its change merge and ships it, and the consent lines its issues name; the default class is marked. Change opens a class's row: its name, whose word starts, merges and ships it, its consent lines, how much is read, its automatic go and how it reads on sensitive paths. Then how an issue gets its class (its labels, the title rule, the default), the two switches, standing work, the automatic go and ship levels, and consent and review | every key of `classes.yml` |
| The owner's paths and keys | each a setting: the paths that always need the owner's go, those no consent gives it, the paths every change may touch, generated output and the largest file; the credential names a change adds only with its consent, the pattern for the others and where a name is read; the checks known red, each with its repository and issue; and the Steward's agent, paths and canary | `sensitive.yml` |
| Prices and budgets | each model's prices per million tokens with where and when each was read, each budget's caps (a pot counts the paid steps approved from it) and each seat, each row's Change opening its setting; then the currency and how spend is read, each a setting | `prices.yml` |
| Zones | each zone: its containers, the credentials it may hold by name, where it may write and whether it may push, its Change opening its setting; then the git hooks your own tools write, which the isolation check passes by, as a setting | `zones.yml` `zones`, `hooks` |
| Words | each word of your own, as "Your word expedite stands for release", with who may say it, its Change opening its setting: what it stands for and the class of work it sets | `lifecycle.yml` `words` |
| Guides | each guide your `guides.yml` lists, as a setting: its name, title and description, and its starter files by path, with Remove to take it off your list; Add a guide adds the next one, with one starter file to fill in, `guides/<name>.md`. A starter file's text changes in Files. Your folder keeps the list, and nothing reads it yet: `mand init` offers the guides of the pack you start from | `guides.yml` `guides` |
| Connections | each connection's settings, a secret only by its name | `connections.yml` |

Each section is its own address and its own read. People and rights is at `/settings/company/people`, read from
`GET /api/company`; each other section is at `/settings/company/<section>` (`classes`, `paths`, `prices`, `zones`,
`words`, `guides` and `connections`), read from `GET /api/company-<section>`. A section reads only what it shows: its file, its
rows and, where its values change in place, the settings of its own file, never another section's. Its heading, its
Edit rules and the box Where a value comes from show at once; while its read is on its way, the section shows the shape
of what lands there, a table's rows or a card's lines.

The nearest value counts. Each field shows its value and one line under it: the layer whose value counts, its file and
its key. The key opens the file in Files. The box at the top, Where a value comes from, holds every layer in the order
Mandately reads them.

- `team · people.yml · session_hours`: your folder's file sets it. Its value counts.
- `the default pack · packs/default/people.yml · waiting_order`: Mandately reads a few keys from the default pack one
  at a time (`people.yml` `session_hours`, `session_recheck_min` and `waiting_order`, and `classes.yml` `levels`), so
  the pack's value counts where your file leaves the key out.
- `people.yml · timezone, not set: Mandately's own default · core/policy.py · _timezone`: neither sets it, so the
  value in Mandately's code applies. The line names its file and its constant, or the function that gives it where the
  value is no constant. The field's help says what it is. A key with no value in Mandately's code says "not set" alone.

Keys whose values come from the same layer and file share one line, such as the keys the People table shows
(`team · people.yml · owner, roles, aliases, agents`) and each class's key under the Impact classes table. The line
under the People table names only the keys a layer sets. While your team adds no right beyond release, go and ship, a
line under it says so: "Your team adds no right beyond release, go and ship yet. Add a right adds one." In a table a
cell keeps each word whole, a model's name, a rule's key and the parts of a link; a path, an address or a link wraps
after its parts, so on a wide screen every table fits the page, and on a phone the table scrolls sideways in its own
box.

`people.yml`, `classes.yml`, `sensitive.yml` and `lifecycle.yml` must be in your folder, so the default pack's copy of
them is never read whole. `prices.yml` is the one file here that falls back to the default pack's whole, when your
folder has none.

A company layer above your team's comes when a second team joins; until then one folder holds your rules. The box
at the top says so once, and no field's layers show the company layer until it holds a value. Your own
notices and theme are kept in the stack's database, on Settings, You. Each field's file name opens that file in
[Files](#files).

A value of People and rights or Impact classes changes in place, as every setting does (see [How the app works](#how-the-app-works)). Each
field shows its layers under it, and once you change it, the one line it makes in the file. Open as a pull request
opens it from your stack. A right's switch on the People table gives or takes one line of `people.yml` `roles`. Add a
person asks for their name on the board, the ids they also sign in as and the rights they hold. Add a right asks for
its name and what it lets a person do. Each makes its own lines, shown under the table, and opens as one pull request.
Neither makes a change without a name: the panel says "Name the person as the board shows them." or "Name the right." A
person `people.yml` lists already, as the owner, by a right, as an agent or by another id, is refused: "bo is on the
list already." Their rights change on the table. A right your rules have already is refused too. A key your file leaves
out shows the default pack's value, and a change writes it into your file. A row your file does not hold yet, such as
another id or a board label, is added by its name: Add an id, Add a label. A class's start, merge and ship offer
`alone`, `review` for a merge, the owner and each right your rules name. A `lifecycle.yml` state a class merges at is
set in Files.

The check refuses a change that does not load, in words under the field: a class with no `start` ("classes.C: missing
`start`"), or an owner that `agents` lists as an agent's account. A file that changed since you opened the screen is
refused too, and nothing opens.

The owner's paths and keys, prices and budgets, zones and words change in place. Each value is a setting: its field,
where its value comes from, and once you change it the one line it changes, what that does in words and what the check
says, then Open as a pull request, as every setting of [the app](#how-the-app-works) does. A path names its repository, or none for every
repository, as `api:alembic/*` holds in `api` alone. Change on a row of a table opens that row's setting under the
table, each column a field and the day a price was read a date; Remove takes the row out. A column the row leaves
out shows the value Mandately gives it, such as a budget's ask share of 0.7, with "Mandately's own default" and the
file and constant it comes from, and nothing is written for it until you change it. Add a model, Add a budget,
Add a seat, Add a zone and Add a word ask for the new row's name, then open the same setting on it. The check refuses
a change in words, and nothing opens: an ask share above its month's cap, a zone with neither a Docker label nor a
name pattern, a word that is one of Mandately's own. Who may say a word is whoever may say its command, on People and
rights. Agents, Runner links here to change a zone. Connections change in place, each on its card of Integrations.

Each section's Edit rules opens the section's file under Settings > Files, the file its row in the table above names,
such as `people.yml` for People and rights. There the file's form changes any of its keys (see [Files](#files)). A
change there opens as a pull request too. With no right in `people.yml`, every field,
switch and button that changes a rule is switched off. One line above the sections says why, once. On your stack the
screen says when it was read, and so does `mand admin` on your machine once you sign in to your stack there. With no
stack that answers, `mand admin` reads your rules files alone, and each field is read-only.

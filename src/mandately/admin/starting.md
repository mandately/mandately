<!-- area: 410 Work Starting -->
<!-- in docs/workspace-management/the-app.md: app 50 -->
## Starting

Starting, under Work, shows released work in the order your rules start it: what is in progress, who waits and why. It
reads your ledger, so it comes from your stack, on its page or through `mand admin`, and says when it was read: "As of 10:42", with Read again. Every
row names the rule that decides it, with its file, such as `selection.yml admit row 11` or `roles/builder.md capacity`.

From the top:

| part | what it shows | the rule |
|---|---|---|
| A hold that stands | "Hold stands: agents get no new items.", who said `hold` on your control issue and when, and Release. A `pause` or a `stop` shows the same way, with what still starts. | `core/control.py` `control.hold` |
| Outside the window | "Outside the window. Work starts again at 08:00 Monday, by the window in selection.yml." | `selection.yml` `params.windows` |
| Slots now | each role that takes items, with its agent: how many items it takes at once (its slots), how many are held, and the issues that hold them, each with the request it is part of, as dispatch counts them | `roles/<role>.md` `capacity`, or the `capacity` word on your control issue |
| Window | the days and hours work may start, in your time zone, the expedite slots in use, how many requests are in progress of the in-progress limit ("1 of 1 in progress", `params.wip`) and the split, each with its rule. Without admission rows in your `selection.yml`: work starts whenever an agent has a free slot. | `selection.yml` `params`, or for the split the `split` word on your control issue, with who said it |
| Released work | each open request that is released, in the order it starts, with its class by name, its place and why in one sentence. With nothing waiting: "Nothing waits to start: every released request is in progress." | below |

Each request has one place:

| place | what it means | the rule |
|---|---|---|
| In progress | admitted, or an item of it given to an agent: who took it and when | the `admit` row that admitted it, by its number |
| Expedite | it is in progress as expedite, outside the in-progress limit, or a shift starts its kind of work first | the `admit` row, or `shift.yml` `starts_first` |
| Next | it waits for one in progress to end ("Next when one in progress ends"), for an agent's slot or for its plan, with about how long from the median time a request is in progress; or the last pass held it for a hold, a pause or a stop that no longer stands, and the next pass admits it again | `selection.yml` `params.wip`, a role's `capacity`, `lifecycle.yml` `reactions.plan`, the `admit` row |
| Waits | a hold that stands on your control issue (then every request not in progress waits on it, on a person, until someone says `release`), an `after` on other work, a day to come, a park, a person's wait, a hold on it, a place it gave up while its work waits on no agent, or an `admission` row that leaves it out, with the wait it read | `core/control.py` `control.hold`, `lifecycle.yml` `waits.holds`, the `admission` row by its number |
| Held | a row needs a fact Mandately cannot read, said in words ("who filed it, which sets its class"), its filing lacks a part, or harness work is at its split | the row, with the fact it reads by its name, `selection.yml` `filing`, `params.split` |

The list groups the requests by what each waits on: an agent, a person or a rule. Work
that waits on no agent is filed by what it waits on now, read as the watch reads its wait, never by the words it had
when it gave its place up: a person, a date (a day to come, or a person's wait whose words name one), code to go live
(its change on a test box or CI, or merged work whose ship is to come), an outside party (a park), its quiet time, or
nothing. A group shows only while it holds a request, or while the address's filter names it. A request that waits on nothing is something to fix: it
links the finding that names it, on its own page. Release
follows the pattern for a word above: kept on the ledger as you, said on your control issue, and recorded on the
watch's next pass. Only a person who holds `release` in `people.yml` may say it. For anyone else it is switched off,
naming who may. Starting reads each decision as the watch recorded it, so a change in your rules shows after the next
pass.

# Work and ships

Released work starts in the order your rules give it, an agent builds it, Mandately lands it on main and a person's
`ship` puts it in front of your users. When something breaks on the way, an incident opens, and your rules say what
starts first until it is fixed. Each page names the rule that decides what it explains, with its file and key.

<!-- figure: ships | Work > Ships on the watch week: the next departure, the deploys of each week and the trains by week -->

::: cards
::: card [Who starts first](who-starts-first.md)
Which released request starts first, how many are in progress at once and why one waits: `selection.yml`.
:::
::: card [Builders and the runner](builders-and-the-runner.md)
The agent that builds each item, and the runner that starts it on your machine within your rules.
:::
::: card [Steps for a person](steps-for-a-person.md)
What only a person can do, filed by an agent and run on their own machine on a `yes`.
:::
::: card [Landing](landing.md)
How a change whose merge check passed reaches main, and what holds it.
:::
::: card [Ships and the daily departure](ships-and-the-daily-departure.md)
How a `ship` runs a deploy, the daily ask for one, and what `ship.yml` checks around it.
:::
::: card [Roll back or forward](roll-back-or-forward.md)
The 2 words that answer a failed deploy, and who may say them.
:::
::: card [Incidents](incidents.md)
An alert that fired: its triage note, its severity, its states and the mark on its fix.
:::
::: card [The shift](the-shift.md)
The events agreed beforehand that make defects and risks start first: `shift.yml`.
:::
::: card [Test boxes](test-boxes.md)
A running copy of your product in your cloud, where a change is checked before it merges.
:::
:::

# People's time

Oversight hours per merged change, one of [the three numbers](the-three-numbers.md), is the time your team spends
answering asks, doing its steps and reviewing changes. This page states the one rule that turns the ledger's times into
those minutes, from `core/metrics.py` `oversight`.

## The rule

The ledger records when a person acted: when they answered an ask, closed a step or reviewed a change. It does not
record how long they looked. Oversight hours, and the report's mix by people's minutes, turn those times into minutes
by one rule, each act up to a cap:

- An answer to an ask counts from when the ask reached the person to their answer, at most 15 minutes. An ask issue
  counts from its filing to the first word a person gave on it, at most 15.
- A step counts from when it opened to when it closed, at most 60 minutes. A cancelled step counts nothing.
- A person's review of a change counts from when the change got the commit reviewed to the review, at most 30 minutes.

A longer wait counts as the cap, because waiting is not work. An agent's or a bot's act counts nothing. Each act counts
once, in the window it fell in, for the person who gave it. A window where no person acted is not measured, never 0:
oversight hours, the headline and the mix by people's minutes all say "No person answered an ask, closed a step or
reviewed a change in this window."

## Where you see it

On Reports in the app, oversight hours stand with the other two of the three numbers. They name where their caps come
from: `core/metrics.py` `OVERSIGHT_CAPS`, Mandately's own default. No rules key sets them, so the line is read-only.
An issue's page says the same caps for the acts on that issue.

<!-- figure: reports-numbers | Reports, the three numbers: oversight hours with their caps, as `core/metrics.py` `OVERSIGHT_CAPS` sets them. -->

The report's mix by people's minutes counts the same minutes by the kind of work of each act's issue. Read
[Mix by people's minutes](how-reports-are-derived.md#mix-by-people-s-minutes).

## The rules behind it

- The rule: `core/metrics.py` `oversight`, its caps in `core/metrics.py` `OVERSIGHT_CAPS`: 15 minutes for an ask, 60
  for a step and 30 for a review.
- The number: `core/metrics.py` `oversight_hours_per_merged`. Read
  [its definition](../reference/report-measures.md#oversight-hours-per-merged-change).
- Who counts as a person: an agent is an account your board marks as one, or one `people.yml` names under `agents`.
  Every other account is a person's.

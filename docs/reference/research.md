# Research

Mandately's design rests on published work. This page names each source, who published it and when, and what it
supports in Mandately. Each link was read on 8 November 2026.

## The measures

### DORA's software delivery performance metrics

DORA, [dora.dev](https://dora.dev/guides/dora-metrics-four-keys/). The measures of how a team delivers software,
split into throughput and instability.

Supports the Delivery part of `mand report`: deploys, change lead time, change fail rate and time to recover. DORA's
current model adds a fifth, rework rate, which Mandately does not report. Read [How reports are
derived](../insights/how-reports-are-derived.md#delivery).

### State of AI-assisted Software Development 2025

DORA, 2025, [dora.dev](https://dora.dev/research/2025/dora-report/). It reports that AI works as an amplifier,
magnifying a team's existing strengths and weaknesses.

Supports reading a team's instability beside its throughput, as agents take on more of the work.

### Project to Product

Mik Kersten, IT Revolution, 2018, [itrevolution.com](https://itrevolution.com/product/project-to-product/). The Flow
Framework: kinds of work, and the flow measures over them.

Supports the Flow part of `mand report`. Mandately reports flow load as work in progress, flow time as release to done,
and flow velocity as issues done per week. It does not report flow efficiency or flow distribution.

## How decisions are delegated

### Manage by exception

PRINCE2, the [PRINCE2 wiki](https://prince2.wiki/Manage_by_exception). Each level decides within limits set by the
level above, called tolerances, and goes up only when a limit would be passed.

Supports asking only at the edge. Your [impact classes](../intake/impact-classes.md) set what agents decide alone, and an
[ask](../intake/asks.md) reaches a person past that.

### ITIL 4 change enablement

Axelos, 2019, [axelos.com](https://www.axelos.com/certifications/itil-service-management). It sorts changes into 3
types: standard, authorised once for every change of its kind; normal, authorised one by one; and emergency.

Supports the classes as an ITIL reader would read them. Work in D and E starts alone, as a standard change does. Work in
A to C waits for a person's `release`, as a normal change waits for its authority. This is a reading aid, not a rule.
We read ITIL 4 through published summaries, not the official text.

## What the design was read against

### Example error budget policy

Steven Thurgood, Google, 19 February 2018, in [The Site Reliability
Workbook](https://sre.google/workbook/error-budget-policy/). A policy agreed in advance: when a service has spent its
error budget, changes stop, except for urgent and security fixes, until it is reliable again.

Read for the shift: a change in which kinds of work start first, raised by an event agreed beforehand. The shift is
planned.

### Shape Up

Ryan Singer, Basecamp, 2019, [basecamp.com](https://basecamp.com/shapeup). How a team shapes work before it commits to
it, and bets on what to build next.

Read for the playbooks: how a kind of work runs, its phases and the word that ends each. The playbooks are planned.

### How it was checked

How we work was read against the Flow Framework, SRE error budgets, Shape Up, ITIL and PRINCE2. An independent review
checked that reading: another agent, one that had not written the design, and all of its changes were taken.

## Other tools' formats

Where another tool already has a format for the same thing, Mandately uses it. The Microsoft Agent Governance Toolkit's
audit format and HumanLayer's shape for a tool call that waits for a person are on [Other tools'
formats](../integrations/other-tools-formats.md), with the version of each that was read.

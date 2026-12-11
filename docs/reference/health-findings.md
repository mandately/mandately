# Health findings

Each kind of thing that needs a person: what Overview and `mand health` say about it, and the one action that clears
it on Overview. The kinds are `core/health.py` `KINDS`, each line is the one `core/lines.py` `health_line` writes,
and each action is `core/overview_reads.py` `ACTIONS`. All three are read when these docs are built, so a new finding arrives
here with its line. How to read them and act on them is on [What needs you](../insights/what-needs-you.md).

<!-- figure: overview-busy | Overview on a busy week: what is off, one card per subject, each with the one action that clears it. -->

## Every finding

<!-- health findings -->

The lines name a team made up for these docs, Wexby, with its issues and times. Yours name your own issues, people
and times. `mand health --json` names each finding by its kind, as the first column does.

## What Mandately fixes by itself

Some findings Mandately heals by itself, a set number of times, before it asks anyone. Which ones, and how, are the rows
of [`heals.yml`](rules/heals.md). A finding a heal fixed leaves the list, and one it did not goes to the roles its row
names.

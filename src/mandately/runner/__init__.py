# SPDX-License-Identifier: BUSL-1.1
"""The runner: the part of Mandately that sits with a team's agents on their own machine (STK-2617).

Where the agents run is named in the team's rules, `.mandately/zones.yml` (`zones.py`): each zone, the containers that
are it, and what it may hold. `isolation.py` checks that each zone holds only that: no credential its zone does not
list, no push credential where pushing is not allowed, no docker socket or folder of credentials, no place it may
write beyond its own, and no git hook planted in a workspace for a later command to run. It reads names, never a
value. `mand runner check` runs it.

The rules reach the agents themselves through their brief: an agent the board starts asks for it through Mandately's
MCP tools (STK-2675), and a session a person starts by hand gets it again after a compaction from Claude Code's one
hook (`mand brief`, STK-2673). Their runs reach the ledger through the board connection (Multica's `task-runs`).

`jobs.py` is the runner that takes jobs itself (STK-2970): it pulls an agent's job, refuses one out of its issue's
bounds before the agent starts, starts the rest with only their keys, and records each run on the ledger. `mand runner
start` runs it, `mand runner queue` queues a job.
"""

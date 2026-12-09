# Your team's rules

These files are your team's rules for Mandately. They say who may start work, whose go a change needs before it
merges, and which paths always need the owner's go. Mandately reads them from your main branch and records every
decision against the version it read.

| file | what it holds |
|---|---|
| `people.yml` | who is accountable, who holds each right, and which accounts are agents |
| `classes.yml` | the impact classes: for each, whether work starts, merges and ships alone or needs a person's word |
| `sensitive.yml` | paths that always need the owner's go, whatever the class |
| `lifecycle.yml` | the states a piece of work moves through, which board status means which state, how a fix for a broken deploy is marked, and an incident's and a key's states |
| `connections.yml` | the board and the repositories Mandately reads, and optionally your alerts, so each one that fires becomes an incident on your board (no credentials) |
| `prices.yml` | optional: what each model's tokens cost, so an agent's run has a cost, and the caps each budget may spend in a month and on one task; without it, Mandately's own list applies, with no caps |
| `playbooks.yml` | optional: your playbooks (change, epic, measurement, incident and rollout), each phase with what it produces, its appetite in agent runs and whose word ends it, the phases each stage turns on, and the board marks for an item's kind of work and playbook; without it, Mandately's own five apply |
| `shift.yml` | optional: the services you measure, the events agreed beforehand that make defects and risks start first until each one's exit (here, a sev 1 incident until it is resolved), and the quiet period that asks the owner what starts next; without it, only a person's `shift` on the control issue raises one |
| `schedule.yml` | optional: every job Mandately runs again and again, and how often; without it, Mandately's own schedule applies |
| `keys.yml` | optional: the keys your team holds, by name and never a value, the day each is due to be rotated, and the folders the leak check (`mand leaks`) reads; without it, nobody is asked to rotate a key |
| `roles/` | optional: the roles Mandately plays behind your board, one file each: what it may do, who acts as it, its zone and its model; without the folder, Mandately's own register applies, and a file of yours replaces only the role of its file name |

To change a rule, edit the file and open a pull request. A change here always needs the owner's go, because these
files are listed in `sensitive.yml`. Your next decisions follow the new rules as soon as it merges.

`mand report` shows the week's numbers from the ledger. The ledger stays on the machine that runs `mand watch`.

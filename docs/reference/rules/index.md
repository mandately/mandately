# Rules files

Your rules are files in `.mandately/` in your repository, and each file has its page here, named by the file. Each
page opens with where the app changes the file, then every setting with what it does, then the default pack's file
as it ships. A change to any of them is a pull request that waits for the owner's go:
[How rules work](../../workspace-management/how-rules-work.md) says how.

| file | what it decides |
|---|---|
| [`people.yml`](people.md) | who is accountable, who else holds each right, and which accounts are agents |
| [`classes.yml`](classes.md) | the impact classes, and whose word starts work, merges its changes and ships it in each |
| [`sensitive.yml`](sensitive.md) | the paths that always need the owner's go, whatever the class |
| [`lifecycle.yml`](lifecycle.md) | the states work moves through, which board status means which, and how a fix is marked |
| [`connections.yml`](connections.md) | the board and the repositories Mandately reads, and the cloud for test boxes, with no credentials |
| [`prices.yml`](prices.md) | optional: what each model's tokens cost, and each budget's caps |
| [`zones.yml`](zones.md) | optional: the places your agents run, and what each may hold |
| [`keys.yml`](keys.md) | optional: the keys your team holds, by name, when each is due to be rotated, and where the leak check looks |
| [`playbooks.yml`](playbooks.md) | optional: how each piece of work gets from its goal to done, and the words that end each phase |
| [`heals.yml`](heals.md) | optional: what Mandately fixes by itself when the watch finds something wrong |
| [`selection.yml`](selection.md) | optional: how your own control plane picks what starts next, so the watch compares it |
| [`schedule.yml`](schedule.md) | optional: every job Mandately runs again and again, and how often |
| [`shift.yml`](shift.md) | optional: the services you measure, and the events agreed beforehand that make defects and risks start first |
| [`ship.yml`](ship.md) | optional: what Mandately checks around a deploy, from each data plane's word to the smoke checks after it |
| [`routing.yml`](routing.md) | optional: which agent takes each item, and the seat each agent's runs use |
| [`guides.yml`](guides.md) | optional: guides for your agents; nothing reads your folder's copy yet |
| [`standards.yml`](standards.md) | optional: how your rules support the obligations of the standards your team chooses |

A role's file, an agent's and a skill's are under Agents and automation:
[`roles/<role>.md`](../../agents-and-automation/roles/index.md#a-role-s-file),
[`agents/<agent>.md`](../../agents-and-automation/agents-as-files.md#your-agents-definitions) and
[`skills/<name>/SKILL.md`](../../agents-and-automation/skills.md#your-team-s-skills).

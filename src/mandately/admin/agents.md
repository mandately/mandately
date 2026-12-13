<!-- area: 610 Agents All agents (each agent, its file, roles and runs) -->
<!-- area: 620 Agents Roles (the register, capacity, routing and seats) -->
<!-- area: 630 Agents Skills (who holds each) -->
<!-- counted: 60 All agents -->
<!-- counted: 70 Roles -->
<!-- counted: 80 Skills -->
<!-- read again: 70 each agent's last 14 days -->
<!-- in docs/workspace-management/the-app.md: app 140 -->
## Agents

Agents has 4 items in the menu, each a list at its own address behind a row of links: Agents (`/agents`), Roles
(`/agents/roles`), Skills (`/agents/skills`) and Runner (your zones). The first 3 come from your stack, on its page or
through `mand admin`, and each reads on its own. They show your board's agents as the watch last read them with its own
Multica sign-in, so everyone sees the same. Each row names the rule that decides it, with its file and key. The numbers
are read from your ledger, with the time they were read.

### Agents

Agents shows every agent of your team once: each one a file in `.mandately/agents/` defines, a role of your register
names, or your board has. A name in your rules and an agent on your board are one agent in 3 cases: the board uses
that name, `people.yml`'s `aliases` give the name that agent's id, or the board's name adds a note in brackets, such
as `Conductor (Claude Opus 5.5)` for `Conductor`. Each agent is a card: online or offline and where, a failed run,
whether it differs from its file, its runs a day and its runs and cost in the last 14 days. With no agent file and no
agent on your board, the list says "No agent yet." with New agent. New agent asks the agent's name, then shows the file
it adds, as `mand init` writes one, with what the check says; Open as a pull request opens it. Mandately reads your board's
agents after a pass, once every 5 minutes at most, so opening Agents asks your board nothing; until its first read, the files
and the ledger show, and where each agent runs shows after its next pass. When a read fails, the lists keep the last read,
and a note says your board's error and since when; the watch says it once. With no board in
`.mandately/connections.yml`, the note says your stack has no board connection.
With no right in `people.yml`, New agent, Write its file, Change its definition, Push to the board, New role, Change,
New skill and Change its text are switched off. One line under the links says why. Choose an agent and its page opens
at once from its card, then reads its own part: 4 sections, each at its own address and its own read, Overview
(`/agents/builder.md`), Work (`?tab=work`), Capabilities (`?tab=capabilities`) and Settings (`?tab=settings`). The list
holds each agent's card alone, so an agent's instructions and its settings are read only on its own page. The sections
show:

| section and part | what it shows |
|---|---|
| Overview: its definition | its file, as merged on main: what it is for, its model, its zone, its skills, its instructions and their version. An agent with no file yet shows Write its file, which starts one from your board's copy. |
| Overview: where it runs | its runtime on your board, online or offline, and the model the board runs it on; whether it has Mandately's tools; Claude Code's sign-in as the setup check last proved it; what on the board differs from its file; and the version last pushed |
| Capabilities: its roles | each role of your register it acts in, in one line: what the role does, what it may do and how many items it takes at once. Open the role in Roles marks its row there. |
| Work: the last 14 days | its runs and how they ended, the issues they worked on (how many, and the latest 5, with Show all for the rest), their minutes, tokens and cost, and the runs a person's word woke. Each number is defined in [How reports are derived](../insights/how-reports-are-derived.md#by-agent). |

Change its definition shows each key of its file as a setting, in place: what it is for, its model (one of
`prices.yml`'s), its zone (one of `zones.yml`'s) and its skills (your team's and your board's, each on or off). Each
setting says where its value comes from, the line it changes and what that means, then opens as its own pull request.
Its instructions are its text below the keys: change them in place, then Open as a pull request. Delete its file opens
the file's delete as a pull request. Its name is the file's: a new name is a new agent, so it changes in Files only.
Write its file, for an agent with no file yet, shows the file it adds from your board's copy. Open its file opens the
whole file under Settings > Files. The check refuses a model `prices.yml` lacks and a zone `zones.yml` does not name,
and says so under the setting.

Push to the board does for that one agent what `mand agents push` does. It makes the agent on your Claude Code runtime
when your board lacks it. It sends what differs from its file on main and gives it Mandately's tools. It also sends the
skills its file names where your board holds an older version. It asks first, as a word does. Mandately pushes with its
own Multica account, through the watch's connection to your board, never during one of its passes. The ledger records
the push as yours. A push needs `writes: true` under `board` in `.mandately/connections.yml`, and a right in
`people.yml`. When Multica refuses the change from Mandately's account, the page says why and records nothing. Make that
account an admin of your workspace, then push again.

Below the agents, one line says how many accounts `people.yml` names as the ones your agents act through (`agents`),
with a link to Settings, Company, People, where they change. Then come the runtimes of your workspace and the runner's
last isolation check.

### Roles

Roles is your register as a table: each role, what it does, what it may do, who acts as it, and how many items it takes
at once. Each role says where its file comes from: your own file in `roles/`, or the default pack's. How many items a
role takes at once comes from the `capacity` word on your control issue while one stands, with who said it and when.
Without one, it comes from the role's `capacity`, or 1 when the file sets none (Mandately's own default). On a phone
each cell keeps its words whole and the table scrolls sideways in its own box.

Change on a role's row opens each key of its file as a setting: what it does, what it may do, who acts as it (an agent,
or Mandately itself), its model (or one model per lane), its zone, how many items it takes at once and Retired, which
turns the default pack's role off. Change its text changes the text below the keys. A role whose file is the default
pack's says so: a change writes your own file, with the change, in place of the pack's. New role asks a name, the
default pack's role it starts from and who acts as it, then shows the file it adds. Each change opens as a pull request.
A retired role is listed with Delete its file, which puts the pack's role back. A role's name opens its page, with
2 sections, each at its own address and its own read: Overview (`/agents/roles/builder.md`) and Settings
(`?tab=settings`). Open its file there opens it under Settings > Files. The check refuses a role whose agent no
file in `agents/` names, and a model or a zone the other files lack.

Below the table is `routing.yml`: where an item's lane is read, which agent takes an item by its facts, the seat each
agent's runs use and its state now, and the lends. A seat is free, at its usage limit until its reset, or lent. Each
value is a setting: Change on a row opens it, and Add a route, Add a seat, Add a title and Add a lend set a new one.
Remove this row takes a route or a lend out. `routing.yml` has no row the rules must keep. The check refuses what the
file's loader refuses: a route to an agent that acts as no role that takes items, a role your register lacks, a seat
lent to itself or a lend that names no seat. Without the file, each item goes to the agent of the role its plan names,
and a first route or seat adds it. Under Advanced are the rules every agent runs under, which no rules file changes.

### Skills

Skills lists your team's skills in `skills/` and `.claude/skills/` on main: each skill, its folder, and the agents
whose file names it, or "Held by nobody". Beside its file's version it says the version your board holds, and which
agents your board gives it to where that differs. Your board's own skills, those outside your repository, are listed
below.

Push to the board on a skill does for that one skill what `mand skills push` does. It sends the skill's text from main
when your board holds another version. It gives the skill to each agent whose file names it, and takes it off the
others. Every other skill stays as your board has it. It asks first, as a word does. Mandately pushes with its own
Multica account, through the watch's connection to your board, and the ledger records the push as yours. A push needs
`writes: true` under `board` in `.mandately/connections.yml`, and a right in `people.yml`. When Multica refuses
Mandately's account a change to an agent, the page names each agent that waits. The skill's text is on your board all
the same. Make that account an admin of your workspace, then push again. An agent's Push to the board sends the skills
its file names.

Change its words on a skill opens its description, what it is for, as a setting of its `SKILL.md`; its `name` is its
folder's, so it changes in Files only. New skill asks the skill's name, then shows the `SKILL.md` it adds in
`skills/`. Each opens as a pull request of the skill's files, as Change its text does. Below your skills are the
default pack's skills, which `mand init` gives the agents of each role, read-only.

Change its text on a skill opens its files as merged on main, `SKILL.md` first, each changed in place. Open as a pull
request checks that the skill still reads as `mand skills push` reads it. Then it opens one pull request of the files
you changed, in the skill's own folder, on a branch of its own. A skill is no rules file, so its change opens apart from any rules file's. A skill is an
instruction to every agent that holds it, so the question and the pull request name those agents. The owner's paths
include `skills/*` and `.claude/skills/*`, so the owner's go merges it. The next push sends the new text to every agent that holds it.

# Glossary

The words Mandately uses, one meaning each. Use these; never their synonyms in the right-hand column.

| Term | Meaning | Not |
|---|---|---|
| Mandately | The product and the company. Capital M, one word. The command is `mandately`, alias `mand`. | MandatelyAI, the Mandately |
| open core | The core is source available (Business Source License 1.1, each release Apache-2.0 after three years); the adapters are open source (Apache-2.0). | open source (for the core), free software |
| mandate | The rules a team writes for who may decide what, per kind of work. In docs, "the rules" is fine; on the site, "the mandate" names the idea. | policy (in public copy), guardrails, governance layer |
| rules, rules files | The files in `.mandately/` that hold the mandate, changed by pull request. | config, YAML |
| owner | The person accountable for the team's work; they hold every right. | admin (the command `mand admin`, or Multica's workspace admin), manager, boss |
| person | Anyone on the team who is not an agent. | human (in copy), user (for team members) |
| agent | Software that does work: Claude Code, Codex, a team's own. | AI employee, copilot, teammate, bot (unless it is one) |
| ask | A request for a person's word, raised when a decision falls outside the rules. Always complete: what waits, why, the choices, what happens with no answer. | notification, alert (an alert source, such as Sentry, Grafana or an uptime probe), approval request |
| the edge | Where the mandate ends and a person decides. "You are asked only at the edge." | escalation |
| release | A person's word to start work that needs it. Also the button. A numbered Mandately is a version. | approve (for starting), kick off |
| go | A person's word to let a held change merge. Also the button. | approve, LGTM, sign off |
| hold | A person's word that stops work until a later word. | block (a `## Consent` or `## Outcomes` block), pause (the `pause` word), reject |
| ship | A person's word to put a change in front of users. A deploy is what a `ship` starts: a GitHub deployment, or a run of your deploy workflow. | deploy (for putting changes live: only a GitHub deployment, a deploy workflow's run and the roles' `deploy` word), release (that is a different word here) |
| impact class | How much a piece of work can affect: A irreversible or external, B money, C what users see, D internal and reversible, E reading and reporting. Unsure counts one class higher. Said by its name first, then the letter: What users see (C). | risk level, priority, tier |
| ledger | The one record of every unit of work and every decision on it. Reports read only the ledger. The app shows it under Record. | log, audit trail (except when naming the use), database (the stack's, for a person's own settings and the dashboards) |
| report | Numbers derived from the ledger for a window, never typed by hand. | dashboard (unless it is one), analytics |
| baseline | The same numbers, measured from a team's own history before Mandately. | benchmark |
| version | A numbered Mandately, such as 0.1.0. | release (for a version: `release` is a person's word) |
| a review that passes | A review that lets a pull request go on. It counts as a go when the reviewer holds go. | approving review, approved review |
| the merge check's login | The GitHub App or account that posts the merge check (`connections.yml` `identities`). | gate, the gate's login |
| merged change | A change that reached main, through a pull request or directly. | PR (when counting), commit (a git commit) |
| release to done | Time from the go-ahead (the latest `release`, else the start) to done. Median, in hours. | cycle time, lead time (DORA's change lead time) |
| oversight hours | The time people spend answering asks and reviewing, per merged change. | babysitting, supervision |
| owner touch | Anything the owner did on the record: a commit of their own, a comment, a word. | intervention |
| watch week | The first week, when Mandately records what the rules would decide and changes nothing. Said back to it after rules on, the header says Watch only. | shadow mode, dry run |
| Watch only | What the header says when someone said `watch` after the rules were on: Mandately records again and posts nothing until `rules on`. | |
| rules on | After the watch week, when the rules decide and asks reach people. | live mode, enforcement |
| board | Where a team tracks work: Multica today. | ticketing system, project tool |
| the app | The pages `mand admin` serves on your stack, from Overview to Settings. | the studio, the page (for the app), admin (for the app: the command `mand admin` keeps its name) |
| Integrations | The app's area for the tools Mandately connects to, each a connection. | |
| Flows | The app's area for how work moves, one screen per flow: Projects, Issues, Pull requests, Ships, Incidents and Loops. Its screens all say Flows above their title. | Flow (as a screen's kicker) |
| Loops | Every automation in one list, under Flows: each event row of `lifecycle.yml` and each job of `schedule.yml`. On a schedule is one of its filters. | Schedule (for the area: `schedule.yml` stays the file's name) |
| Starting | The requests waiting to start, and why each waits: Work > Starting. | |
| Record | The app's area that reads the ledger: one issue's trail, the signed export, retention, keys and training records. | |
| Settings | The app's area for how Mandately is set up: Integrations, Company, You, Setup check, Upgrade and Files. | Setup (for the area: Setup check keeps its name) |
| Files | The rules files as they read, under Settings, each with its history and its docs page. | Library (for the files: Multica's library of MCP servers keeps its name) |
| connection | How Mandately reads a board or git provider. In code and docs for contributors: adapter. | integration, plugin |
| runner | The part that runs on a team's machine and takes work within the rules. | worker (except Hatchet's worker, always named), agent host |
| person runner | The same runner on a person's laptop, doing the steps only a person can. | |
| outcome list | What must be true at the end of a piece of work. Only a person changes it, and each change is recorded. | goals, OKRs, deliverables |
| project | A project on the team's board, with its outcome list and the stage it is at: what the team works towards. Called project, as the board and GitHub call it. | initiative, programme, workstream |
| milestone | A named point in a project's outcome list, with the requests that reach it and when it is done. Not built yet. | |
| stage | Where a project is on its path, in the stages the team's rules name, such as new development, business as usual and retire. It moves on a person's exit word. | phase (a playbook has phases), status (a board status, a GitHub commit status, a connection's), milestone (that is a milestone) |
| playbook | How a kind of item runs: its phases, what each produces and the word that ends each one. Never the task order. In the docs, Playbooks is the page under Planning and `playbooks.yml` the file under Reference. | process, workflow (a GitHub workflow), template (a request template) |
| epic | The playbook for an outcome that splits into several builds, across repos or stages. A small piece of work runs `change` instead. | feature (as a playbook's name: a feature is a kind of work) |
| kind of work | Feature, defect, risk or debt (from the Flow Framework). Set at filing; a later change is recorded. | type, category (a state's category), ticket type |
| in progress | A released request that holds one of the places the in-progress limit allows at once (`selection.yml` `params.wip`): "1 of 1 in progress". An agent's slots are something else: the items it takes at once. | WIP slot, slot (for a request) |
| exit | The point where a phase, or a project's stage, ends on a person's word: `release`, a look, `ship`, `live`. "Your word at the exits." | gate, checkpoint, approval step |
| shift | A change in which kinds of work start first, raised by an event agreed beforehand, ending on its own exit. | freeze, code red |
| pack | A ready set of rules files a team starts from. | template (a request template), preset |
| Mandately's own default | The value Mandately's code gives a setting that neither the team's rules nor the default pack set. A screen names it with the file and the constant it comes from, such as `core/policy.py` `ROUNDS`. | the default pack (for a value from Mandately's code), built-in default, fallback |
| function | An area of a company's work beyond engineering, run with its own rules: compliance, support, marketing. | department, module |
| constitution | The rules about the rules: what may change them, and what always needs the owner. | meta-policy |
| consent | What a person agreed to when releasing work: its scope, the keys it may use, its spend. | permissions (a GitHub token's permissions) |

# What Mandately is

Mandately keeps your team's rules for who may decide what as files in your repository: your mandate. Agents work
inside it, you decide only what the rules leave open, and every decision lands on one ledger.

Your rules are the files in `.mandately/` in your repository, such as [`people.yml`](../workspace-management/people-and-rights.md#owner),
whose `owner` names the person accountable for the team's work. Read [How rules work](../workspace-management/how-rules-work.md) for each
file.

## How work runs

1. **Your board**: work is filed, on Multica.
2. **Your rules**: decide each step, whose word starts it, merges it and ships it.
3. **Agents**: do the work, inside your rules.
4. **You**: answer at the edge, where your rules leave a decision to a person.
5. **The ledger**: keeps every decision, with the rule that made it. Every report reads it.

## Three surfaces, one product

- **The app** is where your team works every day. Your stack serves it, behind each person's Multica sign-in: Overview,
  Inbox, Projects, Work, Agents and Reports, with Settings and flows one link away. A word given there counts the same
  as one typed on your board. Read [The app](../workspace-management/the-app.md).
- **The docs**, these pages, take you from nothing to your rules on, and explain each part.
- **The website**, [mandately.ai](https://mandately.ai), says what Mandately is and what it is not.

Between them sit the `mand` command on your server, your board and git. Mandately runs on your team's machine and
sends your code nowhere: your agents use your own model accounts. It reads Multica boards and GitHub.

Mandately records decisions. It does not review your code: your agents and your reviewers do.

## Pick your path

- **You already use Multica**: your team has a Multica workspace, and a daemon that runs your agents. Go to
  [Before you start](on-a-multica-you-run.md#before-you-start).
- **Start from nothing**: your team has GitHub and a server, and no board yet. [Start from nothing](start-from-nothing.md)
  is one command, `mand start`: it sets up the board, the daemon, your agents' tools and your rules, stopping only
  for you.

On either path, `mand ready` checks each piece of the setup in order. It names the first piece that is missing, with
its fix. Run it whenever you like: [read what it checks](on-a-multica-you-run.md#check-the-setup).

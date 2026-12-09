# Mandately documentation

Mandately keeps your team's rules for who may decide what as files in your repository: your mandate. Agents work
inside it, you decide only what the rules leave open, and every decision lands on one ledger.

::: flow
1. **Your board**: work is filed
2. **Your rules**: decide each step
3. **Agents**: do the work
4. **You**: answer at the edge
5. **The ledger**: keeps every decision
:::

## Four ways in

::: ways
::: way Set it up
### From nothing to your first week

One command on your server. It stops for 2 sign-ins and 3 questions, then opens a pull request with your rules.

[Start from nothing](getting-started/start-from-nothing.md)
:::
::: way Run the first week
### Watch, then turn your rules on

What Mandately records while it changes nothing, and how you decide to turn the rules on.

[Your first week](getting-started/your-first-week.md)
:::
::: way Change how work runs
### Change a rule

Every rule is a file in your repository. The app changes one field and opens the pull request.

[How rules work](workspace-management/how-rules-work.md)
:::
::: way Check the record
### Keep, export and verify

The ledger holds every decision with the rule that made it. Export it signed for an auditor.

[Export and verify the ledger](workspace-management/keep-export-and-verify.md#export)
:::
:::

## Every section

<!-- sections -->

::: note
**New here?** Read [What Mandately is](getting-started/what-mandately-is.md) first: three surfaces, one product. The
app is where your team works every day. Then read [the glossary](reference/glossary.md): the few words Mandately uses,
one meaning each.
:::

## The commands

[mand commands](reference/mand-commands.md) lists every command, what it does and where the app does the same.

## Your rules

Your rules live in `.mandately/` in your repository, and change by pull request. Each file has its page under
[Rules files](reference/rules/index.md), and [How rules work](workspace-management/how-rules-work.md) explains them.

## The source

<!-- if released -->
The source is on GitHub at [mandately/mandately](https://github.com/mandately/mandately). Mandately is open core: the
core is source available under the Business Source License 1.1, and the connections are open source under Apache-2.0.
<!-- else -->
The source is published with the first version. Mandately is open core: the core is source available under the
Business Source License 1.1, and the connections are open source under Apache-2.0.
<!-- end -->

To connect another board, git provider or tool, read [Write a connection](integrations/write-a-connection.md). The research the
design rests on is on [Research](reference/research.md).

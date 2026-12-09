<!-- area: 720 Reports Spend -->
<!-- in docs/workspace-management/the-app.md: app 100 -->
## Spend

Spend, under Reports, shows each budget this month. It reads the daily spend reading on your ledger, so it comes from your
stack, on its page or through `mand admin`, and says when it was read. Every row names the rule that decides it, with its file, such as
`prices.yml caps.agents`.

| part | what it shows | the rule |
|---|---|---|
| A budget past its cap | first: what it spent of its cap, and the ask that went to the owner, by name, with its issue. These are the budgets `mand health` names past their cap; a pot is never one, as each of its steps past a cap was asked about on its own. | `prices.yml` `caps.<budget>.asks`, `core/health.py` `over_cap` |
| Each budget | a meter: spent this month, the warn line, the pace by the month's end and the cap, then its state: open, warned, past its cap, no total, not read yet, or no source. What it counts: the bills of the spend sources that name it, and the agents' runs at the prices in `prices.yml`. Where each value comes from: your rules or the default pack, the file and the key, and "not set" for a default, such as `warn` at 70%. | `prices.yml` `caps.<budget>`, `core/spend.py` `spend.read`, `connections.yml` `spend` |
| Spend sources | each source in `connections.yml` `spend` with the budgets it feeds. A source no budget names says so, such as "GitHub Actions bill: not used by your rules": its bills are kept on the ledger and no budget counts them. | `connections.yml` `spend[<n>].budgets` |
| Bills by key | this month's bill of each key a spend source read, in the bill's own currency, and the budget that counts it, such as "key-agents (openrouter): 300 USD this month, counted by agents." A key no budget names, or one billed in another currency than `prices.yml`, is kept on the ledger and no budget counts it: the line says which. | `core/spend.py` `bill` |
| Tasks over their cap | each issue whose runs passed a budget's task cap this month, and its ask: hold or go. | `prices.yml` `caps.<budget>.task` |
| Runs without a cost | the runs this month on a model `prices.yml` does not list, and their issues. While there are any, a total is a lower bound. | `core/metrics.py` `unpriced_runs`, `prices.yml` `models` |
| Subscriptions at list price | each seat this month at its list price beside what is billed, and what covers the difference, each with its rule. | `prices.yml` `subscriptions.<seat>` |

A budget that counts no run, and that no spend source names, has no source: it reads 0 every day. A change to a cap is
a pull request to `prices.yml`, from Models and prices under Settings > Company. How a budget is read and when the owner
is asked is in [Spend and budgets](../insights/spend-and-budgets.md).

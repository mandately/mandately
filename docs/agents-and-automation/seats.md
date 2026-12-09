# Seats

A seat is the subscription an agent's runs use, by a name your team gives it, such as `build`. `routing.yml` `seats`
says which agents run on each seat, and `lend` lends an idle seat to one at its usage limit. A seat is only a name:
your rules never hold its token. Each run on your ledger names its seat, so a limit or a cost reads per seat.

## When a seat hits its limit

A run can stop because its seat hit its usage limit. The seat then sits out the limit until its reset, no new item
goes to an agent on it, and a reaction's wake to one waits for the reset. Once the seat is free, each run the limit
stopped runs again, once. While it waits, a row under
`lend` can lend it an idle seat, so its agents work on. Read
[Usage limits and lending a seat](../workspace-management/how-rules-work.md#usage-limits-and-lending-a-seat) for each case, and how the watch
moves a seat's token on Multica.

## Seats on the ledger

A `seat` row is one of the seats in your [`routing.yml`](../workspace-management/how-rules-work.md#usage-limits-and-lending-a-seat), by its name.
It is `limited` while the seat sits out a usage limit, with the reset, and `lent` while it runs another seat's agents,
with that seat and when they go back. Each change is one transition: `seats.limited`, `seats.reset`, `seats.lent` and
`seats.returned`. The run a limit stopped records `seats.limit` on its own row, and `seats.rerun` once it runs again or
never will, with the reason.

## Where you see them

Runner, under Agents in the app, shows each seat `routing.yml` names: free, at its usage limit with when it resets, or
lent; its agents; its runs this month and the runs its limit stopped; and its price this month, from `prices.yml`
`subscriptions`. Roles, beside it, changes the seats and the lends as pull requests. `mand health` lists each seat at
its limit, with the runs that wait. Read [The app](../workspace-management/the-app.md#runner).

## Read more

- [Routing](../workspace-management/how-rules-work.md#routing): which agent takes an item, and the seats in `routing.yml`.
- [Zones and keys](zones-and-keys.md): where your agents run, and the keys each place may hold.

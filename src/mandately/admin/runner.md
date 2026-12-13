<!-- area: 640 Agents Runner (where your agents run: zones, the isolation check, the runner's jobs, seats and test boxes) -->
<!-- count says: 40 Beside Runner, it is the zones in `zones.yml`. -->
<!-- counted: 85 Runner -->
<!-- in docs/workspace-management/the-app.md: app 150 -->
## Runner

Runner, under Agents, shows where your agents run and what each place may hold, by name. It reads your rules and your
ledger, so it comes from your stack, on its page or through `mand admin`, and says when it was read: "As of 10:42", with Read again. Every row names
the rule that decides it, with its file, such as `zones.yml zones.builders` or `routing.yml lend[0]`. Each card says
which file its values come from: your rules, or the default pack's file. The isolation check with the zones, the jobs,
the seats and the test boxes each read on their own, so the page draws what is ready first, each part in its own shape
in grey until it lands.

From the top:

| part | what it shows | the rule |
|---|---|---|
| The isolation check | the last time `mand runner check` ran: clean, such as "The isolation check was clean 6 minutes ago."; what it found, by kind and zone, such as "The Docker socket in builders"; late, when it is older than 30 minutes; or not run yet. The ledger keeps counts only, so run `mand runner check` on your server to see each finding. Below it, the job of your schedule that runs the check, with Run it now. | `core/health.py` `isolation`, `schedule.yml` `jobs.isolation`, `core/queue.py` `ask` |
| Each zone | a card: how its containers are matched (a Docker label or a name pattern), how many the last check found, the keys it may hold by name and never their values, where it may write, and whether it may push. | `zones.yml` `zones.<name>` |
| Jobs the runner took | the last 14 days, newest first: the job, its issue, its agent and zone, and running, done, failed or refused, as `mand runner start` said each. A refusal says why, such as "Zone builders does not list PAYMENT_API_KEY under `keys`." Runs your board starts itself are not the runner's, so they are left out. | `runner/jobs.py` `bounds`, `zones.yml` `zones.<name>.keys` for a key its zone does not list |
| Jobs that wait for the runner | each job `mand runner queue` put in the queue, oldest first: its issue, its agent and zone, the keys it is handed by name, and when it was queued. Below them, why `mand runner start` and `mand runner queue` stay in a terminal: they run on the runner's machine, with its keys, so this page starts and queues nothing. | `runner/jobs.py` `LedgerJobs`, `zones.yml` `zones.<name>` |
| Seats | each seat `routing.yml` names: free, at its usage limit with when it resets, or lent; its agents; its runs this month and the runs its limit stopped; its price this month; and whether it lends an idle seat or borrows one. | `routing.yml` `seats.<name>` and `lend`, `core/seats.py`, `prices.yml` `subscriptions.<name>` |
| Test boxes | each box up for a change, with its hours of its cap, such as "1.2 h of 3", and past its time once over it; each change whose check waits for a box, as at most `max_boxes` run at once; each box deleted in the last 14 days, with why; and each person's own box, up until when, with Stop. | `connections.yml` `cloud.max_hours` and `cloud.max_boxes`, `people.yml` `boxes.<person>` |

Run it now asks your scheduler to run the isolation check once, on its next beat, outside its schedule. It follows the
pattern for a word: kept on the ledger as you, and shown as asked, with your name, until it runs. Whoever holds
`release` in `people.yml` may ask it; for anyone else the button is switched off, naming who may. With no scheduler that
keeps running on your server, or a check running now, nothing is asked, and the page says why.

Stop says `down` on the box's issue and follows the pattern for a word above: kept on the ledger as you, and recorded
on the watch's next pass, when the box stops and keeps its disk. A word you said shows as said at once. The box's
person, the owner and whoever holds `box` in `people.yml` may say it. For anyone else the button is switched off,
naming who may.

Under Advanced is `zones.yml` as merged on main. Edit rules opens [Settings, Company, Zones](#company), where you change
each zone in place and a change is a pull request; with no zones, Add a zone opens it too. With no right in
`people.yml`, Edit rules and Add a zone are switched off, and Advanced says it is read-only for you. One line at the top
of the screen says why. How the runner works is in [Builders and the runner](../work-and-ships/builders-and-the-runner.md).

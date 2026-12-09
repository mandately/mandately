# Remove it

Removing Mandately takes 3 steps: stop the schedule, uninstall the command, and delete what it kept. Your ledger is
your record: to keep it, export it first, as [Export](../workspace-management/keep-export-and-verify.md#export) says.

The rules this page reads: [`schedule.yml`](../agents-and-automation/the-schedule.md#the-jobs), the jobs `mand schedule remove` stops.

Stop the schedule, then uninstall:

```bash
mand schedule remove
pipx uninstall mandately
```

Delete the folder under `~/.local/share/mandately/`, and remove `.mandately/` from your repository by pull request.

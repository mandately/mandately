# The wake hook and the brief

Two hooks keep a run to your rules without a person watching it. The wake hook, `mand wake`, ends a run that a
person's word woke, before it spends anything. The brief, `mand brief`, gives a session the issue it works on and your
rules for it, and gives them back after a compaction. The words the hook reads are your board's, and those of
`lifecycle.yml` `words`. What a run's end wakes is `lifecycle.yml` `run.wakes`.

## When a person speaks on an issue

Multica wakes an issue's agent on every comment. A word Mandately reads is for Mandately: `release`, `go`, `hold`,
`ship`, a word of your own from `lifecycle.yml`, or a reply to an agent's ask. A sentence or a mention is for the
agent, and its run goes on as before.

A word is for Mandately alone when only issue keys, a number, a class or a commit's sha follow it. Anything more is
for the agent too, such as findings under a `go`, or the points of a `changes:` reply. Mandately acts on the word all
the same: the `go` stands, and the reply answers the ask. The agent's run goes on and reads the rest.

A word goes on to an agent only when it addresses that agent's role. Today one word does: a `release` on a request
with no plan is the cue for the role that plans, whatever else the request waits on. When that role's agent holds the
request, its run goes on and plans it, and your reports count that run as work. Any other agent's run ends, as does
every other word.

The wake hook adds one line to the prompt of a run that a word woke: the run has nothing to do, and the line comes
before any other instruction to reply. It says to call no tool and reply with the one word Done. Multica posts a
run's last reply as the agent's comment, except an empty one, or Done on a run a comment started. So the run posts
nothing. The hook reads the run's
record on your board: what woke it, and which comments it was given. It adds the line only when one comment woke the
run, and that comment was a person's word. In the watch week it does nothing.

The ledger marks such a run, and counts of runs leave it out. Its cost stays in the cost per merged change. When a
marked run spends over 2,000 output tokens, `mand health` says so: the hook is missing, or it does not load.

### Install the wake hook

Mandately's server adds the hook itself. When Multica's daemon starts `mand mcp` in an agent's Claude Code run, the
server adds the hook to the settings of the user that runs the daemon, on that machine. From the next run, the hook is
on. A session a person starts by hand is left as it is, and so is a runtime other than Claude Code.

To add it before your agents' first run, or to check it, run these on the daemon's machine, as the daemon's user:

```bash
mand wake install
mand wake check
```

The first adds one hook to that user's Claude Code settings, beside any hooks already there. It names `mand` by its
path, as found on your PATH, so the hook runs whatever PATH the daemon gives it. The second says whether the hook is
there, and fails when it would do nothing: an older hook that looks for `mand` on a PATH that has none, or a path that
is gone. On the daemon's machine, `mand ready` checks the same, from the daemon's own PATH.

```json title="~/.claude/settings.json"
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "[ -x /home/ann/.local/bin/mand ] || exit 0; /home/ann/.local/bin/mand wake",
            "timeout": 30
          }
        ]
      }
    ]
  }
}
```

A Multica run loads these settings, and never your repository's `.claude/settings.json`. When the daemon's user has
`CLAUDE_CONFIG_DIR` set, the hook goes in `settings.json` in that folder.

When the server runs where `mand` is not on the PATH, as `python3 -m mandately.cli mcp`, the hook it adds runs
Mandately the same way, with that Python and that folder. On a machine without either, the hook does nothing, and
`mand wake check` says so. Hooks of earlier versions looked for `mand` on the PATH: run `mand wake install` again to
replace one.

Some machines have managed settings that allow managed hooks only. There, put the entry that `mand wake install
--print` prints in the managed settings file. On such a machine, `mand wake check` and `mand ready` read the hook in
that file, since no other loads.

## Sessions people start by hand

The third commit of `mand init` gives the sessions people start by hand the same brief and the same tools:

- Claude Code's hook, in `.claude/settings.json`, puts the brief back after a compaction.
- Mandately's server, in `.mcp.json`, gives the session Mandately's tools. Claude Code asks each person once before it
  starts a server from this file.

A Multica run does not load these two files: Claude Code reads them from the folder it starts in, and Multica starts
each run in its own folder, with your repository beneath it. Its agents get the tools from Multica's library instead.
A Multica run does load the Claude Code settings of the user that runs the daemon, which is where the wake hook goes:
[read how to install it](#install-the-wake-hook).

Mandately's Claude Code plugin brings the same hook and server to every session a person starts, in any repository.
It adds a skill that says how to work inside your rules: when to read the brief, check a path or ask a person. Cursor
reads it too, without the hook. It is in the public repository from the version after 0.1.0. Install it with
`pipx install mandately`, then `claude plugin marketplace add mandately/mandately` and
`claude plugin install mandately@mandately`. In a repository where `mand init` wrote the two files, the brief then
comes twice after a compaction.

### The hook

`mand init` writes the hook to `.claude/settings.json` in your repository:

```json title=".claude/settings.json"
{
  "hooks": {
    "SessionStart": [
      {
        "matcher": "compact",
        "hooks": [
          {
            "type": "command",
            "command": "command -v mand >/dev/null 2>&1 || exit 0; mand brief",
            "timeout": 30
          }
        ]
      }
    ]
  }
}
```

Claude Code runs it at `SessionStart` with the source `compact`, each time it compacts a session's conversation. A
compaction drops the brief the session had, so the hook runs `mand brief` and adds what it prints to the session.

It runs for each person who has `mand` installed, in sessions they start themselves. On a machine without `mand`, it
does nothing.

### The server

The setup adds Mandately's server to `.mcp.json` in your repository, beside any servers your team has there:

```json title=".mcp.json"
{
  "mcpServers": {
    "mandately": {
      "command": "mand",
      "args": ["mcp"]
    }
  }
}
```

### When they speak

In the watch week, the hook stays silent, and each tool answers that your rules are not on yet. They speak once your
rules are on: when the merged `connections.yml` sets `writes: true` for your board. Mandately reads the issue live from
your board, with the board login on the machine that runs the session. The hook posts nothing and writes nothing.

### What the brief holds

- The issue the branch names, by the key in the branch name, such as `WX-12-mirror`.
- Its state on your board.
- Its impact class, and whose word it needs to start and to merge.
- Whether it still waits for a `release`, and who said `hold` if it is on hold.
- Its consent: the scope, the keys and any other bounds, from its description and any consent posted since.
- The paths that always need the owner's go.
- The asks agents raised on it, open or with their reply.

A branch that names no issue gets one line instead. It tells the session to ask the person which issue the work is
for, then to work on a branch with its key in the name. A branch that names an issue your board lacks gets the same.

### It never refuses

The hook only reminds a session of your rules. The merge check on each pull request decides the merge. If Mandately
cannot read the board, it says so once and the session goes on without the brief.

### The earlier hooks

Earlier versions of `mand init` wrote 3 more hooks, all running `mand check`: at the start of a session, on each
prompt, and before each edit and push. They are removed. When `mand init` writes `.claude/settings.json`, it takes them
out and keeps your team's own hooks.

A repository that merged them before keeps them until someone deletes the `mand check` entries by pull request. Until
then they do nothing.

## Read more

- [Mandately's tools](mandatelys-tools.md): `brief` and the other tools an agent's run calls.
- [`words`](../reference/rules/lifecycle.md#words): a word of your own for one of the board's.
- [`run`](../reference/rules/lifecycle.md#run): the run ends that wake an agent.

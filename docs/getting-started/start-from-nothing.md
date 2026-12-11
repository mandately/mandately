# Start from nothing

One command on your server sets Mandately up from nothing: your board, the daemon that runs your agents, their tools
and your rules. It stops only for you: 2 sign-ins and 3 questions. Then it opens a pull request with your rules.

You need a Linux server you can reach with ssh, with Ubuntu 24.04 or Debian 12, or later, and a user that may use
sudo. You also need the repository that holds your rules on GitHub, the GitHub account your agents push as, an email
address for each person, and a model account for Claude Code, such as Anthropic's.

We suggest Multica as your board: Multica Cloud, or Multica on your own server under its licence. Either way, the
workspace is your team's. Mandately reads it and posts to it.

The rules these steps write:

- `owner` in [`people.yml`](../workspace-management/people-and-rights.md#owner): who is accountable, your second answer.
- `go_paths` in [`sensitive.yml`](../reviews/the-owners-paths.md#go-paths): the paths that always need the owner's go, your third.
- `writes` in [`connections.yml`](../integrations/multica.md#its-settings): `true` at once on a board with no history.

::: steps
::: step Install the command
Sign in to the server with ssh, as the user that will run your agents, never with `su` or `sudo -i`: `mand start`
needs the user's systemd, which only a sign-in starts. Then install the command:

<!-- if released -->
```bash
sudo apt update && sudo apt install -y pipx && pipx install 'mandately[postgres]'
```

The line installs pipx first, as Ubuntu and Debian leave it out.
<!-- else -->
::: note
Mandately is not released yet. Once it is, this line does this step:
`sudo apt update && sudo apt install -y pipx && pipx install 'mandately[postgres]'`
:::
<!-- end -->
:::

::: step Run mand start
Run this, with your repository's name:

<!-- if released -->
```bash
~/.local/bin/mand start your-org/your-repo
```
<!-- else -->
::: note
Mandately is not released yet. Once it is, this line does this step: `~/.local/bin/mand start your-org/your-repo`
:::
<!-- end -->

It does each step of the setup in order, says what it did, and stops only for you:

1. **Install what is missing.** It lists what it found and what it installs: git, `gh`, Docker, the `multica` command
   and Claude Code. Say yes, then enter your sudo password once. The same sudo keeps your agents running after you sign
   out.
2. **Your board**: Multica on this server, or Multica Cloud. On this server, it runs Multica's own install script, and
   keeps Multica at 0.8.1, the command and the images. Then it makes the owner, your workspace, the Mandately account
   and its token, as an admin.
3. **The owner's email, then your team's.** Each person after the owner is invited to the workspace.
   The Mandately account takes `mandately@` and the owner's domain. When that is a public one, such as gmail.com, it asks for an
   address your team reads, as its sign-in code goes there. The account signs in before it is made an admin.
4. **The Claude sign-in.** Open the address it shows, sign in, and paste the code back. It saves the token Claude
   prints where the daemon reads it, and proves it with one short turn on your model account.
5. **The GitHub sign-in**, as the account your agents push as: enter the code it shows at github.com/login/device.
   Mandately uses this sign-in too. It clones your repository and registers it with the workspace. A board with no
   project gets its first one, named for your repository: each piece of work belongs to a project. Then it turns off
   Multica's wake for finished sub-issues, so an ask you answer wakes no agent on its work.

On Multica Cloud, the accounts are made in your browser. `mand start` lists the steps, then asks for your workspace's
slug and the Mandately account's token, hidden as you paste it.

::: note
Without email, Multica writes each sign-in code to its backend's log, and `mand start` reads it there. Do that only on
a server nobody else can reach. With email set up (Multica's `RESEND_API_KEY`), it asks for each code from the email.
:::
:::

::: step Answer 3 questions
It asks 3 questions for your rules: the pack, who is accountable, and the paths that always need the owner's go. Each
has a suggestion; press Enter to keep it. The pull request lists everything else it assumed. A board that has history
gets one more question: watch for a week first, or rules on now. Read [Pick a pack](on-a-multica-you-run.md#pick-a-pack)
for what each pack changes.
:::

::: step Merge the pull request
**Merge it now?** Yes is your go on the rules. Then **Require Mandately's merge check on main?** Yes adds
`mandately/merge-check` to what main requires, and changes nothing else. With a GitHub App, main requires it from
the App: read [Require the check from Mandately's App](on-a-multica-you-run.md#require-the-check-from-mandately-s-app).

Then it starts Mandately's stack, adds your agents to the board, and checks the setup. A new stack is ready after the
watch's first pass, a few minutes after it starts, and `mand start` waits for that pass, up to 15 minutes. It ends with
"Nothing is missing" and the address of Overview, or with the first piece missing and its fix. Run it again after a
fix: it goes on from where it stopped.
:::
:::

## What you will see

`mand start` ends with the address of Overview. Open it and sign in with your Multica account, as
[Open the app](../workspace-management/the-app.md#open-the-app) says. When you chose to watch for a week first, your first week has started: the
baseline is measuring, and nothing is asked this week.

<!-- figure: day-one | Overview on day 1: your first week has started, and the setup check names the first piece missing. -->

For that week Mandately only watches: it records what your rules would decide and changes nothing on your board or in
git. Read [Your first week](your-first-week.md) for what it records, and how you decide to turn your rules on. A new
board has no history to watch, so its rules are on from the first day: Mandately posts its asks and the merge check at
once.

Write what your first project must deliver on Projects: its outcome list. Then file each piece of work as an issue on
your board. When an issue lacks its project, playbook or class, the Planner sets them from what you wrote and drafts
its consent lines. Open the issue on your stack's page, read the draft, and choose **Confirm and release**: the lines
then bind. Saying `release` on the board starts the work too, bound by your rules alone. Read
[What a filing names](../work-and-ships/who-starts-first.md#what-a-filing-names).

## Start from nothing by hand

These are the steps `mand start` takes, in its order, for a server it cannot set up or a step you want to do yourself.
Each step says where it runs: on the server, in your browser or on GitHub.

::: steps
::: step Get the server ready
On the server, install Python 3.11 or newer, git, pipx and the GitHub command line. On Ubuntu 24.04 or Debian 12, or
later:

```bash
sudo apt install python3 git pipx gh
```

Install Docker too, with its compose plugin, as Docker's guide says. Mandately's stack runs on it, and so does
Multica on your own server.

Do every step on the server as one Linux user, the one that will run your agents. That user needs sudo: the installs
use it, and Multica's install script puts its command line in `/usr/local/bin`.
:::

::: step Run Multica
Pick one:

- **Multica Cloud**: sign up at multica.ai. There is nothing to install.
- **On your server**: follow Multica's own guide, `SELF_HOSTING.md` in Multica's repository, with its images as they
  are. Multica sends sign-in codes by email, so set `RESEND_API_KEY` as that guide says.

This guide is tested with Multica 0.8.1. `mand ready` notes a daemon on another version.

::: note
Without email, Multica writes each sign-in code to its backend's log. Read codes there only on a machine nobody else
can reach, never on a public server.
:::
:::

::: step Make your workspace
In your browser, sign in to Multica as the owner: the person accountable for the team's work. Make a workspace and
note its slug, the short name in its address. Then invite each person by email, from the workspace's members page.
:::

::: step Add the Mandately account
Mandately posts as an account of its own. In your browser, as the owner, invite an email address you keep for it, as
an admin. With the `multica` command line signed in as the owner, this does the same:

```bash
multica workspace member invite mandately@your-domain --role admin
```

Accept the invitation as that account. Then, signed in as it, make a personal access token in its settings, under API
Tokens. It starts with `mul_`.

As a plain member, the account still watches, asks and records. It cannot make agents or add Mandately's server to
your workspace: an owner or admin then does both by hand. [Read why it is an admin](on-a-multica-you-run.md#a-multica-account-for-mandately).
:::

::: step Turn off the wake for finished sub-issues
Each ask Mandately files is a sub-issue of its work. When sub-issues finish, Multica wakes the agent of their parent
issue and posts what that run says, so each answered ask would bring a comment nobody asked for. In your browser, as
the owner, open your workspace's settings, then **Wakeups**, and turn off **On by default** under **When sub-issues
finish**.
:::

::: step Set up the daemon
The daemon is what runs your agents. On the server, install the `multica` command line as Multica's guide says, for
example with Homebrew:

```bash
brew install multica-ai/tap/multica
```

Then sign it in as the Mandately account, not as yourself, with the account's token. For Multica on your server,
name its address first:

```bash
multica setup self-host --server-url https://multica.your-domain
```

It saves the address, then waits for a sign-in in a browser. Over ssh, press Ctrl+C there: the address stays saved.
For Multica Cloud, skip this. Then, on either:

```bash
multica login --token
multica daemon start
```

The first line asks for the token. Keep the daemon running after you sign out, and start it after a restart of the
server:

```bash
multica daemon autostart enable
sudo loginctl enable-linger $USER
```

The autostart is a systemd service of your user. Without the second line, it stops when you sign out, and starts only
at your next sign-in.
:::

::: step Give the daemon Claude Code
Your agents run in Claude Code, with your team's own model account. On the server, install it, then make a sign-in
token for the server:

```bash
curl -fsSL https://claude.ai/install.sh | bash
claude setup-token
```

It prints an address to open in your browser. Sign in there, and the browser shows a code: paste it back. Then the
command prints the token, one line that starts `sk-ant-oat01-`. The code you pasted is not the token.

The daemon's service carries only your PATH, so a key you export in your shell never reaches it. Keep the token in a
file only you can read. This saves it, and refuses anything that is not a token:

```bash
mkdir -p ~/.config
F=~/.config/multica-daemon.env
read -rsp 'Token: ' T; echo
case "$T" in
  sk-ant-oat01-*) (umask 077; echo "CLAUDE_CODE_OAUTH_TOKEN=$T" > "$F") ;;
  *) echo 'That is not the token. It starts sk-ant-oat01-.' ;;
esac
unset T
```

Paste the token at the prompt: it stays hidden as you paste. With an API key instead, write `ANTHROPIC_API_KEY=` and
the key in that file. A key starts `sk-ant-api`. Then give the file to the daemon's service:

```bash
chmod 600 ~/.config/multica-daemon.env
systemctl --user edit multica-daemon
```

In the editor, add these 2 lines, save, then restart the daemon:

```ini
[Service]
EnvironmentFile=%h/.config/multica-daemon.env
```

```bash
systemctl --user restart multica-daemon
```

Later, `mand ready` checks the token's shape, then proves the sign-in with one short Claude Code turn on your
model account.
:::

::: step Give the daemon Mandately
Your agents start Mandately's tools with the `mand` command, so the daemon must find it. On the server:

<!-- if released -->
```bash
pipx install 'mandately[postgres]'
pipx ensurepath
```

The `postgres` part lets every `mand` on this server read the ledger in Mandately's stack.

Open a new terminal, so the shell finds `mand`, then restart the daemon from it, so the daemon finds it too:

```bash
multica daemon restart
```
<!-- else -->
::: note
Mandately is not released yet. This guide describes the first version, and `pipx install mandately` works once it is
out.
:::
<!-- end -->
:::

::: step Let your agents push
Your agents push branches and open pull requests as the GitHub account the daemon's user signs in with. Give that
account write access to your repositories, then, on the server:

```bash
gh auth login
gh auth setup-git
```

The second line lets git push and fetch without a password prompt.
:::

::: step Clone your repository
Your rules live in the repository your team works in most, usually your main product repository. On the server, give
git the name and email for the commits of the setup, then clone it:

```bash
git config --global user.name "Ann Smith"
git config --global user.email ann@your-domain
gh repo clone your-org/your-repo
cd your-repo
```

Run every `mand` command in this checkout from now on.
:::

::: step Keep your tokens in one file
On the server, make a folder only you can read:

```bash
mkdir -p -m 700 ~/.config/mandately
```

Keep the Mandately account's token in a file there:

```ini title="~/.config/mandately/env"
MULTICA_TOKEN=mul_...
# only if you run your own Multica server
MULTICA_SERVER_URL=https://multica.your-domain
```

Mandately reads your repositories and posts its merge check with your `gh` sign-in. To keep its posts apart from your
agents' pushes, give it a GitHub token of its own: add `GITHUB_TOKEN=` and the token to this file, then test it and
choose it on the GitHub card of [Integrations](../workspace-management/the-app.md#integrations). [Read which permissions it needs](on-a-multica-you-run.md#a-github-token).

```bash
chmod 600 ~/.config/mandately/env
```

Every `mand` on this server reads this file: the ones you run, your schedule's jobs and your agents' tools. A
command of your own in your schedule gets its tokens as variables of its environment. A token set in your shell wins
over the file, and `mand ready` says which one it read.
:::

::: step Start Mandately's stack
Mandately's stack runs beside your Multica, on this server: its own Postgres, Hatchet, the watch, the dashboards and
Grafana. Your Linux user needs to be in the `docker` group. In your checkout, on the server:

<!-- if released -->
```bash
mand up
```

It takes the tokens from `~/.config/mandately/env`, and asks for any that is missing. With no GitHub token there, it
uses your `gh` sign-in's, and takes it again after you sign in to `gh` again. It also asks for your Claude
key, for the agents your runner starts. Each prompt hides what you enter. Press Enter to skip the Claude key when
Claude Code is signed in on the server. It makes every password itself, in a settings file only you can read.

When Multica runs on this server, `mand up` finds it, keeps off its ports and joins its network. The stack's watch
reaches Multica there by its service name, `http://backend:8080`. It never starts or changes Multica.

The server keeps one ledger, in the stack's Postgres, which listens on the server's loopback only. `mand up` writes
its address into `~/.config/mandately/env`, so every `mand` on this server reads it. A ledger file that `mand` kept on
this server before is copied in once, before the stack's watch starts.

It runs once. Until the pull request of `mand init` is merged, the watch and the dashboards wait for your rules,
healthy, and start by themselves when they are on main. The stack then measures your baseline once, and `mand up` adds
the wake hook and your schedule on this machine. Every setup command ends with the first piece `mand ready` finds
missing, so you never need to guess the next step. [Read what the stack runs](turn-your-rules-on.md#run-it-on-a-server).
<!-- else -->
::: note
Mandately is not released yet. Once it is, `mand up` starts the stack from the installed package.
:::
<!-- end -->
:::

::: step Check your setup
In your checkout, on the server, with your workspace's slug:

```bash
mand ready --workspace your-slug
```

It names the first piece still missing. Until the pull request of `mand init` merges, that is your rules. Once they
name your workspace, `mand ready` alone does. [Read what it checks](on-a-multica-you-run.md#check-the-setup).
:::

::: step Go on with the setup
Your board runs, and the daemon can run your agents. Follow [Set up](on-a-multica-you-run.md#set-up) from its second step, Answer 3
questions: Mandately is installed already. Run every command there on the server, in your checkout.
:::
:::

## If Mandately says

::: says
| Mandately says | What to do |
|---|---|
| Your rules are not on main yet | Merge the pull request from the setup, then run the command again. |
| multica: no token | Sign in as the Mandately account with the `multica` command line, or set `MULTICA_TOKEN`. |
| Could not read the board | Check `MULTICA_TOKEN`, and `MULTICA_SERVER_URL` if you run your own Multica server, then run `mand init` again. |
| github: no token | Set `GITHUB_TOKEN`, or sign in with `gh auth login`. |
| api.github.com: rate limit reached; waiting until ... | Nothing. It goes on by itself after the reset. If it happens often, give Mandately a token from an account of its own. |
| Could not fetch main from origin | Give git credentials that work without a password prompt: `gh auth setup-git`, or a deploy key (see [Keep the watch running](turn-your-rules-on.md#keep-the-watch-running)). |
| git needs your name and email to commit | Set them with `git config --global user.name` and `git config --global user.email`, then run `mand init` again. |
| A branch called mandately/init already exists | A pull request from an earlier setup is open. Merge or close it, or pick another name with `--branch`. |
| A baseline is already recorded | The baseline stays as the reference. To measure it again, add `--replace`. |
| This repository already has .mandately/ on main | Your rules exist. Change them by pull request. |
| Your rules have a mistake in ... | The message names the file and the key. Fix it by pull request. |
| No Claude Code runtime of your workspace is online | Start the daemon on your server with `multica daemon start`, then run the command again. |
| More than one Claude Code runtime is online | Name the one for your new agents with `--runtime`. |
| Multica refused this login a change | Make the Mandately account an admin of your workspace, then run the command again. |
| The schedule is installed for another checkout | One machine runs one schedule. Run `mand schedule remove` in that checkout first. |
| The tmux session mandately runs the schedule of another checkout | One machine runs one schedule. Run `mand schedule remove` in that checkout first. |
| Neither systemd nor tmux runs on this machine | Install tmux, then run `mand schedule install` again. Or run `mand schedule` in a terminal that stays open. |
| systemd refused to start the timers | Read systemd's reason in the message, fix it, then run `mand schedule install` again. To take the files out, run `mand schedule remove`. |
| multica: writes are off | Your rules are not on yet, so Mandately changes nothing on your board. Until then, make your agents and give them the server [by hand](../agents-and-automation/mandatelys-tools.md#add-mandately-s-tools-to-multica). |
| Another mand schedule is running on this ledger | One runs already, and it runs every job. Leave it running, or stop it before you start another. |
| Hatchet is not installed | Run `pip install 'mandately[hatchet]'`, or leave out `--with hatchet` to run the jobs on this machine. |
| The Hatchet worker reads its token from ..., and there is none there | On a server with Mandately's stack, run `mand up`: it writes it. With a Hatchet of your own, put `HATCHET_CLIENT_TOKEN` in `~/.config/mandately/env`. Then run `mand schedule install --with hatchet` again. |
| The schedule runs here with the ... already, on ... | The queue and Hatchet refuse each other on one machine. Run `mand schedule remove`, then install the one you want. |
| Hatchet made no token for a worker on this server | Run `mand up` again once Hatchet is up. To read why, run `docker compose logs hatchet` in `~/.local/share/mandately/stack`. |
| Docker refused this user | Add your user to the `docker` group with `sudo usermod -aG docker $USER`, sign in again, then run `mand up` again. |
| Docker is not installed | Install Docker Engine and its compose plugin, as Docker's guide says, then run `mand up` again. |
| The stack's database is there, but ... lacks ... | The stack's `.env` lost a password its database holds. Put back the `.env` it was made with, then run `mand up` again. |
| The watch and the dashboards wait | Your rules are not on main yet. Merge the pull request of `mand init`: they start by themselves within a minute, and `mand up` runs once. |
| This mand lacks psycopg to reach it | Run `pipx inject mandately 'psycopg[binary]'`, then run `mand up` again. |
| The tokens file ... names another ledger in MANDATELY_LEDGER_URL | Every `mand` here reads that ledger, and the stack's watch keeps its own. To read the stack's, take the line out of `~/.config/mandately/env`, then run `mand up` again. |
| Mandately's stack on this server runs the watch, baseline and dashboards jobs | Nothing. The stack runs them, and the schedule runs the other jobs. |
:::

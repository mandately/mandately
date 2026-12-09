#!/bin/sh
# The mandately, page and dashboards services' entrypoint: keeps a clone of the repository that holds your rules in
# /work/rules, then runs a `mand` verb against it with the ledger in /state. The page reads the watch's clone, in the
# volume they share, so it waits for that clone and never clones, fetches or configures it. `watch` is the default; every other verb
# that keeps state gets /state the same way, e.g. `docker compose run --rm mandately upgrade` (the list below is every
# verb whose `--state` the CLI takes: tests/test_deploy.py holds it to the parser).
set -eu

repo=/work/rules
verb=${1:-watch}
if [ $# -gt 0 ]; then shift; fi
# The one credential helper (mandately.adapters.gitcred): it answers each clone and fetch with the git
# connection's credential, the GitHub App's token or GITHUB_TOKEN, read from the environment on each call; nothing
# secret is written to the clone. Set on each start, so a clone an older image made switches to it.
helper="!$(command -v python3) -m mandately.adapters.gitcred"
if [ "$verb" = page ]; then
  until [ -d "$repo/.git" ]; do sleep 5; done
elif [ ! -d "$repo/.git" ]; then
  if [ -z "${MANDATELY_RULES_REPO:-}" ]; then
    echo "MANDATELY_RULES_REPO is empty. Set it in deploy/.env to the repository that holds your rules." >&2
    exit 2
  fi
  echo "Cloning $MANDATELY_RULES_REPO into $repo."
  git -c credential.helper= -c "credential.helper=$helper" -c credential.useHttpPath=true \
    clone --quiet --filter=blob:none "$MANDATELY_RULES_REPO" "$repo"
fi
if [ "$verb" != page ]; then
  git -C "$repo" config --replace-all credential.helper "$helper"
  git -C "$repo" config credential.useHttpPath true
fi

# The watch and the dashboards read the rules as merged on the default branch (whatever origin's HEAD names: main, master
# or another), so before the first rules pull request merges they wait here, healthy, and start themselves: `mand up`
# runs once. The marker tells the healthcheck it is waiting; `why` says what it waits for.
rules_on_default_branch() {
  head=$(git -C "$repo" ls-remote --symref origin HEAD 2>&1) || { why="cannot reach origin: $(printf %s "$head" | tail -n 1)"; return 1; }
  branch=$(printf '%s\n' "$head" | sed -n 's|^ref: refs/heads/\([^[:space:]]*\)[[:space:]]*HEAD$|\1|p' | head -n 1)
  [ -n "$branch" ] || branch=$(git -C "$repo" symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null | sed 's|^origin/||')
  : "${branch:=main}"
  out=$(git -C "$repo" fetch --quiet origin "$branch" 2>&1) || { why="cannot fetch $branch: $(printf %s "$out" | tail -n 1)"; return 1; }
  git -C "$repo" cat-file -e "origin/$branch:.mandately/people.yml" 2>/dev/null \
    || { why=".mandately/people.yml is not on $branch yet"; return 1; }
  git -C "$repo" remote set-head origin "$branch" >/dev/null 2>&1 || true
}
case $verb in
  watch | dashboards)
    marker=/state/waiting-$verb
    said=
    until rules_on_default_branch; do
      if [ "$why" != "$said" ]; then
        echo "Waiting for your rules: $why. The $verb starts when the pull request merges."
        said=$why
      fi
      if [ ! -f "$marker" ]; then mkdir -p "$(dirname "$marker")" && : >"$marker"; fi
      sleep "${MANDATELY_RULES_WAIT_EVERY:-30}"
    done
    rm -f "$marker"
    # The baseline loop, in the background for as long as the watch runs. It measures the baseline once while none is
    # recorded, again every hour if that failed. Each minute it also takes a person's Run now on the schedule's
    # baseline job (Reports' Measure again) and runs it once, as the person who asked: `mand schedule --take`, which
    # also tells the page that this loop runs, so the page keeps a Run now only while it does.
    if [ "$verb" = watch ]; then
      watch=$$
      (
        measured='' retry=0
        while kill -0 "$watch" 2>/dev/null; do
          if [ -z "$measured" ] && [ "$(date +%s)" -ge "$retry" ]; then
            if mand -C "$repo" baseline --state /state --if-none; then measured=yes; else retry=$(($(date +%s) + 3600)); fi
          fi
          mand -C "$repo" schedule --state /state --take || true
          sleep "${MANDATELY_TAKE_EVERY:-60}"
        done
      ) &
    fi ;;
esac

case $verb in
  watch) exec mand -C "$repo" watch --state /state "$@" ;;   # at schedule.yml's `watch` cadence, from the rules
  page) exec mand -C "$repo" page --state /state "$@" ;;     # it waits for the rules on main by itself
  dashboards) exec mand -C "$repo" dashboards --state /state "$@" ;;   # at schedule.yml's `dashboards` cadence
  baseline | report | headline | health | ready | upgrade | agents | skills | runner | mcp | schedule | retention | export | ledger | leaks | training | explain | departure | preflight | defaults | inbox | adopt | notice | look)
    exec mand -C "$repo" "$verb" --state /state "$@" ;;
  *) exec mand -C "$repo" "$verb" "$@" ;;
esac

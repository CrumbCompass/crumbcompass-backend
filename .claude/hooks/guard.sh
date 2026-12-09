#!/bin/sh
# CrumbCompass guard for Claude Code (PreToolUse hook on Bash).
#
# Enforces the hard rules in crumbcompass-docs/claude/WORKFLOW.md, so they hold
# even when an instruction is missed. Exit code 2 blocks the command and shows
# the reason to Claude.
#
# Canonical copy: crumbcompass-docs/claude/hooks/guard.sh. Every repo carries an
# identical copy in .claude/hooks/guard.sh; after editing the canonical copy, run
# crumbcompass-docs/claude/sync-hooks.sh and open a PR in each repo.

input=$(cat)

# Pull a top-level string field out of the hook's JSON input (no jq dependency).
field() {
  printf '%s' "$input" | sed -nE "s/.*\"$1\"[[:space:]]*:[[:space:]]*\"(([^\"\\\\]|\\\\.)*)\".*/\1/p"
}

cmd=$(field command)
[ -z "$cmd" ] && exit 0
cwd=$(field cwd)

block() {
  echo "Blocked by the CrumbCompass guard: $1. See crumbcompass-docs/claude/WORKFLOW.md." >&2
  exit 2
}

# Only Morten or Vincent merge PRs.
if printf '%s' "$cmd" | grep -qE 'gh[[:space:]]+pr[[:space:]]+merge'; then
  block "only Morten or Vincent merge pull requests; leave the PR open for them"
fi

# No direct pushes to a default branch.
if printf '%s' "$cmd" | grep -qE 'git([[:space:]]+-C[[:space:]]+[^[:space:]]+)?[[:space:]]+push'; then
  if printf '%s' "$cmd" | grep -qE 'push[^;&|]*[[:space:]:+](main|master)([[:space:];&|]|$)'; then
    block "no direct pushes to main or master; push a branch and open a PR"
  fi
  branch=$(git -C "${cwd:-.}" branch --show-current 2>/dev/null)
  case "$branch" in
    main|master) block "you are on $branch; create a branch first, then push that" ;;
  esac
fi

# seed_local.py drops every table: only ever against SQLite.
if printf '%s' "$cmd" | grep -q 'seed_local'; then
  if ! printf '%s' "$cmd" | grep -qE 'DATABASE_URL=["'"'"']?sqlite:'; then
    block "seed_local drops every table; run it as DATABASE_URL=sqlite:///./local.db python -m scripts.seed_local"
  fi
fi

exit 0

#!/bin/sh
# CrumbCompass guard for Claude Code (PreToolUse hook on Bash).
#
# A safety net against *accidental* rule breaks by Claude, enforcing the hard
# rules in crumbcompass-docs/claude/WORKFLOW.md. It pattern-matches the command
# text, so it errs on the side of blocking; it is not a security boundary.
# The real controls are server-side (GitHub branch protection, once the org is
# on a plan that supports it for private repos) and in code (seed_local.py
# refuses non-SQLite databases itself).
#
# Exit code 2 blocks the command and shows the reason to Claude.
#
# Canonical copy: crumbcompass-docs/claude/hooks/guard.sh. Every repo carries an
# identical copy in .claude/hooks/guard.sh; after editing the canonical copy, run
# crumbcompass-docs/claude/sync-hooks.sh and open a PR in each repo.

input=$(cat)

# Pull a top-level string field out of the hook's JSON input (no jq dependency).
field() {
  printf '%s' "$input" | sed -nE "s/.*\"$1\"[[:space:]]*:[[:space:]]*\"(([^\"\\\\]|\\\\.)*)\".*/\1/p"
}

# Unescape JSON \" and \\ so quoted arguments match like the shell sees them.
cmd=$(field command | sed -e 's/\\"/"/g' -e 's/\\\\/\\/g')
[ -z "$cmd" ] && exit 0
cwd=$(field cwd)

has() { printf '%s' "$cmd" | grep -qE -- "$1"; }

block() {
  echo "Blocked by the CrumbCompass guard: $1. See crumbcompass-docs/claude/WORKFLOW.md." >&2
  exit 2
}

# Only Morten or Vincent merge PRs: gh pr merge (with any global flags), or the API.
if has 'gh[^;&|]*[[:space:]]pr[[:space:]]+merge' || has 'gh[^;&|]*[[:space:]]api[^;&|]*/merge'; then
  block "only Morten or Vincent merge pull requests; leave the PR open for them"
fi

# No pushes to or from a default branch. Any push in a command that also names
# main/master as a ref is blocked, wherever it appears (errs on the side of blocking).
if has 'git[^;&|]*[[:space:]]push([[:space:]]|$)'; then
  if has '(^|[[:space:]:+/"'"'"'])(refs/heads/)?(main|master)(["'"'"']|[[:space:];&|)]|$)'; then
    block "no pushes to main or master; push a feature branch and open a PR (run the push as its own command)"
  fi
  branch=$(git -C "${cwd:-.}" branch --show-current 2>/dev/null)
  case "$branch" in
    main|master) block "you are on $branch; create a branch first, then push that" ;;
  esac
fi

# git diff/log/show options that write files, run external programs, or read
# files outside the repo (the read-only git commands are pre-approved).
if has 'git[^;&|]*[[:space:]](diff|log|show)([[:space:]]|$)' && has '--(output|no-index|ext-diff|textconv)'; then
  block "git diff/log/show with --output, --no-index, --ext-diff or --textconv is not allowed"
fi

# .env files hold real secrets (backend: the production database). .env.example is fine.
envrefs=$(printf '%s' "$cmd" | grep -oE '(^|[[:space:]/"'"'"'=<])\.env(\.[A-Za-z0-9_-]+)?(["'"'"']|[[:space:];&|)>]|$)' | grep -v '\.env\.example')
if [ -n "$envrefs" ]; then
  block "commands that touch .env files are off limits (they hold real secrets); ask a human to check or change them"
fi

# seed_local.py drops every table. The script itself refuses non-SQLite URLs;
# this catches the obvious mistake earlier.
if has 'seed_local' && ! has '(^|[;&|][[:space:]]*)DATABASE_URL=["'"'"']?sqlite:[^;&|]*seed_local'; then
  block "seed_local drops every table; run it as DATABASE_URL=sqlite:///./local.db python -m scripts.seed_local"
fi

exit 0

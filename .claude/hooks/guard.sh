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

# Decode JSON escapes: \" and \\ become what the shell sees; every other escape
# (\n \r \t \f \b \uXXXX) becomes a command separator, so multi-line commands
# split where the shell splits them and nothing hides behind an escape.
cmd=$(field command | sed -E -e 's/\\\\/\x01/g' -e 's/\\"/"/g' -e 's/\\u[0-9a-fA-F]{4}/ ; /g' -e 's/\\[bfnrt]/ ; /g' -e 's/\x01/\\/g')
[ -z "$cmd" ] && exit 0
cwd=$(field cwd)

has() { printf '%s' "$cmd" | grep -qE -- "$1"; }

block() {
  echo "Blocked by the CrumbCompass guard: $1. See crumbcompass-docs/claude/WORKFLOW.md." >&2
  exit 2
}

# Only Morten or Vincent merge PRs: gh pr merge (with any global flags), the
# REST or GraphQL merge APIs, or a gh alias that could hide either.
if has 'gh[^;&|]*[[:space:]]pr[[:space:]]+merge' || has 'gh[^;&|]*[[:space:]]api[^;&|]*/merge' \
  || has 'mergePullRequest|enablePullRequestAutoMerge' || has 'gh[^;&|]*[[:space:]]alias[[:space:]]+(set|import)'; then
  block "only Morten or Vincent merge pull requests; leave the PR open for them"
fi

# No pushes to or from a default branch. Any push in a command that also names
# main/master as a ref is blocked, wherever it appears (errs on the side of blocking).
if has 'git[^;&|]*[[:space:]]push([[:space:]]|$)'; then
  # Keep pushes plain so the checks below see what git will do: no other-repo
  # options (the branch check reads the current repo) and no shell expansion.
  if has 'git[^;&|]*[[:space:]](-C|--git-dir|--work-tree)' || has '[$`]'; then
    block "run git push plainly from inside the repo (no -C/--git-dir/--work-tree, no \$variables or backticks)"
  fi
  # JSON \uXXXX escapes never appear for ordinary letters in Claude's commands,
  # so one in a push command can only hide a ref name.
  if field command | grep -q '\\u'; then
    block "git push commands may not contain \\u escapes"
  fi
  # --all, --mirror and glob refspecs push main/master without naming it.
  if has '[[:space:]]--(all|mirror)([[:space:]=]|$)' || has 'push[^;&|]*\*'; then
    block "git push --all, --mirror or wildcard refspecs would push main/master too; push one named branch"
  fi
  if has '(^|[[:space:]:+/="'"'"'])(refs/heads/)?(main|master)(["'"'"']|[[:space:];&|)]|$)'; then
    block "no pushes to main or master; push a feature branch and open a PR (run the push as its own command)"
  fi
  branch=$(git -C "${cwd:-.}" branch --show-current 2>/dev/null)
  case "$branch" in
    main|master) block "you are on $branch; create a branch first, then push that" ;;
  esac
fi

# git diff/log/show options that write files, run external programs, or read
# files outside the repo (the read-only git commands are pre-approved). Git
# accepts unique prefixes of long options, so match prefixes: --ou(tput),
# --no-in(dex), --ext(-diff), --textc(onv). Also external-diff/pager overrides.
if has 'git[^;&|]*[[:space:]](diff|log|show)([[:space:]]|$)'; then
  if has '[[:space:]]--(ou|no-in|ext|textc)' || has 'GIT_EXTERNAL_DIFF|GIT_PAGER|diff\.[^[:space:]]*\.(command|textconv)|diff\.external|core\.pager'; then
    block "git diff/log/show with --output, --no-index, --ext-diff, --textconv or external diff/pager overrides is not allowed"
  fi
fi

# .env files hold real secrets (backend: the production database). .env.example is fine.
# Any token starting with .env counts (.env, .env.local, .envrc, …) except
# exactly .env.example.
envrefs=$(printf '%s' "$cmd" | grep -oE '(^|[[:space:]/"'"'"'=<:\\])\.env[^[:space:]"'"'"';&|)<>]*' | sed -E 's/^[^.]+//' | grep -vxF '.env.example')
if [ -n "$envrefs" ]; then
  block "commands that touch .env files are off limits (they hold real secrets); ask a human to check or change them"
fi

# seed_local.py drops every table. The script itself refuses non-SQLite URLs;
# this catches the obvious mistake earlier.
if has 'seed_local' && ! has '(^|[;&|][[:space:]]*)DATABASE_URL=["'"'"']?sqlite:[^;&|]*seed_local'; then
  block "seed_local drops every table; run it as DATABASE_URL=sqlite:///./local.db python -m scripts.seed_local"
fi

exit 0

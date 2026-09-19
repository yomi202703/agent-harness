# Allow-list .gitignore for a new repository

Read this when a repository is being created, or when `hooks/pre-commit` warns at
a root commit that the `.gitignore` is not allow-list shaped. It used to be the
`git-init` skill; that skill was retired on 2026-09-19 (d-ah-20260919-009) because
the hooks below enforce the parts that matter and this template was the one thing
only the skill carried.

## Shape

Ignore everything, then restore only what may be tracked. A deny-list ("ignore
these") fails when something is forgotten; an allow-list fails closed.

```gitignore
# Allow-list: ignore everything, then restore only what may be tracked.
/*
!/.gitignore
!/README.md
# Add one line per top-level item to track, for example:
# !/src/
# !/skills/

# Inside restored directories, still drop state, secrets and PII.
**/.DS_Store
**/__pycache__/
**/node_modules/
**/.venv/
**/.env
!**/.env.example
# Development history, real data and personal settings stay local.
**/*-private/
**/local_defaults.json
.leak-denylist
```

Do not rewrite it into a deny-list later. The second layer, `leak_scan.sh`, kills
PII that slips into what the allow-list admitted; loosening the first layer leaves
only the second.

## The rest of a safe first commit

1. `git rev-parse --git-dir` first; an existing repository is not re-initialised.
2. Identity: `git config user.name '<handle>'` and
   `git config user.email '<handle>@users.noreply.github.com'`. The pre-commit
   hook refuses any other author email unless the repository sets
   `git config leak-check.allowEmail true` once.
3. Gate: `sh <leak-check>/leak_scan.sh install` sets `core.hooksPath` to the
   skill's `hooks/` (`install --copy` copies both hooks into `.git/hooks/` with
   `chmod +x` when another tool already owns `hooksPath`), initialises the
   global denylist from `.leak-denylist.example` if it is missing, and ends
   with `doctor`, which prints one ok / warn / FAIL line per wiring fact. The
   `git-gate` PreToolUse hook blocks an agent's commit or push in a repository
   whose `doctor` would show the hooks missing.
4. Denylist: words that matter only in this repository (a client name, an id
   shape as `re:\b[0-9]{13}\b`) go in `$(git rev-parse --git-common-dir)/leak-denylist`;
   words that matter everywhere go in the global file `install` created beside
   `leak_scan.sh`. A tracked `.leak-denylist` stops `leak_scan.sh` with
   `GATE: error`, and `doctor` names it.
5. Audit before the first commit: `sh <leak-check>/leak_scan.sh --tracked`, and
   redact or ignore whatever fails.
6. Commit. A remote defaults to private; public only after `--tracked` passes.

# A new repository's first commit

Prepare this audit before running local setup, which creates the repository's
first commit on `main`.

## .gitignore

`setup_repo.py` writes the common ignore block from
`harness/global/gitignore.common` and the farm's runtime paths into
`.gitignore`. Keep real data in the ignored `data/` directory. Add any
project-specific paths to `.gitignore` before staging existing files.

## The rest of a safe first commit

1. Run `git rev-parse --git-dir` in the target directory. If it has no Git
   repository, run `git init -b main`.
2. Set the commit identity with `git config user.name '<handle>'` and
   `git config user.email '<handle>@users.noreply.github.com'`. The pre-commit
   hook refuses any other author email unless the repository sets
   `git config leak-check.allowEmail true` once.
3. Run `sh <leak-check>/leak_scan.sh install`. It sets `core.hooksPath` to the
   skill's `hooks/` (`install --copy` copies both hooks into `.git/hooks/` with
   `chmod +x` when another tool already owns `hooksPath`), initialises the
   global denylist from `.leak-denylist.example` if it is missing, and ends
   with `doctor`, which prints one ok / warn / FAIL line per wiring fact. The
   `git-gate` PreToolUse hook blocks an agent's commit or push in a repository
   whose `doctor` would show the hooks missing.
4. Put repository-specific private terms in
   `$(git rev-parse --git-common-dir)/leak-denylist`. Put shared private terms
   in the global denylist that `install` creates beside `leak_scan.sh`.
5. Stage any existing setup files intended for the first commit and run
   `sh <leak-check>/leak_scan.sh --tracked`. Redact or ignore any findings.
   The installed pre-commit hook scans the staged setup files, including the
   files setup generates.
6. Run `~/harness/agent-harness/scripts/setup_repo.py --root PATH --hosting local`.
   Setup creates the initial commit. For hosted setup, use the chosen hosting
   option. Set up hosted repositories as private and run the tracked audit
   before making them public.

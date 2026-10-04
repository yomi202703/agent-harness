---
name: docops
description: Check the four documentation governance roles in any git repository, observe its directory shape, and verify migrations or read-only fleet sweeps.
---

# docops

Use for a documentation governance check, a commit boundary integration, or
migration validation. Resolve this skill's path through symlinks before locating
scripts. The shared validators remain in agent-harness; never copy repository
content into this skill. Read the target repository's freeze pointer before
changing governance documents. Preserve append-only units, relations and frozen
prose. This skill performs checks; it does not authorize editing or migrating a
repository.

Run `python3 <skill>/scripts/check_repo.py --root <repo> [--json]`.
Omitting `--root` finds the git toplevel from the working directory. Exactly four
checks run: root AGENTS.md pointers and size, docs/TODO.jsonl format, decision
unit/relation records, and failure records (`docs/failures/`, added 2026-10-05). Ledger discovery is confined to this root, in order:
`docs/decisions`, `report/decisions`, `decisions`. Each absent target independently
skips. An existing AGENTS.md without a usable ledger is an evaluation error.
Exit 0 means passed or skipped, 1 means a violation, and 2 means an evaluation
error without any violation. A violation takes precedence over an error.

Human output starts with the absolute real root. Every diagnostic starts with a
path in that root. JSON output is a single object with `root` and `checks`; each
check has `name`, `argv`, `exit`, `lines` and `state` (passed, failed, error,
skipped). Delegated stdout and stderr are captured into `lines`.
For a read-only cross-repository run add `--no-staged-only`; it is forwarded to
the decision validator and disables both the numeric-claim and append-only
index guards. A commit boundary must retain those guards.

Run `python3 <skill>/scripts/check_tree.py --root <repo> [--json]` separately.
It reads the owner's Repository shape tree in `harness/global/CLAUDE.md`.
JSON has `root` and `items` with `name`, `state`, `condition`. Exit 0 means all
required items exist, 1 means some are absent, 2 means the root or shape could
not be evaluated. The secret environment file is never inspected or reported.
Unit directories require a decisions README; `_dev/` requires plan and archive;
`data/raw/` requires sources.md. Optional raw/received inputs and drafts are
observed through their existing directories; external provenance is not guessed
from arbitrary filenames. Existing data directory names are left alone. Source
may be src/, scripts/, source/, or a directory containing Python __init__.py.
Do not add this completeness observation as a fourth commit gate.

Run `python3 <skill>/scripts/verify_migration.py --root <repo>` with:

- `--absent <path>...` for removed files or directories (including dangling links).
- `--no-literal <string> --scope <pathspec>...` for each independent group.
  Scopes belong only to the preceding literal; a scope without a literal is an
  argument error. No scopes means the whole repository. Tracked and untracked
  files are both searched, because a migration's own output is not staged yet
  and a tracked-only search certified a tree whose new files it could not see.
  Gitignored paths are never searched, which is what keeps the secret
  environment file uninspected. `--tracked-only` restores the commit-boundary
  reading. Git errors raise rather than certifying an empty inventory.
- `--json-valid <path>...` for JSON parsing.

Migration assertions exit 0 when all pass and 1 for violations. Use explicit
pathspec exclusions for immutable history. This program never moves anything.

Record a fleet with `python3 <skill>/scripts/sweep_fleet.py --repos <csv>
--out <json>`. The output must be outside every inspected root, and every root
is checked for that before the first one is inspected: the guard used to sit
inside the sweep, so a fleet whose output path lived in its last repository
swept every repository before it and then refused. Recording writes no file
inside the inspected repositories and makes no judgement about exits.
It preserves input order in `{"rows": [{"root": "absolute real path", "argv":
["strings"], "exit": 0, "stdout": "text", "stderr": "text"}]}`.
Judge that file with `--check <json> --expect-rows <n>`. The expected count comes
from the caller, never the recording. Exit 0 requires that count, exits in 0/1/2,
no Traceback in either stream, the root as the first stdout line, and every
remaining nonempty line in either stream starting with a path under that root.
Foreign roots are rejected even when absent from the fleet. Inspect violations;
a fleet is allowed to fail governance rules while passing this execution audit.

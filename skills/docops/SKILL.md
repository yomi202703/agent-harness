---
name: docops
description: Check the four documentation governance roles in any git repository, observe its directory shape, and verify migrations or read-only fleet sweeps.
---

# docops

`S=~/harness/agent-harness/skills/docops` is this skill; four scripts under `$S/scripts/`, one per job, run as `python3 $S/scripts/<name>.py`. Each prints its facts with `--help`, and every non-zero exit ends with a `NEXT:` line naming the move: follow it. The scripts check and record; they never edit the repository they read, nor does this skill authorise it.

The four roles are the ones in the owner's global CLAUDE.md table: root `AGENTS.md`, `docs/TODO.jsonl`, `docs/decisions/`, `docs/failures/`.

| job | command | what you choose |
| --- | --- | --- |
| the commit gate on one repository | `check_repo.py [--root <repo>]` | the root (default: the git toplevel of the cwd); `--no-staged-only` only for a read-only look at a repository you are not committing in |
| is the tree complete | `check_tree.py [--root <repo>]` | the root; an observation against the repository shape in the owner's global CLAUDE.md, not a gate |
| did a migration land | `verify_migration.py --root <repo> --absent <path>... --no-literal <text> --scope <pathspec>...` | which paths must be gone; which literals must not appear and where, one `--scope` group per literal, e.g. `--scope . ':!docs/decisions'`; `--tracked-only` to ignore untracked files |
| a fleet, read-only | `sweep_fleet.py --repos <path,path,...> --out <json>`, then `sweep_fleet.py --check <json> --expect-rows <n>` | the fleet (one row per repository; `~` expands), an output path outside every repository in it, and the row count you know and the recording does not; a passing `--check` is the clean sweep; the rows hold each repository's verdict |

`--json` on the first two prints one object. Before changing any governance document in the target repository, read its `docs/decisions/README.md`; units, relations and frozen prose are append-only.

# herdr-ops delegation: design

Status: implemented 2026-10-03 without a plan stage, on the owner's word (「plan使う必要ないです。も実装しちゃって」). Live smoke of `--write` passed 2/2 on 2026-10-03 (d-ah-20261003-101500) with a worker kind since removed (d-ah-20261005-115510); a claude reader smoke passed 3/3 on 2026-10-05. Traces, bounded output, safe re-delivery and the SKILL.md split were added on 2026-10-05 (below).

## What this is for

The owner talks to one agent. That agent discusses, briefs, and reports; it does not do the work. Work goes to workers it starts on herdr, in the shape of kunchenguid/firstmate (captain = owner, first mate = the conversational agent, crew = herdr workers). The reason is efficiency: the agent that discusses keeps a context free of file reads, retries and test output, and the owner can watch or type into any worker's pane.

Why herdr workers and not in-process subagents: a subagent can also run in the background and also returns only a summary, so parallelism and context separation alone do not decide it. What does is that a herdr worker is visible and can be typed into, outlives the conversational agent's compaction or restart, can be claude or codex, and is bounded per worker by its own argv. Short read-only lookups can stay subagents.

## Decided

| decision | content |
|---|---|
| d-ah-20261003-084905 | only writing workers get a worktree; readers run in the delegating agent's cwd |
| d-ah-20261003-085907 (supersedes 084906) | no automatic merge; the delegating agent reports branch, worktree path, diff stat, check result; merging is the owner's act; exec_guard farm-bare-merge stays |
| d-ah-20261003-084907 | herdr-ops itself is generalized; no separate skill |
| d-ah-20261003-085908 | any git repository from the start; farm lane where `harness/farm/` exists, plain git worktree elsewhere; a writer outside a git work tree is refused |
| d-ah-20261003-090732 | the data directory is `data/` and holds inputs only; delegation symlinks it whole; trees that deviate are fixed on their own queues (TDF: TODO row p3) |
| d-ah-20261003-091530 | dependencies are linked like the data directory: `data`, `.env`, `.venv`, `node_modules`, each only if the main tree ignores it |
| d-ah-20261003-091100 | a `--write` worker may commit on its own branch; push stays denied (held by the brief since d-ah-20261005-115510); its clause that the delegating agent reads the diff is superseded by d-ah-20261005-130403 |
| d-ah-20261003-095546 | a worker asks mid-task by appending `needs-decision:` / `blocked:` to `<report>.status`; `wait_report.py` ends as `needs_decision` / `worker_blocked` and resumes with `--status-from` |
| d-ah-20261003-095547 | invoking herdr-ops turns on a frontmatter PreToolUse hook refusing `Agent`, `Task` and `Workflow` for the session; `hooks` admitted to skillctl's key set |
| d-ah-20261003-095548 | runs live under `~/.local/state/herdr-ops/runs/`; `spawn.py --report` records the report; `pending.py` lists uncleaned runs after a restart; `cleanup.py` marks `cleaned_at` |
| d-ah-20261003-101500 | `smoke_live.py --write` is the standing writer check; the status channel, `pending.py` and the deny hook measured live |
| d-ah-20261005-115507 | every script appends a best-effort trace beside the run; `measure.py` summarises; spawn time is `agent start` (~4 s), script-side calls are milliseconds |
| d-ah-20261005-115508 | stdout capped at 1024 B with overflow to a detail file; `deliver.py --task-file` composes the brief; at most one re-send, only while the pane is still idle, else `delivery_unconfirmed` |
| d-ah-20261005-115509 | SKILL.md is the interface contract (≤4096 B); detail lives in `reference/ops/` section files named one per Read next line |
| d-ah-20261005-115510 | the cancelled worker kind removed; kinds are claude (default) and codex; herdr and git prohibitions are held by the brief for every kind |
| d-ah-20261005-124716 | the writer smoke reuses one fixed, marked repository; `--trust-setup` leaves one tab per kind where the owner answers the folder-trust dialog once; a blocked start records `trust_needed` |
| d-ah-20261005-130403 (supersedes the diff-reading clause of 091100) | a reviewer reader in the writer's worktree, briefed by `deliver.py --reviewer`, returns a verdict of at most 1500 B checked by `review_summary.py`; the delegating agent never reads the diff or test output |
| d-ah-20261006-110952 | `spawn.py` retries `agent_name_not_found` once: the failed tab is closed and retired from the ledger, a fresh tab starts under the same name; a second failure is `agent_name_not_found` |

## Shape of the change

The five pinned scripts stay as they are and keep their contract. What is added sits beside them and calls them.

### 1. `spawn.py --write`

A new flag. Without it, behaviour is unchanged (a reader). With it, before `tab create`:

1. Resolve the repository: `git -C <cwd> rev-parse --show-toplevel`. Not a work tree: exit 2 `not_git` and create nothing.
2. Cut the worktree:
   - repository holds `harness/farm/`: refuse unless `--lane <name>` is given and the lane was opened by `open_lane.py` (which needs a committed contract, d-ah-20260906-005). The script does not write contracts; the delegating agent does, as today.
   - otherwise: `git worktree add -b deleg/<name>-<stamp> <path> HEAD`, with `<path>` under `~/.local/state/herdr-ops/worktrees/<repo>-<hash8>/`, outside every repository. (Briefly moved into `<repo>/.claude/worktrees/` by d-ah-20261003-093821 on a misread trust measurement; moved back by d-ah-20261003-094751: Claude Code checks the primary checkout's trust, not the location.)
3. Link into the new worktree, from the main tree, each of `data`, `.env`, `.venv`, `node_modules` that exists there and is ignored there. A directory becomes a real directory of per-child symlinks: a symlink named `data` does not match the ignore pattern `data/` and shows as untracked, and a per-worktree `info/exclude` is not read (both measured 2026-10-03). Each link is re-checked against the worktree's status and removed if it would show.
4. Record in the main tree's status which paths were dirty at cut time, so the brief can say "these changes are not in your tree" (HEAD is the base; uncommitted work is not carried).
5. Pass the worktree as `--cwd` to `tab create`, and write `worktree`, `branch`, `base_commit` into the ledger entry.

### 2. Registry of delegation worktrees

The ref store is the registry, not a file: branches under `refs/heads/deleg/` plus `git worktree list --porcelain`. This is the lesson of d-ah-20260805-008 (a work-tree registry is rewound by `git reset --hard`).

New script `worktrees.py`:

- `list` — every `deleg/*` branch: worktree path, base commit, commits ahead, whether it is merged into the main branch, whether its worktree is dirty.
- `close --branch <b>` — removes the worktree and deletes the branch only when it is merged, or when `--discard` is passed (the owner said to drop it). Refuses a dirty worktree. Farm lanes are closed by `close_lane.py`, never here.

`cleanup.py` is unchanged: it closes tabs and never touches a worktree, because an unmerged branch has to outlive the tab.

### 3. Waiting without stopping the conversation

The recipe runs `wait_report.py` in the background (Claude Code: Bash `run_in_background`), so the delegating agent keeps talking to the owner and is re-invoked when the report lands or the wait ends in an error code. `wait_report.py` itself does not change. SKILL.md's recipe changes from a foreground sequence to: spawn → deliver → background wait → (conversation continues) → on completion, read report, report outcome, cleanup.

### 4. Report and hand-off for a writer

On completion a reviewer reader is spawned in the writer's worktree and briefed with `deliver.py --reviewer --base <base> --branch <branch>`; its bounded verdict, validated by `review_summary.py`, is the final check before the owner merges (d-ah-20261005-130403). The delegating agent reads only that verdict, never the diff or test output, and reports branch, worktree path, the verdict and its diffstat. It does not merge.

### 5. A reader that wrote

Before spawning a reader, record `git status --porcelain` of its cwd. `cleanup.py` compares. New entries are reported to the owner as `reader_wrote` with the paths. A warning, not a refusal: another session may have written the same tree in the meantime, and the comparison cannot tell them apart.

### 6. Orchestra

Unchanged in shape. A child that writes is spawned with `--write` by the orchestra and gets its own worktree; the orchestra reports each child's branch. The orchestra itself is a reader unless it writes.

## Open questions

1. (settled by d-ah-20261003-091100: writers commit, push denied, the delegating agent reviews.)
2. (settled by d-ah-20261003-091530: linked.)
3. Whether `spawn.py` should decide reader vs writer, or the brief. This design makes it the caller's flag; nothing infers it.
4. Where the conversational agent's "do not do the work yourself" rule lives. No command decides it, so it is prose in SKILL.md.

## Rejected for v1

- treehouse as the worktree backend for non-farm repositories: it copies `.worktreeinclude` files rather than symlinking, its pool reuse needs the branch merged (fine with manual merge, but couples lifetime to it), and it adds an external binary to pin. Revisit with open question 2.
- herdr's own `worktree` verbs: unmeasured on 0.9.0 (model.md), and they bypass the farm.

## Verification

- Unit tests with `fake_herdr.py` plus a temporary git repository: `--write` cuts a worktree on `deleg/*`, symlinks `data/` and `.env`, passes it as `--cwd`, refuses outside a work tree, refuses a farm repository without `--lane`.
- `worktrees.py close` refuses an unmerged branch without `--discard` and a dirty worktree.
- `smoke_live.py --write` runs a writer round against a scratch repository (built; d-ah-20261003-101500). Since d-ah-20261005-124716 it runs in a fixed repository the owner trusted once per kind; claude and codex each passed 2 of 2 writer rounds unattended on 2026-10-05.

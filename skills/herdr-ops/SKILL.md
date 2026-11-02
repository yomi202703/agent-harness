---
name: herdr-ops
description: Delegate work to herdr CLI agents with report-based completion and isolated writer worktrees; use inside `HERDR_ENV=1`.
hooks:
  PreToolUse:
    - matcher: "Agent|Task|Workflow"
      hooks:
        - type: command
          command: python3 "$HOME/.claude/skills/herdr-ops/scripts/deny_delegation.py"
    - matcher: "Bash"
      hooks:
        - type: command
          command: python3 "$HOME/.claude/skills/herdr-ops/scripts/deny_herdr_commands.py"
---

# herdr-ops

Choose whether the task benefits from a visible, resumable worker session.
Delegate repository inspection, implementation, retries and test execution to
workers; keep task judgment, briefing, review of validated results and owner
reporting in this session.

- Choose each assignment's scope, reader or writer role, and worker family.
  Choose a full round (`scripts/round.py --help`) for a writer and fixing
  reviewer, or bare workers for independent and parallel assignments.
- Answer worker questions within session authority. Resolve input and
  permission requirements externally; decide who can supply the missing
  input without automating approval. Reserve Spec changes, undelegated acts,
  landing on main and irreversible acts for the owner.
- Judge a finding by its reachable trigger, expected behavior under the Spec
  or an existing contract, actual behavior and evidence. Internal code need
  not be named in the Spec. Missing tests, coverage and hypothetical states
  alone are not defects; zero findings is a valid result.
- Verify handed findings against the current branch before treating them as
  open or closed. Decide whether a defect remains, a fix introduced a new
  defect, or an earlier defect moved. Choose the reason for closing an item
  and the next approach for one that remains.
- The fixing reviewer takes a spec mismatch (code against a cited Spec or
  contract passage) as correct and fixes it without a test. It decides a bug,
  handed or from its own search, by a reproducing test under `_dev/explore/`:
  a failing test means fix and rerun; a passing one closes the item with
  `closed: R:I wrong: test <path> passed: <reason>`. A test that caught a real
  defect stays under `_dev/explore/kept-tests/` until the lane closes; every
  later fixing reviewer runs every kept test, and a failing kept test is a
  finding to fix. At lane close a kept test goes with the worktree, and
  reaches main only as a regression guard with its line in `EVIDENCE.jsonl`.
- Handle exhausted rows and repeated findings within session authority.
  Change your own scoping and approach when an earlier defect is still
  present; report any real defect left behind in plain words. Choose further
  work from the validated result, escalating a Spec change only when needed.
- When proposing landing, explain the branch, worktree, commits, verdict,
  checks, diffstat and material findings from the validated results so the
  owner can judge the proposal.

For worker-family and model tradeoffs, consult `reference/ops/recipe-kinds.md`.
Outside-check material follows `scripts/outside_check.py`: the conversation
budget is 1,000,000 UTF-8 bytes. Codex splits whole files across conversations
with repeated shared context. For both clients, a file that cannot fit whole
with that context is answered unavailable with its path, byte size and budget,
and counts as answered. Oversized changed files are listed instead of packed;
files that fit are supplied whole, without truncation. See
`reference/ops/readers-writers.md` for the rally and split behavior.
When deciding whether an orchestra is worth its extra pane and report hop,
consult `reference/ops/orchestra.md` and `reference/recipes.md` (a2).
When unsure whether work belongs in this session or a worker, consult
`reference/ops/judgment.md`.

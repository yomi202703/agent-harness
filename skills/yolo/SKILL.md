---
name: yolo
description: Execute an approved implementation plan continuously through delegated subagents. Use when the user says "yolo", invokes "/yolo", or asks to run an agreed plan to verified completion without routine check-ins while keeping main as the orchestrator rather than the implementer.
---

# YOLO

Run an approved plan to verified completion with a fresh implementer for each task, an independent task review after each implementation, and a whole-branch review at the end.

## Controller boundary

- Main reads the plan, resolves ambiguities, creates the task ledger, dispatches workers, checks evidence, accepts or rejects work, and integrates accepted results.
- Main does not implement, test, or fix worker scope. Return gaps to the implementer or a fresh fixer.
- Run tasks continuously. Stop only for an unresolved blocker, an ambiguity that changes the approved plan, or completion.
- Keep one writer at a time unless native isolation makes the write scopes independent.

## Preflight

1. Confirm that the plan is approved and names concrete tasks and acceptance criteria. If no approved plan exists, stop and use the planning workflow first.
2. Read the plan once. Extract global constraints and scan for contradictions between tasks, constraints, and review requirements.
3. Present all plan contradictions as one batched owner question. If none exist, continue without a check-in.
4. Read [references/using-git-worktrees.md](references/using-git-worktrees.md) and establish or confirm isolation.
5. Record the branch merge base and create the durable workspace with `scripts/sdd-workspace <repo-root> <plan-file>`.
6. Create one ledger entry per task: `id / status / owner / brief / report / base / head / validation / review`.

## File handoffs

- Generate a task brief with `scripts/task-brief PLAN_FILE N`. The printed file is the single source of task requirements.
- Give the implementer the brief path, the task's place in the project, interfaces established by earlier tasks, resolved ambiguities, validation commands, and a report path.
- Do not paste the whole plan or accumulated task history into a dispatch.
- Require the implementer to write the full report to the report path and return only status, commits, a one-line validation summary, and concerns.
- Generate a review package with `scripts/review-package BASE HEAD`. Give the reviewer the brief path, report path, review-package path, and the exact global constraints that bind the task.

## Model selection

- Specify the worker model explicitly on every dispatch.
- Use the configured mechanical model for complete, isolated one-file or two-file tasks.
- Use the configured standard model for multi-file integration, debugging, and prose specifications.
- Use the most capable configured model for architecture judgments and the final whole-branch review.
- Use at least the standard model for reviewers unless the diff is mechanically trivial.

## Task loop

For each pending task:

1. Record `BASE=HEAD`, generate the task brief, and mark the task `in_progress`.
2. Dispatch a fresh implementer using [implementer-prompt.md](implementer-prompt.md). Give it the absolute path to [references/test-driven-development.md](references/test-driven-development.md).
3. Require implementation, focused tests, self-review, commit, and the structured report.
4. Handle the returned status using the routing below.
5. Read the actual diff and validation evidence. Do not accept the worker summary as proof.
6. Generate the review package and dispatch a fresh read-only reviewer using [task-reviewer-prompt.md](task-reviewer-prompt.md).
7. If the reviewer reports Critical or Important findings, dispatch one fixer with the complete task finding list. Require covering tests and append the fix evidence to the same report.
8. Generate a new review package and dispatch a fresh reviewer. Repeat until approved or three review/fix rounds have failed to converge.
9. Record Minor findings in the ledger for final-review triage.
10. Mark the task `done` only when acceptance, validation, spec compliance, and task quality all pass.

## Worker status routing

- `DONE`: inspect the diff and evidence, then review.
- `DONE_WITH_CONCERNS`: read the concerns. Resolve correctness or scope concerns before review; record non-blocking observations and continue.
- `NEEDS_CONTEXT`: provide only the missing context and re-dispatch.
- `BLOCKED`: determine whether the cause is missing context, insufficient reasoning, excessive task size, or a broken plan. Add context, choose a stronger worker, split the task, or escalate the plan issue accordingly.
- Never retry an unchanged dispatch after a worker reports a blocker.

## Review rules

- Task review is scoped to the brief and actual task diff. Whole-branch review happens once after all tasks.
- Reviewer prompts remain neutral. Do not instruct a reviewer to ignore a finding or pre-rate severity.
- Do not ask a reviewer to repeat tests already evidenced by the implementer unless a concrete risk requires one focused check.
- Treat a plan-mandated defect or a conflict between a finding and the approved plan as an owner decision. Present the finding beside the controlling plan text.
- Resolve every `Cannot verify from diff` item before accepting the task.
- Re-review every fix. An implementer's self-review never replaces independent review.

## Durable progress

- Store briefs, reports, review packages, the ledger, and merge-base metadata under the workspace created by `scripts/sdd-workspace`.
- Update the ledger after each dispatch, review, fix, and acceptance.
- After compaction or resume, trust the ledger and `git log`, not conversational recollection.
- Do not re-dispatch tasks already marked `done` unless integration validation reopens them.

## Final review and handoff

1. After all tasks are `done`, run the plan's combined validation from the integrated branch.
2. Generate `scripts/review-package MERGE_BASE HEAD` and dispatch the most capable reviewer with [references/code-reviewer.md](references/code-reviewer.md), the plan, the package, and the accumulated Minor findings.
3. If final review finds issues, dispatch one fixer with the complete list, require covering tests, and re-run final review.
4. If combined validation fails, reopen the responsible task and return it to a worker.
5. When validation and final review pass, read [references/finishing-a-development-branch.md](references/finishing-a-development-branch.md) and perform its completion handoff.

## Completion return

```text
STATUS: DONE | BLOCKED
PLAN: path
TASKS: done/total
COMMITS: range
VALIDATION: commands and results
FINAL_REVIEW: approved | blocked with findings
LEDGER: path
HANDOFF: merge/PR/keep/discard result or pending owner choice
```

## Scope

The owner said: 「うんmspが誰がtdfかをわかっていないんだよね。というケースが結構あってね.」, chose to have it investigated, and after the report said: 「じゃあtodoにしてください.」

Facts from `_dev/explore/session-identity/report.md` (2026-10-21, read-only investigation):

- On 2026-10-21 a project session looking for the session that handles another project sent its question to an unrelated read-only web-search investigator spawned by an agent-harness session.
- `ListAgents` shows each peer as a name, a `[ref]`, kind, status and age. The name is the user-chosen session name, or else the basename of the session's working directory plus a two-character suffix. No cwd, project, role, task or title is shown.
- Sessions started in the same directory differ only by that suffix; four `agent-harness-*` peers were listed at once.
- herdr holds each pane's cwd, terminal title and herdr agent name (set by `skills/herdr-ops/scripts/spawn.py`), but nothing joins them to the messaging name.
- Claude Code supports user-chosen session names, which `ListAgents` shows; no script in this tree sets one.
- Nothing on this machine records which session handles which project.

Finished behaviour: not settled yet. Whether to give sessions meaningful names when they start, or to add a lookup from project to session, is the owner's to decide later; the Acceptance stays the placeholder until then.

## Owned paths

- `docs/failures/f-ah-20261005-153841.md`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/contract-0.9.0.md`
- `skills/herdr-ops/reference/model.md`
- `skills/herdr-ops/reference/ops/orchestra.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-kinds.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/_worktree.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deny_delegation.py`
- `skills/herdr-ops/scripts/deny_herdr_commands.py`
- `skills/herdr-ops/scripts/flags.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`

## Acceptance

`python3 scripts/todo_v3.py acceptance-missing --row t-ah-20261021-153821`

## Execution notes

Reconciliation 58cfaef42dc176ac9fa5325a4a94f43b78009633 t-ah-20261021-153821 CONSOLIDATE: The owner merged this row into t-ah-20261019-224528 on 2026-10-23 (「9まとめる」); its Spec is docs/specs/multiple-main-sessions.md. Target: t-ah-20261019-224528.

## Source text

# A session can tell which peer session handles a project

## Scope

The owner said: 「うんmspが誰がtdfかをわかっていないんだよね。というケースが結構あってね.」, chose to have it investigated, and after the report said: 「じゃあtodoにしてください.」

Facts from `_dev/explore/session-identity/report.md` (2026-10-21, read-only investigation):

- On 2026-10-21 a project session looking for the session that handles another project sent its question to an unrelated read-only web-search investigator spawned by an agent-harness session.
- `ListAgents` shows each peer as a name, a `[ref]`, kind, status and age. The name is the user-chosen session name, or else the basename of the session's working directory plus a two-character suffix. No cwd, project, role, task or title is shown.
- Sessions started in the same directory differ only by that suffix; four `agent-harness-*` peers were listed at once.
- herdr holds each pane's cwd, terminal title and herdr agent name (set by `skills/herdr-ops/scripts/spawn.py`), but nothing joins them to the messaging name.
- Claude Code supports user-chosen session names, which `ListAgents` shows; no script in this tree sets one.
- Nothing on this machine records which session handles which project.

Finished behaviour: not settled yet. Whether to give sessions meaningful names when they start, or to add a lookup from project to session, is the owner's to decide later; the Acceptance stays the placeholder until then.

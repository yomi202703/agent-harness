# A herdr worker asks the Supervisor who it is

## Scope

### The owner's words (verbatim)

- 2026-11-04: 「herdr-agent-identity: herdr
  で動く作業者は、普段は自分が誰かを知る必要がない。なので常に指示文で名前や役割を渡すのではなく、知りたいときにその場で
  Supervisor に問い合わせて知れればよい。agent-supervisor2 の Supervisor が、`show`
  と同じやり方で呼んだ相手を見分け、台帳にあるその作業者の名前・役割・lane・round・起動元を返す問い合わせを足すことを考えて
  ほしい。台帳に足りない項目があれば何が要るか調べて。完成の確認は、その問い合わせのテストだけを走らせるものにする。調べれば
  わかることは私に聞かず、わからないことだけ質問して。」
- 2026-11-04, answers to this investigation's questions (1: where a worker
  learns of the command; 2: what 起動元 means; 3: replace the held row
  `t-ah-20261021-142655` or add a row beside it; 4: which round number):
  「agent-whoami 質問への答え。1 AGENTS.md に supervisor.py whoami があることを 1
  行書いておく。指示文には入れない。2
  起動元、という表現はよくなかったかもね。別にその用途限定ではないから気にしなくてもいいかも。ただ session
  同士の繋がり、とかはみれるようにしていた方が良いんだよな。3 一本化 4
  どっちもでいい。それぞれ何の番号か分かるように出して。」
- 2026-11-04, answers to this investigation's second questions (1: whether
  a worker in another repository also learns of the command through the
  global layer, `harness/global/CLAUDE.md` rendered into
  `harness/generated/AGENTS.md`, or whether the line in agent-harness's
  `AGENTS.md` is enough; 2: whether the links also run the other way, to
  the sessions and workers the caller started):
  「agent-whoami 質問への答え。1 global の方、だ。2 逆向きもあった方が良いね。」
  Answer 1 puts the one line of the earlier answer 1 in the global layer
  instead of in agent-harness's root `AGENTS.md`.
- Earlier, on row `t-ah-20261021-142655` (`docs/specs/herdr-agent-identity.md`):
  「herdr で動くagentそれぞれの役割や名前がagent側はわからないという課題がある.これも解決したい」,
  「herdr の作業者の名前と役割をどう渡すか.これは後で考えるtodo」. That
  Spec left the channel to the owner; the words above choose a query to the
  Supervisor instead of a brief header, and answer 3 makes this Spec the one
  carrying that row's request: no second row for the same request is kept
  beside it. Row `t-ah-20261021-142655` is consolidated into this Spec's
  row, as `t-ah-20261021-153821` was into `t-ah-20261019-224528`
  (`docs/TODO.jsonl`).
- Because of answer 2, the answer below does not use the label 起動元; it
  shows each recorded link between the caller's session and another
  session, named by what the link is.

### Now

- `harness/supervisor/supervisor.py` does not exist yet. It is created by
  row `t-ah-20261103-150258` (`docs/specs/agent-supervisor2.md`, open). That
  Spec defines `supervisor.py show <notice key>`: `show` only tells the
  Supervisor over local IPC that it was called and waits for the reply; the
  Supervisor identifies the calling process from that local connection,
  walks its parent processes itself in the process table while `show`
  waits, and matches them against the runtime pid and start time registered
  for a session's binding. A parent chain, pid or start time that `show`
  reports is never trusted, and a use left in the durable inbox while the
  Supervisor was down has no match.
- The Supervisor's registry in that Spec (item 2) records, for sessions,
  the session key, repository, opener, wake kind and, for an
  `open_session.py` session, its name and tab; for the running instance the
  herdr agent and pane and the runtime pid with start time; for lanes,
  workers and registered background work an id, lane, repository, fixed
  origin session, process identity, status and report paths. Item 3 has
  herdr-ops keep, per worker, the session key that started its run, the
  worker, its herdr target and the work id, rebuilt from the run ledger, with
  the worker's own session and the work's origin session kept apart. It
  records no role and no round.
- The run ledger entry written by `skills/herdr-ops/scripts/spawn.py` holds
  `name`, `kind`, `model`, `run_id`, `worker_id`, `task_id`, `dispatch_id`,
  `attempt_number`, `attempt_id`, report paths and, only for a run inside a
  farm lane, `lane`. It holds no role, no round and no starting session.
  `report.md.identity.json` holds only `run_id`, `task_id`, `worker_id`,
  `attempt_id` and `dispatch_id`.
- `skills/herdr-ops/scripts/round.py` keeps the role (`writer` or
  `reviewer`) and the round only in its own `round-<N>.json` record
  (`round`, and `loop_round` when `--round-offset` is used), and puts them
  into the worker's name as `<role initial>-<lane, 8 chars>-r<round>-<12 hex>`.
  It calls `spawn.py` with `--task-id` the row and `--worktree` the lane.
  The worker's name carries the round directory's number (`round`); finding
  ids carry the loop round (`loop_round`, which equals `round` when no
  offset is given).
- No brief states a worker's name, lane or round; a role sentence goes only
  to fixing and read-only reviewers (`docs/specs/herdr-agent-identity.md`).
- Links between sessions that `docs/specs/agent-supervisor2.md` has the
  registry keep: a session's opener (the session that opened it with
  `scripts/open_session.py`, recorded apart from its origin), the fixed
  origin session of a lane, worker or registered work, and for a herdr-ops
  worker the session key that started its run, kept apart from the work's
  origin session (items 2 and 3).
- Root `AGENTS.md` (with `CLAUDE.md` a symlink to it) is loaded only by
  sessions in this tree and its lane worktrees. The global layer is loaded
  by every agent on this machine: `~/.claude/CLAUDE.md` links to
  `harness/global/CLAUDE.md` and `~/.codex/AGENTS.md` to
  `harness/generated/AGENTS.md`, which `scripts/render_harness.py` renders
  from it and whose `--check` fails while the two differ (`AGENTS.md`).
  Neither mentions the Supervisor. The global file names commands by
  `~/harness/agent-harness/...` paths, and every bullet of it carries a
  decision unit pointer, the rule `scripts/check_always_loaded.py` enforces
  on always-loaded files with a 1,200-byte cap per bullet.

### Finished

1. **The query.** `python3 <absolute path>/harness/supervisor/supervisor.py
   whoami` is added. Like `show`, it only tells the Supervisor over local
   IPC that it was called and waits for the reply; it reports no identity,
   pid or parent chain of its own and writes nothing. The Supervisor
   identifies the caller exactly as it does for `show`: from the local
   connection, by walking the caller's parent processes itself while
   `whoami` waits, until one matches the runtime pid and start time
   registered for a session's current binding. An inherited environment
   variable, a pane, tab or agent display name, or a working directory never
   identifies the caller.
2. **The answer.** For a matched caller it prints, from the registry, its
   session key and, for a herdr-ops worker, its name (the herdr agent name
   recorded for it), role, lane, row and two round numbers, each labelled
   with what it counts: `round`, the round directory's number that the
   worker's name carries, and `loop_round`, the loop round with
   `--round-offset` added that finding ids carry (the same as `round` when
   no offset was given).
3. **Links between sessions.** It also prints each link the registry holds
   between the caller's session and another session, one per line, each
   labelled with what the link is and giving the other session's key:
   the session that opened the caller (opener), the session that started
   the caller's herdr-ops run, and the origin session of the caller's work,
   each where recorded; and, the other way, each session the caller opened
   and each worker whose run the caller started (owner:
   「逆向きもあった方が良いね。」). Only links recorded in the
   registry are printed; none is inferred from a repository, directory,
   tab, pane or name. A field or link the registry does not hold for that
   caller is printed as not recorded, never guessed; a session that is not
   a herdr-ops worker gets its session fields and links only. `whoami`
   changes no registry state, notice, delivery or confirmation, and a
   `whoami` call is never evidence of delivery.
4. **No identification, no answer.** When no binding matches, when the
   binding is held as ambiguous or `identity_pending`, or when the
   Supervisor cannot be reached, `whoami` prints why and exits non-zero
   without printing any identity, including none from the last stored state.
5. **What the registry gains.** The run ledger entry, and so the
   Supervisor's worker record rebuilt from it, records the worker's `role`,
   `round` and `loop_round` beside the existing `name` and `lane`, and the
   session key that started the run (already required by
   `docs/specs/agent-supervisor2.md` item 3). `skills/herdr-ops/scripts/spawn.py`
   writes the role and round numbers when its caller gives them;
   `skills/herdr-ops/scripts/round.py` gives its `writer` or `reviewer`
   role, the `round` of its record and that record's loop round. A spawn
   without them records none. The opener and origin links come from the
   registry fields `docs/specs/agent-supervisor2.md` already defines; no
   other new field is needed for them.
6. **Where a worker learns of it.** The global layer gains one bullet, in
   `harness/global/CLAUDE.md`, saying that `python3
   ~/harness/agent-harness/harness/supervisor/supervisor.py whoami` tells a
   session, when it wants to know, who it is in the Supervisor's registry
   (owner: 「global の方、だ。」). The bullet carries the pointer of the
   decision unit that adopts this Spec, so `scripts/check_always_loaded.py`
   passes on that file, and `harness/generated/AGENTS.md` is rendered again
   by `scripts/render_harness.py` so that `--check` passes. Root `AGENTS.md`
   does not gain the line. No brief gains that line or the worker's name,
   role, lane, round or session links (owner: 「指示文には入れない。」).

Create `tests/test_supervisor_whoami.py`, with one line per test in
`tests/EVIDENCE.jsonl`. With a temporary state directory and fake process
table, it checks that a caller whose parent chain reaches a registered
worker's runtime pid and start time gets that worker's name, role, lane,
row, `round` and `loop_round` each labelled, the session that started its
run and its work's origin session; that a caller opened by another session
gets that opener, and the opening session gets the opened session and the
workers it started, each labelled by link; that a matching pid with another
start time, an unmatched caller, an ambiguous binding and an unreachable
Supervisor get no identity and a non-zero exit; that an identity `whoami`
reports, or an inherited environment variable, is ignored; that a missing
field or link is printed as not recorded; that `whoami` writes no registry
state; and that `round.py` stores the writer and reviewer role, `round` and
`loop_round` (with and without `--round-offset`) in the ledger entries it
starts through `spawn.py`.

## Next step of

`t-ah-20261103-150258`

## Owned paths

- `AGENTS.md`
- `CLAUDE.md`
- `README.md`
- `WINDOWS.md`
- `_dev/demo/stage3-violation.log`
- `_dev/measure/2026-08-12-seats-first-real-panel/seat-findings.json`
- `docs/failures/collected.jsonl`
- `docs/failures/f-ah-20261005-120320.md`
- `docs/failures/f-ah-20261005-153841.md`
- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261021-194815.md`
- `docs/failures/f-ah-20261023-012150.md`
- `docs/failures/f-ah-20261023-020449.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-023714.md`
- `docs/failures/f-ah-20261023-120305.md`
- `docs/failures/f-ah-20261023-122153.md`
- `docs/failures/f-ah-20261023-142406.md`
- `docs/failures/f-ah-20261023-145302.md`
- `docs/failures/f-ah-20261024-032428.md`
- `docs/failures/f-ah-20261024-142626.md`
- `docs/failures/f-ah-20261025-184744.md`
- `docs/failures/f-ah-20261026-021734.md`
- `docs/failures/f-ah-20261026-030330.md`
- `docs/failures/f-ah-20261026-030544.md`
- `docs/failures/f-ah-20261026-114541.md`
- `docs/failures/f-ah-20261026-130034.md`
- `docs/failures/f-ah-20261026-130149.md`
- `docs/failures/f-ah-20261026-140945.md`
- `docs/failures/f-ah-20261026-200529.md`
- `docs/failures/f-ah-20261027-023044.md`
- `docs/failures/f-ah-20261027-024345.md`
- `docs/failures/f-ah-20261027-030049.md`
- `docs/failures/f-ah-20261027-180736.md`
- `docs/failures/f-ah-20261029-013339.md`
- `docs/failures/f-ah-20261031-021032.md`
- `docs/failures/f-ah-20261103-215501.md`
- `docs/failures/f-ah-20261104-003132.md`
- `docs/failures/f-ah-20261104-200327.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/away-mode.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-issue-wait.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/guard-removal.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/multiple-main-sessions.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261017-022732.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `harness/config/hooks.toml`
- `harness/config/infrastructure-monitor.md`
- `harness/farm/controller.py`
- `harness/generated/AGENTS.md`
- `harness/global/CLAUDE.md`
- `harness/global/reference/governance-failures.md`
- `harness/hooks/render_guard.py`
- `scripts/check.py`
- `scripts/check_always_loaded.py`
- `scripts/check_doc_roles.py`
- `scripts/check_failure_records.py`
- `scripts/check_repo_shape.py`
- `scripts/git-hooks/pre-commit`
- `scripts/governance_docs.py`
- `scripts/harnessctl.py`
- `scripts/hook_probe.py`
- `scripts/open_session.py`
- `scripts/render_harness.py`
- `scripts/setup_repo.py`
- `skills/chatgpt-app/scripts/agent.py`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/deadcode/scripts/deadcode.py`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/contract-0.9.0.md`
- `skills/herdr-ops/reference/model.md`
- `skills/herdr-ops/reference/ops/hot-path.md`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/orchestra.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-kinds.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/_worktree.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/deny_delegation.py`
- `skills/herdr-ops/scripts/deny_herdr_commands.py`
- `skills/herdr-ops/scripts/flags.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/tests/test_outside_oversized.py`
- `tests/EVIDENCE.jsonl`
- `tests/test_evidence_guards.py`
- `tests/test_failure_guards.py`
- `tests/test_harness_guards.py`
- `tests/test_harnessctl.py`
- `tests/test_supervisor_whoami.py`

Written by `scripts/todo_v3.py admit`.

## Acceptance

`python3 -m pytest -q tests/test_supervisor_whoami.py`

## Execution notes

Linked as Next step of t-ah-20261103-150258 on readmission: A herdr worker asks the Supervisor who it is

- 2026-11-07: Added the read-only whoami IPC query using kernel peer ancestry and the current runtime pid/start binding; it reports recorded worker metadata and labelled session links, and fails without a verified caller. Round role and round numbers flow through spawn into the run ledger; the global discovery bullet was rendered. Acceptance: 12 passed. No brief identity headers were added.

# check-skill

## Scope

1. A bare check is one thing, run by one script, and its callers differ only in
   where they call it from and what they do with its findings. Create
   `skills/barecheck/scripts/bare.py` to run it; `scripts/investigate.py` and
   `skills/herdr-ops/scripts/outside_check.py` (its Opus conversation) call it
   and keep no checking prompt, answer form or `claude` invocation of their
   own.
2. What a bare check counts as a defect is written once, in one text with no
   per-caller sections. Create `skills/barecheck/reference/check.md`, a
   reference of the `barecheck` skill, to hold it; `skills/barecheck/SKILL.md`
   keeps only the owner's `/barecheck NAME` trigger. The text judges the
   checked target against its authority. It carries everything today's
   `BARE_BRIEF` and the outside check's `prompt()` say about what to look for
   and how to look:
   - only read, and change nothing;
   - report concrete defects only, each in one of four kinds: contradiction
     (the target disagrees with itself or its authority), unworkable (done or
     run as written it would not work, including statements false of the
     repository or of an outside tool, bugs, and broken existing behaviour),
     design-gap (a case the ordinary path always reaches is left open, or
     behaviour the authority requires is missing) and over-built (handling,
     special cases or detail the authority does not ask for, or a split by
     case where one general rule would do);
   - a rare case, input or failure the authority does not name is not a defect
     when left unhandled, and internal implementation code is not a defect
     merely because the authority does not name it;
   - check every fact about an outside tool (CLI, flags, output, service or
     library) in its latest official documentation, and cite the passage and
     source each finding rests on.
3. Every caller gets one answer form, owned by `bare.py`: each finding has its
   kind, a severity of blocking or minor, the finding sentence, the passage of
   the target it is about (path, line, text), and its sources (repository path,
   line and text, or an official page's URL and the quote relied on).
4. `bare.py` takes four things and knows nothing of who calls it: the tree to
   check, a statement of the target, the authority (text and files to read),
   and, when there are any, the findings of earlier checks. Each caller hands
   what it already holds:
   - the investigation: the Spec as the target, the owner's words from the
     idea row and the repository as the authority, and `bare-history.json`;
   - the outside check: the judged commit's change as the target, and as the
     authority the row, its Spec and the lane review judgments it builds into
     its material today (`docs/specs/lane-review.md`).
   `bare.py` sends the reference's defect text (item 2), not its reconsider
   message (item 6), followed by the target and authority, as the first prompt
   to a
   fresh `claude -p` on Opus. That process keeps `--safe-mode` and
   `--disable-slash-commands`, which stop it from loading any skill itself
   (https://code.claude.com/docs/en/cli-reference, `--safe-mode`: "CLAUDE.md,
   skills, plugins, hooks, MCP servers, custom commands and agents ... do not
   load"), and has only Read, Glob, WebSearch and WebFetch, in a copy of the
   tree it may only read.
5. The checking agent only reads and answers; its answer is its only output.
   The reference does not tell the agent where its own findings go or what
   follows them. The
   caller alone decides that: `scripts/investigate.py` delivers them to the
   investigate agent's tab, and `skills/herdr-ops/scripts/round.py` carries
   them to the lane's next round, as today. `outside_check.py` still writes
   each finding it gets from `bare.py` as the line `round.py` reads,
   `- [severity] path:line sentence`, from the finding's severity, its
   passage's path and line and its sentence, as it does today from its own
   answer; that line form is the lane's record, not a checking answer form.
6. When it is handed earlier findings, `bare.py` resumes the same session once
   to reconsider its first answer against them
   (`docs/specs/review-recheck.md`). For a lane, `round.py` hands
   `outside_check.py`, and `outside_check.py` hands `bare.py`, the outside
   findings of the earlier rounds in its own round directory, the same rounds
   it reads for the fixing reviewer's prior findings today. The reconsider
   message is one text for every caller, written in the reference as its own
   part after the defect text and sent only in that resumed turn, followed by
   the earlier findings: each earlier finding was handed on to be handled, and
   may since have been fixed, closed, decided by the owner or left open, so
   whether it still stands is judged against the current target the session
   has read; each finding's citations point into the tree as it was at that
   check; decide for each finding of the first answer whether to withdraw, keep
   or adjust it, and answer in the same form. `docs/specs/review-recheck.md` is brought to this
   one message and to its use by both callers.
7. An outside check runs once per judged commit. `round.py` no longer repeats a
   check without a blocking finding by the other family; a round's outside
   check is done when that one check completes.
8. The owner's `/barecheck NAME` still starts the investigation bare check, as
   `skills/barecheck/SKILL.md` describes today.

## Non-goals

- Codex. Which client a round's outside check uses is chosen as today
  (`client_for` in `outside_check.py`); when it is Codex, the Codex
  conversation keeps its present prompt and answer form. This Spec covers the
  Opus check only, beyond dropping the repeat of item 7. The owner: 「codexを利用も考えない、opusのみに範囲を狭めましょう」

## Owned paths

- `AGENTS.md`
- `CLAUDE.md`
- `README.md`
- `docs/failures/collected.jsonl`
- `docs/failures/failures.jsonl`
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
- `docs/specs/branch-lanes.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/continue-outcome.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-no-main.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-mac-linux.md`
- `docs/specs/direct-fix.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failure-group-f-ah-20261005-012844.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-other-repo.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/hand-steps.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/idea-merge.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-formal-spec.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-records-out-of-explore.md`
- `docs/specs/investigate-session.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/lane-review.md`
- `docs/specs/local-main-pr-only.md`
- `docs/specs/main-sync.md`
- `docs/specs/ops-clients.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/outside-check-split-material.md`
- `docs/specs/outside-check-split-threshold.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/review-recheck.md`
- `docs/specs/row-replacement.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-commands.md`
- `docs/specs/sleep-timeout-spent-retry.md`
- `docs/specs/spec-bare-check.md`
- `docs/specs/status-view.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/team-repo.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3.md`
- `docs/specs/tool-simplify.md`
- `docs/specs/work-placement.md`
- `harness/config/hooks.toml`
- `harness/config/infrastructure-monitor.md`
- `harness/farm/controller.py`
- `harness/farm/row_material.py`
- `harness/hooks/spec_guard.py`
- `scripts/explore_sweep.py`
- `scripts/investigate.py`
- `scripts/status_view.py`
- `scripts/todo_v3.py`
- `skills/barecheck/SKILL.md`
- `skills/barecheck/reference/check.md`
- `skills/barecheck/scripts/bare.py`
- `skills/herdr-ops/scripts/_run_state.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `tests/DELETED.jsonl`
- `tests/EVIDENCE.jsonl`
- `tests/test_status_view.py`
- `tests/test_supervisor.py`
- `tests/test_supervisor_integration.py`
- `tests/test_supervisor_whoami.py`


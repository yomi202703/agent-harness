# An investigation's bare check reconsiders its own findings against the earlier runs' findings before they reach the investigate agent

## Scope

### The owner's words (verbatim, 2026-11-10 and 2026-11-11)

「関係ないけど,今ってbarecheckどうなってる？なんか過去質問を十分参照していない気がするんだけど.」

「1.指摘だけでいいと思う.指摘ってリスト化されているんだっけ?」

「bareについては、まず指摘する→その後にlane agentに送る前に、bare自身に過去の指摘一覧を注入される、その上で指摘を取り下げるか継続か調整かを判断させ,その修正版をlane agentに送る感じがいいだろう.だから一番最初に起動のbareは見ない、って感じがいいだろう。言いたいことわかる？」

「そうです。investigateのことです. 加えて,確かにどっちものbareagentに反映するのも悪くないかも？と感じた.
同じセッションを再開して、の意味です.」

"lane agent" in the third quote is the investigate agent; "bare自身" is the same
Claude session of the bare check, resumed.

### Now

`python3 scripts/investigate.py bare --name NAME`, which `idle` starts in the
background, checks the current `docs/specs/NAME.md` in up to `BARE_ATTEMPTS`
(3) attempts. Each attempt is one `claude -p` call (`claude_result`) in a
fresh clone of a snapshot commit, with `BARE_SCHEMA`, tools
`Read,Glob,WebSearch,WebFetch` and `--no-session-persistence`; the clone is a
temporary directory removed when the attempt ends. Its standard input,
also written to `bare-brief.md`, is `BARE_BRIEF` followed by the owner's
words of the idea row the investigation started from (d-ah-20261109-175951).
Each run first deletes the
previous run's `bare-findings.json` and `bare-{n}.json`, so no earlier run's
findings are kept in a list: they survive only in `_dev/explore/NAME/bare.log`,
which collects each run's standard output. No call of the bare check sees an
earlier run's findings. `notify` delivers the run's findings to the
investigate agent's tab as a `[bare check] ` message.

### Finished

1. **The findings history.** `_dev/explore/NAME/bare-history.json` is a JSON
   list with one entry per completed `bare` run of this investigation, in run
   order: `{"run": K, "findings": [FINDING, ...]}`, K counting from 1 and FINDING being exactly a finding the run
   delivered to the investigate agent (the reconsidered list of item 3).
   A completed run appends its entry, also when its findings list is empty,
   before `notify` delivers it. A failed run appends nothing. Nothing deletes
   or rewrites an entry.

2. **The first turn sees no history.** Each attempt starts as now: the
   first call's standard input is `bare-brief.md` as built now, holding no
   earlier findings, and its answer is checked by `bare_findings` as now.

3. **The second turn reconsiders, in the same session.** When
   `bare-history.json` holds at least one entry, the attempt then resumes the
   first call's Claude session with `--resume` and sends one more message,
   holding every entry of `bare-history.json` verbatim, grouped by run, with
   the note that each entry's Spec citations point into the Spec as it was at
   that run. The message tells the session that each of those findings was
   delivered to the investigate agent, who fixed it or had the owner decide
   it, so the current Spec it has read is the result of handling them, and
   tells it to
   decide for each finding of its first answer, with that understanding,
   whether to withdraw it, keep it or adjust it; the message sets no further
   rule for that decision. It tells the session to answer with the resulting findings list in `BARE_SCHEMA`. That
   list, checked by `bare_findings`, is the attempt's answer: it is what
   `bare-findings.json`, the history entry and `notify` carry, and what
   `status.json` `bare.findings` counts. When the history is empty (the investigation's first
   completed run) the first answer is the attempt's answer and no second
   call is made.
   - Both calls of one attempt run in the same clone, which is removed only
     after the second call; the first call is started with `--session-id`
     set to a fresh UUID instead of `--no-session-persistence`, and the
     second call passes `--resume` with that UUID. Both calls carry the
     same model, tools, `--allowedTools`, isolation options, `--json-schema`
     and timeout that `claude_result` passes now, as the herdr-ops outside
     check's `ask_opus` resumes its Opus session with identical limits.
   - The attempt fails as now, and the retry rule of `BARE_ATTEMPTS` applies
     to the whole attempt: when either call fails, either answer fails
     `bare_findings`, or the clone is not clean at the attempt's end.
   - When the attempt ends, the session's transcript under
     `~/.claude/projects` is removed, as the outside check's
     `forget_opus_session` removes its own.
   - `bare-A.json` holds attempt A's answer of item 3.

4. **What does not change.** `BARE_BRIEF` and the owner's words after it,
   `BARE_SCHEMA`, the four kinds,
   `bare_findings`, `BARE_ATTEMPTS`, `idle` (including its `unchanged` reply
   for an already-checked Spec), the `[bare check] ` message form, the shape
   of `status.json` `bare` (`findings` a count) and admission by `scripts/todo_v3.py` stay as they are.
   `bare.log` keeps collecting standard output and is no longer the only
   record of earlier findings.

This Spec changes `scripts/investigate.py` only; it extends the bare check
of `docs/specs/investigate-session.md` item 5 and replaces, for the second
turn, `docs/specs/spec-bare-check.md`'s rule that the bare check sees no
earlier round's findings.

## Owned paths

- `docs/failures/collected.jsonl`
- `docs/failures/failures.jsonl`
- `docs/human-input.jsonl`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/away-mode.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/continue-outcome.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/cross-platform-mac-linux.md`
- `docs/specs/direct-fix.md`
- `docs/specs/explainer-skill.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failure-group-f-ah-20261005-012844.md`
- `docs/specs/failure-group-f-ah-20261005-013018.md`
- `docs/specs/failure-group-f-ah-20261005-013019.md`
- `docs/specs/failure-group-f-ah-20261005-013020.md`
- `docs/specs/failure-group-f-ah-20261005-015947.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-other-repo.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/hand-steps.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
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
- `docs/specs/leak-check-supervisor.md`
- `docs/specs/local-main-pr-only.md`
- `docs/specs/main-sync.md`
- `docs/specs/ops-clients.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/row-replacement.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/session-claim-unchecked.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-commands.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/sleep-timeout-spent-retry.md`
- `docs/specs/spec-bare-check.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/status-view.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/team-repo.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `docs/specs/tool-simplify.md`
- `docs/specs/work-placement.md`
- `harness/config/hooks.toml`
- `harness/farm/close_lane.py`
- `harness/farm/controller.py`
- `harness/farm/open_lane.py`
- `harness/farm/spec.py`
- `harness/hooks/spec_guard.py`
- `harness/supervisor/supervisor.py`
- `harness/verify/receipt_run.py`
- `scripts/check_records.py`
- `scripts/check_repo_shape.py`
- `scripts/check_todo.py`
- `scripts/explore_sweep.py`
- `scripts/investigate.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/DELETED.jsonl`
- `tests/test_pr_landing.py`
- `tests/test_supervisor_integration.py`


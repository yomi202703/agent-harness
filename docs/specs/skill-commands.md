# Each skill's SKILL.md is a command list generated from --help

## Scope

### The owner's words (verbatim)

「skill-commands 全部の skill の md が古くなっている。最新にする。1 skill の md には手順を書かず、すぐ使えるコマンドの一覧だけを載せる。手順が要るなら、それは自動化していない証拠なので、自動化する。2 コマンドの一覧は各スクリプトの --help から自動で作り、古くならないようにする。3 前の下書き herdr-ops-md1 の調べた結果と検査も使う。」

「skill-commands 1 呼ぶ側が判断すること（いつ使うか、worker の種類、オーナーの権限が要るとき）は、md の表の形で残してよい。2 reference/ などのファイルも削る。3 今回の対象は herdr-ops、investigate、adopt の 3 つにする。4 コマンドの一覧に載せるのは、呼ぶ側が実際に実行するスクリプトだけ。5 herdr-ops-md1 は完全に置き換える。」

「skill-commands 1 実測の記録もフォルダと一緒に消す。2 一覧に載せるのは spawn、deliver、wait_any、wait_report、cleanup、pending、round（再開のときだけ）、worktrees、smoke_live。pin_check、outside_check、review_summary、scratch、publish_report は他のスクリプトの中から呼ばれるので載せない。」

「skill-commands 1 はい。round.py はすでに pin_check を呼んでいるので、spawn.py にも呼ばせる。2 普段の round は controller が始めるので範囲外。一覧に載せなくてよい。」

「skill-commands Acceptance が && でつないでいるので取り込めなかった。つながずに 1 つのコマンドにする。これはただの修正で従うだけで質問は不要」

### Now

- The three target skills have 19 Markdown files: `skills/adopt/SKILL.md`, `skills/investigate/SKILL.md`, and 17 in `skills/herdr-ops`, which are SKILL.md and 16 files under `reference/` (4 at its top level and 12 under `reference/ops/`). Neither investigate nor adopt has a `reference/` directory.
- Each SKILL.md is hand-written. Nothing generates any part of it from a script, and nothing compares it with a script's `--help`.
- herdr-ops has 25 `.py` files directly under `skills/herdr-ops/scripts/`. Only some are run by the caller:
  - `skills/herdr-ops/SKILL.md` names `scripts/round.py` and `scripts/outside_check.py`.
  - The recipe in `reference/ops/hot-path.md` names `pin_check`, `spawn`, `deliver`, `wait_any`, `wait_report` and `cleanup`.
  - `reference/operations.md` names `worktrees.py` after a writer and `pending.py` for recovery.
  - `reference/ops/read-next-full.md` lists `scripts/smoke_live.py`, which runs `spawn`, `deliver`, `wait_report`, `cleanup` and `pin_check` itself.
  - `round.py` runs its stages as child scripts (`run_child`), among them `review_summary` and `outside_check`. It runs `pin_check.py` before it creates the round's ledger, and so before any tab (`run`, `record["pin"] = call("pin_check.py")`). It then runs `spawn.py` for each worker.
  - `spawn.py` does not run `pin_check.py`. `pin_check.py` fails with `pin_mismatch` when the client, server or socket `ping` differs from 0.9.0 / 22 / endpoint generation 1.
  - The rest are not caller commands: the hooks `deny_delegation.py` and `deny_herdr_commands.py`, the `_*.py` modules, `flags.py` ("Not a CLI"), `publish_report.py` (run by the worker), `scratch.py` (run by `close_lane.py` and `cleanup.py`), `measure.py` and `non_grill_inventory.py`.
- `skills/herdr-ops/reference/model.md` and `contract-0.9.0.md` hold the herdr 0.9.0 measurement records.
- `scripts/investigate.py` exposes the subcommands `brief`, `answer`, `wait` and `verify`, plus a hidden `_run` (`help=argparse.SUPPRESS`). `skills/adopt/SKILL.md` runs `scripts/todo_v3.py admit`.
- Examples of stale text:
  - `skills/investigate/SKILL.md` steps 2 and 5 show `--owner-words WORDS` on every `brief` and `answer` call. They do not mention that `--owner-words` defaults to the latest human `/investigate` command (`scripts/investigate.py` `words_help`), or the `--wait` flag and the `wait` subcommand. A session followed those steps and wrote its own extractor and wait loop (`docs/failures/f-ah-20261107-164040.md`).
  - `skills/investigate/SKILL.md` step 6 shows `todo_v3.py admit --spec … --investigation NAME --owner-words ADOPTION --why REASON`. `skills/adopt/SKILL.md` shows `admit --investigation NAME --transcript PATH`. `todo_v3.py admit` defaults `--spec` to the investigation's Spec and `--why` to the Spec's title.
- `skills/investigate/SKILL.md` has six numbered steps. Its `scripts/script_ownership.json` is `prose-remains`, with 6 remaining rules, and each rule is marked `already-in-code-or-interface`. The adopt and herdr-ops records are `reviewed-clear`. `skills/herdr-ops/scripts/non_grill_inventory.py` fails when a SKILL.md's SHA-256 differs from its record, or when a remaining rule's excerpt no longer matches its lines.
- `skills/herdr-ops/SKILL.md` keeps caller choices as prose bullets: when to delegate, the worker family, judging findings, and what is reserved for the owner. It also states outside-check mechanics, such as the 1,000,000-byte budget, and the fixing-reviewer rules. It sends the caller to `reference/ops/recipe-kinds.md`, `readers-writers.md`, `orchestra.md`, `judgment.md` and `reference/recipes.md` (a2).
- `scripts/skillctl.py` `validate_skill` checks frontmatter and decision ids in SKILL.md and README.md only.
- The `--help` of several herdr-ops scripts is their module docstring, which carries decision ids and history, for example `round.py` and `review_summary.py` ("superseded by").
- The draft `docs/specs/herdr-ops-md1.md` has no TODO row. Its findings still hold for herdr-ops:
  - 10 reference files restate what the scripts enforce or emit.
  - 8 of them carry a "moved verbatim from SKILL.md" banner.
  - Reference files carry decision ids.
  - `readers-writers.md` and `recipe-writer.md` share word-for-word passages, which `docs/specs/herdr-ops-reviewer-tests.md` requires.
  - Indexes point to sections that no longer exist.
  - `_common.py` `NEXT` strings name `reference/ops/…` files.

### Finished behaviour

1. **Three skills.** This Spec covers `skills/herdr-ops`, `skills/investigate` and `skills/adopt` only. The other skills, their Markdown files and their records are unchanged.
2. **What a SKILL.md holds.** The body of each of the three SKILL.md files has the following, in this order. The frontmatter, including herdr-ops' hooks, is unchanged.
   - its title;
   - at most one Markdown table of caller choices, whose rows are only the following: when to use the skill, which worker family to pick (herdr-ops), and when owner authority is needed;
   - one generated command list.

   It has no numbered or ordered steps and no other prose. A caller choice that today sits in a SKILL.md bullet, in `skills/*/scripts/script_ownership.json` `caller_choices`, or in a deleted reference file such as `recipe-kinds.md`, `orchestra.md` or `judgment.md`, becomes a table row only when it is one of these three kinds. Anything else is carried as item 4 says, or dropped.
3. **Generated from --help.** `scripts/skillctl.py` gains a `commands` subcommand:
   - `skillctl commands NAME --write` runs each entrypoint declared for skill NAME with `--help`. For each subcommand the parser shows, it also runs that subcommand's `--help`. It writes the output between a start marker and an end marker in that skill's SKILL.md, leaving the rest of the file unchanged.
   - Each listed command is shown in the form the caller runs: herdr-ops scripts by `$HOME/.claude/skills/herdr-ops/scripts/…`, as the frontmatter hooks do, and `investigate.py` and `todo_v3.py` from the agent-harness checkout.
   - The entrypoints are declared in one tracked place per skill, which the generator reads. Only scripts the caller runs are declared:
     - herdr-ops: `spawn.py`, `deliver.py`, `wait_any.py`, `wait_report.py`, `cleanup.py`, `pending.py`, `round.py`, `worktrees.py` and `smoke_live.py`. The list labels `round.py` as for resuming a stopped round only. `pin_check.py`, `outside_check.py`, `review_summary.py`, `scratch.py` and `publish_report.py` are not listed, because other scripts run them;
     - investigate: `scripts/investigate.py` with `brief`, `answer`, `wait` and `verify`. The hidden `_run` is not listed;
     - adopt: `scripts/todo_v3.py admit`.
   - `skillctl validate` regenerates the block in memory. It fails, naming the skill, when the committed block differs or when an entrypoint's `--help` exits non-zero. `skillctl validate --all` and the existing `scripts/git-hooks/pre-commit` call to it therefore fail on a stale list.
4. **A step becomes automation.** Every step, rule or mechanic that one of the three SKILL.md files or a deleted file states today is carried in one of two ways, or it is dropped:
   - by the command itself, through its default, a flag or a subcommand; or
   - by its `--help`, or by the ERROR/NEXT lines it prints. A `NEXT` entry in `skills/herdr-ops/scripts/_common.py` stays under 200 characters.

   In particular:
   - `investigate.py` `brief` and `answer` work without `--owner-words`, and `--wait` and `wait` appear in the generated list.
   - After a round ends, `investigate.py` prints a NEXT line that names the report and Spec to read, and the `answer` or `/adopt` step that follows.
   - `todo_v3.py admit --help` states the `--row ID` case for an `idea` row, which `skills/adopt/SKILL.md` states today.
   - `round.py --help` states the exit codes 0, 10, 11, 12, 14 and 2, and the recovery each persisted `stop_state` permits: `blocked`, `infrastructure_hold`, `needs_decision`, `died`, `exhausted` and `terminal`.
   - The outside-check budget and oversized-file behaviour that herdr-ops SKILL.md states today are carried only by `outside_check.py`, which `round.py` runs.
   - The caller never has to run `pin_check.py` first, as `reference/ops/hot-path.md` says today. `spawn.py` runs the pin check itself, before it creates a tab or a writer worktree, and fails closed with `pin_mismatch` when the pin does not hold. `round.py` keeps its existing pin check.
   - The fixing-reviewer rules live only in the generated brief (`FIXING_REVIEWER` and `compose_reviewer_brief` in `_common.py`), which is unchanged.
   - Each listed script's `--help` matches its code. For example, quotations come from any file tracked at the lane's base commit, as `_common.require_quotation` does.
5. **Other files are deleted.** All of `skills/herdr-ops/reference/` is deleted: the 16 files, including `model.md`, `contract-0.9.0.md` and `recipes.md`. Their measurement records are deleted with the folder and are not kept anywhere else. The three skills then have no Markdown file other than SKILL.md. Every reference to a deleted file is rewritten to name SKILL.md or a script's `--help`, or it is removed. This covers the `NEXT` strings in `_common.py`, the scripts' docstrings, and `skills/herdr-ops/scripts/tests/test_guards.py`, which changes only where it reads a deleted file or deleted text.
6. **herdr-ops-md1 is replaced.** `docs/specs/herdr-ops-md1.md` is deleted, and this Spec carries what it found. `docs/specs/herdr-ops-reviewer-tests.md` no longer requires the fixing-reviewer phrases in SKILL.md, `readers-writers.md` or `recipe-writer.md`. Its Files list, Scope text and Acceptance drop that requirement, and its other assertions stay.
7. **Checks taken from herdr-ops-md1.** For every `*.md` file of a skill that declares entrypoints, outside `Manager.SKIP_DIRS`, `skillctl validate` also reports each of the following, naming the file and line. It skips frontmatter, fenced code blocks and the generated block.
   - a decision id (the existing `decision_id_errors` pattern, HTML comments included);
   - a segment of 8 or more words that occurs more than once in the skill's checked text. A segment ends at a blank line, at the start of a list item, at a table cell boundary `|`, and at `.`, `!` or `?` followed by whitespace. Inline markers are removed, whitespace is collapsed and the text is lowercased;
   - the history phrases `moved verbatim`, `superseded by`, `since <YYYY-MM-DD>` and `old SKILL.md`, case-insensitive;
   - a relative link, or a backticked `…/….md` or `…/….py` path, that resolves to nothing. In a skill's `*.py` file, a `reference/….md` string that does not exist is also reported;
   - a numbered or ordered list, or any Markdown file in the skill other than SKILL.md.
8. **Dependent records.** Each of the three `skills/*/scripts/script_ownership.json` files records the new `reviewed_sha256`. investigate's 6 remaining rules leave `remaining_rules`, because their excerpts no longer exist, and its status becomes `reviewed-clear`. `skills/herdr-ops/scripts/non_grill_inventory.py` then exits 0.
9. Create `tests/test_skill_commands.py`. It checks the following on a synthetic skill in a temporary directory, and on the tree:
   - a changed `--help` makes `validate` fail until `commands --write` is run;
   - a caller-choice table is accepted;
   - each item 7 check reports its case;
   - when the pin check reports `pin_mismatch`, `spawn.py` exits with that error and has run no `tab create`;
   - `python3 scripts/skillctl.py validate --all` exits 0 on the tree;
   - `python3 skills/herdr-ops/scripts/non_grill_inventory.py` exits 0 on the tree;
   - `skills/herdr-ops/reference` and `docs/specs/herdr-ops-md1.md` do not exist.

Done when items 1 to 9 hold and the acceptance passes.

## Owned paths

- `README.md`
- `docs/failures/f-ah-20261005-153841.md`
- `docs/failures/f-ah-20261005-153842.md`
- `docs/failures/f-ah-20261006-131848.md`
- `docs/failures/f-ah-20261006-212551.md`
- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261009-161132.md`
- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261020-153702.md`
- `docs/failures/f-ah-20261020-182048.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/failures/f-ah-20261021-150809.md`
- `docs/failures/f-ah-20261021-151831.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261021-172152.md`
- `docs/failures/f-ah-20261021-194815.md`
- `docs/failures/f-ah-20261021-201356.md`
- `docs/failures/f-ah-20261023-010012.md`
- `docs/failures/f-ah-20261023-012151.md`
- `docs/failures/f-ah-20261023-020448.md`
- `docs/failures/f-ah-20261023-020449.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-023714.md`
- `docs/failures/f-ah-20261023-035125.md`
- `docs/failures/f-ah-20261023-120305.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122153.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261023-133059.md`
- `docs/failures/f-ah-20261023-142406.md`
- `docs/failures/f-ah-20261023-145302.md`
- `docs/failures/f-ah-20261023-145551.md`
- `docs/failures/f-ah-20261024-015334.md`
- `docs/failures/f-ah-20261024-032428.md`
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-142626.md`
- `docs/failures/f-ah-20261024-143010.md`
- `docs/failures/f-ah-20261024-150249.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/failures/f-ah-20261024-225024.md`
- `docs/failures/f-ah-20261025-174022.md`
- `docs/failures/f-ah-20261025-175120.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-181815.md`
- `docs/failures/f-ah-20261025-182101.md`
- `docs/failures/f-ah-20261025-184744.md`
- `docs/failures/f-ah-20261025-185440.md`
- `docs/failures/f-ah-20261025-192933.md`
- `docs/failures/f-ah-20261026-021734.md`
- `docs/failures/f-ah-20261026-030330.md`
- `docs/failures/f-ah-20261026-030544.md`
- `docs/failures/f-ah-20261026-033626.md`
- `docs/failures/f-ah-20261026-033934.md`
- `docs/failures/f-ah-20261026-034030.md`
- `docs/failures/f-ah-20261026-040049.md`
- `docs/failures/f-ah-20261026-040513.md`
- `docs/failures/f-ah-20261026-043204.md`
- `docs/failures/f-ah-20261026-044342.md`
- `docs/failures/f-ah-20261026-114541.md`
- `docs/failures/f-ah-20261026-130034.md`
- `docs/failures/f-ah-20261026-130149.md`
- `docs/failures/f-ah-20261026-140945.md`
- `docs/failures/f-ah-20261026-150752.md`
- `docs/failures/f-ah-20261026-190134.md`
- `docs/failures/f-ah-20261026-200529.md`
- `docs/failures/f-ah-20261027-015100.md`
- `docs/failures/f-ah-20261027-015247.md`
- `docs/failures/f-ah-20261027-021848.md`
- `docs/failures/f-ah-20261027-023044.md`
- `docs/failures/f-ah-20261027-024345.md`
- `docs/failures/f-ah-20261027-030049.md`
- `docs/failures/f-ah-20261027-180736.md`
- `docs/failures/f-ah-20261027-194832.md`
- `docs/failures/f-ah-20261028-030007.md`
- `docs/failures/f-ah-20261028-031544.md`
- `docs/failures/f-ah-20261028-033905.md`
- `docs/failures/f-ah-20261028-170710.md`
- `docs/failures/f-ah-20261028-172424.md`
- `docs/failures/f-ah-20261028-205112.md`
- `docs/failures/f-ah-20261028-205649.md`
- `docs/failures/f-ah-20261028-213359.md`
- `docs/failures/f-ah-20261028-222449.md`
- `docs/failures/f-ah-20261029-010650.md`
- `docs/failures/f-ah-20261029-013339.md`
- `docs/failures/f-ah-20261029-150830.md`
- `docs/failures/f-ah-20261030-040950.md`
- `docs/failures/f-ah-20261103-215501.md`
- `docs/failures/f-ah-20261103-222539.md`
- `docs/failures/f-ah-20261104-000002.md`
- `docs/failures/f-ah-20261104-154927.md`
- `docs/failures/f-ah-20261104-171318.md`
- `docs/failures/f-ah-20261104-175634.md`
- `docs/failures/f-ah-20261104-200327.md`
- `docs/failures/f-ah-20261104-203317.md`
- `docs/failures/f-ah-20261105-114517.md`
- `docs/failures/f-ah-20261105-125945.md`
- `docs/failures/f-ah-20261105-135632.md`
- `docs/failures/f-ah-20261105-142423.md`
- `docs/failures/f-ah-20261105-151406.md`
- `docs/failures/f-ah-20261106-011251.md`
- `docs/failures/f-ah-20261106-021836.md`
- `docs/failures/f-ah-20261106-182753.md`
- `docs/failures/f-ah-20261106-183115.md`
- `docs/failures/f-ah-20261107-023547.md`
- `docs/failures/f-ah-20261107-033653.md`
- `docs/failures/f-ah-20261107-162041.md`
- `docs/failures/f-ah-20261107-164040.md`
- `docs/failures/f-ah-20261107-164310.md`
- `docs/failures/f-ah-20261107-170353.md`
- `docs/failures/f-ah-20261107-170449.md`
- `docs/failures/f-ah-20261107-170912.md`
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
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/chatgpt-issue-wait.md`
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
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-other-repo.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/guard-removal.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-quotation-base.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-formal-spec.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-records-out-of-explore.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/leak-check-supervisor.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/outside-check-split-material.md`
- `docs/specs/outside-check-split-threshold.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/row-replacement.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-deadcode.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/script-owned-work-report.md`
- `docs/specs/script-owned-xlsx-router.md`
- `docs/specs/session-claim-unchecked.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/sleep-timeout-spent-retry.md`
- `docs/specs/spec-bare-check.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/status-view.md`
- `docs/specs/t-ah-20261009-162134.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182507.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261015-213020.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/config/hooks.toml`
- `harness/config/infrastructure-monitor.md`
- `harness/farm/close_lane.py`
- `harness/farm/controller.py`
- `harness/farm/integrate.py`
- `harness/farm/open_lane.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/generated/AGENTS.md`
- `harness/global/CLAUDE.md`
- `harness/global/reference/HARNESS.md`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/spec_guard.py`
- `harness/verify/receipt_run.py`
- `scripts/check.py`
- `scripts/check_repo_shape.py`
- `scripts/check_skill_lifecycle.py`
- `scripts/check_skill_policy.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/explore_sweep.py`
- `scripts/git-hooks-global/pre-commit`
- `scripts/git-hooks/pre-commit`
- `scripts/harnessctl.py`
- `scripts/hook_probe.py`
- `scripts/investigate.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/skillctl.py`
- `scripts/todo_v3.py`
- `skills/adopt/SKILL.md`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/deadcode/_dev/trial-agent-harness.md`
- `skills/deadcode/scripts/deadcode.py`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/contract-0.9.0.md`
- `skills/herdr-ops/reference/model.md`
- `skills/herdr-ops/reference/operations.md`
- `skills/herdr-ops/reference/ops/hot-path.md`
- `skills/herdr-ops/reference/ops/judgment.md`
- `skills/herdr-ops/reference/ops/mid-task-restart.md`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/orchestra.md`
- `skills/herdr-ops/reference/ops/read-next-full.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-full.md`
- `skills/herdr-ops/reference/ops/recipe-kinds.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_reports.py`
- `skills/herdr-ops/scripts/_run_state.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/_worker_failure.py`
- `skills/herdr-ops/scripts/_worktree.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/deny_delegation.py`
- `skills/herdr-ops/scripts/deny_herdr_commands.py`
- `skills/herdr-ops/scripts/flags.py`
- `skills/herdr-ops/scripts/measure.py`
- `skills/herdr-ops/scripts/non_grill_inventory.py`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/pending.py`
- `skills/herdr-ops/scripts/pin_check.py`
- `skills/herdr-ops/scripts/publish_report.py`
- `skills/herdr-ops/scripts/review_summary.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/tests/test_outside_oversized.py`
- `skills/herdr-ops/scripts/wait_any.py`
- `skills/herdr-ops/scripts/wait_report.py`
- `skills/herdr-ops/scripts/worktrees.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/EVIDENCE.jsonl`
- `tests/test_failure_guards.py`
- `tests/test_farm_close_lane.py`
- `tests/test_harness_guards.py`
- `tests/test_investigate_rounds.py`
- `tests/test_pr_landing.py`
- `tests/test_skill_commands.py`
- `tests/test_skill_lifecycle.py`
- `tests/test_skillctl.py`
- `tests/test_todo_idea.py`

## Acceptance

`python3 -m pytest -q -p no:cacheprovider tests/test_skill_commands.py tests/test_skillctl.py skills/herdr-ops/scripts/tests`

## Non-goals

- The skills other than herdr-ops, investigate and adopt.
- Comparing documents across skills.
- Changing what any script decides, apart from defaults, `--help`, NEXT lines, docstrings and the pin check in `spawn.py`.
- How a normal round starts. The controller starts it, and the command list does not name that command.

## Execution notes

Implemented generated command blocks from the entrypoints in each skill's ownership record, stale-help and documentation validation, spawn pin enforcement, and investigation NEXT messages. Removed all 16 herdr-ops reference documents and their active pointers; herdr-ops-md1.md was already absent at the lane base. Updated the reviewer Spec and all three ownership fingerprints. The acceptance command passed (126 tests); the investigation suite passed (34 tests). Controlled faults made all 16 new cases fail before restoration; the six guards have RED/GREEN records in tests/EVIDENCE.jsonl. An intermediate run with temporary fixtures inside the checkout inherited repository policy and failed seven existing guards; the rerun used a recorded external temporary directory and passed. See f-ah-20261107-174045.

Rejoined main at 306f35517 without conflicts; the 042628-1 spec acceptance passed (23 tests), the row acceptance passed (129 tests), and `skillctl validate --all` and `non_grill_inventory.py` exit 0.

Reconciliation c4da9840912eccdb8c014373d826eead34ac477a t-ah-20261107-171848 DONE: Landed PR #15 for 171848-1 at 991e660b41ae1fc7fce7950d7f6b4eefa364c8e3


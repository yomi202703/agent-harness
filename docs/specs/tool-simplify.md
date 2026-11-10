# Tools back to a minimal form: no generated explanations, no --help, no NEXT lines, no Spec-state combinations

## Scope

### The owner's words (verbatim)

「tool-simplify 道具が複雑すぎる。そもそも説明なんて必要ない。コードを見ればいいんだから。--helpも廃止していい
  。状態の組み合わせを想定していないのは、逆に作り込みすぎているから。つまり作り込みすぎている部分を廃止して、最小限の構成に戻したいと考えている.」

「tool-simplify 1 herdr-ops、adopt、investigate全般。2 残して良さそうだ。3 --helpという機能自体廃止したい。4
  はい。5 良いと思う。」

In round 2, the owner answered the round-1 questions in order. The tools are herdr-ops, adopt and investigate as a whole (1). The caller-choice table stays (2). The `-h`/`--help` option itself is removed, not only its text (3). The herdr-ops-md1 Markdown checks go (4). A round may start from, and overwrite, whatever `docs/specs/NAME.md` currently holds (5).

「tool-simplify　残す　消す」

In round 3, the owner answered the two round-2 questions in order. `-h`/`--help` and help text stay on scripts that are not entrypoints of the three skills (残す). The other over-built parts of `scripts/investigate.py` named in the question go: the read-only git option allowlist for observations, the "latest /investigate already used" check, and the NEXT lines (消す).

「tool-simplify 会話記録から owner の言葉を確かめる処理は残す。それ以外の候補は全部消す:--observations
  そのもの、--dry-run、調査用ブランチ、古い brief 形式、固定の5問と出典照合と report.md と verify、Spec
  のテスト名拒否、SKILL.md の --help 貼り付け。」

In round 4, the owner kept one thing and removed the rest. The check of owner words against the session transcript stays. Everything else listed goes: the `--observations` option itself (so observations go entirely, not only command entries), `--dry-run`, the investigation branch, the old brief format, the five fixed questions with their source checks, `report.md` and `verify`, the refusal of a Spec that names a test, and the `--help` output pasted into SKILL.md.

「tool-simplify 1 --observations はオプションごと廃止(前回の答えのとおり)。2 herdr-ops の NEXT 行と NEXT
  の表も消す。エラーは code と message だけ残す。3 前の回の言葉をまた拾ってもよい。--owner-words は必須にしない。」

In round 5, the owner answered the three round-3 questions in order. The `--observations` option goes entirely, as round 4 said (1). The herdr-ops NEXT lines and the `NEXT` tables go as well, and an error keeps only its code and message (2). A round may pick up an earlier round's words again, and `--owner-words` stays optional (3).

「tool-simplify 1 復旧の判断に使う欄(failure_event、recoverable、stop_state、cause、questions)は残す。消すのは
  next だけ。2 「Spec のテスト名拒否」とは、テスト名を拒否する処理のことではなく、Spec
  にテストそのものを書くことを禁止する決まりのこと。禁止は Spec
  の書き方の決まりとして文章で残し、テスト名を見つけて拒否する処理(investigate.py、todo_v3.py
  admit、scripts/check_spec_tests.py)は全部消す。3 looked_at は消す。誰も見ないので要らない。4 今ある
  refs/heads/investigate/* ブランチは、この変更が入ったあとに全部消す。5 explore_sweep.py の古い brief.md の例外も消す。」

In round 6, and again with the same words in round 7, the owner answered the five round-5 questions in order. The error fields herdr-ops reads to decide recovery stay, and only `next` goes (1). The rule that a Spec carries no test stays as a Spec-writing rule in text, and every piece of code that looks for test names and refuses goes: in `scripts/investigate.py`, in `scripts/todo_v3.py` `admit`, and `scripts/check_spec_tests.py` itself (2). `looked_at` goes from the investigator's answer (3). Every existing `refs/heads/investigate/*` branch is deleted after this change lands (4). The old `brief.md` exception in `scripts/explore_sweep.py` goes (5).

This reverses the "command list generated from --help" part of `docs/specs/skill-commands.md`, its requirement that `investigate.py` print a NEXT line, and its herdr-ops ERROR/NEXT lines (item 4). It also reverses, for `scripts/investigate.py`, the checked observations, the five fixed questions and the mechanically re-checked claim sources of d-ah-20261020-125722 and `docs/specs/investigate-tool.md`. Of d-ah-20261108-054540 it keeps the rule that a Spec carries no test case and reverses only its enforcement by a script.

### Now

- `skills/investigate/SKILL.md`, `skills/adopt/SKILL.md` and `skills/herdr-ops/SKILL.md` each hold a block between `<!-- skillctl commands:start -->` and `<!-- skillctl commands:end -->`. The block is the `--help` output of every entrypoint and subcommand declared in that skill's `scripts/script_ownership.json` `entrypoints`.
- `scripts/skillctl.py` builds the block (`command_block`, which runs each script and subcommand with `--help`) and writes it with `skillctl commands NAME --write`. `validate_skill` fails with "stale command list" when the committed block differs, and runs the extra Markdown checks `command_doc_errors` (duplicate 8-word segments, history phrases, ordered lists, broken relative paths, any Markdown file other than SKILL.md) only for a skill that declares entrypoints. Other skills get only the frontmatter and decision-id checks.
- The entrypoints declared for the three skills are 9 herdr-ops scripts (`spawn.py`, `deliver.py`, `wait_any.py`, `wait_report.py`, `cleanup.py`, `pending.py`, `round.py`, `worktrees.py`, `smoke_live.py`), `scripts/investigate.py` and `scripts/todo_v3.py` (`admit`). Every argparse parser keeps its default `-h`/`--help` option. The herdr-ops scripts show their module docstring as `--help` text. For example, `round.py`'s docstring lists its exit codes and `stop_state` recovery, which `docs/specs/skill-commands.md` item 4 requires `--help` to carry.
- `scripts/investigate.py` and `scripts/todo_v3.py` give their parsers `description=` and `help=` text. The `investigate.py brief --observations` help says "JSON list (empty allowed)", but the option takes a file path; a session that passed `'[]'` was refused (`f-ah-20261109-021417`). `investigate.py` also hides `_run` by editing argparse's private `_choices_actions` so that the generated list does not show it.
- `scripts/investigate.py` `expected_spec` refuses a round with "repository Spec is not in the expected state" unless the repository Spec is the one the last round published, or exactly what `todo_v3.py admit` made of it. To decide the second case it peels up to `READMISSIONS = 4` readmission notes in every whitespace spelling (`without_notes`), tries several ways the Owned paths bullets could have been written (`without_paths`, `paths_block`), checks the HEAD commit subject (`admission_wrote`), and reruns `todo_v3.execution_header` and `add_note` on each candidate (`admitted`). `brief` also refuses a Spec that is in HEAD but missing from the working tree. `publish_spec` runs `expected_spec` again just before it replaces the Spec.
- After a session restored the committed `failure-auto-resolve` Spec, round 3 was refused with that message (`f-ah-20261109-015242`).
- `scripts/investigate.py` `observations` accepts two kinds of entry: a file citation, checked against the snapshot, and `{"argv": …, "expect_contains": …}`, which it runs. `reading_command` admits only `grep`, `ls`, `wc` and `git` `log`/`show`/`grep`/`blame`/`ls-files`/`rev-parse` with options listed in `GIT_FLAGS` and `GIT_VALUES`, and adds `--no-pager`, `core.fsmonitor=false`, `--no-ext-diff` and `--no-textconv`.
- `owner_words`, when `--owner-words` is not given, takes the latest human `/investigate` arguments and refuses them when any `_dev/explore/*/owner-words.md` already holds them ("already a round of …").
- `print_next` prints `NEXT: Read … report.md and … in full.` and a follow-up sentence to stderr after a completed or failed round, from `brief`/`answer` with `--wait`, `wait` and `_run`.
- `brief --dry-run` writes the brief and a status with `state` `dry-run`, and starts no investigator.
- `snapshot_commit` records each round's snapshot commit on `refs/heads/investigate/NAME` with a compare-and-swap. `investigation_ref` makes `brief` refuse when that ref exists, and `answer` refuse when it is not at the recorded commit.
- `visible_files` also reads investigations in the old layout: a top-level `brief.md` cut at `WORDS_HEADING` and `WORDS_BOUNDARY`, plus an optional `owner-answers.md`. `answer` refuses a status without `round` ("earlier investigations cannot be continued").
- Each brief carries the five fixed `QUESTIONS` and a "Checked observations" section, and `answer` copies round 1's section into every later round. The answer has an `answers` entry with claims for each question. `verify` (both the function and the subcommand) marks each claim `source-match`, `source-mismatch` or `no-source`. `report` writes them to `round-N/report.md`. `earlier_questions` reads earlier rounds' `owner_questions` through `verify`.
- The answer format and `SCHEMA` require `looked_at`, the investigator's self-reported list of files read. `verify` refuses an answer without it, and `report` prints it in `report.md`.
- `scripts/check_spec_tests.py` holds `test_cases`, which looks for an Acceptance heading, a test runner, a test file or a test node in a Spec. Neither `publish_spec` nor `scripts/todo_v3.py` `admit` calls it any more (commit c6638ce6), and `scripts/check.py` does not run it. Text still says the refusal exists: `docs/specs/spec-writing.md` says it "makes `investigate` and `admit` refuse a spec that names a test", and `PROHIBITIONS` in `investigate.py` says "a Spec that names a test is refused".
- `scripts/explore_sweep.py` keeps any `_dev/explore` child that holds `owner-words.md` or `brief.md` (`RECORDS`), and its docstring says investigate keeps both there. Only the old layout has a top-level `brief.md`; the current layout keeps `brief.md` under `round-N/` beside a top-level `owner-words.md`.
- The repository has 26 `investigate/*` branches, from `investigate/acceptance-rules` to `investigate/tool-simplify`.
- `skills/herdr-ops/scripts/_common.py` holds a `NEXT` table of 74 error codes and `NEXT_DEFAULT`. `emit_error` puts `next` from that table into every error object, and `error_diagnostic` prints `ERROR: herdr-ops:VERB: CODE: MESSAGE` and a `NEXT: …` line to stderr. `ArgumentParser.error` adds a `next` that says to run `--help`. The hooks `deny_delegation.py` and `deny_herdr_commands.py` pass their own `next` to `error_diagnostic`, and its two lines become the hook's `permissionDecisionReason`.
- `skills/herdr-ops/scripts/_worker_failure.py` holds a second `NEXT` table, with one entry for each of the 6 stop states. `persist_stop` writes `next` from it into a stopped round's error, and `refusal` uses the table's keys to recognise a recorded `stop_state`. The `round.py` docstring says a stopped round exits 2 "with code/message/next".
- Besides `code`, `message` and `next`, error objects carry fields other herdr-ops code reads: `failure_event` and `recoverable` (`fields`, read by `child_event` and `startup_blocked`), `stop_state` and `cause` (`persist_stop`, read by `refusal`), and `questions` for a `needs_decision` stop.

### Finished behaviour

1. **No generated command list.** None of the three SKILL.md files has a `skillctl commands` block. Each keeps its frontmatter, its title and its caller-choice table, and nothing else.
2. **skillctl back to the common checks.** `scripts/skillctl.py` has no `commands` subcommand, no `command_block`, no stale-command-list check, no command markers and no `command_doc_errors`. `skillctl validate` checks herdr-ops, investigate and adopt the same way it checks every other skill. The `entrypoints` key is removed from the three `skills/*/scripts/script_ownership.json` files, and each `reviewed_sha256` matches its new SKILL.md, so that `skills/herdr-ops/scripts/non_grill_inventory.py` still exits 0.
3. **No --help.** This covers every argparse parser and subparser in the 9 herdr-ops scripts listed under Now, in `scripts/investigate.py` and in `scripts/todo_v3.py`.
   - Each is built with `add_help=False`, so `-h` and `--help` are no longer options. Passing either one is an unrecognised argument, as for any other unknown option.
   - They carry no `description=`, `epilog=` or `help=` strings, including `help=argparse.SUPPRESS`.
   - `investigate.py` no longer sets `subs.metavar` or edits argparse's private `_choices_actions` to hide `_run`.
   - Module docstrings may stay as code, but no parser shows them.
   - Other option names, defaults and behaviour are unchanged.
4. **No Spec-state combinations in investigate.** `scripts/investigate.py` no longer compares the repository Spec with a recorded state. A round is given the repository's current `docs/specs/NAME.md` if it exists, or an empty prepared file if not. When the round succeeds, its Spec replaces the repository file. `expected_spec`, `admitted`, `admission_wrote`, `without_notes`, `without_paths`, `paths_block`, `ADMISSION_NOTE`, `PATHS_BLOCK`, `SENTINEL`, `STRIPPED`, `READMISSIONS`, and the "in HEAD but missing from the working tree" refusal are removed. `status.json` no longer needs `spec_sha256` or `spec_commit` for that check.
5. **Other over-built parts of investigate removed.** In `scripts/investigate.py`:
   - **No observations.** `brief` has no `--observations` option. `observations`, `reading_command`, `GIT_COMMANDS`, `GIT_FLAGS`, `GIT_VALUES` and `snapshot_source_matches` are removed. No brief has a "Checked observations" section, and `answer` no longer copies one from round 1.
   - **Owner words.** `owner_words` no longer reads `_dev/explore/*/owner-words.md`. Without `--owner-words`, a round takes the latest human `/investigate` arguments in the transcript, whether or not an earlier round holds them. The transcript check (`check_owner_words`) is unchanged, both for given words and for `todo_v3.py`'s `/adopt` lookup.
   - **No NEXT line.** `print_next` is removed, and no mode prints a NEXT line. The JSON status on stdout, the ERROR line and the exit code are unchanged.
   - **No dry run.** `brief` has no `--dry-run` option, and no status has `state` `dry-run`. Every accepted `brief` starts an investigator.
   - **No investigation branch.** No `refs/heads/investigate/NAME` ref is created, moved or checked, and `investigation_ref` is removed. Each round still runs in a clone of its own snapshot commit (HEAD plus the visible files), and `status.json` still records that commit. A round is still refused while the previous one is running, by the `completed`/`failed` state check in `answer`.
   - **No old brief format.** `visible_files` reads only each investigation's `owner-words.md`. `WORDS_HEADING`, `WORDS_BOUNDARY` and the "earlier investigations cannot be continued" refusal are removed.
   - **No fixed questions, source checks, report or verify.** `QUESTIONS` is removed, and the brief has no "Fixed questions" section. The answer format and `SCHEMA` have no `answers` entries, claims or `looked_at`, and `PROHIBITIONS` no longer speaks of claims, claim sources or `looked_at`. `owner_questions` is the answer's only field. It stays and is read as now by the next round's "Questions the investigators asked" and by `wait`. The `verify` subcommand and function, `source_shape`, `safe_name`, `line_matches`, `source_matches`, `report`, `cell`, `questions_cell` and `escape_cell` are removed, and no round writes `report.md`. A round is `completed` when the investigator returns an answer and its Spec is published; otherwise it is `failed`, with the reason in `status.json`.
   - **No test-name refusal in investigate.** `publish_spec` does not import `check_spec_tests` or refuse a Spec that names a test. `PROHIBITIONS` still tells the investigator to write no test case in the Spec (no Acceptance section, test runner, test file or test name), but no longer says such a Spec is refused.
6. **No NEXT in herdr-ops.** In `skills/herdr-ops/scripts`:
   - `_common.py` has no `NEXT` table and no `NEXT_DEFAULT`. `_worker_failure.py` has no `NEXT` table, and `refusal` recognises a recorded `stop_state` without it.
   - No error object has a `next` field. This covers `emit_error`, `ArgumentParser.error`, `persist_stop` and the two hooks.
   - On an error, stderr has only the `ERROR: herdr-ops:VERB: CODE: MESSAGE` line, with no `NEXT:` line. A hook's `permissionDecisionReason` is that one line.
   - The `round.py` docstring no longer says a stop carries `next`.
7. **No test-name check anywhere.** `scripts/check_spec_tests.py` is deleted. `scripts/todo_v3.py` `admit` does not import it or refuse a Spec that names a test. No script looks for test names in a Spec.
8. **No old-layout exception in the sweep.** `scripts/explore_sweep.py` keeps an investigation directory only for its top-level `owner-words.md`. `brief.md` is no longer in `RECORDS`, and the docstring no longer names it.
9. **Investigation branches deleted.** After this change lands on main, every `refs/heads/investigate/*` branch in the repository is deleted. Nothing creates one again (item 5).
10. **Current Spec reflects the change.** `docs/specs/skill-commands.md` no longer requires any of these:
   - the generated command list (items 2 and 3);
   - the `skillctl commands` subcommand;
   - a rule or mechanic carried by a script's `--help` (item 4), for example `round.py --help` stating its exit codes or `todo_v3.py admit --help` stating the `--row ID` case;
   - the NEXT line `investigate.py` prints after a round (item 4);
   - the item 7 Markdown checks;
   - the herdr-ops ERROR/NEXT lines and the 200-character limit on `_common.py` `NEXT` entries (item 4).

   Its other items stay as they are: the reference files stay deleted, the pin check stays in `spawn.py`, and the `reviewed_sha256` records stay.

   `docs/specs/spec-writing.md` keeps the rule that a spec names no test case (no Acceptance section, test runner, test file or test name) and that every lane is judged by `python3 scripts/check.py`. It no longer says that `scripts/check_spec_tests.py` makes `investigate` and `admit` refuse such a spec.

### Non-goals

- What any script decides beyond items 3 to 8 is unchanged: owner-word checks against the transcript, the `todo_v3.py admit` gate on a completed investigation (`completed_investigation`, which reads `status.json`), ERROR lines, error codes and exit codes. The error fields that herdr-ops code reads to decide recovery (`failure_event`, `recoverable`, `stop_state`, `cause`, `questions`) stay.
- Skills other than herdr-ops, investigate and adopt. The parsers of scripts that are not entrypoints of those three skills keep `-h`/`--help` and their help text, among them `scripts/skillctl.py`'s remaining `inventory` and `validate`, the herdr-ops scripts other scripts run (`pin_check.py`, `outside_check.py`, `review_summary.py`, `scratch.py`, `publish_report.py`) and the controller.

## Owned paths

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
- `docs/specs/away-mode.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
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
- `docs/specs/main-sync.md`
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
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/global/reference/HARNESS.md`
- `harness/global/reference/governance-decisions.md`
- `harness/global/reference/governance-failures.md`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/spec_guard.py`
- `harness/verify/receipt_run.py`
- `scripts/check.py`
- `scripts/check_leak_wiring.py`
- `scripts/check_repo_shape.py`
- `scripts/check_skill_lifecycle.py`
- `scripts/check_skill_policy.py`
- `scripts/check_spec_tests.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_test_evidence.py`
- `scripts/check_todo.py`
- `scripts/explore_sweep.py`
- `scripts/git-hooks/pre-commit`
- `scripts/harnessctl.py`
- `scripts/investigate.py`
- `scripts/new_todo.py`
- `scripts/prune_tests.py`
- `scripts/run_todo_done.py`
- `scripts/skillctl.py`
- `scripts/todo_v3.py`
- `skills/adopt/SKILL.md`
- `skills/adopt/scripts/script_ownership.json`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/deadcode/_dev/trial-agent-harness.md`
- `skills/deadcode/scripts/deadcode.py`
- `skills/herdr-ops/SKILL.md`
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
- `skills/herdr-ops/scripts/script_ownership.json`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/conftest.py`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/wait_any.py`
- `skills/herdr-ops/scripts/wait_report.py`
- `skills/herdr-ops/scripts/worktrees.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/DELETED.jsonl`
- `tests/EVIDENCE.jsonl`
- `tests/test_pr_landing.py`
- `tests/test_skill_lifecycle.py`


## Execution notes

Implemented in d06cb776b. Without `refs/heads/investigate/NAME` the snapshot commit is reachable from no ref, so `snapshot` now fetches it by id into an empty clone (`git fetch --upload-pack "git -c uploadpack.allowAnySHA1InWant=true upload-pack"`); a disposable three-round run against a stub `claude` completed every round, carried the Spec forward, wrote no `report.md` and created no ref. herdr-ops `round.py` `refuse` lost its `next` argument (33 calls), stopped-round validation no longer requires `error.next`, and `harness/farm/controller.py` no longer reads it for `reboot_recovery`. The orchestrator hand-off `record["next"]` on a successful exit-14 round result is not an error object and stays. `C.ArgumentParser` keeps its default `--help`, since `pin_check.py`, `outside_check.py` and `review_summary.py` use it; the entrypoints pass `add_help=False`. `scripts/check_skill_policy.py` now expects skillctl's public commands to be `inventory` and `validate` only. Item 9 (deleting the `investigate/*` branches) is the owner's act after landing and was not done here. `python3 scripts/check.py` passed 20/20.

Merged main 03caaab15, which added the bare check (`t-ah-20261107-163346`), into this lane. Its rounds, reruns, automatic next rounds, `bare` status and `# Findings of the bare checks` brief section stay. Its parts that rest on what this row removes go: bare file citations get no source status (`source_matches` is gone), its NEXT text and `wait` description go with `print_next` and help text, an automatic round copies no observations and moves no investigation ref, and `earlier_findings` no longer reads `report.md` for pre-bare rounds. A disposable stub-`claude` run completed four rounds with `next_round` `{"limit": 3}`, and three invalid bare answers ended `bare` `failed`.

Reconciliation ebd5d0c15d5641cfc9df17b97e8d7756cec6d177 t-ah-20261109-040153 DONE: Landed PR #26 for 040153-1 at 3fcdd61274cb6c98c258705f29160f508c05c81f


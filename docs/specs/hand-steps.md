# A kept test's evidence line is written by a command, not by hand

## Scope

The owner said (2026-11-03, round 1): 「メインセッションが手でやっている冗長な作業を減らしたい。」 Two read-only workers named four steps:
「1 新しいテストの RED/GREEN を取って tests/EVIDENCE.jsonl の 1 行を手で書いている(RED を取る使い捨て worktree、2 回の実行、ソースの hash、JSON の組み立て)。2 chatgpt-app で送信したあと、invocation を待つループと fetch と最後の回答の抜き出しを手で組んでいる。3 herdr-ops の単独 worker で、spawn・deliver・wait_report・cleanup の間にパスを手で写している。4 investigate の SKILL.md が古く、--owner-words が必須のように書かれ、--wait に触れていない。」
Commit handling is excluded: 「commit まわり(ロック待ち、Owner-words の trailer、failure 記録の commit)は commit-auto で扱うので、ここでは外す。」 That is `docs/specs/commit-auto.md`.
Steps 2 to 4 are not part of this Spec: the owner narrowed it to evidence lines on 2026-11-10 (「OK」 to keeping only the EVIDENCE part). Step 2 (chatgpt-app) was already split off: 「chatgpt-app のコマンドは別の Spec に分け、EVIDENCE、herdr-ops、SKILL.md の部分は今すぐ進める。」 (owner, round 3). That command waits for chatgpt-issue-wait to land on main (owner, round 2: 「chatgpt-issue-wait が main に入るのを待ってから進める」).

### How it works now

1. Evidence lines. `scripts/check_test_evidence.py` only checks `EVIDENCE.jsonl`. It does not write it. A line must have `guard` (`<file>::<test>` under the suite directory), `ground` (`contract` or `finding`) plus a key of that name, `red.rev`, `red.assertion`, `green.rev` and `status` (`VERIFIED`/`UNVERIFIED`). A guard named twice is refused ("is already named on line N"). In this repository the reset is in force (`_dev/plan/evidence-driven-review-spec.md` exists), so an `UNVERIFIED` line is refused and every registered guard is run, all within 600 seconds in total. No script in the tree writes a line, so the session works out each RED and GREEN run, the blob hashes and the JSON by hand. The recent hand-written lines differ in shape (`source_blob` or `source_blobs`; `log` a repository path or "session scratchpad …"; `contract` holding the owner's words with their date). Each guard is now named once in `tests/EVIDENCE.jsonl`.

### Finished

1. Evidence. Create `scripts/record_evidence.py`. Given a kept test's node id, a RED revision and `--contract TEXT`, the session's statement of the contract the test guards, it takes the steps the owner listed. It runs the test once on a disposable worktree of the RED revision with the test copied in, and once on the current tree. It computes the git blob hashes of the test file and the named source files, builds an evidence line that `check_test_evidence.py` accepts, and appends it to the `EVIDENCE.jsonl` of the suite the test is in (owner, round 2: 「新しいコマンドが EVIDENCE.jsonl に自分で書き足す」). TEXT is passed as the line's ground and stored as given in its `contract` field; with an empty TEXT the command writes nothing (docs/specs/discard-words.md item 13; earlier, owner, round 2: 「テストを残す許可は、根拠として私の言葉を渡さないと書けないようにすることで示す」). The command checks it against no session transcript (owner, round 3: 「transcript と照らし合わせるほど厳密にする必要はない。言葉を渡さないと書けないだけで十分。」). A RED run that passes, or a GREEN run that does not pass, writes no line, and the command says which run failed. A guard that already has a line is refused, not appended twice. Choosing the RED revision or injected fault, and whether to ask the owner to keep a test at all, stay with the session.
   Create `tests/test_record_evidence.py`. Its tests cover only this command, clone no repository and finish in a few seconds (owner, round 2: 「EVIDENCE を書くコマンドにだけテストを足す。repository を clone せず数秒で終わるものにする。」). They are kept with evidence lines, and they run inside `check_test_evidence.py`'s 600-second budget. `python3 scripts/check_test_evidence.py` passes.

Unchanged: commit behaviour (`docs/specs/commit-auto.md`), the chatgpt-app skill, herdr-ops, and the existing lines of every `EVIDENCE.jsonl`.

## Owned paths

- `docs/failures/collected.jsonl`
- `docs/failures/failures.jsonl`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/away-mode.md`
- `docs/specs/commit-auto.md`
- `docs/specs/continue-outcome.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller.md`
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
- `docs/specs/lane-review.md`
- `docs/specs/leak-check-supervisor.md`
- `docs/specs/local-main-pr-only.md`
- `docs/specs/main-sync.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/row-replacement.md`
- `docs/specs/session-claim-unchecked.md`
- `docs/specs/skill-commands.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/sleep-timeout-spent-retry.md`
- `docs/specs/spec-bare-check.md`
- `docs/specs/status-view.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261017-022732.md`
- `docs/specs/tool-simplify.md`
- `scripts/check.py`
- `scripts/check_repo_shape.py`
- `scripts/check_test_evidence.py`
- `scripts/record_evidence.py`
- `scripts/setup_repo.py`
- `skills/chatgpt-app/scripts/agent.py`
- `skills/leak-check/tests/EVIDENCE.jsonl`
- `tests/DELETED.jsonl`
- `tests/EVIDENCE.jsonl`
- `tests/test_record_evidence.py`

Written by `scripts/todo_v3.py admit`.

## Acceptance

`python3 scripts/check_test_evidence.py`

## Execution notes

- `python3 scripts/record_evidence.py NODE_ID --red REV --owner-words WORDS [--source PATH ...] [--root ROOT]`. Runs pytest (`sys.executable -m pytest`) on a disposable `git worktree add --detach` of REV with the current test file copied in, then on the current tree; removes the worktree. RED must exit non-zero, GREEN zero. The line has `ground: contract`, `contract` = the words verbatim, `red.rev` = "<sha> with the guard applied", `red.assertion` = pytest's first exception line (worktree path shown as `<red worktree>`), `green.rev` = HEAD, or "working tree based on <HEAD>" when the test or a named source is uncommitted, `green.guard_blob`, `green.source_blobs`, `green.assertion` = pytest's summary. No log path is stored.
- The five tests in `tests/test_record_evidence.py` build a fresh `git init` repository in `tmp_path` (no clone) with hooks pointed at an empty directory. Their lines were written by the command itself, with RED = 4b00dc015 (no `scripts/record_evidence.py`) and the owner's round-2 words as the ground. Each test runs two pytest subprocesses at most; the file took 12 to 25 s in round 1 with other farm lanes running, and 5 to 6 s in round 2 at load average 8 to 14 (about 1 s per test).
- `check_test_evidence.py` in this tree validates the ledgers only and does not run guards, so the 600-second budget in "How it works now" was not exercised.

Reconciliation e11a42df81c62564835467315a01aef231f4880f t-ah-20261110-162600 DONE: Landed PR #88 for 162600-1 at f3199f880dbc3fb68975ce7308f534defb784d05


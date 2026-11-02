<!-- herdr-ops operations, one section; moved verbatim from SKILL.md. -->
## Readers and writers

- A worker that only reads runs in your cwd. `spawn.py` records the tree's `git status` and `cleanup.py` reports any line that appeared since as `reader_wrote` — a warning, since another session writing the same tree looks the same.
- A worker that writes is spawned with `--write` and runs in a worktree of its own (d-ah-20261003-084905, d-ah-20261003-085908). In a git repository without the lane registry `contracts/lanes.jsonl`, `spawn.py` cuts it from HEAD on `deleg/<name>-<stamp>` under `~/.local/state/herdr-ops/worktrees/`. A claude writer meets Claude Code's folder-trust dialog only when the repository itself is untrusted: Claude Code checks the primary checkout's trust for a worktree, wherever the worktree sits (d-ah-20261003-094751). That dialog is `blocked`, the owner's turn; never answer it and never pre-register trust. In a repository with a farm (one holding `contracts/lanes.jsonl`, d-ah-20261015-132529), open the lane with `~/harness/agent-harness/harness/farm/open_lane.py --repo <repository>` first and pass its path as `--worktree`; `spawn.py` never cuts there. Outside a git work tree a writer is refused.
- The worktree gets what git does not carry by link from the main tree: `data/`, `.env`, `.venv` and `node_modules`, each only if the main tree ignores it, a directory as a real directory of per-child symlinks so the ignore rules still match (d-ah-20261003-090732, d-ah-20261003-091530). `data/` holds inputs only; a tree that writes into it is fixed on its own queue. An install a worker runs lands in the main tree's environment.
- HEAD is the base. What is uncommitted in the main tree is not in the worktree; `spawn.py` returns it as `writer.main_dirty`, and the brief should say so when it matters.
- A writer commits on its own branch; it must not push, merge or rebase (d-ah-20261003-091100; its review step superseded by d-ah-20261005-130403).
- Use `scripts/round.py --lane <lane> --worktree <path> --branch <branch> --base <base_commit> --unit <decision_id> --row <todo_id> --round-dir <run>` for one writer/reviewer round. The writer defaults to codex (`--writer-kind claude` reverses the pair); the reviewer is always the other family. Reuse the round directory for the next round, which receives unclosed earlier findings. Both briefs name the open row in the worktree's `docs/TODO.jsonl` and the units directory; caller-written task files are refused. Recorded keyed needs_decision answers reach the next generated brief even when delivery confirmation failed. Fresh attempts and separate reports make every round observable by `wait_any.py`. The script validates `review_summary.py`, records the verdict and findings in `round-<N>.json`, and cleans up only its tabs after review. Exit codes are 0 ok, 10 changes-needed, 11 blocking, 12 needs_decision or blocked, 14 left_behind for the session and 2 error/refusal. Questions preserve the tabs and ledger for the caller, and an unfinished round refuses duplicate starts. Recovery is determined by persisted `stop_state`: `needs_decision` permits only `--resume`, after a durable answer record matching the recorded key and question event, even with zero receipts; recovery first reads the final report and status file and advances finished work without sending, even if the pane is gone; unfinished living work receives the latest answers under the same ids and exact text (ordered by per-question sequence, never timestamp); `died` permits only one counted `--retry` on the same round, keeping commits and completed writer work; outside a recorded outage or sleep, a gone worker without completion evidence uses the shared recovery policy: `died` if the counted retry is unspent, `exhausted` if spent; its replacement receives recorded answers in the brief; `blocked` (exit 12, a herdr `blocked` worker with no report) permits `--resume` after its input or approval is resolved externally; approval is never automated; `infrastructure_hold` (exit 2, a failure overlapping a recorded outage or sleep) permits `--retry`, which rechecks the existing report and worker without spending the counted retry; `exhausted` and `terminal` permit neither. The session handles a failed retry as `exhausted`. A terminal refusal names its cause, including missing/corrupt state, an invalid target or an identity mismatch. Outside a recorded outage or sleep, recoverable delivery errors use the same shared policy and retry count: `died` if unspent, `exhausted` if spent, both exit 2; inside one, a gone worker or recoverable delivery error is `infrastructure_hold`. A controller lost without an exit is recorded as died or exhausted on the next locked call. Replacement spawns first close every tab in the round's ledger. Each worker has a 60-minute deadline (`--timeout-ms 3600000`), extended by recorded outage and sleep seconds.
- Read only the validated round envelope (follow `detail_path` for overflow), never `git diff` or raw test output. Findings retain the validated text in `finding`; `prior` contains 1-based `<round>:<index>` links to earlier findings at the same path and line. From round 2 the reviewer gets unclosed earlier findings with `<round>:<index>` ids and appends ` same_theme_as: <round>:<index> <label>` to a finding line that follows on from one, including at another path or line. The label is exactly one of `left_behind` (the earlier finding's defect is still there), `introduced` (a new defect the fix created) and `moved` (the earlier defect now at another site); a mark without one, or with another word, is refused as malformed. `review_summary.py --prior-findings <registry.json>` admits only ids in that earlier-finding registry and returns finding objects with optional `same_theme_as` and `label`, and `left_behind` true when any finding carries that label. Round records keep the mark beside `prior`; `repeats` counts marked findings. Every left_behind, including a second or later one on the same item, completes with exit 14 and `left_behind` true (d-ah-20261018-042134). The next round requires the session's structured quotation brief via `--approach-brief FILE`; see `recipe-writer.md` for its shape. Spec changes, undelegated acts and landing remain the owner's. An introduced or moved repeat changes no exit code; the session chooses another round for changes-needed/blocking. Merging is the owner's act. For parallel workers or recovery outside a completed round, use the manual spawn/deliver/wait/summary steps in `recipe-writer.md`.
- Verify each handed item on the current branch. Close fixed, already resolved or out of scope items with `closed: R:I <disposition>: <one-line reason>`. Close a wrong bug finding with `closed: R:I wrong: test <path> passed: <one-line reason>`, where `<path>` starts with `_dev/explore/`. `review_summary.py` checks that shape only and returns `closed_items` with the test path in `test` for wrong closures. It lists the line numbers of `closed:` lines it could not admit in `rejected_closures`, leaving those items open. `round.py` persists closures and excludes closed defects from later briefs and registries; a fresh confirmation that the defect remains overrides a closure. Use left_behind only after confirming the defect remains (d-ah-20261016-190818).
- `cleanup.py` closes tabs and never touches a worktree. `worktrees.py list` shows every `deleg/*` branch with its worktree, `merged` and `ahead`; `worktrees.py close --branch <b>` removes one only once it is merged, or with `--discard` when the owner dropped it, and refuses a dirty worktree. Farm lanes close with `~/harness/agent-harness/harness/farm/close_lane.py --repo <repository>`.

The fixing reviewer distinguishes two kinds of finding. A spec mismatch cites
a Spec or existing contract passage (a decision unit, SKILL.md or reference
file) that the code disagrees with: take it as correct and fix it without a test;
never close it as wrong. A bug claims a failure (a crash, wrong result, or lost
or corrupted state): write a test reproducing the claimed failure and run it
to decide, rather than reasoning. If it fails, fix the bug and rerun until it
passes; if it passes, close the handed item as wrong. There is no exception
for bugs hard to test. Apply the same method to the reviewer's own search:
fix a suspected bug only after its reproducing test fails; neither fix nor
report one whose test passes.

Write these tests under `_dev/explore/` in the lane worktree, which git ignores.
Do not keep a test whose run showed the finding wrong. A test that failed before
the fix caught a real defect: keep it under `_dev/explore/kept-tests/` as a
`test_*.py` file until the lane closes. Do not delete or weaken a kept test.
Along with the task's checks and the reproducing tests, every fixing reviewer
runs every kept test before its verdict, when that directory holds a test:
`python3 -m pytest -q -p no:cacheprovider _dev/explore/kept-tests`.
A failing kept test is a finding to fix: fix it and rerun until every kept test
passes, or report it as a finding when its fix is outside the row's requirements.
At lane close, a kept test reaches main only as a regression guard that caught
a real defect, with valid RED before the fix and GREEN after, its line in
the skill's `EVIDENCE.jsonl`, and only outside the contract's forbidden paths; commit
that tracked guard on the lane branch. Any other kept test goes with the worktree
when the lane closes and the worktree is removed.

The fixing reviewer searches changed sites and the paths they reach thoroughly,
fixes within scope, and looks elsewhere only by choice. Outside checks use bare
Opus on odd loop rounds and a shell-less Codex on even rounds. Both families
verify the Spec and find bugs in three directions: Spec to code, code to Spec,
and code to existing behaviour. Findings cite both the relevant
Spec passage and code; internal code need not be named by the Spec.

`scripts/outside_check.py` packs Codex's initial material to 500,000 UTF-8
bytes and counts prompts and answers against a 1,000,000-byte conversation
budget. Material over the remaining budget splits into fresh conversations
that repeat the shared context and divide whole files. Every split must finish
before findings are combined. A file may exceed the packing target when it
still fits in a conversation.

For either client, a requested tracked file that cannot fit whole with shared
context within that budget is answered `UNAVAILABLE` in the asking conversation,
with its path, UTF-8 byte size, budget and the reason “too large to send whole”.
The requesting turn in `rally.json` records that answer in
`answered_unavailable`; the path counts as answered for split progression and
requesting it again is a repeat. Other requested material still proceeds, in a
later turn or split when it does not fit beside the notice. Material and
further turns leave 16,384 bytes of the budget (`NOTICE_RESERVE_BYTES`) so the
asking conversation normally has room for that notice; a file fits only with
that reserve left. Notices that no longer fit in what remains of the asking
conversation (a batch longer than the reserve, or earlier notice turns that
spent it) travel with the split instead, recorded on its `split`, rather than
overflowing the conversation.
A changed file whose text cannot fit beside the whole shared header, deleted
file names included, is oversized: it is listed with its size and the same
reason, and its text is never sent. Its own diff stays in the shared diff
while that diff fits; a changed file whose own diff cannot fit is listed
without it. A changed file that is not UTF-8 text is judged by its own
diff alone and listed with its stored byte size. The authority is listed the same way when it cannot fit
beside that header. When changed files that each fit cannot fit together in the
shared diff, the largest own diffs move out of it, each whole, into the packed
material until the rest fits; Codex receives them across split conversations
and Opus is told to read those files. Files that fit are sent whole, never
truncated.

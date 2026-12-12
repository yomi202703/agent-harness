# leak-early

## Aim

A private home path that is going into a lane's PR is found within seconds of
entering the lane's commits or the lane's records, not after the round's
review, acceptance and the landing's checks have run on it.

Measured 2026-12-12 in the agent-harness main checkout:

- `harness/farm/integrate.py` `_publish_ready` runs `record_commit`, then
  `build_candidate`, and only then `repo_policy.publication_scan` on the PR
  commit. Round 6 of lane 1cdbac68-1 ran acceptance until 21:06 and two
  landing runs of the full test suite from about 21:19:31 to 21:49:46 (one
  through `spec.finish`, which reached `todo_v3.run_acceptance`, one through
  `record_commit`'s own `run_common_check`) before the scan stopped it.
  Since merge 9e42a3bce (investigation test-rerun, 2026-12-13),
  `spec.finish` passes `accepted=True` to `todo_v3.reconcile`, which then
  runs no acceptance, so `record_commit` runs the full suite once, through
  `run_common_check`.
- `scripts/repo_policy.py scan-publication` took 4.4 s on `lane/1cdbac68-1`
  (21 commits not on the remote) and 1.1 s on `lane/11dae930-1` and
  `lane/6d27e04c-1` (2 commits each).
- The landing scans one commit, not the lane's history. `_publish_ready`
  builds `pr_head` with the fetched main as its one parent
  (`integrate.py` line 1531) and scans only `[pr_head]` (line 1549), so a
  later commit that takes the home path out of the lane's tree clears it.
  A commit built the same way for `lane/1cdbac68-1`, its head's tree on its
  merge base with the remote main, scanned in 2.4 s (19 files).
- Round 5's PR commit 91b33c92f held the home path only in
  `tests/EVIDENCE.jsonl`, a file of the lane; round 6's, 121a399a1, only in
  `docs/human-input/answers/20261212-203619.json`, an input record that
  `record_commit` copies in (measured by investigation test-rerun;
  f-ah-20261212-224515). Investigation test-rerun left the early
  publication scan to this work (owner, 2026-12-12: 「ok、item
  2はleak-earlyに任せて外して」).
- The first round of a loop, and a round after one that stopped before the
  writer published its report (`writer_again`), run the writer and the
  reviewer; other rounds run only the reviewer. The reviewer fixes and
  commits in the lane worktree (`harness/workers/scripts/round.py`, lines
  467, 853 to 859 and 954). The owner agreed to this wording after the
  second bare check, 2026-12-12: 「その文面で直して」.
- No git hook runs in this tree, by docs/specs/git-hooks.md
  (d-ah-20261128-201833), so nothing reads a lane's commit as it is made.
- Of the 252 human-input items in the record store
  (`_dev/farm/records/docs/human-input/items`), 75 hold the home path, every
  one of them a LANDED item whose `decision` field carries the `cd` into the
  repository's absolute path, written by `integrate.py` (the LANDED writer
  near line 1134). None of the 239 stored answers holds it since the main
  session's fix of f-ah-20261212-215121.

## Scope

1. The landing scans before it tests. At the start of `_publish_ready`,
   before `record_commit`, in a repository whose service is not `local`, the
   landing builds, moving no ref, one commit the way it builds `pr_head`: the
   tree that merges the fetched main with the lane head and the lane's input
   records (`lane_input_files`), on the fetched main as its one parent. It
   runs `repo_policy.publication_scan` on that commit, which reads that one
   commit and not the lane's history. A finding stops the round with the
   same "publication history leak scan failed" message as today, before any
   test of the landing has run. The owner chose this on 2026-12-12 over
   dropping the item: 「1」, after the bare check showed that scanning the
   records commit would read the lane's whole history.
2. The round scans what the landing will publish after each turn that can
   commit, and hands a finding back as a finding. After a writer's turn and
   after a fixing reviewer's turn, in a repository whose service is not
   `local`, the round builds, moving no ref, one commit the way the landing
   builds `pr_head`: the lane head's tree with the lane's input records
   (`lane_input_files`) added, on the lane head's merge base with the remote
   main as its one parent. The round runs `repo_policy.publication_scan` on
   that commit. A finding after a writer's turn goes to the reviewer as a
   finding of the round, naming each file and what the scan found, and the
   reviewer fixes it with an ordinary commit. A finding after the reviewer's
   turn, the last turn of a round, is added to the round's findings; the
   round then runs neither acceptance nor the lane tests, ends with a verdict
   that is not ok, and the next round fixes it with an ordinary commit, as
   it does a review finding. Today acceptance runs whatever the review found
   (`round.py` around line 493). A finding in an input record, which no lane
   role can change, stops the round before acceptance with the scan's
   message. No history is rewritten. The owner chose the ordinary fixing
   commit on 2026-12-12, after the bare check showed that the landing scans
   one commit and not the lane's history: 「1」. This replaces the owner's
   earlier choice of rewriting the lane's commits, which rested on the
   opposite reading. For a finding after the reviewer's turn the owner chose,
   the same day: 「finding にして次のラウンドで直させて」.
3. Every record is checked as it is written. `scripts/records.py` `write`
   and `write_named` refuse a record whose serialized text holds the bytes of
   the home path, and the refusal names the field and says to write `~`
   instead. Through these two functions this covers rows, human-input items,
   answers and withdrawals, lanes opened and closed, and failure records,
   statuses, events and discards. The owner chose every record over only the
   records a lane's PR copies on 2026-12-12: 「1」. On 2026-12-12 none of the
   stored or tracked rows (226 stored), lanes opened (101) or closed (5),
   answers (239), withdrawals (4) or tracked failure records held the home
   path, so no writer other than the LANDED one below meets the refusal.
   The text is not changed for the writer, because a literal path can carry
   meaning that `~` does not, as in the sed pattern of f-ah-20261212-215121. The owner chose refusing over silent replacement
   on 2026-12-12: 「1」. The LANDED item writer in `integrate.py` writes its
   `cd` with the home folder as an unquoted `~` and the rest of the path
   quoted, so that it is not refused and the shell still expands the `~`.
   Today it quotes the whole absolute path with `shlex.quote`, which would
   quote a leading `~` too. A repository outside the home folder keeps its
   quoted absolute path. The owner agreed on 2026-12-12: 「OK」.
4. The writer's brief in `harness/workers/scripts/_common.py` says that a
   committed file or commit message must not hold the home path, that `~`
   stands for it, and that a round hands back a finding when the lane's
   tree holds it.

## Verification

- Test: End to end, a lane in a scratch repository with a non-local service
  whose writer commits a file holding the home path: the reviewer is handed
  the finding, its ordinary fixing commit makes the next scan pass, and
  acceptance then runs. When the reviewer's own commit adds the home path,
  the round ends not ok without running acceptance or the lane tests, and
  the next round is handed the finding. The item says how long each scan
  took and what the round record shows. The same lane in a scratch repository whose service is
  `local` runs no scan and is not stopped.
- Test: End to end, a landing whose records commit holds an input answer
  with the home path: the landing stops with the leak scan message, and the
  item shows that the common check command did not run. A landing whose
  lane had an earlier commit holding the home path, taken out again by a
  later commit, is not stopped.
- Test: A property for item 3: for generated records of every directory
  `write` and `write_named` accept, writing refuses every one whose
  serialized text holds the home path bytes and writes every one that does
  not, and a LANDED item the writer builds for a generated repository path
  under the home folder is written.

## Preconditions

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- Every repository the work touches, whether it is done in, changes or
  reads it, the repository of the lane's own worktree included and a
  repository the work itself creates excluded, is taken to hold everything the
  latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
  without this work's own change to it. What a repository has since
  written into a file that `setup_repo.py` only creates is part of the
  rest of its content. This is taken as given: an
  investigation does not confirm it, and a difference from it that an
  investigation or a bare check sees is not raised. A lane that cannot
  finish because of such a difference reports that as it reports any
  other reason it cannot finish. The work does not handle any way a
  repository differs from it, whatever the cause. This item does not
  bind what the work's own Scope sets out to change. What the hosting
  service holds or allows, and the rest of a repository's content, are
  not covered by this item.

## Non-goals

- Running the full test suite fewer times within one landing. In round 6 of
  lane 1cdbac68-1, one `publish_ready` ran it twice, from about 21:19:31 to
  21:34:11 and from 21:34:11 to 21:49:46: once through `spec.finish`, which
  runs `todo_v3.reconcile` and `run_acceptance` (`scripts/todo_v3.py` line
  1109), and once through `integrate.py`'s own `run_common_check` (line
  1455). The investigation test-rerun took this up (the owner merged
  landing-recheck into it: 「test-rerunに統合して」), and its merge 9e42a3bce
  left `run_common_check` as a landing's one full run.
- Rewriting the 75 stored LANDED items that already hold the home path.
- Mutation testing of this work: the landing's scan before the push stays
  as it is, so an earlier check that misses a home path costs time and
  leaks nothing. The owner chose this on 2026-12-12: 「1」.

## Execution notes

- Items 1 to 4 are in 483627f2f, its guards' evidence in f0e6562a7. No Spec
  premise turned out wrong.
- Measured 2026-12-13. End to end in scratch repositories: a writer's home
  path, writer scan 1.9 s (not passed), reviewer scan 1.9 s (passed), verdict
  ok; a reviewer's home path, writer scan 1.7 s (passed), reviewer scan 2.0 s
  (not passed), verdict changes-needed, no `acceptance` key, one open item of
  source `publication-scan`. In this repository on lane/2ea0ccdf-1: the
  round's scan 2.5 s, the landing's early scan 2.8 s (14 files).
- The round record gains `publication_scans`, one entry per scan: `after`,
  `head`, `commit`, `seconds`, `passed`.
- A finding in an input record stops the round at whichever scan first sees
  it, the writer's turn included, in the same stop state as today's landing
  stop. When a scan fails, one more scan of the input records alone tells
  whether the finding is in them.
- A writer-turn finding is in the reviewer's task text and takes no item id;
  the scan after the reviewer's turn is what holds it open.
- The landing skips its early scan when the lane head does not merge with the
  fetched main; the existing combine step reports that.
- `shared()` in `harness/supervisor/farm.py` replaces the home folder only
  where a `/` follows it, so an escalation whose text names the bare home
  folder is now refused as it is written. Read from the code, not reproduced.
- `tests/test_leak_early.py` adds about 2 minutes to the suite.

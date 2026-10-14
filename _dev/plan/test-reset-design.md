# Test reset: herdr-ops and chatgpt-app start over with designed guards

Status: draft spec, 2026-10-14, for discussion with the owner and ChatGPT. There is no decision or row yet. It applies
d-ah-20261014-120258 (evidence-driven verification, `_dev/plan/evidence-driven-verification-design.md`) to two
skills by resetting their tests, in place of that design's pilot (§8 there). Open points are **R<n>** in §9.

## 1. Owner's words

- 「一度テストを全部削除する.が正解だrefacterがないこと自体がおかしい。」
- 「いや,herdropsとchatgptappのみ.herdropsにより勝手にテストケースが量産されているタイプが非常に冗長である。」
- 「ゴミテストが多すぎるのがよくない.あとテストケースがたりないと指摘するタイプのloopにより時間がかかっていることが大量にあると考えられる.」
- 「検証用使い捨てテストは量産していいが、残さないとの合意・記録だけ残してmerge前などにちゃんと設計する、という合意は得たよね？てことは次から記録する仕組み」

## 2. What is there now

Counts are from the tree at 5705a707, 2026-10-14 (n=1 count).

| skill | test files | test functions | suite time |
| --- | --- | --- | --- |
| herdr-ops | 22 | 335 | about 430–450 s at load 6–12 (n=4 runs, 2026-10-13) |
| chatgpt-app | 15 | 352 | about 60 s default; the real-app e2e about 17 min (n=2 runs) |

Nearly every one of these tests was written by an LLM writer or fixer during herdr-ops rounds, answering review
findings. Most are full cross products of states and stages. A herdr-ops lane runs its whole suite five times:

1. at open, to show red at base;
2. for the receipts;
3. at the integrate check;
4. at landing;
5. at the done-run.

That is over half an hour of reruns per lane.

Review loops also run long for a second reason. Reviewers return "a test case is missing" findings, and every one
starts another round.

## 3. What changes

- **R-a Delete.** Delete every file under `skills/herdr-ops/scripts/tests/` and `skills/chatgpt-app/scripts/tests/`,
  except what §5 keeps, in one commit, as one decision. Everything else keeps its tests: the repository `tests/` and
  the other skills. Git keeps the history, so nothing is lost beyond recall.
- **R-b Design guards.** Each skill gets a short list of guarantees (§4). The owner approves it, as P3 of the design
  requires. Only tests that guard one of them, with valid RED evidence and a line in `EVIDENCE.jsonl`, are kept.
- **R-c Explore freely, keep nothing.** Writers and fixers may write any number of tests while working, in
  `_dev/explore/` (ignored by git). None reaches main unless admitted as a guard before landing.
- **R-d Refactor is a step.** Each lane's lifecycle gains a step before landing, after the code is green: tidy the code
  and design the kept tests from what exploration found (red, green, refactor). It is not a later cleanup.
- **R-e Reviewers stop asking for more cases.** A reviewer finding of the kind "a test case is missing" or "this
  combination is not covered" is not a finding. The exception is an accepted defect with no guard, or an approved
  guarantee with no guard. The reviewer brief says so, and so does `review_summary.py` validation, if a label can mark
  it.

## 4. First guarantee lists (proposals for the owner)

**chatgpt-app**

1. A send types its prompt only into an empty new chat on a managed instance, never the owner's own app.
2. The stored prompt equals the prompt sent, after the app's own trim, or no id is issued.
3. A sent prompt is never resent.
4. `--timeout` bounds the whole send.
5. A transient read failure after sending is retried inside the deadline. It never becomes a stored-text mismatch.
6. fetch returns a conversation only as one settled, unchanged snapshot.
7. Only ids a send printed are fetched, read or shown.

**herdr-ops**

1. A worker never receives the same prompt twice.
2. A finished worker is never run again.
3. An owner's recorded answer is never lost across resume.
4. Retries are counted. One retry is allowed, then the owner gets the question.
5. Cleanup closes only its own ledger's tabs.
6. Completion is the report file alone.
7. Every composed brief carries its fixed rules: the scope rule of d-ah-20261014-122731, and the forbidden commands.

## 5. Acceptance while guards are rebuilt

- **chatgpt-app.** Proposed: keep `test_e2e_real_app.py`. It caught both real defects of 2026-10-13. Its 11 cases
  become the first contract guards for guarantees 2 and 7, and run as the e2e acceptance entry. The stand-in tests go.
- **herdr-ops.** Proposed: `smoke_live.py`, which runs real herdr once, is the acceptance until the guards for §4 are
  admitted. Each guard is admitted with its own RED evidence and is added to the acceptance as it lands.

## 6. Order

1. **Recording first.** Land explore-shape-1 (row t-ah-20261014-121649): `_dev/explore/`, `EVIDENCE.jsonl`, and
   `check_test_evidence.py`.
2. **Then the reset.** The owner approves §4. Then delete per R-a, and switch the two skills' acceptance per §5.
3. **Then rebuild.** One lane per skill: explore in `_dev/explore/`, admit guards with evidence, and run the refactor
   step.
4. **Then resume.** The lanes waiting on these skills resume on the new acceptance: herdr-scope-1 (scope rule) and
   chatgpt-cont-1 (continuation).

Lanes on other paths go on as they are: explore-shape-1 and todo-done-fix-1.

## 7. Recording mechanism (summary)

`EVIDENCE.jsonl` in each test directory holds one line per kept test: its guarantee or finding, RED (the revision and
expected assertion), GREEN (the revision), and the status, VERIFIED or UNVERIFIED. A test added without a line is
refused. Exploration lives in `_dev/explore/` and cannot be committed. Both are built by row t-ah-20261014-121649.

## 8. Not done

- Deleting tests in other skills or in the repository `tests/`.
- Keeping any of the deleted stand-in tests "just in case". A guarantee that needs one gets a designed guard instead.
- A test count target or cap.

## 9. Open points

- **R1** Does chatgpt-app keep its real-app e2e (§5)? Proposed: yes.
- **R2** Is `smoke_live.py` an acceptable interim acceptance for herdr-ops, or is a short guard set required before
  the delete lands?
- **R3** Are the §4 lists the right guarantees? They are the owner's to approve.
- **R4** Can `review_summary.py` refuse "missing test case" findings mechanically, or only the brief?
- **R5** Should the farm stop rerunning the same suite on the same tree (open, receipts, check, landing, done)? It is
  related but separate; not part of this spec unless the owner adds it.

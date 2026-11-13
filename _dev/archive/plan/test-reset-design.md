# Test reset: herdr-ops and chatgpt-app start over with designed guards

Status: draft spec v0.2, 2026-10-14. v0.2 takes in the ChatGPT review of v0.1 (conversation 6acefd2a), all five of its required changes, on the owner's 「OK」. Decided as d-ah-20261014-133351; rows t-ah-20261014-133410 (chatgpt-app), t-ah-20261014-133417 (herdr-ops), t-ah-20261014-133428 (farm reuse, R5). It applies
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

- **R-a Delete, but only behind minimal guards.** The old tests are deleted in one commit, as one decision, and only
  when that commit also brings the minimal guards of §5 and switches acceptance to them. Main never runs a moment
  without them. The delete list names test files explicitly: `test_*.py` under `skills/herdr-ops/scripts/tests/` and
  `skills/chatgpt-app/scripts/tests/`. Support files (`__init__.py`, `fake_core.py`, `fake_herdr.py`, `SCENARIOS.md`,
  `mode_page.js`, `page_steps.js`, any `conftest.py`, `EVIDENCE.jsonl`) are judged one by one, kept where a guard
  uses them. Everything else keeps its tests: the repository `tests/` and the other skills. Git keeps the history.
- **R-b Design guards.** Each skill gets a guarantee list (§4), approved by the owner (P3 of the design). Only tests
  admitted as one of the two kinds below are kept, each with a line in `EVIDENCE.jsonl`.

  | guard | evidence required |
  | --- | --- |
  | regression | a real defect, or an equivalent fault injected; valid RED before the fix, GREEN after |
  | contract | an approved guarantee, an expected result grounded independently, how it is observed, GREEN |

  Fault injection on a contract guard is extra evidence of detection, recorded apart from a real defect's RED. A
  contract guard never needs a past defect.
- **R-c Explore freely, keep nothing.** Writers and fixers may write any number of tests while working, in
  `_dev/explore/` (ignored by git). None reaches main unless admitted as a guard.
- **R-d Refactor review is a step; refactoring is not forced.** Each lane, after the code is green:
  1. guard admission;
  2. refactor review (required): duplication, needless branches, needless abstraction, in code and tests;
  3. refactor, only where the review finds a need;
  4. final verification: the guards pass on the final code, and where production changed how a guard detects its
     defect, its RED is checked again.

  A production refactor that makes tests faster, such as an injectable clock or poll interval (design §7), is its own
  change with its own verification.
- **R-e Findings carry a class, and only grounded classes start a round.**

  | class | ground required | can require a fix |
  | --- | --- | --- |
  | `DEFECT` | the guarantee or contract broken, expected and actual behaviour, how to reproduce | yes |
  | `GUARD_GAP` | the approved guarantee, and why current acceptance would not detect its breach | yes |
  | `EXPLORE_IDEA` | an input or combination worth trying | no |
  | `CONTRACT_PROPOSAL` | a property proposed to guarantee | only after the owner approves it |

  "There is no test for X" is an `EXPLORE_IDEA` unless it shows a breach (`DEFECT`) or a missing check of an approved
  guarantee (`GUARD_GAP`). `review_summary.py` checks the class and its required fields, never the wording: an
  `EXPLORE_IDEA` cannot be blocking, and a repeat of the same breach does not start another round. A serious safety
  concern without a reproduction goes to the owner rather than being dropped.

## 4. Guarantee lists (proposals for the owner)

A guarantee is not one test. One state-transition model may check several guarantees; one guarantee may need a check
at two boundaries.

**chatgpt-app**

1. **Isolation.** A run reads and writes only managed instances and the conversations its own sends issued, never the
   owner's app or another conversation. When the managed instance cannot be identified, the send stops.
2. **New chat only.** In new-chat mode, the prompt is typed only into an empty new chat on a managed instance.
   Continuation, when it lands, states its own target rule.
3. **Three outcomes.** A send ends as one of: stored and matching (the id is printed), a real stored mismatch (exit 9),
   or unknown (sent, outcome unproven). Unknown is never reported as a mismatch.
4. **No automatic resend.** One send operation is never repeated automatically. An unknown outcome is checked
   against the conversation, not resent.
5. **One deadline.** `--timeout` bounds the whole send on a monotonic clock: start, typing, sending, checking, showing.
6. **Bounded retry.** A transient read failure after sending is retried inside the deadline; past it, the outcome is
   unknown.
7. **Settled snapshot.** fetch returns a conversation only when two reads agree and the reply is finished; otherwise
   nothing.
8. **Issued ids only.** fetch, read and show accept only an id a send issued, by a durable record, not by stdout alone.

**herdr-ops**

1. **Isolation.** One worker's brief, answers, report, tab and state never reach another worker or another ledger.
2. **No duplicate dispatch.** One dispatch (worker, task, dispatch id) is delivered at most once, across interruption
   and resume.
3. **No rerun of a finished worker.** Finished is a persisted terminal state.
4. **Owner answers survive.** An answer is persisted before it is acknowledged, and survives resume.
5. **Counted retry.** The unit counted, and its count across resume, are stated; one retry, then the owner.
6. **Own tabs only.** cleanup closes a tab only when its identity matches its ledger; when unsure, it does not close.
7. **Completion is a valid report.** Complete means a report for this run's id, well formed and final. A file that
   exists, is stale or is half written is not completion.
8. **Fixed rules in briefs.** Every composed brief carries the scope rule (d-ah-20261014-122731) and the forbidden
   commands. This guards the brief only; enforcing the commands is the hooks' guarantee, checked by their own tests.

## 5. Minimal guards before the delete

Before the delete commit, a guard (regression or contract, §3 R-b) runs in acceptance for each of these:

- **herdr-ops**, as a state-transition or fault-injection check, may be one file:
  - interruption just after delivery, then resume: no duplicate dispatch (4.2);
  - interruption just after an owner answer is saved, then resume: the answer remains (4.4);
  - cleanup does not close another worker's tab (4.6);
  - a stale or half-written report is not completion (4.7).

  `smoke_live.py` stays beside them as the real-process boundary check, not alone.
- **chatgpt-app**: the real-app e2e shrinks from 11 cases to 2 (owner, 2026-10-14: 「2」). The 11 cases are one
  boundary, stored prompt equals prompt sent, crossed with content shapes and with argv or file input; about 17
  minutes (n=2 runs), mostly the 60 s pause between cases. The two kept:
  1. one small prompt holding every shape at once (headings, a link, inline and fenced backquotes, lists, a table,
     Japanese, inner blank lines) with leading and trailing whitespace, BOM and U+3000 around it. It catches both
     defects of 2026-10-13 (link and backquote escaping, trailing whitespace) as a regression guard;
  2. one prompt of 5000 characters or more, which the app takes as an attachment, a separate path inside the app.

  argv against file input differs only in loading, before the app, and is checked without the app. Two cases with
  one pause take about 2 to 3 minutes, inside the 600 s limit (d-ah-20261007-022108), so the e2e runs in landing
  acceptance and no deep e2e entry is needed. Checks for isolation (4.1) and unknown-not-mismatch (4.3) join them.

**One inventory, once.** Before the delete, the old tests are sorted coarsely by the guarantee, real defect or boundary
they hold, and matched against §4. An important uncovered item gets a guard, or the owner retires it. This rescues no
old test; it records what the delete gives up.

**Collected, not just green.** Acceptance checks that each listed guard was collected and ran and passed: not skipped,
xfailed or deselected. An `EVIDENCE.jsonl` line alone never makes a guard green. The switched acceptance is checked
from outside the reset lane, not only by that lane's own run.

## 6. Order

1. **Recording.** Land explore-shape-1 (row t-ah-20261014-121649): `_dev/explore/`, `EVIDENCE.jsonl`,
   `check_test_evidence.py`.
2. **Approval.** The owner approves the §4 lists.
3. **Inventory** of known real defects and of what the old tests hold (§5).
4. **Minimal guards** (§5), admitted with their evidence.
5. **Delete and switch** acceptance, in one commit with step 4's guards active.
6. **Continue.** One lane per skill keeps exploring and admitting guards, with the refactor step (R-d). Then
   herdr-scope-1 and chatgpt-cont-1 resume on the new acceptance.

Lanes on other paths go on as they are: explore-shape-1 and todo-done-fix-1.

## 7. Recording mechanism (summary)

`EVIDENCE.jsonl` in each test directory holds one line per kept test: its ground (regression or contract, with its
name), RED where required, GREEN, and status (VERIFIED or UNVERIFIED). A test added without a line is refused.
Exploration lives in `_dev/explore/` and cannot be committed. Both are built by row t-ah-20261014-121649.

## 8. Not done

- Deleting tests in other skills or in the repository `tests/`.
- Keeping deleted tests "just in case". A needed guarantee gets a designed guard.
- A test count target or cap.
- Judging the reset by test count. It is judged by detection (known defects and guarantee breaches caught), run cost,
  and upkeep (tests and review rounds touched when one guarantee changes).

## 9. Open points

- **R1** Settled: chatgpt-app keeps two real-app e2e cases in landing acceptance (§5); no deep e2e entry.
- **R2** Settled: the §5 minimal guards, owner 「OK」 2026-10-14.
- **R3** Settled: the §4 guarantee lists, owner 「OK」 2026-10-14.
- **R4** Settled: the finding classes go into the herdr-ops reset row (t-ah-20261014-133417).
- **R5** The farm reruns the same suite five times per lane (open, receipts, check, landing, done). Result reuse when
  the code, tests, dependencies and settings are the same, never for real-app or outside-state tests, is filed as its
  own row, apart from this spec.

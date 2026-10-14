# Test consolidation: tests written to prove a fix, tests kept to guard main

Status: superseded 2026-10-14 by _dev/plan/evidence-driven-verification-design.md (d-ah-20261014-120258); frozen. Proposals and unresolved
choices are **O<n>** in §9.

## 1. Problem

The herdr-ops and grill-run suites have grown until they no longer fit their own acceptance deadline. Row
t-ah-20261013-124717 has one acceptance command running both suites. It took about 450 s + 350 s on 2026-10-13, at
load 6–12, against a 600 s deadline (d-ah-20261007-022108). Two done-runs of it timed out, so the row cannot be marked
done on any load.

Measured 2026-10-10 (one herdr-ops run, `--durations`), the three slowest tests took 201 s, 162 s and 140 s, about
500 s together. The slowest, `test_living_unfinished_worker_replays_from_each_retry_stage`, runs 2 roles x 3 stages
x 3 pane states. That is 18 full rounds of real round.py subprocesses against a fake herdr subprocess, with real
poll sleeps (1.0 s launch, 0.5 s report, 0.25 s idle).

Almost every one of these tests was written by an LLM fixer answering an LLM review finding. The fixer proves its
fix with a test, then widens the test to the whole cross product, so the next review cannot ask "and stage Y?". The
owner:「対応？あ、こういうケースは盛れてるとかってこと？」. Nobody has checked which combinations reach different code,
or which tests guard a defect that occurred.

## 2. Principle

A test does two different jobs:

- **proof**: this round's fix works. Written during the rounds, as concrete as the finding.
- **guard**: main stays free of the defects this lane found. Kept on main and paid for by every later run.

The rounds keep producing proof freely; nothing in the fixer's or reviewer's brief changes. Before landing, one step
turns the lane's proof into the smallest guard that still catches every defect the lane fixed. Only that guard
lands.

Consolidation is not deletion by judgement. A test leaves only when commands show nothing is lost (§5). "Fewer,
clearer tests" is the aim; one opaque test that packs every scenario together is not (§6).

## 3. Lifecycle of a lane

| phase | who | tests |
| --- | --- | --- |
| round 1 | writer | adds proof tests for the task |
| rounds 2..n | fixing reviewer | adds proof tests per finding; each round is its own commit on the lane |
| consolidation | consolidator (§4) | rewrites the lane's new and changed tests, plus related existing ones, into the guard |
| gate | `test_gate.py` (§5) | decides whether the guard keeps every fix caught |
| landing | owner, `integrate.sh` | the gate is a contract acceptance entry, so landing reruns it on the merge |

## 4. The consolidation step

- **When.** After the last round's reviewer ok and before the receipts. It is skipped when the lane is small (§7). The gate still runs either way.
- **Who.** A fresh codex writer in the lane worktree, round-numbered like the others, writing one commit.
- **Input.** The row and the decision. The lane's fix commits: base..head, and for each, the finding it answered (from the round records). The tests the lane added or changed. The existing tests that import or run the lane's changed production modules.
- **May change.** Test files and test helpers inside the contract's owned paths. It may not change production code. The gate's G0 rejects any production diff between the pre-consolidation head and the consolidated head.
- **How.**
  - Group tests by the invariant they check. Example: "a resumed round never resends a prompt the worker already received."
  - Within a group, keep one case per distinct code path. Merge the rest into a table-driven test, or into a direct test of the deciding function.
  - Keep at least one end-to-end case per group.
  - Make poll and backoff intervals injectable, so tests run with near-zero sleep where waiting is not the thing under test.
  - Pin every original failing input explicitly in a case (parametrize row or named example), so the regression stays visible by name.
- **Output.** A consolidation table in the report: each removed or merged test, the test that now covers it, and the invariant. Plus the gate's result.

## 5. The gate: `harness/farm/test_gate.py`

One command decides. It exits 0 only when all of G0–G4 hold. Each check prints what failed.

- **G0 production unchanged.** The consolidation commit changes no file outside test paths.
- **G1 every fix is still caught.**
  - For each fix commit C on the lane that touches production code: in a scratch worktree at the consolidated head, reverse-apply only C's production hunks. Leave the tests at the consolidated head.
  - Run the acceptance. It must fail.
  - A commit whose production hunks do not reverse-apply cleanly is reported as `unrevertable`. It then needs a named regression case that the session confirms by reading (**O3**).
  - A fix with no failing acceptance after reversal means the guard lost the defect, so the gate fails.
- **G2 no code path lost.**
  - Branch arcs of the lane's changed production files, executed by the acceptance, recorded before consolidation and after.
  - After must include every arc before covered.
  - Recorded with stdlib `sys.monitoring` (Python 3.14 has branch events), so no dependency is added (**O2**).
- **G3 within budget.**
  - The acceptance's CPU time (user + sys of its process group) must be within the suite's budget (**O4**).
  - CPU time, not wall time, so machine load does not decide the result.
- **G4 green.** The acceptance passes on the consolidated head.

The gate runs as a `[[acceptance]]` entry in the lane contract. Its receipt is written like any other, and `integrate.sh`
reruns it on the merge. No change to integrate is needed.

## 6. What consolidation must not do

- Fold distinct code paths into one case because they share an invariant. G2 catches this.
- Move logic into shared test helpers until a failing test no longer says what failed. Each kept test names its invariant and its case.
- Remove a test that guards a defect from an earlier lane on the evidence of this lane alone. Existing tests may be merged only when G2 holds for their production files too, and their named failing inputs stay pinned.
- Loosen an assertion.

## 7. When to skip

The consolidation step is skipped when both of these hold (**O5**):

- the lane adds fewer than 10 test functions, counting parametrized cases;
- the lane raises the acceptance's CPU time by less than 10 percent over base.

G1 and G4 still run on a skipped lane, so every landing proves its fixes are caught.

## 8. One-time consolidation of herdr-ops and grill-run

The existing suites predate this rule. Each gets one row, run as a lane like any other, with these differences:

- G1 has no lane fix commits to reverse. It uses fix commits found in history that touch the suite's production files and still reverse-apply at head. It reports how many it could use (**O3**).
- G2 compares against the current suite: no arc covered today may be lost.
- Target: the suite runs inside its budget at load 10. The first step is injectable poll intervals.
- Row t-ah-20261013-124717 stays open until this lands, then its done-run is retried.

## 9. Open points

- **O1** Does the consolidator run as its own round, or as the last fixing reviewer's second job? Own round proposed: a different brief, and its commit is easy to gate.
- **O2** Use stdlib `sys.monitoring`, or add coverage.py (not installed today)? Stdlib proposed; check branch-arc fidelity on 3.14 first.
- **O3** How should `unrevertable` fixes and the historical fixes in §8 be handled? Proposed: a named case plus the session's read. Report the share; nothing is silently skipped.
- **O4** Budget values per suite, and whether CPU time replaces the 600 s wall-clock acceptance deadline for test commands (d-ah-20261007-022108). That is a separate decision, related to the owner's rule that timeouts detect and do not judge.
- **O5** The skip thresholds (10 tests, 10 percent) are first guesses.
- **O6** Where it lives. The step belongs to herdr-ops' lane recipe and to grill-run's controller before READY_TO_LAND. The gate script is shared under harness/farm.
- **O7** How heavy should the real-app chatgpt-app e2e suite be inside G1? Each run is real conversations. Proposed: G1 uses the default (stand-in) suite only, and the e2e suite stays a separate acceptance.

## 10. Rejected

- **Cap the number of tests per lane.** It counts tests, not what they guard.
- **Tell the fixer to write minimal tests from the start.** It asks for the design before the defect is understood, and the fixer is paid to make review pass.
- **Delete slow tests by reading them.** No command shows what is lost.
- **Raise the acceptance deadline.** The cost stays and grows with every lane.
- **Property-based testing everywhere (Hypothesis, not installed).** It may suit pure decision functions later. It is not a replacement for G1.

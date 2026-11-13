# Evidence-driven verification: exploration is disposable, guarantees stay explicit

Status: design v0.1, 2026-10-14, for herdr-ops and grill-run lanes (Python 3.14). It replaces the test consolidation
draft (`_dev/archive/test-consolidation-design.md`). Built from the owner's draft of 2026-10-14, the ChatGPT review
of the consolidation draft the same day, and the owner's placement choice (§5). Decision: d-ah-20261014-120258.

## 1. Purpose

Today an LLM fixer adds tests on every review round and tries to cover every exception and state combination. Test
count and run time grow, and what each test guarantees is unclear. Lane t-ah-20261013-124717 cannot be marked done:
its two suites take about 800 s against a 600 s acceptance deadline (n=2 timed-out runs, 2026-10-13).

This spec does not fix that by tidying tests after the fact. **It separates, from the start, the tests run to verify a
change from the tests kept on main.** Goals:

1. Do not limit how deep an LLM explores. Budget its compute and time instead.
2. Keep on main only the tests needed to hold an explicit guarantee.
3. Make every acceptance cheaper while keeping the ability to catch regressions.

Maximising test count, coverage or mutation score is not a goal.

## 2. Principles

- **P1 Exploration is disposable.** Tests written while exploring are thrown away by default. Exploration code,
  generated inputs and mutants have no claim on main. What is recorded: the defects found, minimal counterexamples,
  how to reproduce them, and the verification results.
- **P2 Guarantees are explicit.** A test kept on main says what it guarantees. Its ground is one of:
  - **contract**: a specification, invariant or important boundary behaviour a human approved;
  - **regression**: a defect that really existed, with evidence that the test detects its return.

  An LLM's judgement that a test "looks useful" is not a ground.
- **P3 The oracle precedes the test.** Correct behaviour is not inferred from what a test happens to pass. An LLM may
  propose a specification or invariant; adopting a new normative one needs the owner. Under an already approved
  specification, individual exploration cases need no owner approval.
- **P4 More exploration does not mean more kept tests.** Ten thousand explored cases do not mean ten thousand kept
  cases. When a cheaper test gives the same guarantee, choose it, but never merge tests at the cost of detecting a
  different defect.

## 3. Kinds of test

| kind | use | kept |
| --- | --- | --- |
| exploration | find defects and counterexamples | thrown away |
| reproducer | reproduce a found defect and confirm its fix | its evidence is kept |
| guard | keep checking an important guarantee | on main |
| e2e | real processes and outside boundaries | the minimum on main |

A reproducer may also be the guard. Exploration code is never promoted to a guard automatically; admission (§4.4) is
always checked.

## 4. Lane lifecycle

### 4.1 Contract

Before implementing, name the behaviour to guarantee from the row or decision. If an existing contract suffices,
nothing more is needed. A new guarantee states the behaviour considered normal, the invariants that must hold, the
conditions out of scope, and the important outside boundaries. Listing every exception case is not required.

### 4.2 Exploration

Once a first implementation exists, explore before the fix-review rounds end, and again after fixes where useful.

| method | what it does |
| --- | --- |
| property-based | generates inputs looking for counterexamples to an approved property |
| metamorphic | checks a relation that must hold across a transformation of the input; the relation itself is grounded in the contract or independent evidence |
| model-based | explores state and operation orderings such as retry, resume, crash and recovery |
| mutation | changes production behaviour locally to measure whether existing and candidate tests detect it |

The methods may run in parallel within one exploration phase. A method that does not apply is skipped with a reason.
Overlapping implementations, such as property-based and model-based, may be shared; four separate suites are not
required.

Exploration runs in the lane's `_dev/explore/` (§5) or a sandbox:

- each explorer has its own budget, and concurrency is limited;
- production fixes are made in a fix round, never by the explorer;
- an exploration failure is not taken as a production defect by itself;
- budgets are set from measurement; there is no fixed test-count target.

Pytest is used as it is. Hypothesis (not installed today) is added only when an exploration needs it.

### 4.3 Triage

| class | meaning | handling |
| --- | --- | --- |
| real defect | a reproducible violation of the correct specification | fix |
| invalid oracle | the test's premise is wrong | discard |
| flaky / inconclusive | unstable reproduction, environment fault, undecided | investigate, or report as unverified |
| mutation kill | an artificial change was detected | evidence of detection power only |
| redundant | adds no guarantee or defect information | discard |

For a real defect, shrink the failing input where possible and confirm RED before the fix and GREEN after it. A
mutation kill alone is never evidence of a real defect.

### 4.4 Guard admission

A candidate for main must be one of these.

- **Regression guard.**
  - It answers a real, accepted defect. A finding judged false is never kept as a guard.
  - There is evidence that it failed on the code before the fix.
  - It passes after the fix.
  - It reruns, and its failure names its cause.
- **Contract guard.**
  - It checks an important property of an approved contract.
  - How the property is observed is stated.
  - It passes on correct production code.
  - It says why no other guard already covers that property well enough.

Either way, a cheaper test giving the same guarantee is preferred. A defect that only shows at a real subprocess or
real app boundary keeps a test at that boundary. E2e tests are kept per system boundary, not per invariant. The
boundaries are pure decision, state transition, subprocess integration and real application.

**Valid RED.** RED counts only when the guard fails on the expected assertion. Syntax errors, import failures,
collection errors, timeouts and environment faults are not detection.

The guard as admitted, which may be a merged or rewritten version of the reproducer, is re-verified against the
defect. The order of preference:

1. on code where the original defect is reproduced (production at the fix's parent, tests as admitted);
2. if that is impossible, on a local fault injection or mutation reproducing the same misbehaviour;
3. otherwise the guard is `UNVERIFIED`.

Reading the code never makes a guard verified, and an `UNVERIFIED` guard never passes automatically.

### 4.5 Landing

Landing does not rerun exploration. It checks five things:

1. Contract acceptance and admitted guards pass on the merged code.
2. Every confirmed defect of the lane has a guard. An exception needs a reason and the owner's approval.
3. Each regression guard's RED evidence belongs to the admitted version of that test.
4. No exploration code or mutant reached main.
5. The existing acceptance deadline holds.

Also:

- **Collection is recorded.** Acceptance records the test ids collected, the counts run, skipped, xfailed and
  deselected, so a guard silently deselected cannot pass as green.
- **Evidence survives a rewritten history.** Evidence names revisions and inputs in a manifest that does not depend
  on the lane's commit ids, so a squash or rebase does not orphan it.
- **Invalid or missing evidence makes the guard `UNVERIFIED`,** and the verification is redone.
- **Timeouts are not failures.** A timeout, collection error or environment fault never counts as an expected RED.

## 5. Where tests live (repository shape)

The owner's placement, 2026-10-14. It changes the global repository shape in `harness/global/CLAUDE.md`, checked by
`scripts/check_repo_shape.py`.

```text
<repo>/
├── _dev/
│   └── explore/          disposable exploration; ignored by git; never lands
└── tests/                guards only; may be empty
    └── EVIDENCE.jsonl    one line per guard: its ground (finding or contract), RED/GREEN evidence, node id
```

- **`_dev/explore/` is ignored by git.** `_dev` as a whole stays tracked. In agent-harness the ignore should not
  need the root `.gitignore` (another session holds uncommitted changes there), for example a `.gitignore` inside
  `_dev/explore/`.
- **Each test directory holds its own `EVIDENCE.jsonl`, in skills too** (`skills/*/scripts/tests/EVIDENCE.jsonl`).
- **A test added after the rule's base revision needs an `EVIDENCE.jsonl` line.** A test without one is refused.
- **Existing tests are grandfathered.** They stay without evidence lines until §8 handles them.

An evidence line, at minimum:

```json
{"guard": "skills/herdr-ops/scripts/tests/test_round.py::test_no_duplicate_prompt",
 "ground": "finding", "finding": "duplicate-prompt-after-resume", "contract": "prompt-delivery-idempotency",
 "counterexample": "report/alive/resume", "red": {"rev": "...", "assertion": "..."}, "green": {"rev": "..."},
 "status": "VERIFIED"}
```

v0 builds no tracking DSL and no database; the file, the node id and the ground are the trace.

## 6. Acceptance tiers and budgets

| tier | when it runs | what it holds |
| --- | --- | --- |
| fast acceptance | on main and at every landing | guards plus the integration and smoke tests needed |
| deep exploration | in a lane's exploration phase | large generated inputs, state exploration, mutation |
| real e2e | where only the outside system shows the guarantee | the needed cases in contract acceptance; costly free exploration runs separately |

The 600 s wall-clock acceptance deadline (d-ah-20261007-022108) stays as the safety stop and is not replaced by CPU
time. CPU time may be recorded beside it; it misses sleeps, polls and deadlocks, which are exactly what makes these
suites slow. A timeout is "verification incomplete", neither green nor a judgement that the change is wrong.

## 7. Making tests fast is production work first

Most of the slow tests' time is real poll sleeps inside real subprocesses. Replacing them with an injectable clock or
poll interval needs a seam in production code. That seam is its own refactor, in its own fix round with its own
tests, before any guard work relies on it. It is never slipped into a test-only change.

## 8. Existing tests

Existing tests are not bulk-deleted when this spec is adopted, and a lane never deletes tests another lane added
without the owner. For herdr-ops and grill-run, an independent pilot comes first. Its target is
`test_living_unfinished_worker_replays_from_each_retry_stage`, which runs 18 cases in 201 s (n=1 `--durations` run,
2026-10-10).

1. State what the 18 cases guarantee, and how many of them reach distinct state transitions or detect distinct
   defects.
2. Try exploring the same behaviour quickly with property-based or model-based tests.
3. Design guards answering the defects the original code actually had, or the approved contract.
4. Show each guard detects its known defect (§4.4), with a valid RED.
5. Identify the guarantees that only a real subprocess shows, and keep a representative integration test for them.
6. Compare detection and run time, old against new. Replacement happens only with the owner's approval.

Reversing every historical fix commit and matching every branch arc are not required. A guarantee no guard replaces
keeps its old test. Coverage, with coverage.py rather than a home-built tracer, may be reported as information about
lost execution paths, never as a pass condition.

## 9. v0 scope

- a way to run disposable exploration;
- a way to classify its results as defect candidates;
- explicit guard admission;
- a light check of RED/GREEN evidence and guard success;
- the link to the existing landing and acceptance.

v0 does not include a wholesale move to another test framework, a new coverage engine, or a general test
consolidation engine.

## 10. Done when

- Mass-generated exploration tests do not flow into main.
- A reproduced defect shows RED before its fix and GREEN after.
- Every guard's admission is explained by a contract or a finding.
- An unverified defect is never treated as proven.
- Guards and contract acceptance pass after merge.
- The 18-case pilot shows whether cost falls without losing a known guarantee. If it does not, nothing is
  generalised.

## 11. Rejected

- Keeping every test an LLM fixer adds.
- Tidying main's tests afterwards behind a complex gate. This was the consolidation draft. Reversing whole fix commits
  proves a commit was caught, not each defect: a commit fixing two bugs passes when one guard remains. Branch-arc
  inclusion proves paths ran, not what was asserted. Reversal per fix commit also multiplies acceptance runs, and a
  gate inside acceptance that reruns acceptance recurses.
- Running the full cross product of exception cases in every acceptance.
- Judging guard quality by coverage or mutation score numbers alone.
- Landing only when every fix commit reverses.
- A cap on the number of tests.
- Forcing all four exploration methods on every lane.
- Owner approval for every individual test case.

## 12. Open points

- **E1** The exact `EVIDENCE.jsonl` schema and the base revision from which the rule binds. Settled by the shape row.
- **E2** Where the landing check (§4.5) runs: in `integrate.sh` or as a contract acceptance entry. A gate that reruns
  acceptance must not itself sit inside that acceptance.
- **E3** Exploration budgets, set from the pilot's measurements.
- **E4** How grill-run's controller and herdr-ops' recipe brief the fixer to put exploration in `_dev/explore/`. This
  comes after the pilot.

Principle: exploration finds counterexamples; humans define guarantees; evidence decides what stays. Explore as much
as you like; add permanent guarantees only with a stated need and a ground.

# Exploration Digest: what exploration found reaches the owner, not the cases

Status: design v0.1, 2026-10-15. Decision: d-ah-20261015-174556. It extends `_dev/plan/evidence-driven-verification-design.md`
(d-ah-20261014-120258) and changes none of its rules. Built from the owner's question of 2026-10-15, the ChatGPT
reply the same day (conversation 6ad08338), and the owner's 「採る」. The RED-only admission gap the reply also
raised (its §6) is not adopted here; it changes d-ah-20261014-120258 and waits for the owner's own decision.

## 1. Purpose

Under the evidence-driven rule, exploration tests stay in `_dev/explore/` and never reach main. That keeps suites
small, but what the workers learned while exploring stays inside the worker: the owner sees only specifications and
the final guards. The owner's words: 「テストケースを考えることは私が判断というか知識量が増える良い機会だと思っている」.

This design carries what exploration found to the owner as a small reading at landing, without turning it into a
per-case approval queue and without growing the suites again.

## 2. Principles

- **D1 The owner judges behaviour, not cases.** The owner decides how the system should behave where exploration
  found that undecided; the owner never approves or rejects individual exploration cases.
- **D2 Exploration, review of findings and guard management stay separate.** Exploring values many tries; review
  values understanding why; guards value cheap detection of important regressions. Mixing them caused the 800 s
  suites.
- **D3 Exploration code stays disposable.** The digest records findings and their evidence, never the exploration
  code. `_dev/explore/` keeps its current rule.
- **D4 One record.** The digest is stored once, in the harness run record; a PR body or another file is never a
  second source of truth.

## 3. The digest

Each exploration result is classified into one of five kinds.

| kind | what the digest shows | owner's part |
|---|---|---|
| 1 defect against an approved specification | minimal reproduction, cause, fix, RED/GREEN | read; no approval |
| 2 undecided specification | the input where behaviour is undefined and the candidate behaviours | **decide the specification** |
| 3 invalid oracle (the worker's premise was wrong) | the premise and why it was wrong | read only |
| 4 explored, nothing found | what was varied and how far; what was not covered | read only |
| 5 an existing guard must change | the guard to remove or replace and the ground | **approve the replacement** |

- A defect under an approved specification is fixed, guarded and evidence-checked by the worker and reviewer, as today.
- "Not written in the specification" is kind 2, never kind 3. Discarding an undefined expectation as an invalid oracle
  hides the decision the owner should make.
- Adopting a specification and adding a guard are separate decisions: an adopted specification may need no new guard,
  and a defect under an existing specification needs no new specification.
- Details the owner can open are the evidence (minimal input, actual result, related specification, reproduction
  conditions such as a seed), never exploration code.

## 4. Where it sits

```text
worker (lane): implement -> explore -> fix and guard -> write the digest
reviewer:      verify implementation, guards, RED/GREEN, and the digest's classification
landing:       change summary + digest + guard count and run-time change + open owner questions
owner:         decide kind 2, approve kind 5, decide landing
```

- **Kind 2 is not held until landing.** When a finding needs a new specification that changes implementation or test
  expectations, it goes to the owner when found (`needs_decision`). Independent work may continue; the worker never
  decides the behaviour or adds a guard for it on its own.
- Across several landings, the same specification question is shown once, with the lanes it affects.

## 5. Keeping it small

- At most about three main findings per landing, chosen by severity, specification uncertainty and how much is new.
  Findings with one cause are shown once with a count ("80 failures, one cause"). More than three open kind-2 or
  kind-5 items are never hidden to fit: the affected landing waits and the decisions are split.
- A guard is kept per independent failure cause, not per failing case.
- The landing view shows the guard delta and the change in kept-suite run time (for example "+2 / -1 guards,
  421 s -> 424 s"). The 600 s deadline stays the stop; an operating target below it (the reply suggested about 480 s)
  is set from measured variation, not assumed.

## 6. Learning, separate from landing

Optionally, the worker marks one finding worth thinking about. It is shown first without the result, as a design
question ("what should happen when ...?"); after the owner has thought, the result, the constraint and the trade-offs
are revealed. Kind-3 findings with a notable wrong premise are good candidates, because they show why the system
keeps a state or refuses an action. This is never required for landing.

## 7. Not decided here

- The digest's exact record format and file location in the run record, and which script renders the landing view.
- How the reviewer checks the classification beyond reading it.
- The operating run-time target.
- Guards for an approved specification that the code already satisfies (no genuine RED is possible); the reply's
  mutation-based evidence proposal needs its own owner decision because it changes d-ah-20261014-120258.

# ripple-check pass (forward consistency)

Loaded by rika-chan's cleanup pass. After a logic change, check that everything depending on the changed premises follows, and simplify what the change made redundant.

## Principles

- R1. The primary source of intent is the conversation; the primary source of the change surface is the diff. Cross-check both. Never fix a premise from one side alone or from a guess.
- R2. Tool output is a candidate. The final call is your own grep plus reading the code. Never conclude from a single grep line.
- R3. Gate every fix on certainty. Fix only where the way to follow is uniquely determined. Anything whose meaning could change, or that splits on intent, is presented, not fixed: this is the one gate that prevents silently changing behavior.
- R4. "Zero inconsistencies found" is not "no inconsistencies exist". Duplicated logic in particular does not surface by following references.
- R5. Record every fix with file:line, the premise it followed, the rationale, and the evidence grounding it (git recency from `git log`, reference count from your own grep, or reference direction from reading), so all fixes stay reversible and auditable. A surfaced finding carries the same named evidence, never a bare assertion.

## Phase 0: Scope

The caller hands the change surface (rika-chan's cleanup: the derived git scope). Take that as the changed lines. The change surface comes from the observation center; every reference grep runs over the search radius (the owning repository), where the callers that break sit. Pull intent from the conversation (goal, decisions, what was declared out of scope, what was reverted). If intent is compressed or cold and cannot be traced, proceed on the handed change surface alone and say so. If neither a handed surface nor intent exists, ask for scope and stop.

## Phase 1: Extract changed premises (deltas)

List how the meaning of values changed, from the changed lines. Number them `D1, D2…` as `<what changed how> @ file:line (goal)`. Angles: return value (range / meaning / type / null / unit) / arguments (count, order, meaning, defaults) / side effects (write target, firing, order) / exceptions (condition, type, swallowing) / invariants / data shape (schema, enum, constants) / branch conditions (thresholds, boundaries).

Also check intent-vs-diff mismatch: in the diff but not the intent = unintended change (suspected accident); in the intent but not the diff = not applied (forgotten). Present both in Phase 4. If there is no delta (formatting-only, etc.), report and stop.

## Phase 2: Find dependents (per delta)

Following symbol references is not enough. For each delta, run the following and open every hit to read it:

- Call sites: does every call site handle the new signature and new return value correctly.
- Parallel / duplicated logic (the most easily missed): the same computation, constant, or decision written independently elsewhere. It does not reference the symbol, so search for the value, expression, or boundary itself and read the paired logic. Hunt for "fixed only one side".
- Tests: tests that pin the old behavior (false green / red), and new behavior left uncovered.
- Types / schemas / contracts / docs / comments / naming / persistence / migration / cache / config / constants / flags.
- Explaining doc (doc-code co-dependency): a reference/*.md, README, or design note whose subject is a changed mechanism (a script or code section). When the mechanism's lines moved in the change surface but its paired doc did not appear in the same surface, flag the pair. This operationalizes the standing rule that a mechanism update and the doc explaining it are one commit. Generate candidates with `sh drift_scan.sh [<range>]` (same dir): it lists changed mechanism files whose referencing docs did not change in the same scope. Each doc is ranked by reference count, so the many-reference explaining doc is distinguishable from a one-line index mention. Pairing is your judgment (which doc explains which mechanism), not a manifest, so it is a candidate: present it (R3); fix only where the doc verbatim states the old premise (Phase 3's certain case).

Collect as `<delta ID> → file:line / content`.

## Phase 2b: Redundancy the change left

Pick up what the change made unnecessary or duplicated. Scope to the changed lines and their neighborhood (whole-repo dead-code sweeping is delegated to the deadcode pass, deadcode.md).

- Old-path residue: old code or branches the new logic replaced and no longer reaches.
- Dead branches: conditions a delta made always-true/false, collapsed cases.
- No-longer-needed: arguments, variables, helpers, imports, flags that fell out of use.
- New duplication: where the change wrote logic identical to something existing (the flip side of Phase 2's duplication - here you delete one side and converge).
- Over-guarding: duplicate guards or checks made meaningless by a changed invariant.

Collect as `R<n> → file:line / what is redundant / proposal (delete, merge, simplify)`.

## Phase 3: Classify and fix

- Already following: consistent; nothing to do.
- Certain: the way to follow is unique (follow a signature, update a doc stating the old premise, align a paired duplicate to equivalence - a new-vs-old inconsistency). Fix it.
- Otherwise: present, do not fix (R3). When presenting a divergence (a paired inconsistency, or a doc-vs-code drift), attach an explicit direction hedge {stale_a | stale_b | uncertain}: resolve to a side only when an evidence oracle decides it, else uncertain.

## Phase 4: Verify and report

If tests / typecheck exist, run them after fixing. Report every fix per R5, plus the intent-vs-diff mismatches from Phase 1.

Report the pass's 未観測 count with its breakdown, zero included. What it counts here:
- Intent that could not be traced, so Phase 0 proceeded on the handed change surface alone. R4 already says a zero finding is not an absence; this is the countable part of it.
- A delta whose dependents could not be enumerated because the reference direction could not be read (dynamic or convention-based loading, a cross-repo consumer, a string-literal call site with no resolvable target).
- A doc-code pair from `drift_scan.sh` that could not be paired: the mechanism changed and a referencing doc did not, but which doc explains which mechanism stayed undecided.
A divergence carried with a `{stale_a | stale_b | uncertain}` hedge is surfaced, not unobserved. `uncertain` there means both sides were read and neither oracle decided; unobserved means the pass could not read one of them at all.
Under `rika.py` the candidates are not `drift_scan.sh` pairs. Two kinds arrive. An `anchor`: an interface token the scope took out of a code file (a definition, a flag, an environment-style name) or a definition whose signature line changed, still named as code by a doc the scope did not touch; `lines` shows where. A `contract`: a governing doc (`AGENTS.md`, `CLAUDE.md`) over a directory whose code changed, with the changed files; read its invariants against the change, because an invariant need not share a word with the code that breaks it. A doc that only names the changed file, and any hit in `_dev/`, a dated or changelog file, or under a history heading, is screened before the request is written; `screening` gives the counts and the run directory's candidate file lists them. A candidate you could not settle is its `unobserved` disposition, and the orchestrator counts it. The first two kinds above are not candidates; report them as `extra_unobserved`.

## 片側だけの照合は同一性を言えない
Checking that a copy matches an original by confirming every one of the original's files is present and identical cannot see a file that was added. A vendored tree can come back as a full blob match with zero modifications while bytecode written by a lint run during the same session sits inside it, because that comparison never asked the question. What noticed it was the leak scanner, which is not an identity check.

Unmodified is a property of the directory, not of the original, so count both directions: `upstream ⊆ local` and `local ⊆ upstream`. A number from one direction is not what the phrase byte-identical means.

Some tools dirty their subject merely by running: python bytecode, and the caches of pytest, ruff and mypy. Against a tree promised unmodified, put the suppression on the dispatch side (`PYTHONDONTWRITEBYTECODE=1` and its equivalents) and pin in a check that the suppression is still there. The blind sweep's snapshot guard loses a verdict to this same mechanism; here what breaks is the claim about a licence.

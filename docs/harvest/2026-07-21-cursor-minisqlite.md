# Transplant brief: cursor/minisqlite

- Target: https://github.com/cursor/minisqlite
- Ref: 4a5c1341fdde38beaf438e0241c9f45833c4b870 (2026-07-17)
- Medium: gh (source-available)
- Read: 11 deep lanes, opus, one surface each. 201,681 LOC, 14 crates, 5,650 tests.
- Status: proposal only. Nothing in the owner's env was edited.

## What this donor is

A from-scratch SQLite reimplementation in Rust, written largely by an agent swarm, published as the artifact behind Cursor's agent-swarm-economics post. For an agent-harness owner the domain (a SQL engine) is not the payload. The payload is that ~200k LOC were authored by cold-context parallel agents, and the repo's structure is visibly shaped by that fact: the file layout, the doctrine placement, and one architectural gate all exist to manage parallel agent authorship. That is the transplantable layer.

## Evidence-layer caveat, stated up front

Two of the four git evidence layers are structurally absent, which bounds every conclusion below.

- Commit history: 3 commits, all 2026-07-17, single author, squashed export. There are no scars. No claim here is grounded in a diff, only in current text plus observed runtime behavior.
- PRs: zero. Issues: one, from an outsider (#1).

Consequence: where a prohibition appears in this repo, I cannot tell whether it was written prophylactically or added after a failure. Two forbidden-suffix strings in the gate (`.canonical`, `.flat_survivor`) read as fossils of specific swarm incidents, but that is inference, not evidence.

This was a full pass: every surface the skeleton revealed got a lane. Nothing was dropped for budget.

## Section 1: Adopt

### A1. A self-authored gate must be closed by an implementation you did not write

Mechanism. Where an oracle and an implementation share an author, the oracle can be moved to fit the implementation. A spec transcribed by the same author is still self-graded at one remove: it verifies what the author understood, and it goes blind exactly where the spec under-determines behavior.

Evidence, and it is the strongest in this harvest because it is observed runtime behavior, not a reading:

- The repo never invokes real SQLite. Zero `Command::new` workspace-wide; `README.md:568` and `ondisk_format_write.rs:18` both state it plainly.
- The file-format lane ran real `sqlite3` 3.51.0 against the engine. Engine-writes/sqlite3-reads passes. sqlite3-writes/engine-reads passes. Engine mutating a real sqlite3 file fails `PRAGMA integrity_check`: free space corruption on two trees plus three leaked pages.
- Bisected to two independent defects: `DROP TABLE` leaks pages, and `INSERT`+`UPDATE`+`DELETE` in sequence corrupts free-space bookkeeping (each op alone is clean).
- All queried data stayed logically correct, which is precisely why 177 in-repo format tests and 5,650 total tests pass over it.

A one-line external check finds real defects in under a second that ~200k LOC of self-authored tests do not.

Proposed adoption. For every skill that emits or converts an artifact (xlsx-router, pdf-to-md, windows-share, transplant, work-report), the gate must include at least one check performed by a tool the owner did not author, not only a self round-trip. Concretely: xlsx-router's self-verify gate reopens its own output with a second reader; pdf-to-md's char-multiset gate compares against an independent text extractor; windows-share's preflight is already the right shape and should say which of its seven axes are externally checked and which are self-asserted.

Relation to the owner's convictions: this refines `DESIGN-OPINIONS.md:11` rather than restating it. The deterministic plain-text ground-truth oracle is necessary and is not sufficient when the oracle's content was transcribed by the same author as the subject.

### A2. A round-trip proves inverse, not correctness

Mechanism. `parse(render(x)) == x` holds for any consistently-wrong convention. A round-trip gate grades the pair as a unit and is blind to a shared error.

Evidence. `fileformat/src/header.rs:315-316` states it directly: the offset-pin test exists because "the round-trip tests only prove read == write⁻¹, which holds for ANY consistent offset choice." The companion discipline is at `ondisk_format_write.rs:9-16`: byte-pin F1/F2/F3 where the spec fully determines layout, assert structural invariants for F4/F5 where the spec leaves freelist order and split points to the implementation. That split is what stops a verifier over-fitting to one implementation's arbitrary choices, which is the failure mode of golden files.

Proposed adoption. Any gate of the form "convert and convert back" gets a companion assertion pinning one side to an external literal. And pin bytes only where the spec determines the answer; assert structure where it does not.

### A3. Architecture as a deterministic gate, with the doctrine in the failure message

Mechanism. Structural conventions become a script that walks the tree and fails the build. The failure text teaches the rule, so the gate needs no companion doc.

Evidence. `crates/minisqlite/tests/seams.rs`, 277 lines, five checks: each seam trait declared exactly once in its named crate (`:110`); exactly one `pub fn parse` workspace-wide (`:145`); no crate without a reverse dependency (`:179`); no non-empty `[features]` table anywhere (`:210`); no `.bak/.orig/.tmp/.rej/.canonical/.flat_survivor` files and no HTML-comment markers in `.rs` (`:241`, built via `concat!` at `:264` so the guard never flags itself). Its header draws the line: "This is an architectural invariant, not a correctness check" (`:3-6`). Failure messages: "The seam stays a single trait so the route cannot fork" (`:132`), "Wire it into the route or remove it - do not park a competing implementation" (`:203`).

Note the boundary this donor drew, which is a useful prior on its own: it enforces mechanically exactly where enforcement is a grep-and-count, and falls back to prose everywhere enforcement would need real static analysis. Any invariant expressible as "walk the tree and count" should be a gate, not a sentence.

Proposed adoption. Add `scripts/seams.py` to agent-harness, run in the same place leak-check runs, asserting: one SKILL.md per skill directory; no orphan skill (every `skills/*/SKILL.md` reachable from a `registry.toml` entry); no parked variants (`.bak/.orig/.canonical/.md.old` under `skills/`); one owner per named capability (leak scanning belongs to leak-check, history rewriting to history-rewrite), so a second skill cannot grow a competing implementation. Write the failure messages as doctrine, not as diffs.

The `no_orphan_crate` check maps onto a live condition in this repo: the working tree currently has `skills/git-init/`, `skills/grill-plan/`, and `skills/leak-check/SKILL.md` untracked, and `skills/rika-chan/reference/{git-init,leak-check}.md` deleted. That is exactly the migration state where an orphan or a parked duplicate survives unnoticed.

### A4. A completeness gate requires an enumerable registry

Mechanism. If the registry cannot be iterated, every guard must hardcode its own list, which silently converts a completeness check into a regression check. The gate then catches only the units its author remembered to type.

Evidence, including the donor asserting the opposite in its own docstring:

- `functions/src/registry.rs:51-52` holds two private HashMaps and exposes no `iter`/`keys`/`names`/`len`.
- `functions/src/scalar/misc.rs:650` hardcodes `&[&Random, &RandomBlob, &LastInsertRowid, &Changes, &TotalChanges]`, and the comment at `:646-649` claims "If a future non-pure builtin forgets the override, this fails." That claim is false: a new impure builtin is simply absent from the array. Identical shape and identical overstated claim at `math.rs:1205-1210`.

A guard's docstring is not evidence the guard works.

Proposed adoption. Any harness gate that checks a property of all skills must enumerate `skills/*/` on disk, never a list in the script. Then assert registry.toml and the directory listing are mutually exhaustive in both directions. This is the check that stops a cold-context agent adding skill number 99 that skips every gate.

### A5. Prove the gate can fail

Mechanism. A gate nobody has watched fail is not known to be a gate. A regression that turns an assertion into a no-op leaves every downstream check silently green, which is a false all-clear rather than a missed failure.

Evidence. `conformance_harness.rs:128-186` wraps every assertion helper in `catch_unwind` and asserts it panics on bad input, with that rationale stated. Verified by the lane: 7/7 pass.

Proposed adoption. Each deterministic gate in the harness gets a self-test that feeds it a known-bad input and asserts non-zero exit: leak-check against a planted fixture secret, the proposed seams script against a planted orphan skill, xlsx-router's self-verify against a deliberately truncated conversion. Run it in the same pass as the gate.

### A6. Three states, and never borrow the benign label for a failure

Mechanism. Measurement failure is its own state, distinct from a real result and from a real failure. The dangerous collapse direction is a genuine failure rendering as expected-absence.

Evidence, both the correct instance and two violations in the same 170-line file:

- Correct: `benches/workloads.rs:103-116` returns `Option`, and `None` prints the literal `unimplemented` in the cell, never `0.0ms`.
- Violation 1: `peak_rss_kib()` at `:59-67` reads `/proc/self/status`, `unwrap_or_default()`s to `""` on any non-Linux host, and returns `0`. Line 169 prints `process peak RSS: 0 KiB` as a measurement. On the owner's darwin box this instrument reports a real-looking zero for "this instrument does not exist here."
- Violation 2: `measure()` at `:104-115` maps every panic to `None`, which renders as `unimplemented`. The closure is full of `.unwrap()`/`.expect()`, so a genuine engine bug, an OOM, or a SQL regression all render identically to "not built yet."

Refinement worth taking: catching broadly to keep a sweep alive is correct. Labelling everything you caught with the most benign cause is not. A caught failure carries which failure it was, or the cell reads `error`.

Proposed adoption. Harness gate scripts exit three states, not two: pass / fail / unevaluated, with unevaluated never collapsed into either. Audit existing scripts for the `peak_rss_kib` shape, where a missing prerequisite returns a plausible value.

### A7. A gap-asserting test is not a passing test

Mechanism. A test that pins a current limitation as expected behavior is green in the same bucket as a test that confirms correct behavior. One number then fuses "spec confirmed" with "our gap confirmed," and the day the gap closes, the test fails and says the gap was right.

Evidence. 51 "not yet supported" assertions sit green among the 5,650. `conformance_foreign_keys.rs:310,361,382,407,469` assert "WITHOUT ROWID ... not supported" as the expected FK behavior; `conformance_correlated_join.rs:713-715` and `minisqlite-engine/tests/engine.rs:292` do the same. `cargo test` reports one number and says nothing about any of it.

Proposed adoption. This is `DESIGN-OPINIONS.md:36` applied at a location the owner has not applied it. Where a harness test pins a known gap, tag it and report it in its own bucket, so the summary line reads "N confirmed, M gaps pinned" rather than a single count.

### A8. Audit the polarity of every optional declaration

Mechanism. Cold-context authors omit fields. The default must absorb the omission safely. Ask, for each optional field: what happens when the author forgets it.

Evidence, both polarities in one file, both self-labeled:

- Fail-closed, correct: `expr/src/function.rs:101-103`, `is_row_count() -> false`, so "a newly-added aggregate is never mis-classified into that fast path until it explicitly opts in."
- Fail-open, knowingly wrong: `:41-47`, `deterministic() -> true`, labeled "SAFETY-CRITICAL CONVENTION (hand-maintained)", where a new non-pure builtin that forgets the override "silently reports deterministic and becomes a wrong answer once such a subquery is memoized."
- Fail-open, admitted: `:66-71`, `specialize_collation() -> None`, "It is NOT un-forgettable."

Proposed adoption. Sweep the harness's own optional declarations (skill frontmatter fields, registry.toml keys, hook config) and flip any whose omission defaults to the permissive answer. A skill that omits a destructive-operation flag should be treated as destructive.

### A9. Contention cells: duplication is an acceptable price for parallel write isolation, when the trade is written at the site

Mechanism. Size and split files so one feature equals one file equals one agent's edit cell. The shared hub is reduced to re-exports and declared off-limits. Where that forces a copied helper, the copy carries a comment naming its twin and the reason.

Evidence. Eight of thirteen crate roots state it, and the load-bearing word is contend: `sql/src/lib.rs:6` ("so features land in their own file and parallel edits don't contend on the crate root"), `catalog/src/lib.rs:11` ("Real code lands in the submodules so each is its own edit cell"), plus `types`, `functions`, `pager`, `plan`, `exec`, `btree`. When it costs duplication the donor says so: `compile/delete.rs:212-214` notes an identical helper in the sibling compiler and that "the two DML compilers are separate contention cells (own files), so the small duplication is intentional rather than a shared module both must edit."

This is a policy applied consistently with the reasoning left at the site, not accumulated slop. The donor paid roughly 830 duplicated lines for it knowingly.

Scope limit, from the counter-evidence: the policy leaked into test fixtures where no contention argument applies (about 784 lines of TestCatalog boilerplate across 21 files, and six divergent copies of the FnContext stub, one of which acknowledges "mirroring scalar/misc.rs" in a comment rather than fixing it). Contention cells apply to files two agents would concurrently edit. Fixtures get a shared module.

Proposed adoption. The owner's SKILL.md-as-hub with substance in `reference/` is already this shape. Make the justification explicit in the skill-authoring guidance so a future pass does not helpfully consolidate it, and add the scope limit to /orchestrate: a written rule for when NOT to factor out a shared file.

### A10. Doctrine at the edit site, with a named pointer to its enforcement

Mechanism. A rule that governs how a file is edited lives in that file, not in a sidecar the editor must be told to read. Where a mechanical guard exists, the prose names the guard by path, and the guard names its own standing.

Evidence. Zero instruction files: no AGENTS.md, no CLAUDE.md, no .cursorrules, no .github. One markdown file in the whole tree. Against that, 224 of 224 source files carry a `//!` block. The pointer runs both ways: `engine/src/lib.rs:8` says "enforced by `minisqlite/tests/seams.rs`", and `seams.rs:3` says "This is an architectural invariant, not a correctness check: correctness is checked elsewhere." Neither can be read as the whole story, and neither duplicates the other.

This is single-owner-with-a-pointer, which is the owner's doc-sync conviction (`DESIGN-OPINIONS.md:47`) realized in code.

### A11. The constraint-sentence template

Mechanism. A constraint sentence names its failure mode. Prose with no named failure mode is inventory and does not transplant.

Evidence. Measured across 224 module docs: 44 percent purely descriptive, 28 percent naming an explicit failure mode, 11 percent issuing a strict prohibition. The best specimen is `engine/src/deferred_fk.rs:17`, which follows a four-part shape: name the invariant, name the class of future change that would break it (a WAL/locking rework), name the resulting failure (a TOCTOU stale-snapshot race), and pre-authorize the audit.

Two supporting variants worth copying:

- State which direction of error is survivable. `exec/src/corr_key.rs:23`: "Over-distinguishing is safe here; under-distinguishing is a WRONG answer. So the rule is: when in doubt, keep them apart." An executor facing an ambiguous case needs the asymmetry, not just the rule.
- A no-op must justify its own safety at the site. `engine/src/dispatch.rs:207-241` makes VACUUM/REINDEX no-ops with a written argument for why the no-op is unobservable, and excludes `VACUUM INTO` because it writes a file. Anything with an observable effect is disqualified from being swept into "accepted no-op."

Proposed adoption. Use the four-part shape for anti-pattern sections in SKILL.md. It survives an agent that disagrees with the rule but not with the consequence.

### A12. Every cited source must resolve, or the citation is decoration

Mechanism. Citations that cannot be resolved from the artifact look like grounding and are unverifiable.

Evidence. 255 code sites across 43 distinct documents cite `spec/sqlite-doc/*.html`. That directory does not exist in the tree, is not gitignored, and no commit touches it. 149 conformance files carry the formula "TRANSCRIBED FROM THE SPEC, never from what the engine returns" (80 occurrences). The README discloses the spec is not vendored (`:589-590`), so this is disclosed rather than hidden, but the consequence stands: a mis-transcribed fixture is indistinguishable from a correct one, and no reader can check a single transcription without leaving the repo.

Proposed adoption. A gate that resolves every reference path in every SKILL.md and reference doc, failing on any that does not exist on disk. Cheap, deterministic, and it catches the decay class where a doc keeps citing a file that moved or never shipped. This is directly live for this repo, which is mid-migration with several reference docs deleted and relocated.

### A13. Two-level verification: assert the plan, not only the result

Mechanism. A behavioral test cannot distinguish "the optimization fired" from "the optimization silently did not fire," because both produce correct output. Assert the structure separately from the work product.

Evidence, with the donor's own rationale, `plan/tests/order_scan_real_catalog.rs:11-17`: the facade tests "can only observe RESULTS, which stay CORRECT whether the Sort is skipped OR kept. So a silent FAILED skip would leave every facade test passing while the whole point of the optimization was lost." The corollary is in the same file: unit tests assert plan shape against a hand-built stub catalog, and an integration test replays the identical assertions against the catalog real DDL produces, because the stub can drift from production.

Proposed adoption. This maps onto /orchestrate directly. Asserting a worker's output never catches "the task graph degenerated to serial" or "the reviewer step was skipped but the result happened to be fine." Assert the dispatched graph shape as its own check. And where a harness test runs against a fixture, run the same assertions once against the real thing.

### A14. Closed dispatch, with unimplemented arms present and loud

Mechanism. The dispatch set is a match over a closed enum, so a missing case is a compile error. Unsupported cases are named arms returning loud errors, never absent arms and never silent no-ops.

Evidence. `exec/src/runner.rs:79-147`, exhaustive over all 25 PlanNode variants with no wildcard; `:6-9` states the rule. `EXPLAIN` errors rather than returning empty (`dispatch.rs:264-266`) and the refusal is itself pinned by a test (`engine/tests/engine.rs:288-291`).

Honest limit: the property lapses twice. `runner.rs:177-183` and `:59` both take `_ =>` on the write path, so DML exhaustiveness is preserved only accidentally, via the read-path match failing to compile first. Even a disciplined codebase kept the closed property in one place and let it go in two.

## Section 2: Deliberately not adopted

Not a footnote. This is where the transplant boundary is drawn.

1. The entire SQL domain layer. B-tree, pager, WAL codec, planner optimizations, 98 SQL builtins, ~115k LOC. Domain content, no harness analogue.
2. The error model. Structured resolution logic (`bind/scope.rs:677-706` carefully distinguishes a miss from an ambiguity) collapses into `Error::Sql(String)` at the boundary, and the AST carries no source position, so the binder could not report one if it wanted to. The lesson is inverted and kept: where a harness gate computes a structured verdict, do not let the handoff to the LLM flatten it to a message string. Do not copy the model.
3. Withholding derives as a general policy. The `Value` mechanism is real and the transitive propagation is elegant: one withheld derive at the vocabulary root quarantines every type that embeds it, covering types nobody thought about. But it is three instances, not a system (`#[must_use]` 0, `#[non_exhaustive]` 0, sealed traits 0, no lints table, against ~150 derive sites that do include PartialEq), and the cost is real: enforcing facade isolation guarantees helper duplication, and two textually divergent `value_eq` copies now exist (`tests/conformance/mod.rs:100` uses total_cmp, `pager/tests/common/mod.rs:264` uses to_bits) with nothing diffing them. Adopt the idea for one specific type if a harness type warrants it. Do not adopt it as a posture.
4. The bench harness framing. No thresholds, no baseline, no machine-readable output, nothing runs it. It cannot detect regression at all. Its state-labelling discipline is taken in A6; the harness itself is not.
5. "Durability harness" as a name. `benches/workloads.rs:121-141` is one clean-reopen roundtrip returning a boolean. The word oversells what the code does, and the real crash work lives elsewhere.
6. The in-memory lock. `walshared.rs:68` is a plain bool in a process-global registry. Crash-holding-a-lock is untested by construction rather than safe by design. Keep the inverse: a harness lock relied on across sessions must be file-mediated with a verified stale-detection path.
7. Poisoned-state recovery by ignoring the poison. `walshared.rs:147`, `unwrap_or_else(PoisonError::into_inner)`, justified in a comment that the next operation re-establishes invariants, with nothing verifying that. This is the anti-pattern in `DESIGN-OPINIONS.md:35`.
8. Existence-only error assertions. 175 of 301 error-assertion sites assert only that something failed, never what; all error-text checks are substring, never exact. The same authors solved this problem for values by deleting PartialEq and did not apply the technique to errors. This is the surface's weakest point.
9. Ordering enforced by statement sequence. The whole atomic-commit protocol rests on the order of statements in `diskstore.rs:281-371` plus a numbered comment block. Nothing structurally prevents a future edit moving the db write above `journal.sync()`. Keep the inverse: make a barrier a value the next stage must consume, so order is a data dependency rather than a convention.
10. Prose-only high-consequence invariants. The single highest-consequence invariant in the repo (`deferred_fk.rs:17`, the continuous write lock) is held by nothing but a comment, and the repo knows it, asking for a re-audit rather than pointing at a guard. Same for "do not buffer an intermediate" (`executor.rs:12`) and "do not add a snapshot-the-whole-database entry point" (`pager/src/lib.rs:13`).
11. No CI, no pinned toolchain, no Cargo.lock, no lint config. Cargo.lock exists on disk but is gitignored, so a fresh clone has no pinned build. Nothing to adopt; noted because the repo's most-advertised property (one external dependency) is the one thing nothing checks, and that guard would be the same manifest-scanning loop the features check already runs.
12. `#![forbid(unsafe_code)]` absence. "No unsafe in library code" is true and unenforced.
13. Fault injection. There is nothing to take, because there is nothing there: no VFS trait, no mock file, no failpoint, six modules holding concrete `std::fs::File`. The absence is the finding, and the donor names it itself (`journal/src/writer.rs:186-188`).

## Section 3: Verification

How the owner confirms each adopted invariant actually holds after adoption.

- A1: plant a deliberately malformed artifact that the self round-trip accepts, and confirm the external checker rejects it. If the external checker agrees with the self-check on every input you can construct, it is not adding a signal.
- A2: change one convention on both sides of a round-trip (an offset, a delimiter, a field order) and confirm the round-trip still passes while the external-literal pin fails. That is the proof the companion assertion is load-bearing.
- A3: run the seams script against a planted orphan skill, a planted `.bak`, and a duplicated capability owner. Three non-zero exits, three doctrine-carrying messages.
- A4: add a skill directory with no registry entry and confirm the gate fails. Then remove a registry entry whose directory exists and confirm it fails in the other direction. Exhaustiveness must be checked both ways.
- A5: this is itself the verification mechanism. The check is that each gate has a self-test, and that the self-test fails when the gate is stubbed to return success.
- A6: run every gate script on a machine missing one prerequisite and confirm it reports unevaluated rather than a plausible value or a pass. The `peak_rss_kib` shape is the specific thing to grep for: a missing input silently yielding a valid-looking default.
- A7: confirm the summary line separates confirmed from gaps-pinned, and that closing a gap turns its test red in a way that reads as "gap closed, update the pin" rather than "regression."
- A8: for each optional field, omit it in a test fixture and confirm the resulting behavior is the conservative one.
- A9: no mechanical check. Verified by review at the next multi-agent edit: did two workers contend on one file.
- A12: move a reference doc without updating its citer and confirm the gate fails. This repo's current working tree is a live test case.
- A13: stub the orchestrate dispatcher to run serially and confirm the graph-shape assertion fails while the output assertions still pass.

## Confidence

Mid-to-high on the mechanisms. High on the runtime finding in A1, which is observed behavior with a bisected repro rather than a reading. Lower on any claim about why a given rule exists, because the squashed history makes intent unrecoverable.

## One thing the owner may want to do outside this brief

The A1 probe found two real defects in the donor (`DROP TABLE` page leak; INSERT+UPDATE+DELETE free-space corruption on a real-sqlite3-authored file, each op clean alone). That is a genuine, reproducible bug report against a public repo with an open conformance discussion already running. Reporting it is the owner's call, not the harvest's.

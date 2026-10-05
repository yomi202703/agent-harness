# deadcode pass (reachability)

Loaded by rika-chan for the reachability pass: either a repo-wide scan, or the candidate orphans handed in for the reachability mop-up; reference resolution is always repo-wide. Detect dead code, verify it, delete it, confirm with tests: end to end. Never escalate "needs review" items.

節: Rules / Phase 0 stack detection / Phase 1 baseline / Phase 2 per-finding verification / Phase 2.5 runtime-evidence gate / Phase 3 batch delete と bisect / flag-retirement mode / Phase 4 final commit。

## Rules

R1. Passing tests is the minimum gate for deletion: necessary, not sufficient. R2. Make a safety commit before any deletion. R3. Tool output is a candidate list. Final judgment is by your own grep + code reading. R4. "Zero dead reports" does not mean "no dead code exists". R5. Test-green ≠ safe. Dead code can revive through feature flags, config, serialization, or reflection, none of which a passing suite exercises. `safety: 3` candidates (functions / methods / classes) are not deleted on the test gate alone: they pass through the Phase 2.5 runtime-evidence gate first; where runtime evidence is unobtainable they are deferred, not deleted. R6. Dynamic-dispatch indicators in a file - `getattr` / `setattr`, `importlib` / `__import__`, `__getattr__` / `__getattribute__`, `eval` / `exec`, or other reflection - make every finding in that file low-confidence. Low-confidence findings are excluded from auto-delete and routed to Phase 2.5. The downgrade is because this pass deletes: a pass that only reports keeps such a flag advisory and leaves the ranking alone, since a silent de-prioritization buries what was never observed. An indicator is not evidence the finding is wrong, so a downgraded candidate stays in the report at its own tier rather than dropping out of it.

## Phase 0: Stack detection & route

| manifest | language | framework file |
|----------|----------|----------------|
| `package.json` | JS/TS | `deadcode-js-ts.md` |
| `pyproject.toml` / `requirements.txt` | Python | `deadcode-python.md` |

Multi-language repo: ask via AskUserQuestion to pick one.

Load `LENSES`, `TEST_CMD`, `FRAMEWORK_HOOKS`, `ENTRYPOINTS` from the framework file.

## Phase 1: Baseline & safety commit

1. Run `TEST_CMD`
   - exit 0 → continue
   - no tests configured → AskUserQuestion: "No tests found. Proceed conservatively with grep + typecheck only?". yes → replace R1 with "grep + typecheck green" (`status: no_tests_conservative`)
   - exit ≠ 0 → exit with `status: tests_red_before_start`
2. Capture the typecheck baseline: run the typechecker and record the pre-existing error set. The deletion gate (Phase 3a) is "no new errors versus this baseline", not "absolute green": a repo that already has unrelated typecheck errors must not make every deletion look unsafe.
3. `git add -A && git commit -m "wip: pre-deadcode-scan snapshot" --allow-empty`
4. Run all `LENSES` in parallel, union the outputs, dedup by `(file, line, name)`. Each lens has `name` and `safety` (1 = safest, 3 = riskiest). Carry `lens` and `safety` on every finding.
   - A lens that is `command not found` → AskUserQuestion to run `bash reference/deadcode-setup.sh --<lang>`. no → `status: aborted_no_tool`.
   - A lens that times out, crashes, or returns malformed/non-JSON output → record `{lens, status: "error", detail}`, drop only that lens's findings, and continue with the others. Never treat a crashed lens as "zero findings = clean".

Output schema: `[{file, line, name, kind, lens, safety}]`.

## Phase 2: Per-finding verification

For each finding, decide silently (do not surface to user):

1. Read the definition site (±20 lines)
2. `rg -n '\b<name>\b'` repo-wide
3. Filter grep output: drop the definition line; drop comment lines; keep string-literal hits. ≥1 line remaining → keep alive, skip. When every remaining hit sits in a test file, still keep alive but record the finding as test-only-referenced in the report: it is a weaker evidence class than production use, not silently equal to "used"
4. Match against `FRAMEWORK_HOOKS` → skip
5. `rg -n "['\"]<name>['\"]"` for dispatcher patterns. ≥1 hit → skip
6. None matched → add to candidate list
7. Tag confidence (R6): if the finding's file contains any dynamic-dispatch indicator listed in R6, mark the candidate `low_confidence`. low_confidence candidates and every `safety: 3` candidate go to Phase 2.5 instead of straight to deletion; `safety: 1–2` non-low-confidence candidates form the deletion list directly.

Name the resulting tier on every candidate so the report is auditable; a tier routes the candidate, it never deletes (R3 and the safety commit stand between any tier and a deletion):
- high = safety 1–2, not low_confidence, zero live grep hits → deletion list.
- medium = safety 3 or low_confidence → the Phase 2.5 runtime-evidence gate, or `deferred_needs_runtime_evidence`.
- low = framework-hook matches, dynamic-dispatch-tainted, or plausibly reachable across a language/API boundary → never deleted; carried in the report's limitations/deferred section and re-surfaced on each run.
- test-only-referenced (from step 3) is annotated alongside whichever tier applies.

## Phase 2.5: Runtime-evidence gate (safety:3 and low_confidence)

`safety: 1–2` candidates skip this gate by design: unused imports / variables, compiler-proven unreachable branches, and orphan files are statically decidable, so a passing typecheck is sufficient proof for them. `safety: 3` (functions / methods / classes) and any `low_confidence` candidate are not statically decidable - liveness for dynamic code is undecidable in general - so they need evidence they are actually unexecuted before deletion.

1. Instrument each candidate's definition site with a lightweight execution marker: a single log line (or counter increment) emitted on entry, tagged with the candidate's `file:name`.
2. Run `TEST_CMD` plus any other exercising workload the repo provides (a `make`/script target that runs the app, a seed/CLI invocation). "Exercising workload" means something that drives production code paths, not just imports modules.
3. A candidate whose marker fired → it is live → drop it (record in `kept_by_runtime_evidence`).
4. A candidate with zero marker hits → it graduates to the deletion list.
5. "No runtime observation feasible" = there is no test or workload that drives the candidate's module at all (importing the module does not count). In that case do NOT delete these candidates: move them to `deferred_needs_runtime_evidence`. `safety: 1–2` deletions still proceed regardless.

Remove the instrumentation before Phase 3 (it is not part of the deletion).

## Phase 3: Batch delete + bisect

### 3a: Stack N commits (sorted safest first)

Sort `deletion_list` by `safety` ascending (1 → 3). This puts unreachable-code and unused-import deletions first; aggressive function/class removals last. If bisect later finds a bad commit, the earlier (safer) ones are more likely to stay.

```
for c in sorted(deletion_list, by safety):
    delete(c)             # imports/vars via Edit, functions/methods/classes via ast-grep
    typecheck             # pyright / tsc
    no new errors vs Phase 1 baseline → git commit -m "deadcode: try remove <file>:<name> [lens=<lens>]"
    new error(s) introduced → git reset --hard HEAD, record in rejected_by_typecheck
```

### 3b: Single test pass + bisect

```
TEST_CMD
```

green → accept all, go to Phase 4. red → `git bisect start HEAD <safety_commit> && git bisect run TEST_CMD` to find bad commit → `git revert --no-edit <bad>` → rerun TEST_CMD → repeat until green. Record in `rejected_by_test`.

### 3c: AST delete (functions/methods/classes)

```
ast-grep run --pattern '<pattern>' --rewrite '' --lang <lang> <file>
```

## Flag-retirement mode (declaration-seeded)

Runs only on an owner declaration "flag F is permanently true/false"; never infer a flag's fixed value. The declaration replaces the Phase 2.5 runtime-evidence gate as the liveness anchor; every other gate stays.

1. Safety commit (Phase 1 unchanged).
2. `rg` F repo-wide. Sites that read F through `getattr` / env / `importlib` / config indirection are R6 low-confidence: defer them, do not rewrite.
3. At each direct site, substitute the declared constant and simplify: `if F: A else: B` collapses to the live arm; delete the dead arm, then delete definitions the collapse left unreferenced.
4. Typecheck (no new errors vs the Phase 1 baseline), single test pass + bisect (Phase 3b), commit as `deadcode: retire flag <F>`.

One flag per run; interacting flags need separate declarations. Branch simplification is a rewrite, not a delete, so include the diff in the report for ratification.

## Phase 4: Final commit & report

If ≥1 deletion:

```
git add -A && git commit -m "deadcode: remove N unused <kind>"
```

Report:

```
status: completed | aborted_no_tool | tests_red_before_start | no_tests_conservative | no_runtime_evidence
safety_commit: <SHA>
deletion_commit: <SHA> or null
removed: [{file, name, kind}]
rejected_by_test: [{file, name, kind}]
rejected_by_typecheck: [{file, name, kind}]
kept_by_runtime_evidence: [{file, name, kind}]          # observed executing in Phase 2.5
deferred_needs_runtime_evidence: [{file, name, kind}]   # safety:3 / low_confidence, no way to observe: NOT deleted
limitations: <free text>
revert_cmd: "git reset --hard <safety_commit>"
```

Map this pass's `status` onto the run's five-state vocabulary when writing the caller's return line, and keep both: `completed` → RAN; `no_runtime_evidence` → CLEAN, with the deferred count carried as 未観測; `no_tests_conservative` → RAN, with the replaced gate carried as 未観測; `aborted_no_tool` and `tests_red_before_start` → UNKNOWN. The pass's 未観測 count is `deferred_needs_runtime_evidence` plus every lens recorded as `error`, plus each limitation below that applied to this tree; report it with its breakdown, zero included.
Under `rika.py` the request also carries textual candidates: code files and top-level definitions under the center that no other tracked file names, already screened. A manifest entry point, a hand-run tool (a tool directory, a shebang, an executable mode), a file identical to the merge base with the `upstream` remote, and an export the package's closed `exports` reaches are removed before the request is written; an export the package may expose some other way, a file the fork changed from upstream, and anything whose reachability the generator could not establish are held back as well. `screening` gives their counts by class, and the run directory's `candidates-deadcode.json` lists each with its reasons. What reaches `candidates` is internal by every fact the generator could establish; it is still a proposal. Give each a disposition; the lens findings, the deferred list, the errored lenses and the limitations stay this pass's own and go in `extra_unobserved`. Files the generator could not read are counted by the orchestrator.

`status` reflects the run as a whole, and `deferred_needs_runtime_evidence` is independent of it: a deferred list may be non-empty under any status. Use `completed` whenever the pipeline finished and ≥1 deletion landed (even if some candidates were deferred). Use `no_runtime_evidence` only when nothing was deleted because every candidate that reached the deletion stage was a safety:3 / low_confidence one that had to be deferred. The deferred list is reported in every case so it is never silently dropped.

`limitations` must always state what this pass structurally cannot see, so a clean report is not misread as proof of no dead code: cross-language reachability (e.g. a Python symbol called only from TS/JS, or via an API/RPC boundary), dead CSS / unused static assets, code behind permanently-off (or permanently-on) feature flags (addressable by Flag-retirement mode once the owner declares the flag's fixed value), and any call made through reflection. None of these are detected by the scan itself.

## Zero importers is not death
A script invoked as a CLI has zero importers by design, and a directory can be mostly such scripts while every one of them is a live entry point. The evidence that decides it is not the import count: it is absence from the README's command list, or output that is already archived. Deletion goes to the owner either way.

An orphan pair that nothing reaches can still be undeletable, because a note elsewhere may point at a constant inside it as the authoritative spelling of something. Reachability and load-bearing are separate axes.

`grep` on this machine is ugrep, whose `--include` behaves differently enough that a real `import clean_md` came back as zero matches. Do not settle a death judgement with one grep; take it again with a python `rglob`.

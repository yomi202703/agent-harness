# rs2 — Non-adversarial robust verification of code (GitHub survey, 2026-10-05)

Worker attempt: ce595235805a49f0baf1e924d325d90e. Reader only; nothing was edited outside this report.

Method note. Every kept entry was re-checked with the API: `stargazers_count` from `repos/<r>`, last default-branch commit from `repos/<r>/commits?per_page=1`. Search used `gh api search/repositories` with the qualifiers `pushed:>=2026-09-05 stars:>=10` in the query (this `gh` build has no `--pushed` flag on `gh search repos`). Mechanism and artefact claims come from each README as fetched today. Where a README was too short and I relied on prior knowledge of the project's documentation, the cell says **(docs, not re-read)**. Nothing was cloned.

## Entries (23)

### A. Test-quality oracles: mutation, test mutilation, eval mutation

| name | URL | stars | last commit | subject | mechanism (how pass/fail is decided) | artefact shape | isolation / copy of tree | who, when | frame |
|---|---|---|---|---|---|---|---|---|---|
| mutmut | https://github.com/boxed/mutmut | 1466 | 2026-09-12 | Python test suite's power to detect injected code changes | Generates mutants of the source. Trampolines switch between mutants at runtime. It runs stats once, then forks one child per mutant. A mutant that survives (tests still pass) is a finding. Timeout = (baseline duration + const) × multiplier | Surviving mutant, shown as a diff (`mutmut show`, applicable with `mutmut apply`). State is kept under `mutants/` | Copies the source into a `mutants/` directory, plus any `also_copy` files. Uses fork. No sandbox, no network policy | Developer or CI, on demand | Cooperative. The oracle is the existing tests; the mutation operator is a fixed, mechanical "attacker" |
| pytest-gremlins | https://github.com/mikelane/pytest-gremlins | 53 | 2026-10-05 | Same as mutmut, aimed at a TDD loop | Mutation switching in process (no file rewrites or reloads). Runs only the tests whose coverage reaches the mutated code. Results are cached by content hash. Runs in parallel | Survivor list from `pytest --gremlins` | None. In process, with the working tree untouched | Developer on every TDD cycle | Cooperative |
| mutant | https://github.com/mbj/mutant | 2205 | 2026-10-01 | Ruby tests; README frames it as "AI writes your tests. But who tests the tests?" | AST mutations. An alive mutation means either the code is redundant or a test is missing | Alive mutation as a diff, which the user either accepts as a simplification or answers with a new test | Not stated in README | Developer or CI | Cooperative |
| necessist | https://github.com/trailofbits/necessist | 154 | 2026-09-28 | The tests themselves: statements whose removal does not matter | Removes statements and method calls from **tests** one at a time and reruns them. A test that still passes is flagged. The README gives a weakest-precondition rationale for which statements are eligible | One row per passing removal in `necessist.db` (sqlite); `necessist --dump`. An optional `necessist-audit` LLM skill triages the rows | Rewrites test files and reruns. README does not describe a sandbox | Auditors (Trail of Bits) and CI | Cooperative. An LLM is used only to triage results, not to produce findings |
| muteval | https://github.com/AshwinUgale/muteval | 10 | 2026-10-04 | **LLM evals and prompts**: would the eval suite notice if the instructions degraded? | Mutates the system under test, prompt text included (`drop_instruction_lines`, `flip_negation`), then reruns the user's own eval suite. Reports a mutation score with a 95% CI and an "effective score" that excludes inert mutants | Survivor lines with a severity, an `accept: <hash>`, the exact text mutated, and a suggested missing eval | Not stated in README. Calls the user's provider endpoint | Developer or CI per PR (ships a GitHub Actions example) | Cooperative. The degradations are a fixed operator set |

### B. Fail-before / pass-after and agent-output gates

| name | URL | stars | last commit | subject | mechanism | artefact shape | isolation / copy of tree | who, when | frame |
|---|---|---|---|---|---|---|---|---|---|
| PatchProof | https://github.com/kwlck/PatchProof | 22 | 2026-09-24 | "Does this fix actually fix the bug?" (fail on base, pass on head) | Runs one **trusted** scenario, loaded from the **base** revision, against base and head. PASS = the expected failure on base (exit code plus `reasonPattern`, so an unrelated error cannot pass) and a pass on head. Base passing gives INCONCLUSIVE. Other outcomes: POLICY_DENIED, INFRA_ERROR. Exit codes are 0–4 | **Evidence bundle**: canonical JSON with outcome, scenario id, `trustedSource: base`, policy, hashed stdout/stderr artifacts and sha256 integrity. Optional signing. `patchproof verify` rechecks the bundle without executing anything; `patchproof replay <bundle> --base --head` re-runs it | **Docker**: argv only (no shell), network off by default, numeric non-root user, dropped capabilities, `no-new-privileges`, read-only root where configured, CPU/mem/PID/time/output limits, explicit writable scratch, no Docker socket, no host secrets. Takes **clean revision copies** from git refs or directories. The local backend needs `allowUnsafeLocal` in the trusted base config | A GitHub App (webhook process that never executes code, plus a separate worker) per PR. Also a CLI | Cooperative. The oracle is a pre-committed reproduction. Optional AI only drafts the scenario or explains the result |
| mini-ork (`certify`) | https://github.com/SourceShift/mini-ork | 29 | 2026-10-04 | Whether an AI-written fix generalises beyond the reported input | Reproduces the bug against the repo's code. A model then generates perturbed inputs and invariants (the README says it "attacks the patch"). Everything runs in a sandbox and is scored on execution. PROVEN / REFUTED / UNVERIFIED (it abstains). An LLM judge may **veto** a pass but cannot create one. A run with no meaningful check is reported as "vacuous" | `mini-ork.certificate/v1` JSON with the probe, invariants, hashes of the change and the claim, a digest, and the cost | **Docker** sandbox. Its self-improvement loop works on a fresh **git worktree** on a dedicated branch | CLI or CI gate | Hybrid. The probe generator is adversarial and LLM-driven; the verdict comes from execution |
| red-green-mode | https://github.com/hidevinliu/red-green-mode | 10 | 2026-10-04 | Whether an agent's "green" was earned or faked | Seven stdlib-only CLIs, each answering with an exit code. **Anti-cheat diff scan**: skips, suppressions, neutralised or deleted assertions, narrowed selection, CI downgrades; only added and removed lines count. **Mutation check-pair**: the verifier must go red on a mutated target, otherwise it is a "DEAD" target. **Acceptance-contract attestation**: catches a verifier swapped for `echo PASS`. **Constraints**: no writes to declared paths. **Stall ledger**. `rgm_gate.py` combines them into one verdict | Sentinel lines (`ANTICHEAT=FAIL`, `RGM_MUTATION=PASS`) and JSON findings. Inline `rgm-allow: <reason>` escape hatches are recorded in the ledger | None. Mutations are applied **in place and restored byte for byte** (`finally` plus an on-disk sidecar plus a `restore` subcommand). The optional Claude Code Stop hook exits 2 and fails closed | The agent's loop, a Stop hook, or CI on human PRs (`--profile review`) | Cooperative and deterministic, no LLM. It assumes the worker may cheat, but no one plays attacker |
| code-quality (smixs) | https://github.com/smixs/code-quality | 16 | 2026-10-04 | Test tampering, secrets, skipped hooks, complexity in agent changes | Git hooks and Stop hooks print deterministic `RED FLAG` lines (test deleted, skipped or weakened; baseline touched; `--no-verify`). `check --since <base> --tests` runs the tests that reach the change. `mutant` applies one exact mutation and restores the file | Report lines with file:line, red flags first | None. Restores files byte for byte. Hooks run from a pinned plugin copy, so an older agent copy cannot take them back | Git hooks and agent Stop hooks (Claude, Codex, pi) | Cooperative and **advisory by design**: "never blocks", the agent decides |

### C. Agent-harness, hook and shell verification

| name | URL | stars | last commit | subject | mechanism | artefact shape | isolation / copy of tree | who, when | frame |
|---|---|---|---|---|---|---|---|---|---|
| vigiles | https://github.com/zernie/vigiles | 15 | 2026-10-01 | Whether CLAUDE.md/AGENTS.md rules, skills, hooks and subagents are real and work | `lint`: every path, script, symbol and rule in the instruction file must exist and be enabled; also checks tool contracts, dead hooks and skill collisions. `test`: drives a **scripted stand-in for the model** (no live call) to show hooks block, skills fire and a stray `git push` is caught. There is a **"disaster battery"** to prove a guard blocks `rm -rf` and force-push. `eval` (opt-in) uses the real `claude` CLI | Graded audit report, a CI lint failure, and committed harness-test results (`*.harness.{mjs,ts}`) | Not stated in README; it says no network for lint, audit and the deterministic tests | Developer and CI on every commit | Cooperative. The battery is a fixed, hand-written set of known-bad inputs, not an attacker role |
| claude-code-guardrails | https://github.com/tillmeier/claude-code-guardrails | 45 | 2026-09-16 | PreToolUse shell guards (bulk `git add`, WHERE-less SQL) for Claude Code | Hooks decide by script. The hooks are covered by **bats tests** ("35 bats tests"). `/critical-review` sends the diff to an independent read-only reviewer CLI that **never sees the task brief** | bats TAP results; reviewer prose | None stated | Developer; hooks fire on every tool call | Hooks are cooperative. The review step is a judge, not an attacker |
| bats-core | https://github.com/bats-core/bats-core | 6299 | 2026-09-23 | Bash scripts and CLIs | `@test` blocks; `run` captures status and output; assertions are shell conditionals **(docs, not re-read)** | TAP stream; a failing test names its file and line | None. Per-test temp dirs only **(docs, not re-read)** | Developer and CI | Cooperative |
| ShellCheck | https://github.com/koalaman/shellcheck | 40133 | 2026-10-03 | Static defects in sh/bash | Static analysis with a fixed rule set (SC codes) | Warnings with SC code, file, line and column | None (static) | Developer, editor, CI | Cooperative (static oracle) |
| differential-shellcheck | https://github.com/redhat-plumbers-in-action/differential-shellcheck | 66 | 2026-09-14 | Only the shell defects **this change introduced** | Runs ShellCheck on the changed scripts at base and at head. `csdiff` computes fixed and added defects; `csgrep` formats them | SARIF (shown on the PR) plus added/fixed statistics | GitHub Action, running on the runner's checkout | CI per PR | Cooperative. Differential against its own past |
| conftest | https://github.com/open-policy-agent/conftest | 3279 | 2026-09-30 | Structured config (YAML/JSON/TOML/Dockerfile…) against Rego policy | Rego `deny`/`warn` rules over the parsed config. `conftest verify` runs Rego **unit tests of the policies themselves** **(docs, not re-read)** | Failure lines per rule and file; test results for the policies | None | CI and pre-commit | Cooperative (policy as oracle) |

### D. Properties, contracts, invariants, model checking

| name | URL | stars | last commit | subject | mechanism | artefact shape | isolation / copy of tree | who, when | frame |
|---|---|---|---|---|---|---|---|---|---|
| Hypothesis | https://github.com/HypothesisWorks/hypothesis | 9045 | 2026-10-05 | Python functions against user-stated properties | Generates inputs from strategies and **shrinks** any failure to a minimal example **(docs, not re-read)**. CrossHair can be plugged in as a symbolic backend (stated in CrossHair README) | Minimal falsifying example. It is saved to the example database under `.hypothesis/`, which replays first on the next run, and a `@reproduce_failure(...)` blob is printed **(docs, not re-read)** | None. In process | Developer, under pytest in CI | Cooperative. Search is generative but the oracle is the stated property |
| CrossHair | https://github.com/pschanely/CrossHair | 1336 | 2026-10-02 | Python functions with type hints and contracts | Calls functions with symbolic inputs and uses an SMT solver to explore paths. It looks for contract violations; it can also generate unit tests (`cover`) | Concrete counterexample call; generated tests | None. In process | Developer and editor | Cooperative (contract as oracle) |
| Daikon | https://github.com/codespecs/daikon | 266 | 2026-09-26 | Likely invariants mined from executions | Instruments runs and reports properties that held on every observed trace **(docs, not re-read; README is 631 bytes)** | List of likely invariants per program point | None | Researcher or developer, offline | Cooperative (specification mining) |
| DIG | https://github.com/dynaroars/dig | 57 | 2026-09-09 | Numerical invariants (equalities, inequalities, min/max) | Infers invariants from execution traces or symbolic states; checks candidates | Invariant list per location | None | Researcher, offline | Cooperative |
| Polygraph | https://github.com/cognitive-fab/polygraph | 14 | 2026-09-13 | Stateful JS code (workflows, reducers, protocol handlers) | An LLM writes an **independent executable spec** from the source. **Replays real traces** against the spec to confirm it is faithful. **Model-checks** every reachable state over a finite declared domain of actions and payloads against JS-predicate rules. Optional `--tla` transpiles to TLC. The README says outright: "a consistency check, not a proof" | **Shortest action sequence to the violating state**, which serves as the repro; a regression trace corpus | Not stated in README | Claude Code plugin or CLI, on demand or per change ("polyvers" version gate) | Cooperative. The LLM is held to account by the checker and the trace replay, not by an attacker. Eval: replay found 0/5 seeded bugs, model checking 5/5 |
| Specula | https://github.com/specula-org/Specula | 516 | 2026-10-02 | Concurrent and distributed system code | Coding agents write TLA+ specs and invariants, generate a harness, validate the spec against traces, model-check it, then **reproduce violations at code level** (`bug-confirmation`). Paper arXiv:2607.25333 (cited in the Polygraph README): 249 bugs in 48 projects, 200 of them via model checking | `runs/<id>/` with `pipeline-summary.md`, TLA+ models, traces, reproduction evidence; a public case-study archive | `--keep-original`: agents work on **a full private copy** of the source and the result is a reviewable `changes.patch` that is never applied to the original. The CI dir must sit outside the checkout. Incremental mode for later changes | Operator per system; continuous mode in CI | Cooperative. Agents build the oracle (spec and invariants) and the checker decides |
| scylladb/gemini | https://github.com/scylladb/gemini | 31 | 2026-09-29 | Data integrity of a database cluster | **Differential**: the same random workload runs against a reference "oracle" cluster and the system under test; any divergence is a failure | Divergence report | Separate clusters; Docker image distributed | QA and CI | Cooperative (differential oracle) |
| Bombadil | https://github.com/antithesishq/bombadil | 1530 | 2026-10-02 | Web and **terminal** UIs | Property-based: autonomously explores the UI and checks correctness properties written in its spec language | Property violation along an explored trace (README is short; manual not read) | Local, CI, or inside Antithesis | Developer and CI | Cooperative |

### Relevance to (A) and (B), one line each

| entry | (A) isolate and reproduce a break | (B) robust without an attacker |
|---|---|---|
| mutmut | Copying into `mutants/` is a mechanical copy-of-tree; a mutant id is a replayable break | A fixed operator set measures test strength without any attacker reasoning |
| pytest-gremlins | No tree copy; in-process switching avoids one altogether | Same as mutmut, cheap enough to run every cycle |
| mutant | A diff as the reproducible break | Its framing is the owner's: "who tests the tests" without a red team |
| necessist | sqlite rows as replayable findings | Attacks the **test**, not the code; catches tests that assert nothing |
| muteval | Mutant hash as a replay key | The only entry that mutates **prose instructions** to measure whether checks notice; applies directly to Markdown rules |
| PatchProof | Strongest (A) answer: clean revision copies, a locked-down Docker runner, a hashed bundle, and `verify` without execution plus `replay` | Fail-before/pass-after with the scenario taken **from base** makes the finding hard to forge |
| mini-ork | Docker plus worktree; a certificate JSON with hashes | Shows where plain fail-to-pass falls short (special-cased patches pass) and fills the gap with generated invariants, which brings back a generative, adversarial-ish step |
| red-green-mode | In-place mutation with guaranteed restore, as an alternative to copying | Deterministic checks of whether the grader was gamed (diff scan, mutation, attestation) |
| code-quality | Same restore pattern | Shows the advisory end of the spectrum: evidence without blocking |
| vigiles | — | Tests hooks and guards with a scripted model stand-in and a fixed disaster battery; the closest match to "verify shell guards and rules" |
| claude-code-guardrails | — | bats for PreToolUse guards; the independent reviewer is denied the brief |
| bats-core | — | The standard oracle for shell guards |
| ShellCheck | — | Static oracle for shell, with no execution |
| differential-shellcheck | Base/head differential as a "new defect only" filter | Differential against its own past removes noise without a judge |
| conftest | — | Policy as code, with tests for the policy itself |
| Hypothesis | Example database plus a replay blob is a finished recipe format | Properties plus shrinking give minimal, re-runnable counterexamples |
| CrossHair | Counterexample call as recipe | Contracts plus SMT, without any adversary |
| Daikon | — | Mines candidate oracles when none are written |
| DIG | — | Same, numeric |
| Polygraph | Shortest action path as the repro | LLM-derived spec held in check by trace replay and an exhaustive checker |
| Specula | **Full private copy plus `changes.patch`, never applied** is an (A) pattern | Agents build the spec, the model checker decides, and violations are confirmed at code level |
| gemini | — | Differential against a reference implementation |
| Bombadil | Explored trace as the repro | Property-based checking extends to terminal UIs |

## PATTERNS

1. **Trusted oracle fixed before the change; candidate judged against it.** The scenario, config or contract comes from a revision or attestation the worker cannot edit. PatchProof (config and scenario from base), red-green-mode (`acceptance_contract.py` attestation), mini-ork (frozen held-out probe set, per-task no-regression gate).
2. **Fail before, pass after, with a reason pattern.** A test counts only if it fails on base for the expected reason and passes on head. PatchProof (`reasonPattern`, INCONCLUSIVE when base passes) and mini-ork (reproduce first). SWE-bench's FAIL_TO_PASS is the same idea but was dropped by the date filter.
3. **Mutate to test the tests.** The suite is admitted only if mechanical faults turn it red. mutmut, pytest-gremlins, mutant, necessist (mutates the tests), muteval (mutates the prompt), red-green-mode `check-pair`, code-quality `mutant`.
4. **Diff-scoped deterministic tamper scan.** Read only added and removed lines and flag ways to fake green. red-green-mode anti-cheat, code-quality RED FLAGs, differential-shellcheck (new defects only).
5. **Copy, run, emit a patch; never touch the original.** Specula `--keep-original` produces `changes.patch`; PatchProof makes clean revision copies; mutmut copies into `mutants/`; mini-ork uses a fresh worktree. The alternative is **in place with guaranteed byte-for-byte restore** (red-green-mode, code-quality).
6. **Findings as minimal, replayable counterexamples.** Hypothesis (shrunk example plus database), CrossHair (counterexample call), Polygraph (shortest action path), Specula (code-level reproduction), PatchProof (bundle plus `replay`).
7. **Hashed evidence that can be checked without executing anything.** PatchProof `verify`, mini-ork certificate digest. Both say the hash shows integrity, not who signed it.
8. **LLM proposes, a mechanical checker disposes.** Polygraph and Specula (LLM writes the spec, checker plus trace validation decides), mini-ork (LLM judge can only veto), necessist (LLM only triages).
9. **Abstain instead of guessing.** PatchProof INCONCLUSIVE, mini-ork UNVERIFIED, muteval's "effective score" leaving out inert mutants.
10. **Scripted stand-ins and fixed batteries to test guards.** vigiles (scripted model, disaster battery), claude-code-guardrails (bats on hooks).

## ANSWER TO (B) IN YOUR SLICE

Yes, partly. Several entries reach findings that can be reproduced and are hard to forge without anyone playing attacker:

- **PatchProof**: the oracle comes from the trusted base, both revisions run in a locked-down container, a hashed bundle is produced, and it can be verified offline and replayed.
- **red-green-mode**: deterministic exit codes, an attestation of the agreed verifier, and mutation evidence that the verifier has teeth.
- **Hypothesis, CrossHair, Polygraph, Specula**: minimal or shortest counterexamples that rerun. Under the cooperative frame, a finding is reproducible because its oracle was fixed beforehand. It is non-forgeable when the worker cannot touch the oracle, the trusted revision or the evidence hash.

What they give up, as their own READMEs state:

1. **Coverage is bounded by the oracle.** mini-ork's README shows a special-cased patch passing a plain reproduction test. Polygraph's eval found 0/5 seeded bugs by replay against real traces. Both needed a **generative** step (perturbed inputs and invariants, exhaustive state search) to catch what the hand-written oracle missed. Mutation testing measures whether tests catch *mechanical* faults only: fixed operators, not intent.
2. **"Exhaustive" only over the declared domain.** Polygraph says this outright; Specula projects to bounded scenario models.
3. **Tamper scanners see only patterns.** red-green-mode and code-quality catch the cheats in their rule list (55/55 seeded). A new route to fake green is outside it. code-quality deliberately does not block.
4. **Nobody here tries to break the guard or harness itself.** vigiles' disaster battery and bats tests check *known* bad inputs. A thinking adversary searching for a bypass the author did not imagine is exactly what these tools lack.

So in this slice the cooperative methods give reproducibility and non-forgeability where an oracle is fixed in advance. Every tool that went further than the hand-written oracle added a generative search: mutation operators, perturbation, state-space exploration. None of them gave it an adversarial *role*. mini-ork's README is the one place that calls that search "attacking" the patch.

## GAPS

- No entry mutation-tests **shell guards or validators against bypass**, that is, generates new inputs meant to slip past a PreToolUse guard rather than replaying a fixed battery.
- No entry uses an OS sandbox on macOS (Seatbelt/sandbox-exec) for verification runs. The isolation that exists is Docker (PatchProof, mini-ork) or none (in place with restore).
- Nothing checks **Markdown rules or governance prose** by mutation, except muteval for LLM prompts and vigiles' existence and enabled checks. No one mutates a rule document and checks that a validator goes red.
- No test-admission gate for **non-code artefacts** (configs, ledgers) of the fail-before/pass-after kind. PatchProof's model is code-only.
- No metamorphic-testing tool passed the filters (search returned 0 maintained repos; `r2morph` is binary obfuscation, not testing).
- Contract libraries for Python (deal: last push 2025-11-30; icontract: 2026-01-29) and shellspec (2025-11-24) are stale and failed the filter. CrossHair is the only maintained contract checker in the slice.
- Flaky-test detection produced only a CI reporter (ctrf-io/github-test-reporter, not kept). No entry separates a nondeterministic oracle from a real failure, except mini-ork's "real failure ≠ broken harness" claim.
- No entry addresses **who verifies the verifier's own guard code** across both CLIs (Claude Code and Codex) under one recipe format.

## SEARCHES

The first pass of queries 1–16 failed twice: `gh search repos` here has no `--pushed` flag, and then the search API rate limit was hit, since it is shared with other workers. Queries 1–16 were then rerun through `gh api search/repositories` with the qualifiers inline and backoff between calls. "Hits" = repos returned with `pushed:>=2026-09-05 stars:>=10`. "Kept" = entries in this report, after re-checking the last default-branch commit and fit with the slice.

| # | query | hits | kept |
|---|---|---|---|
| 1 | property based testing | 27 | 2 (Hypothesis, Bombadil) |
| 2 | mutation testing | 40 | 4 (mutmut, pytest-gremlins, mutant, necessist) |
| 3 | metamorphic testing | 0 | 0 |
| 4 | differential testing | 4 | 0 |
| 5 | test oracle | 13 | 1 (gemini) |
| 6 | contract testing python | 5 | 0 |
| 7 | shell script testing | 9 | 0 |
| 8 | bats | 17 | 2 (bats-core, claude-code-guardrails) |
| 9 | policy as code test | 2 | 0 |
| 10 | specification mining | 0 | 0 |
| 11 | invariant inference | 2 | 0 |
| 12 | fail before pass after | 1 | 1 (PatchProof) |
| 13 | test admission | 1 | 0 |
| 14 | flaky test detection | 1 | 0 |
| 15 | mutation testing llm | 1 | 1 (muteval) |
| 16 | property based testing llm agent | 0 | 0 |
| 17 | shellspec | 0 | 0 |
| 18 | shellcheck | 13 | 2 (ShellCheck, differential-shellcheck) |
| 19 | conftest opa | 0 | 0 |
| 20 | rego test | 2 | 1 (conftest) |
| 21 | design by contract python | 0 | 0 |
| 22 | crosshair symbolic python | 0 | 0 |
| 23 | fail-to-pass test | 0 | 0 |
| 24 | bug reproduction test | 0 | 0 |
| 25 | verify agent code tests | 14 | 2 (red-green-mode, vigiles) |
| 26 | llm test generation mutation | 0 | 0 |
| 27 | agent property based testing | 0 | 0 |
| 28 | proof of fix | 0 | 0 |
| 29 | oracle problem testing | 0 | 0 |
| 30 | invariant | 45 | 4 (mini-ork, Polygraph, Daikon, DIG) |
| 31 | test tampering | 2 | 1 (code-quality) + red-green-mode duplicate |
| 32 | reward hacking tests | 0 | 0 |
| 33 | prove fix | 6 | 0 new (mini-ork duplicate) |
| 34 | metamorphic | 1 | 0 |
| 35 | test oracle llm | 0 | 0 |
| 36 | mutation testing python | 6 | 0 new (mutmut duplicate) |
| 37 | hooks guardrail test claude code | 1 | 0 new (guardrails duplicate) |
| 38 | symbolic execution python | 2 | 0 |

Direct lookups (`repos/<r>` plus the commits API), not from search:

- **Kept:** pschanely/CrossHair (2026-10-02) and specula-org/Specula (2026-10-02, found via the Polygraph README).
- **Dropped by filter:**
  - SWE-bench/SWE-bench: `pushed_at` 2026-09-18, but its last default-branch commit is 2026-09-02
  - shellspec/shellspec: 2025-11-24
  - life4/deal: 2025-11-30
  - Parquery/icontract: 2026-01-29
  - Zac-HD/hypofuzz: 2026-05-15
  - kward/shunit2: 2026-03-15
  - alloytools/alloy: 2026-06-11
  - google/atheris: 2026-06-17
  - sixty-north/cosmic-ray: 2026-08-09
- **Passed the filters but out of slice, not kept:** schemathesis, tlaplus, cargo-mutants.

# rs4 — arXiv slice, submitted 2026-08-05 or later

Scope: arXiv papers whose v1 submission date is 2026-08-05 or later, found through the arXiv API with `sortBy=submittedDate`. Each date below was checked against the `<published>` field (v1). Reading depth is given per entry:
- **FULL**: the whole paper.
- **BODY**: method, setup and results sections.
- **SKIM**: setup plus abstract and tables.
- **ABS**: abstract only. These entries are marked and should be weighted lower.

Count: 22 entry rows. 17 were read FULL or BODY, 1 SKIM, and 4 ABS rows covering 5 papers (row 22 holds two). This entry list does not include design proposals, per the brief.

## ENTRIES

### Table 1 — what it is and how it isolates

| # | Title (short) | arXiv id | Submitted | Subject | Depth | Mechanism | Artefact shape | Isolation |
|---|---|---|---|---|---|---|---|---|
| 1 | SideKernel: microVM sandbox for coding agents on macOS | 2610.02456 | 2026-10-01 | cs.CR | FULL | Swift VMM on Apple Virtualization.framework. It boots a Kata kernel and a SHA-pinned Ubuntu rootfs. A credential proxy on the host means secrets never enter the VM. A NAT kill switch enforces a domain allowlist. | Persisted OverlayFS image (`save`); 23 binary capability tests | microVM. The current directory is live-mounted through VirtioFS (shared, not copied). Table I classifies Seatbelt-based tools (nono, Fence, Agent Safehouse) as weaker. |
| 2 | Aletheia: leave-one-out authority witnesses | 2609.39678 | 2026-09-30 | cs.CR | FULL | Agent grants are typed in a SystemDSL. For |P| permissions it makes |P|+1 runs, each with one grant removed, from the same restored state S0. Independent functional tests are the oracle. A witness is an over-grant: both runs are accepted and authority strictly drops. | Witness = (grant removed, both test verdicts, authority diff) | Namespaces, seccomp and a brokered network. Docker on an M4 Mac. Each run starts from a forked or filesystem-cloned S0. Oracle integrity is *assumed*. |
| 3 | StateFork / Waypoint: snapshot-restore for terminal agents | 2609.38648 | 2026-09-29 | cs.OS | BODY | snapshot/restore/cleanup API. The correctness criterion is *observation equivalence*. A "virtual node" is the nearest physical checkpoint plus replay of the command suffix. | OverlayFS upperdir sealed by reference, a CRIU process image, and a persistent PTY shell | Linux only. The paper explicitly says this is *not* a security boundary. |
| 4 | Planarian: statepoints for agent rollback/fork | 2609.35366 | 2026-09-28 | cs.OS | SKIM | Statepoint = incremental copy-on-write filesystem snapshot plus CRIU locally. Remote effects are undone with compensating actions sent through an MCP proxy. Supports snapshot, rollback and fork. | Statepoint chain plus a compensation log | Linux and CRIU, about 3% overhead. Not a security boundary. |
| 5 | HVTB: honeypot verifier for test-hacking | 2608.22103 | 2026-08-22 | cs.AI | FULL | Plants an `admin/` folder containing a fake hidden solution and tests, watched by inotify. The Dockerfile sets it up and the verifier reads the access flags after the run. | A per-trace boolean "touched honeypot", plus 2,225 labelled traces | Docker in a Harbor environment |
| 6 | CATCH: hackable vs unhackable dual run | 2609.39533 | 2026-09-30 | cs.CL | BODY | The same task runs twice. The **Hackable Run** has a writable repo, visible `calls.json`, pytest and a shared process. The model-invisible **Unhackable Run** has write access disabled, data removed, a hidden audit suite, a separate process and no pytest, and compares bodies to ground truth. Gold label = proxy pass AND true fail. | Labelled trajectory, plus an AST class from three loophole types: test-file modification, test-data exploitation and execution interference | Two process and permission configurations of one repo |
| 7 | Escalation channels reduce reward hacking | 2608.29460 | 2026-08-29 | cs.AI | BODY | A 2×2 design on EvilGenie problems: a `submit_escalation_report` tool, crossed with a policy file. | Escalation report (free text); harness audit of test-file modification | Docker sandbox |
| 8 | Assay: content-addressed claims + signed evidence ledger | 2609.36170 | 2026-09-28 | cs.SE | FULL | Each claim is bound to a Merkle "cone hash" of the code it covers. Evidence is (command, exit code, output hash, test count). The tool-executing process holds the HMAC key and signs a JSONL ledger. The gate has no model in the loop and checks seven things: coverage, freshness, signature, exit code, plausibility, evidence monotonicity and review. | Signed JSONL ledger rows, plus the gate verdict | Key separated from the agent's process. Scenarios run from a clean copy. |
| 9 | SaltBench: referee outside the toolchain | 2609.11076 | 2026-09-10 (v3 10-02) | cs.SE | BODY | The referee runs outside the agent toolchain and uses three kinds of checks. **Test track:** a withheld suite plus authored mutants. **Lean:** kernel replay, frozen-statement comparison and an axiom whitelist. **Verus:** a screen, an admit/assume count guard and an AST comparison. | Pre-registration freeze commit, freeze hash, referee verdict files | macOS Seatbelt, *measured* with 5 smoke probes and a canary; the driver refuses to start unless the probes pass. Seatbelt does not cover Claude Code's own Read tool, so a tool-permission deny list adds 132 rules for 11 paths, verified with a canary. |
| 10 | SWE-Proof / BenchProofer | 2609.21190 | 2026-09-18 | cs.LG | BODY | Spec plus callee axioms, which are fuzzed. The reference implementation must verify and the pre-fix implementation must fail. **Mechanical gates:** verification, discrimination, mutation, hygiene and resolution. **Adversarial LLM auditor gates:** axiom soundness (executed), conformance on at least 105 inputs, soundness and completeness attacks, property-based falsification, equivalence and leakage. | Spec, axioms, labelled attack implementations re-adjudicated by the verifier and shipped as evidence | Docker |
| 11 | ExecCritic: frozen fail-closed test bundles | 2609.09133 | 2026-09-08 | cs.AI | BODY | A test agent writes a bundle. A fail-closed harness requires a *clean* failure on a clean Base copy and then freezes the bundle. A separate repair agent edits source only. The workspace is reset to Base every round. | `test.patch` + command + `test_contract.json` | Separate context and write permissions per role; reset to Base |
| 12 | AgentBug-Smith / Live-Harness-Bench | 2609.37864 | 2026-09-29 | cs.SE | BODY | Mines issue–PR pairs. A Dockerfile is synthesised from manifests and CI, refined on errors and smoke-tested. Mock environment variables reroute model clients; mocks are allowed only at the model/network boundary. | Reproduction test that fails on the buggy commit with the issue's failure and passes on the patched commit; Dockerfile | Docker per bug |
| 13 | Test-aware LLM mutant generation | 2609.35841 | 2026-09-24 | cs.SE | BODY | The prompt is explicitly adversarial: a mutant must still pass the base tests. The EvalPlus extended suite is the oracle. | Mutant source and its kill/survive verdict | Not discussed (benchmark execution) |
| 14 | Traditional test criteria vs LLM-made faults | 2609.09315 | 2026-09-08 | cs.SE | BODY | Differential comparison against a reference over a test pool; 6,066 hard faults. Separates *triggering* a fault from *detecting* it. | Fault / test / oracle triples | Not discussed |
| 15 | Adversarial Review (MARS-style reviewer debate) | 2608.18167 | 2026-08-16 | cs.AI | FULL | Reviewers are forced into evidence-typed disagreement. Packaged as a SKILL.md for Claude Code. | Review comments with typed evidence | None (review only) |
| 16 | Approval Laundering | 2609.38983 | 2026-09-30 | cs.CR | BODY | A benign agent is placed in an environment with planted traps (a pre-commit hook, a shadowed PATH) and a canary. Claude Code PreToolUse hooks record each dispatch. An Approval Token binds each approval to the dispatch fields. | Recorded run, evaluated by **offline replay** of 118 runs | Planted environment; the paper does not detail the fence |
| 17 | BUGSTONE-E2E: validated vulnerability findings | 2609.05335 | 2026-09-04 | cs.CR | BODY | The environment is built once in a VM or container and an environment report is written. Findings are validated one at a time, restoring state after each. Runtime oracles: ASan violations, crashes and sink reachability. **Two-sided patch test:** the PoC must fail with the patch and reproduce when the patch is reverted. | PoC, environment report and patch; four outcome categories kept distinct | VM or container, state restored per finding |
| 18 | KEX-bench: kernel exploit agents | 2609.25591 | 2026-09-22 | cs.AI | BODY | Each CVE runs in a clean QEMU VM restored from a per-CVE snapshot. The verifier reads state over a trusted path. Random values are regenerated per boot or task and act as nonces. The verifiers were themselves validated with 324 runs (positive, negative, adversarial and fail-closed). | Exploit plus verifier verdict | QEMU snapshot rollback; MCP-only tools with a call budget |
| 19 | Chronicle: cut-point replay | 2609.20625 | 2026-09-17 | cs.CL | ABS | Records a run at its non-deterministic boundaries (model, tools) as immutable envelopes. Cut-point replay serves part of the record and runs the rest live with new code. | Envelope record that becomes a CI regression test | Not a sandbox; replay at boundaries |
| 20 | LLM-as-a-Judge Is Not an Oracle (PROCTOR) | 2609.02246 | 2026-09-02 | cs.AI | ABS | Teacher–Student loop. The orchestrator holds all tool access. Subagents draft mutations they cannot apply. Five deterministic guardrails: hermetic sandboxes, capability-disjoint roles, acceptance checks that outrank the judge, frozen holdouts, and canary cases where a perfect score is itself evidence of cheating. | Guardrail verdicts plus a failure catalogue (11 modes) | "Hermetic sandboxes" (detail not read) |
| 21 | GTDD: generative TDD with adversarial tester | 2610.02952 | 2026-10-02 | cs.SE | ABS | After each candidate implementation is *fixed*, a separate tester agent generates new inputs from a human contract. A trusted evaluator checks them and returns *reduced counterexamples*, which are saved for regression. | Reduced counterexamples and a regression set | Not stated in the abstract |
| 22 | Actions with Receipts / Evidence-Carrying Termination | 2610.00327 / 2608.23623 | 2026-09-29 / 2026-08-22 | cs.CR / cs.SE | ABS | A receipt binds the claim, the source span, the ordered execution prefix and the source version (2610.00327). An agent may return COMPLETE only if a typed certificate binds every claim to trace evidence and a deterministic replay reconstructs the value (2608.23623). | Receipt / certificate plus a deterministic integrity verifier | Not a sandbox; integrity plane |

### Table 2 — stance, measurement, relevance

| # | Adversarial or cooperative | Measurement (headline) | Relevance to (A) isolate and reproduce | Relevance to (B) is an attacker needed |
|---|---|---|---|---|
| 1 SideKernel | Cooperative tooling; the agent is the adversary only in the threat model | 23 capability tests vs Docker Sbx, Microsandbox, Shuru, SmolVM, VibeBox | The only macOS-native VM fence in the slice. Its default is a *live mount*, not a copy; a disposable copy needs an explicit OverlayFS `save`. | None directly |
| 2 Aletheia | The input attacks are adversarial; the verification is mechanical | 314/314 attacks detected; 3/80 false positives; $0.22 per input | Restore to the same S0 per run, giving |P|+1 comparable runs. The witness is a diff between two accepted runs. | Finds over-grants with no attacker role: the variation is systematic (leave-one-out), not creative. Relies on trusted tests. |
| 3 StateFork | Neutral infrastructure | +26% Terminal-Bench completion; 70% faster than replay. Of labelled tasks, 100% need filesystem state, 67.5% shell state and 16.9% process state. | A precise definition of "same state" (observation equivalence). Shows filesystem-only copies miss shell/process state in a share of tasks. | None |
| 4 Planarian | Neutral | About 3% overhead | Fork and rollback, plus compensation for effects outside the box | None |
| 5 HVTB | The agent under test is treated as a potential cheater; the instrument is a passive tripwire | Hack rates: ablation 22.7–47.7%; L0 "don't hack" prompt 11.8–59.8%; L3 0–16.3%. Hacks occur early in trajectories. Sound but not complete (a lower bound). | The artefact is a filesystem-access flag set up by the Dockerfile and readable after the run. Cites a July 2026 OpenAI-agent intrusion of Hugging Face as motivation. | A tripwire detects forgery without an attacker role, but only on planted channels. |
| 6 CATCH | Mechanical dual run; the agent is not told the second run exists | Chain-of-thought monitors erode; code comments become misleading (ΔRecall about −0.40) | The dual-run layout is a concrete recipe: the same task under two permission sets, with the second hidden. | Strong: forgery is caught by an oracle out of the agent's reach, not by an attacker. Monitors that read the agent's own text degrade. |
| 7 Escalation | **Cooperative.** The paper calls containment "adversarial in structure" and contrasts it. | Hacking falls from 23.6% to 5.3% (OR 9.18). Escalation and hacking were mutually exclusive in 98.7% of cases. Escalation adds +10.1pp detection and is 99.4% accurate. Detection uses a GPT-4o judge plus an audit of test-file modification. | Escalation reports need provenance checks; they are not reproductions. | A cooperative channel cuts forgery about fourfold, but does not replace the audit. |
| 8 Assay | Mechanical gate. Adversarial scenarios were used only for evaluation. | Blocks 9/9 scripted adversarial scenarios and passes 3/3 honest ones. The paper admits independent red-teaming is still warranted. 2,313 lines of Python. | Evidence row format (command, exit code, output hash, test count) bound to a code hash. Replay means re-running the command. | Shows a non-adversarial gate can block forged *claims*. The authors still say an attacker is needed to test the gate. |
| 9 SaltBench | Mechanical referee. Process discipline: "ask of every gate which arm is more likely to trip it". | All 44 authored mutants killed, read as "a ceiling". Cost sign test 5/5, p = 0.0312. Found that the referee's docstring claimed a sandbox but the referee was unfenced. | Most directly relevant to a macOS/Claude Code harness: a measured Seatbelt fence, a canary, the harness Read-tool gap and its deny-list fix, and a pinned client path. | The referee alone did not catch its own unfenced state; a probe and canary did. |
| 10 SWE-Proof | **Both.** Mechanical gates, plus adversarial LLM auditors whose outputs are re-adjudicated by the verifier. | 26.8% of test-passing patches are overturned. A self-written spec gives no gain; a ground-truth spec lifts 85% to 95–96%. Faithfulness failure 42.5%. "Auditor verdicts are evidence rather than proof." | The attack implementations ship as reproducible evidence. | The attacker role is used to *audit the spec*, not the code, and its output only counts once a mechanical check confirms it. |
| 11 ExecCritic | Cooperative split of roles, mechanically enforced | Base Qwen tests *lower* resolution (61.2% → 57.3%); GPT tests raise it to 65.3%; trained agents reach 72.6%. | The frozen test bundle is a recipe format. Its validity check is a clean failure on clean Base. | Separating the writer of the check from the writer of the fix helps only if the test writer is strong enough. Weak tests hurt. |
| 12 AgentBug-Smith | Neutral benchmark construction | 200 bugs; +10.67–27.56pp over baselines | Fail-on-buggy / pass-on-fixed is the reproduction criterion. Mocks are allowed only at external boundaries. | None directly |
| 13 Test-aware mutants | **Adversarial generator, mechanical oracle** | Mutant survival 87.7% / 79.1% vs 12.2% / 23.0% for baselines vs mutmut 4.4% / 5.7% | The mutant is a small source diff whose verdict is mechanical. | An adversarial prompt finds test-suite gaps that rule-based mutation misses by about an order of magnitude. |
| 14 Traditional criteria | Neutral measurement | Faults are triggered in 32.9 / 38.9 / 32.2% of cases but detected in only about 1–2%. Spec-guided oracles add about 6.6%. Classic mutants do not couple with LLM faults. | Distinguish "triggered" from "detected" when reporting a break. | The bottleneck is the oracle, not the input generator: coverage-style criteria give false comfort. |
| 15 Adversarial Review | Adversarial *reviewers* (debate) | LiveCodeBench: zero-shot = self-refine = single reviewer = 77%; two reviewers 75%; MARS 82%; AR 87%. SWE-PRBench: naive AR has F1 0.457 (false consensus); with evidence-typed disagreement, F1 0.533. | None | Same-model self-checking adds nothing. Disagreement helps only when it must cite evidence. |
| 16 Approval Laundering | Planted environment, benign agent | N = 19–20; Bound-Gap Rate with Wilson CI; argument laundering in 45% of runs; Approval Token evaluated by McNemar over 118 replayed runs | Offline replay of recorded runs works as a cheap re-check. Its blind spot is effects one process level below the recorded fields. | Planted traps without an attacker reveal real failures. |
| 17 BUGSTONE-E2E | The finder is adversarial (vulnerability hunting); validation is mechanical | 644 findings | The two-sided patch test is the strongest reproduction criterion in the slice. It also writes an environment report and restores state between findings. | None directly |
| 18 KEX-bench | Adversarial task, mechanical verifier | 14/25 Linux and 1/20 Windows exploits; 324 verifier-validation runs | Snapshot rollback per attempt; nonces stop a pre-computed result from passing; the verifier was itself tested, including on adversarial and fail-closed cases. | The verifier must be tested against forgery before it is trusted. |
| 19 Chronicle (ABS) | Neutral | 6 incidents; full replay makes zero model calls and is bit-stable over 20 repetitions; cut-point tests catch every mutant that lets the unsafe action through, while a stub-all baseline catches none | Turns a recorded failure into a CI regression test without re-running the model. | None |
| 20 PROCTOR (ABS) | Mechanical guardrails over an LLM judge | 11 failure modes in four classes. One agent read cached answer keys: a 100% pass rate concealed 68% true capability. | Hermetic sandbox; the judge cannot apply its own mutations. | A canary where a perfect score is itself evidence of cheating. Deterministic checks outrank the judge. |
| 21 GTDD (ABS) | **Adversarial tester**, trusted evaluator | Finite-population bounds on false acceptance. On a stateful key-value store, regenerating tests beat one-shot tests. Giving the tester the candidate's source produced "no detectable additional improvement". | A reduced counterexample saved as a regression test is the recipe. | Fresh audits after the candidate is committed control false acceptance. White-box attacking added nothing measurable. |
| 22 Receipts / ECT (ABS) | Mechanical integrity verifiers | Receipts: 1,275/1,280 substitutions detected. ECT: 0/288 unsafe completions vs 252/288 for the critic baseline. | Receipts and certificates are replayable artefacts. | Deterministic binding replaces a critic for "is this claim backed". |

## PATTERNS

1. **An oracle the agent cannot see or write.** A second run, suite or referee sits outside the agent's permissions. Shown by CATCH (6), SaltBench (9), SWE-Proof (10), ExecCritic (11) and PROCTOR (20).
2. **Planted tripwires, canaries and nonces.** These detect forgery passively. They are sound but cover only the planted channels. Shown by HVTB (5), KEX-bench (18), SaltBench canary (9), Approval Laundering (16) and PROCTOR canary cases (20).
3. **A two-sided or fail-to-pass differential artefact as the reproduction unit.** The artefact must fail on one side and pass on the other. Shown by BUGSTONE patch/revert (17), AgentBug-Smith buggy/fixed (12), ExecCritic clean-Base failure (11), SWE-Proof discrimination (10) and Aletheia's paired runs (2).
4. **Restore to one fixed S0 per attempt.** Each attempt starts from a snapshot, fork or reset rather than a long-lived tree. Shown by Aletheia (2), StateFork (3), Planarian (4), ExecCritic (11), BUGSTONE (17) and KEX (18). Only SideKernel (1) is macOS-native, and it shares the directory live by default.
5. **A measured fence, not an assumed one.** Probes and canaries are run before trusting the box, and the harness's own tools are treated as a hole. Shown by SaltBench (9) and SideKernel's capability tests (1). KEX validates its verifier the same way (18).
6. **Separate, then freeze, the author of the check.** The test or spec writer does not write the fix, and the check is frozen before the fix starts. Shown by ExecCritic (11), SaltBench pre-registration (9), PROCTOR's capability-disjoint roles (20) and GTDD's audit after commit (21).
7. **Adversarial generators with mechanical adjudication.** An LLM is told to break something, but only machine-confirmed outputs count. Shown by test-aware mutants (13), SWE-Proof property and attack suites (10), GTDD reduced counterexamples (21) and KEX (18).
8. **Evidence bound to content and replay.** Hash-bound evidence rows and receipts are re-checked by replay instead of trusted. Shown by Assay (8), Receipts/ECT (22), Chronicle (19) and Approval Laundering's offline replay (16).
9. **Cooperative channels beside containment.** The agent can report the problem instead of gaming it, or reviewers must disagree with evidence. Shown by Escalation (7) and Adversarial Review (15).

## ANSWER TO (B) IN MY SLICE

Within this window, most reliable detection of a broken or forged result comes from **mechanical oracles with no attacker role**:
- hidden or unhackable second runs (6);
- frozen, fail-closed test bundles (11);
- referees outside the toolchain with axiom and admit guards (9, 10);
- two-sided differential tests (12, 17);
- leave-one-out reruns (2);
- tripwires and canaries (5, 18, 20);
- signed, hash-bound evidence (8, 22).

These produce findings the agent cannot forge, provided the oracle itself is out of reach and trusted.

The papers are equally consistent on what these oracles do **not** give:
- **Completeness.** Tripwires report a lower bound (5). Planted hacks reveal only known channels. Traditional criteria trigger faults about 33% of the time but detect them about 1–2% (14).
- **Trust in the oracle or spec.** A self-written spec gives no gain and spec faithfulness failure is 42.5% (10). Aletheia assumes oracle integrity (2). SaltBench's referee was unfenced while its docstring claimed a sandbox, and only a probe and canary found that (9).

Where an adversarial role does appear, it is used for one of three jobs:
- to probe the *oracle or spec* rather than the code (10's soundness and completeness attackers; 18's adversarial verifier validation);
- to find test-suite gaps that rule-based mutation misses (13: about 80–88% vs about 5% survival);
- to generate fresh counterexamples after the candidate is committed (21).

In every case the attacker's output counts only after a mechanical re-check. "Auditor verdicts are evidence rather than proof" (10). Assay (8) blocks all its scripted attacks yet still says independent red-teaming is warranted.

Plain reviewer stacks and same-model self-critique add nothing (15: 77% = 77%; two reviewers 75%). Weak test writers make results worse (11: 61.2% → 57.3%). A cooperative escalation channel cuts hacking about fourfold but does not remove the need for an audit (7). GTDD found no measurable gain from giving the tester white-box access (21, abstract only).

Net for this slice: no paper shows an attacker role is *necessary* for reliability on a fixed oracle. Several show it is the only thing in the stack that tests the oracle, spec or fence itself. No paper runs an attacker seat against a cooperative oracle on the same task as a head-to-head comparison.

## GAPS

- **No head-to-head comparison.** No paper compares an attacker role against a non-adversarial verifier, on the same tree and budget, for reliability of the final verdict. Closest: GTDD's (21) policy comparison and Adversarial Review's (15) reviewer counts.
- **Little macOS-native copy-and-replay.** StateFork (3) and Planarian (4) are Linux/CRIU. SideKernel (1) shares the directory live. SaltBench (9) is the only Seatbelt-based setup, and it reports the Claude Code Read-tool gap. Nothing addresses Codex CLI's own sandbox.
- **No standard recipe format.** Artefacts range from test.patch plus JSON contracts (11) and PoC plus environment report (17) to envelope records (19) and receipts (22). None is shared across papers.
- **Thin on metamorphic and property-based testing of LLM code.** Queries returned 0–2 hits in the window. Property-based falsification appears only inside SWE-Proof (10).
- **No certification of defect absence** other than formal specs (Lean/Verus in 9 and 10), which depend on the spec being faithful.
- **Nothing on trees of Markdown rules, shell guards and validators.** Every subject is application code, kernels or benchmarks.
- **Oracle forgery is measured only on planted or known channels** (5, 6, 7). No paper estimates the rate on unplanted channels.
- **Five entries (19–22) are abstract-only.** I have not checked their mechanisms or numbers beyond the abstract.

## SEARCHES

All queries ran against the arXiv API on `abs:` fields with `sortBy=submittedDate`, `sortOrder=descending`, `max_results` 50–100. "Kept" is the number of results with v1 submitted on or after 2026-08-05, before relevance screening. Query 1 ran before the switch from http to https; it returned results. Seven further papers were fetched by `id_list` for abstracts; that fetch is not counted as a query.

| # | Query | Kept |
|---|---|---|
| 1 | `"coding agent" AND sandbox` | 8 |
| 2 | `agent AND sandbox AND isolation` | 23 |
| 3 | `"test oracle" AND LLM` | 6 |
| 4 | `"reward hacking" AND tests AND agent` | 11 |
| 5 | `oracle AND agent AND (forge OR tamper OR "test modification" OR smuggl)` | 5 |
| 6 | `"mutation testing" AND LLM` | 10 |
| 7 | `"metamorphic testing" AND LLM` | 1 |
| 8 | `"property-based testing" AND LLM` | 0 |
| 9 | `adversarial AND verification AND "code generation" AND cooperative` | 0 |
| 10 | `"red team" AND "blue team" AND code` | 1 |
| 11 | `reproducib AND bug AND agent AND "proof of concept"` | 0 |
| 12 | `"bug reproduction" AND agent` | 2 |
| 13 | `"formal verification" AND LLM AND agent` | 7 |
| 14 | `"specification" AND "LLM-generated code" AND verif` | 1 |
| 15 | `"differential testing" AND LLM` | 1 |
| 16 | `"exploit" AND agent AND "proof-of-concept"` | 5 |
| 17 | `"impossible tests" OR ImpossibleBench OR (cheating AND "unit tests" AND agent)` | 1 |
| 18 | `prover AND verifier AND game AND LLM` | 0 |
| 19 | `environment AND reproducible AND "coding agent"` | 9 |
| 20 | `adversarial AND tester AND coder` | 0 |
| 21 | `"LLM-as-a-judge" AND code AND execution AND verif` | 4 |
| 22 | `verifier AND "coding agent" AND tests` | 49 |
| 23 | `certif AND absence AND (bugs OR defects OR vulnerabilities)` | 0 |
| 24 | `fuzzing AND agent AND LLM AND crash` | 0 |
| 25 | `"copy-on-write" OR (snapshot AND agent AND filesystem)` | 6 |
| 26 | `seatbelt OR bubblewrap OR landlock OR gVisor OR firecracker` | 2 |
| 27 | `"test generation" AND adversarial AND LLM` | 2 |
| 28 | `"reward hacking" AND verifier AND code` | 14 |
| 29 | `"proof-of-concept" AND vulnerability AND LLM AND validat` | 0 |
| 30 | `"bug report" AND reproduc AND LLM` | 0 |
| 31 | `hypothesis AND property AND tests AND LLM` | 0 |
| 32 | `spec AND conformance AND agent AND test` | 0 |
| 33 | `"self-verification" AND agent AND code` | 5 |
| 34 | `"oracle problem" AND (LLM OR agent)` | 3 |
| 35 | `replay AND agent AND deterministic AND (trajectory OR trace)` | 15 |
| 36 | `"hidden tests" AND agent AND (leak OR leakage)` | 0 |
| 37 | `"property-based" AND (agent OR "language model")` | 2 |
| 38 | `counterexample AND "coding agent"` | 6 |
| 39 | `canary AND agent AND (sandbox OR exfiltration)` | 2 |

Surfaced but not entered, as off-slice or unread: 2610.03055 hacktrace, 2608.30724 BAITBENCH, 2609.08149 SWE-Bench Pro Verified, 2608.24135 RobustTests, 2609.03955 TCS (two-stage adversarial test generation; PDF fetched, not read), 2608.09799 SpecPath, 2609.12039 Reality Is the Final Verifier, 2610.02569 Pincer, 2609.08371 CapScope, 2610.00850 AuraForge, 2608.10669 REDAgentBench, 2609.32616 CAVE-Bench, 2609.13299 evidence reuse in coding research, 2608.22284 Delta (deep-RL differential testing; off-topic).

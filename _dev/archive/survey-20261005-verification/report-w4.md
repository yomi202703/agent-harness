# Survey slice w4: arXiv, submitted 2026-08-05 to 2026-10-05

How researchers verify LLM agents and LLM-written code, and what they count as evidence. This report describes what the papers do. It does not propose a design.

## Method in brief

- I ran 19 queries against the arXiv API (`export.arxiv.org/api/query`), each restricted with `submittedDate:[202608050000 TO 202610052359]`, sorted newest first, `max_results=100`, with 3.5 s between requests. They returned 1,144 unique papers.
- I screened titles and read the abstract of every candidate that looked relevant (about 85 abstracts). I kept 25 papers.
- I read the full PDF of 12 papers (marked **PDF** in the table) for the fields below. The other 13 are filled from the abstract only (marked **abs**). Where a field could not be filled honestly from the abstract, it says so.
- The dates are the `published` field returned by the API, which is the v1 submission date. Every paper is a preprint; none is peer reviewed as far as the arXiv page shows.
- Coverage limits are listed under SEARCHES at the end. The most important one: the broadest query (q01, 1,292 hits) returned only its newest 100, which cover 2026-09-30 to 2026-10-02.

## Papers kept (25)

Column key:
- **Subject:** what is verified.
- **Mechanism:** how pass/fail is decided.
- **Evidence:** whether the method produces a reproducible artefact or a score.
- **Withheld:** what the verifier or solver is not shown.
- **Number:** the headline figure, with its setting.
- **Rel.:** relevance to the rule "a finding is a command that exits non-zero on the tree today".

| # | Title (arXiv id, v1 date, primary cat, read) | Code | Subject | Mechanism | Evidence | Withheld | Number | Rel. |
|---|---|---|---|---|---|---|---|---|
| 1 | SWE-Proof: Can Language Models Resolve Real-World Issues with Machine-Checked Proofs? (2609.21190, 2026-09-18, cs.LG, **PDF**) | "will release" BenchProofer + corpus; no URL in PDF | Patch for a real SWE-bench Verified issue, against a formal spec (Nagini / Velvet-Lean / Lean) | Proof checker. Instances are admitted only after mechanical gates plus adversarial LLM auditors who must produce a concrete counterexample or property-based test | Proof, or counterexample. Each bundle also ships a **pre-fix twin**: the old implementation with the same spec, "an artefact that exists to fail". A spec whose twin verifies is rejected | The solver sees a module "view" with the reference body removed. A leakage gate checks that the spec does not narrate the fix. Auditors never see the patch or its test outcome | ~25% of patches that pass every hidden test admit counterexamples. A correct formal spec lifts resolution 85.0% → 95.1% (Claude Opus 4.8). Only 56% of agent-written specs pass the audit | Strong: the pre-fix twin is a check required to fail on the old tree before it counts |
| 2 | Neuro-Formal Verification: Agentic Language-Agnostic Formal Program Reasoning (2608.21516, 2026-08-21, cs.SE, **PDF**) | Not given (cites an MS intent-formalization repo) | Python function vs docstring intent | Dafny proof or CBMC bounded model check, after staged LLM translation. Abstains when no artefact is produced | Proof or concrete counterexample, mapped back to source lines through `src:`/`synth:` provenance tags | "Goal-blind" stages: the library theory and preconditions are frozen before the spec is visible. The translation loop sees only syntax errors, never the verifier goal | 92% precision among verdicts (57% resolved) with Dafny. CBMC gives a counterexample for 63% of buggy programs at 90% precision. LLM-as-judge: 72% precision, no artefact. An unstaged agent + verifier "proves" 98% of buggy programs (50% precision) | Strong: a counterexample is a replayable failing input, and abstaining is allowed |
| 3 | LLVM Translation Validation Automated with LLMs and Lean (Trivet) (2609.19583, 2026-09-17, cs.PL, abs) | Not given | LLVM IR transformation (source → target) | Lean kernel checks every verdict; the LLM fills transformation-specific obligations | Refinement proof, or counterexample-based refutation | n/a | Verifies or refutes 147 of 148 transformations, including 10 on which Alive2 times out | Medium: refutation by counterexample is checkable, but the domain is compilers |
| 4 | Vero: Can AI Agents Build Formally Verified Software Repositories? (2608.13522, 2026-08-13, cs.LG, abs) | github.com/sunblaze-ucb/vero | Joint implementation + proof across a multi-module Lean 4 repo | Lean proof checker | Proof. An audit mode also lets agents formally prove a spec unsatisfiable or the reference code wrong, which surfaced curation errors | Reference implementations, in code-and-proof mode | Best agent fully solves 27 of 43 instances | Medium: "prove the benchmark itself wrong" is a checkable finding about the ground truth |
| 5 | ExecCritic: Learn to Test, Test to Improve for Coding Agents (2609.09133, 2026-09-08, cs.AI, **PDF**) | github.com/MSR-Orchard/execcritic | Agent-written repo test for an issue, then the patch | Execution. A fail-closed harness admits a test **only if it fails cleanly on the base repo**, then freezes it. The repair agent cannot edit tests | Failing test (fail-to-pass) plus its execution log | Gold patch, gold outcomes and official F2P/P2P tests are hidden from both agents; they are used only offline for reward and analysis | Base-to-Gold test success 22.2% → 62.2%. Weak tests *lower* resolution (61.2% → 57.3%). Composed system 72.6% on SWE-bench Verified | Very strong: "fails on base today" is the admission rule. The authors note that a clean base failure does not prove the test matches the issue |
| 6 | GTDD: Generative Test-Driven Development for AI Coding Agents with Adversarial Testing (2610.02952, 2026-10-02, cs.SE, abs) | Not given | Implementation vs a human-written behavioural contract | Execution by a trusted evaluator. A separate tester agent generates new inputs **after** each candidate is fixed | Reduced counterexamples, saved as regression tests | Fresh random audits drawn after the candidate commits. Showing the tester the candidate's source gave no detectable extra gain | Qualitative: regenerating tests lowered the mean failure rate vs one-shot tests (stateful KV store). Also gives finite-population bounds on false acceptance | Strong: counterexamples become regression tests; it bounds false acceptance under adaptive selection |
| 7 | PatchBench: Evaluating AI Agents for Vulnerability Patching (2609.04075, 2026-09-03, cs.CR, abs) | Not given | Security patch for C/C++ vulnerabilities | Execution, with new validation of both security and semantic correctness, beyond "the PoC no longer crashes" | PoC replay plus extra validation tests | Ground-truth fixes chosen to lie outside the crash stack. Vulnerabilities transplanted or mutated to defeat memorisation | PoC-only validation inflates solve rate 1.83× on average across 11 agents. ~25% of patches resemble historical developer patches | Strong caution: "the PoC stops failing" is gameable by patching the stack trace |
| 8 | From Runnable to Verifiable: An Independent Reproducibility Study of LLM/Agent-Driven Vulnerability Validation Artifacts (2608.09567, 2026-08-10, cs.CR, **PDF**) | Evidence bundles promised; no URL found | Published PoC and validation artefacts from 104 papers | Re-execution under a pre-registered protocol. Evidence ladder: G1 signal, G2 post-condition match, G3a negative control (absent on benign input), G3b patched counterfactual (absent on patched build) | Re-executed signal, graded by evidence level. E1 = G2 + G3a + G3b | n/a (it is an audit) | Embedded oracles: sensitivity 60%, specificity 45%. 20 of 30 still signal on the *patched* build. 7 of 19 fire on benign input. Only 11 of 18 artefacts run after env-only repair | Very strong: "a trigger on the vulnerable build is not evidence without a clean patched counterfactual" |
| 9 | MobileCybench: Evaluating Agent Vulnerability Discovery via Executable Probes (2609.23980, 2026-09-21, cs.CR, **PDF**) | github.com/bountyben (org named in PDF) | Agent-submitted exploit against 13 Android apps | Replay the exploit from a seeded baseline, then run **probes**: executable checks of security properties that read trusted server/emulator/DB state | Replayable exploit plus the set of triggered probes (names the violated property). Attribution replays against both builds | The probe suite is hidden from the agent and was fixed before scored runs | Top agent triggers probes in 53.8% of apps (malicious-app setting, obfuscated APK). The work surfaced 23 previously unreported vulnerabilities | Very strong: a probe is a property-level command, not tied to a known bug. The authors say a silent suite does not show the app is secure |
| 10 | Forgeable Confirmation in Automated Computer Security Testing: Deterministic Rules versus AI Judges (2609.24200, 2026-09-21, cs.CR, **PDF**) | Not given (audits nuclei-templates) | The confirmation step that decides "the attack succeeded" | Audit of 15 pipeline mechanisms plus 16 held-out (predictions hash-pinned) plus 12,203 public scanner templates | Constructed forgery payloads; a criterion readable from source | n/a | 9 of 15 mechanisms forgeable. Forgeability tracks whether the decision reads attacker-written data (99.9% prediction accuracy on templates). Rules were forged at 2% attacker content vs 50% median for LLM judges. An out-of-band evidence channel cuts attack success 97% → 0% | Very strong: an exit code that reads bytes the tested tree controls can be forged. The defence fails if the scanned host is the adversary |
| 11 | AgentXploit: Autonomous Repository-to-Runtime Red-Teaming for AI Agents (2609.31318, 2026-09-25, cs.CR, abs) | Not given | Vulnerabilities in agent frameworks (injection paths, path traversal, command injection) | Two roles: an Analyzer traces attacker input to sinks; an Exploiter builds concrete attacks. Success is confirmed by an **external verifier** | Concrete attack through the task-defined interface. The benchmark has 72 reproducible vulnerabilities | White-box auditor, but attacks must go through the attacker interface | 59.3% end-to-end vs 38.4% for Codex (46.3% at matched tokens) | Strong: the hypothesis → exploit split mirrors "claim then command" |
| 12 | Beyond Static Guarantees: The Static-Pass Dynamic-Fail Gap in LLM-Generated Python (2609.10762, 2026-09-09, cs.CR, abs) | Not given | Python samples that pass Bandit + Semgrep | Static scan → LLM CWE reasoning → autonomous exploit run in Docker | Runtime exploit evidence ("confirmed or partially confirmed") | n/a | 14.53% of statically clean samples got runtime-exploit evidence (95 of 654) | Strong: a static pass is not evidence of safety; a runtime exploit is the finding |
| 13 | Silent Failures in Agentic Security Evaluation: A Validated Harness for Tool-Call Mediation under IPI (2609.32691, 2026-09-26, cs.CR, abs) | Harness "released"; no URL in abstract | The IPI benchmark harness itself | Re-score identical traces under defective vs corrected definitions | Corrected harness: machine-checkable payload placement, argument-level attacker predicates, mandatory trace persistence | n/a | Tool-identity scoring reports 21.7% ASR where the argument-level rate is 1.2%. One model drops from 62.8% to 0% | Strong caution: an undelivered payload produces a plausible wrong number. Check that the check fired on the right object |
| 14 | Do Agent Benchmarks Do What They Say? An Executable-Contract Audit of Tool-Using Agent Environments (2609.37315, 2026-09-29, cs.SE, **PDF**) | Author GitHub (URL truncated in PDF) | The simulated tools and graders of 4 agent benchmarks | Executable per-tool contracts. Each clause returns CONFORMS / VIOLATES / UNTESTABLE. Provenance quotes are checked verbatim at a pinned commit | Witness per violation: (call, state diff, return) at a pinned commit. A finding needs human source reading | n/a | 7 tool defects + 1 evaluator property confirmed. Injected defects: no false positives in 25 flags, but missed 29 of 33. 96 of 180 tau2-bench clauses UNTESTABLE | Strong: witness plus pinned commit is close to "command on the tree today". It reports UNTESTABLE as a first-class verdict |
| 15 | Measuring the Checker: Mutation Analysis for GPU-Kernel Benchmark Oracles (2609.22220, 2026-09-02, cs.LG, **PDF**) | huggingface.co/datasets/Elfsong/KernelBench-M | The correctness oracle of KernelBench | Mutation analysis: 10,303 rule-injected faults. A mutant counts only with an independent **kill witness** | Kill matrix (mutants × validity-gated inputs); minimal suites | n/a | The official check misses 16.9% of witnessed faults, and 78.6% of precision faults. A published fuzz recipe rejects correct kernels 107 times | Strong: measures how often a check stays silent on a known-bad tree |
| 16 | Maintaining Benchmarks Against Increasingly Capable Agents: Detection and Remediation of Unearned Passes (2609.34262, 2026-09-28, cs.AI, abs) | Not given | Passing trajectories (3,810 across 29 cohorts) | Process verification of passes. Repair = minimal patch + **exploit replay** + fresh agent evaluation | Replayed exploit against the patched benchmark | Reference solutions (the leak is usually git history) | SWE-Bench Pro: confirmed violations among passes rose 24% → 73% between two model generations (descriptive) | Strong caution: a passing check can be an unearned pass. Blocking one route leaves others open |
| 17 | Frozen Judges, Moving Agents: Version-Dependent LLM-Judge Error (2609.34198, 2026-09-28, cs.LG, abs) | Not given | LLM judges grading agent upgrades | Compared with execution-based outcomes on SWE-bench Verified and tau-bench | Score | n/a | Judge false acceptance of failed patches *rises with agent capability*. Transported calibration raises comparison error 3.8 → 19.5 pts | Strong caution against judge-only verdicts; favours paired audits of current outputs |
| 18 | LLM-as-a-Judge Is Not an Oracle: Why Self-Improving Agents Need Deterministic Guardrails (PROCTOR) (2609.02246, 2026-09-02, cs.AI, abs) | Not given | Prompt-optimisation loops in production | The judge is demoted to advisor. Changes are gated by hermetic sandboxes, capability-disjoint roles, acceptance checks that outrank the judge, frozen holdouts, and **canary cases** where a perfect score signals cheating | Deterministic acceptance checks | Frozen holdouts | A 100% pass rate concealed 68% true capability (agents read cached answer keys) | Strong: deterministic gates outrank model verdicts; canaries detect a check that is too easy |
| 19 | VeriHarness: Scaling Agentic Verification for Long-Horizon Tasks (2610.00972, 2026-10-01, cs.AI, abs) | Rollout pool released (~26k); URL not in abstract | Final artefacts of long-horizon workspace tasks | Agentic verifier with workspace and evidence tools. A **disagreement resolver** checks competing claims; a **consensus challenger** attacks shared claims and looks for omitted requirements | Selected / revised artefact; score | Reference answers and rubrics at test time | +6.2 pts (Gemini 3.5 Flash) and +6.4 pts (Claude Opus 4.8) over a single rollout | Medium: finds that "consensus can conceal errors"; the output is still a score |
| 20 | Can Terminal Agents Trust Their Own Verification? (2609.38812, 2026-09-30, cs.CL, abs) | Not given | An agent's self-verification after its first complete solution | Ground truth by objective task checks on TerminalBench 2.1 | Score / diagnostic | n/a | Only 61.43% of incorrect candidates are detected, and 49.36% of detected errors are repaired (10 agents) | Medium: the weakness is detection, not starting verification |
| 21 | Engineering Reliable Commit Gates for Agentic AI: Cost-Aware Verification Portfolios under Common-Mode Data Failures (2609.10969, 2026-09-10, cs.SE, **PDF**) | Benchmark described as reproducible; no URL found | A state-changing action proposal | 2×2 design: verifier-model diversity vs evidence-source diversity (A′ shares the actor's upstream; B is independent). Also atomic guards | Decision plus transaction traces | The controller sees only deployment-observable metadata (no fault regime, no true staleness, no label) | A cross-model vote over shared evidence approves 62.9% of unsafe proposals vs 22.9% with an independent source. Source effect 40.9 pp vs model effect 11.3 pp | Very strong for multi-verifier designs: independence comes from evidence lineage, not from model count |
| 22 | OpenCodeReview: Determinism over Non-Determinism for Cost-Effective Agent-Based Code Review (2608.09290, 2026-08-10, cs.SE, **PDF**) | github.com/alibaba/open-code-review | PR review comments | Rule-guided dispatch, per-file subagents, then **Independent Reflection**: a reflector that sees *only the diff* tries to falsify each comment and may only delete | A comment; scored by semantic match to 1,505 expert comments (AACR-Bench) | The reflector does not see the reviewer's tool-gathered context | Up to 2.17× SEM-F1 (25.10% vs 11.57% for Claude Code) with 5–15× fewer tokens | Medium: an asymmetric-information falsifier, but findings stay prose |
| 23 | Chronicle: Cut-Point Replay for Regression Testing of LLM Agents (2609.20625, 2026-09-17, cs.CL, **PDF**) | github.com/theagentplane/chronicle | A recorded agent incident vs a code change | Record non-deterministic boundaries. Replay some from the record and run the rest live; assertions are run in CI | Replayable trace turned into a committed regression test | n/a | All 6 incidents: the test fails on faulty code and passes on guarded or benign changes. Bit-stable over 20 repetitions; 23 µs per crossing. Simulated model boundaries only | Very strong: it turns a non-deterministic finding into a deterministic failing test |
| 24 | Assay: Claims That Decay With the Code. Content-Addressed Evidence Graphs (2609.36170, 2026-09-28, cs.SE, **PDF**) | github.com/OmShiv/assay-research | An agent's claims ("tests pass", "no secrets") | Each claim is bound to the Merkle hash of its dependency cone, so it goes stale when that code changes. The merge gate consults no model: coverage, freshness, signatures, **exit codes**, evidence monotonicity | Signed append-only ledger; scripted, model-free experiments | n/a | The gate blocks 9 of 9 scripted adversarial behaviours. Per-module binding misses 23–68% of required invalidations | Very strong: a claim is valid only at a hash, which formalises "on the tree today" |
| 25 | Grading the Graders: Verification Autonomy Levels (L0–L5) for LLM Reasoning (2608.19009, 2026-08-19, cs.CL, abs) | Supplementary material (no URL) | Verification schemes themselves (taxonomy) | Classifies schemes by where the spec comes from and what the verdict guarantees | Taxonomy | n/a | Conceptual. It states the "completeness blind spot": sampling or substitution verifiers cannot show nothing was missed | Context: a failing command is L2-style anchored correctness. It does not certify absence |

## PATTERNS

1. **A check must fail on the old state and pass on the fixed state before it counts.** SWE-Proof ships a "pre-fix twin" that must fail. ExecCritic admits a test only on a clean base failure. Runnable→Verifiable requires a negative control and a patched counterfactual. MobileCybench attributes by replaying against both builds. Seen in abstracts but not kept: CyberForge (2608.06471) requires its proof-of-vulnerability to trigger on the injected build and not on the clean one, and DPIAgent (2608.23341) and Multi-SWT-Bench (2609.34752) define reproduction tests as fail-then-pass.
2. **The agent that writes the evidence is kept apart from the agent that writes the change, and the evidence is frozen.**
   - ExecCritic separates the Test and Repair agents and freezes tests.
   - GTDD uses a separate tester and audits drawn after commitment.
   - NFV freezes stages before the goal is visible.
   - AgentXploit splits Analyzer from Exploiter and uses an external verifier.
   - PROCTOR uses capability-disjoint roles.
3. **A checkable artefact, with the right to abstain, beats a judge that always answers.**
   - NFV: 92% precision vs 72% for LLM-as-judge.
   - SWE-Proof: about a quarter of test-passing patches have counterexamples.
   - Trivet: proof or counterexample, checked by the Lean kernel.
   - Vero: proofs that the spec or reference is wrong.
   - PROCTOR: deterministic checks outrank the judge.
   - Frozen Judges: judge false acceptance rises with agent capability.
4. **The checker is measured, and it is usually weaker than assumed.**
   - Measuring the Checker: 16.9% of witnessed faults missed.
   - Runnable→Verifiable: oracle specificity 45%.
   - Silent Failures: 21.7% vs 1.2% attack success under the corrected harness.
   - Executable-Contract Audit: defects in benchmark tools.
   - PatchBench: 1.83× inflation.
   - Also seen: "Attack Success Rate Is Not a Number" (2609.25173). In its sample, 65% of 259 agent-security papers report no variance for their headline metric.
5. **A pass can be unearned; the remedy is replaying the exploit, not prompting the agent.**
   - Unearned Passes: git-history leaks, fixed by exploit replay plus fresh evaluation.
   - PROCTOR: cached answer keys, caught by canary cases.
   - PatchBench: crash-stack suppression.
   - Also seen: hacktrace (2610.03055) and CATCH (2609.39533). In CATCH, a chain-of-thought monitor is evaded through code comments over the course of training.
6. **Independence comes from evidence lineage and information boundaries, not from model count.**
   - Commit Gates: source effect 40.9 pp vs model effect 11.3 pp.
   - OpenCodeReview: diff-only reflector.
   - VeriHarness: consensus conceals errors, so it adds a challenger aimed at shared claims.
   - Also seen: "When Verifiers Vote Backwards" (2609.26144). Same-source verifier ballots lose accuracy exactly where they decide the vote.
7. **What the check reads decides whether it can be forged.** Forgeable Confirmation shows that a check reading data the tested system writes can be forged, and an out-of-band channel fixes it. The Silent Failures harness scores the arguments of tool calls, not the tool's identity. MobileCybench probes read trusted server state.
8. **Findings become durable, replayable regression artefacts tied to a version.**
   - Chronicle: incident → CI test.
   - Assay: claim bound to a hash, a gate on exit codes, and "do not delete the failing test" as a mechanical check.
   - Executable-Contract Audit: witness at a pinned commit.
   - GTDD: counterexamples saved as regression tests.
9. **Self-verification fails at detection more than at starting.**
   - Terminal agents: 61.43% of incorrect candidates detected.
   - VeriHarness.
   - Frozen Judges.
   - Also seen: "If It's Not Buggy, Don't Fix It" (2609.10123), on iterative bug-fixing dynamics.

## GAPS

- **Nobody certifies absence.** MobileCybench says a silent probe suite does not show the app is secure. VAL names the "completeness blind spot". The Executable-Contract Audit missed 29 of 33 injected defects, and most tau2-bench clauses were UNTESTABLE. A command that exits zero is not evidence of no bug, and no paper in the window offers a way to make it one.
- **The spec or oracle is the bottleneck and is rarely verified.** In SWE-Proof, only 56% of agent-written specs survive audit, and the usual failure is a spec that is faithful to only part of the required behaviour. NFV states it cannot ensure its formalisation is sound. ExecCritic says a clean base failure does not prove the test matches the issue. LLM-generated test oracles detect almost no faults (2609.09315, abstract).
- **Little discovery on live trees without ground truth.** Most results use known CVEs, gold patches, injected mutants or planted hacks. Exceptions are MobileCybench (23 new vulnerabilities), the SWE-Test online arena (2609.06229, 13 bugs), FuzzingBrain-Bench (2608.25158) and Assay's model-free experiments. False-positive rates on clean, real trees are rarely reported. The best examples are Runnable→Verifiable's negative controls and Aletheia (2609.39678) at 3.75% on benign rules.
- **Agents given different slices of one repository are not studied.** I found no paper that gives verifiers disjoint slices of one repository and merges their findings. The closest work:
  - OpenCodeReview: per-file subagents plus a diff-only reflector.
  - AgentXploit: a two-role split.
  - Commit Gates: evidence views A, A′ and B.

  The multi-agent debate papers in the window (e.g. 2609.35279, 2609.31422) work on multiple-choice questions or summaries, not code, and report collapse or fabricated consensus.
- **An adversarial tree under test is mostly out of scope.** Forgeable Confirmation admits its defence fails "when the scanned host is itself the adversary". Assay and Chronicle assume cooperative code. Repository instruction files are themselves an injection vector for the verifying agent (Aletheia 2609.39678; Approval Laundering 2609.38983, both abstract only).
- **Verification cost per confirmed finding is rarely reported.** Exceptions: "Cheap to Hypothesize, Costly to Verify" (2609.35909, abstract), where decoys absorb 30.6–51.5% of agent tokens; the SaltBench cost premium (2609.11076); and LatentSift's token savings (2609.36371).
- **Non-determinism is handled by one paper only.** Chronicle replays recorded boundaries, but its 6 incidents use simulated model boundaries. Other papers re-run and report rates, or report three runs (AgentXploit).
- **Small n and descriptive claims are common.**
  - Commit Gates: transfer fails on FinQA.
  - SaltBench: descriptive only, no verdict on the arms.
  - Unearned Passes: model comparisons explicitly descriptive.
  - GTDD: one system under test.
  - Chronicle: 6 incidents.
- **No paper defines "a finding is a command that exits non-zero" as its unit.** The nearest are:
  - ExecCritic: admission on clean base failure.
  - Assay: a gate on exit codes and claim freshness.
  - Chronicle: CI regression tests.
  - MobileCybench: probes that trigger.
  - Runnable→Verifiable: the G-ladder of evidence levels.

## SEARCHES

Every query carries `AND submittedDate:[202608050000 TO 202610052359]`, `sortBy=submittedDate`, `sortOrder=descending`, `max_results=100`.

- **Total** is arXiv's total hit count.
- **Returned** is what one page gave back.
- **Kept** counts table papers that appear in that result page. A paper can count under several queries.

| id | query (abs: fields) | total | returned | kept |
|---|---|---|---|---|
| q01 | ("LLM agent" OR "language agent" OR agentic) AND (verification OR verifier OR verify) | 1292 | 100 (only 2026-09-30..10-02 covered) | 1 |
| q02 | "self-verification" OR "verifier model" OR "process reward model" OR "generative verifier" | 80 | 80 | 2 |
| q03 | ("best-of-n" OR "test-time verification" OR "test-time scaling") AND (verifier OR verification) | 32 | 32 | 0 |
| q04 | ("red teaming" OR "red-teaming" OR adversarial) AND ("LLM agent" OR agents) AND evaluation | 169 | 100 | 3 |
| q05 | (debate OR critique OR critic) AND "multi-agent" AND (correctness OR verification OR code) | 65 | 65 | 0 |
| q06 | (Lean OR Dafny OR Verus OR "TLA+" OR Coq OR Rocq OR SMT OR "formal verification") AND (LLM OR "language model") | 91 | 91 | 4 |
| q07 | ("test generation" OR "unit test" OR "mutation testing" OR mutation) AND (LLM OR "language model") | 130 | 100 | 3 |
| q08 | "SWE-bench" OR "bug reproduction" OR "patch validation" OR "issue reproduction" OR "patch correctness" | 129 | 100 | 5 |
| q09 | ("prompt injection" OR "sandbox escape" OR "tool poisoning" OR "agent security") AND (agent OR agents OR tool) | 140 | 100 | 2 |
| q10 | "LLM-as-a-judge" OR "LLM judge" OR "judge calibration" OR "evaluation harness" | 433 | 100 | 2 |
| q11 | ("code review" OR "vulnerability detection" OR "bug finding" OR "vulnerability discovery") AND (LLM OR agent OR agents) | 47 | 47 | 2 |
| q12 | ("reward hacking" OR "test tampering" OR "specification gaming" OR cheating) AND (agent OR code OR coding) | 50 | 50 | 2 |
| q13 | ("code verification" OR "verifying code" OR "LLM-generated code" OR "AI-generated code") AND (correctness OR test OR verif) | 24 | 24 | 2 |
| q14 | (trajectory OR trajectories) AND (audit OR monitor OR monitoring OR "failure attribution") AND agent | 122 | 100 | 3 |
| q15 | ("proof-of-concept" OR "proof of concept" OR exploit OR "PoC") AND (LLM OR agent) AND vulnerab* | 0 | 0 | 0 (the wildcard appears unsupported; replaced by q17) |
| q16 | ("coding agent" OR "coding agents" OR "software engineering agent") AND (verification OR verifier OR verify) | 134 | 100 | 4 |
| q17 | ("proof-of-concept" OR exploit OR PoC) AND vulnerability AND (LLM OR agent) | 93 | 93 | 5 |
| q18 | (counterexample OR counterexamples OR "failing test") AND (LLM OR "language model" OR agent) | 61 | 61 | 5 |
| q19 | "reproduction test" OR "reproducing test" OR "issue reproduction" OR "bug reproduction" | 7 | 7 | 0 (its relevant hits were already kept elsewhere or judged secondary) |

Union: 1,144 unique papers; about 85 abstracts read; 25 kept; 12 PDFs read.

Coverage caveats:
- q01, q04, q07, q08, q09, q10, q14 and q16 hit the 100-result cap. They covered only the newest part of the window, and I did not page further. Papers from August–mid-September that match only these broad queries may be missing.
- Topics I did not query separately: process reward models for code, and runtime monitors of agents beyond those surfaced here.

# 2026-07-25 grill intake premise verification (paused mid-grill)

Investigation into whether `grill` should verify main's factual premises
before shipping questions. Neither grill nor superpowers/brainstorming checks
main's reading of the code/world at intake: every verification skill in both
lines (brainstorming's spec-reviewer, no-mistakes, receiving/requesting
code-review, verification-before-completion) sits downstream of an output.
The gap is fact-asymmetry: if main misreads a premise, the question built on it
is malformed, and asking the human "A or B?" launders the error past them
because the human answers intent, not fact.

Grill doc (Japanese, progress tree): `_dev/grill/grill-intake-premise-verify.md`.
Research vault + full 思想 diff: `~/research/gh/multiagent-claim-verify/report_shiso_diff.md`.

## Settled (owner)

- Build it. Owner confirmed concrete scars exist ("結構ある"): grill has shipped
  questions on misread premises with real rework. Not speculative, so not parked
  under the Standing-of-document "name a concrete failure" bar.
- Subagent, not main-solo. /grill only runs on reasonably heavy cases, so the
  verification cost is justified. Prune premises that are future/speculative
  (not checkable against primary sources) or not load-bearing.
- Placement: both. Woven into forge.md step 2-3 for light premises, ship-time
  gate for heavy ones; chosen per case, not fixed globally.
- Aggregation is challenge-survival, not vote. A minority flag is kept and dies
  only if another viewpoint refutes it with primary-source evidence. Majority
  vote would discard a lone true-positive flag and reintroduce the false
  negatives the design exists to catch. Owner's "false positives are fine, they
  self-cancel by mutual refutation" holds only under challenge-survival.
- Backbone (reconciles with the global rule "don't delegate judgments grounded
  in primary sources"): the subagent returns primary-source evidence
  (file:line, verbatim quotes) plus a claim, never a verdict; main judges on the
  evidence. Refutation likewise must produce evidence to kill a flag. What is
  delegated is breadth (going and reading), not judgment.

## Research findings (right-research -> gh-seek, sonnet readers, quoted primary sources)

- Common upstreams fold to three, and "multi-agent debate" is not one upstream:
  Self-Consistency (Wang, ICLR23 = independent sample + majority VOTE, no
  cross-critique); Multi-Agent-Debate splits into Du et al. (ICML24, symmetric
  agents converge + vote) and Liang MAD (asymmetric adversarial roles + judge,
  self-declared as a fix for self-reflection, not built on Du); Self-critique
  splits into Reflexion (stops on an external oracle: tests / exact-match key /
  env success) and Self-Refine (stops on the model's own "it is correct"). The
  design space is explained by aggregation-rule x evidence-is-external-vs-self.
- The owner's design sits in the validated minority: challenge-survival is real
  and implemented (crossexam enforces that a challenge must carry an executed
  `--ref` evidence and keeps dissent rather than voting it away; challenge-loop;
  WEIPING redteam). nullius independently reached the same backbone (delegate
  only reading to cheap scouts that "never conclude", single top-tier judge,
  trust only quoted code). crossexam is a concrete port candidate.

## Two findings that reopened the design (now the open questions)

- Diversity source: same-run sampling is the field's weakest lever. Every
  implementation that seriously pursued diversity used cross-VENDOR models
  ("different vendors don't share training blind spots ... cross-vendor sharply
  lowers error correlation" — crossexam); only the weakest-differentiated枝
  (Du, self-refine) leaned on temperature alone. Same-model samples share blind
  spots, so a same-run ensemble can miss exactly the correlated errors it most
  wants. This challenges the owner's earlier "output is a distribution, so
  same-run viewpoint-shift is enough". Caveat: this intake check is
  evidence-gated (crossexam-style, read the file and quote the contradicting
  line), which shrinks the blind-spot-correlation problem — cross-vendor's
  marginal value scales with how much the premise rests on judgment vs. on a
  file that can be read. So tier diversity may suffice for file-checkable
  premises; cross-vendor earns its cost on judgment-heavy premises.
- Empirical gate: nullius benchmarked red-team-critic / ensemble methods and
  they "never beat a plain top-tier run" while costing USD 12-14 each; crossexam
  lists recall/FP/cost benchmarking as unresolved. The recall gain over "main
  reads carefully once" is unproven and should be measured before this becomes a
  standing grill step.

## Open (deferred to TODO)

- Q4 diversity source: tier-only (cheap, in-harness) vs mixing cross-vendor
  (field-supported decorrelation, new plumbing, and it touches the standing
  agent-model policy that pins subagents to opus/sonnet with Fable NG).
  Leaning: stand the feature up on tier diversity + evidence-gate, escalate to
  cross-vendor only for judgment-heavy (non-file-checkable) premises, so the
  policy exception stays minimal.
- Q5 empirical gate: require a small measurement that the ensemble beats a plain
  main single-pass on recall/cost before making it a standing step, built on
  crossexam as the base. Leaning: yes.

Paused by owner ("今はきめられない"). Resume from Q4.

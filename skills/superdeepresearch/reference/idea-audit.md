# idea-audit

The mandatory per-cycle adversarial sweep on idea candidates. It closes the
generation-side hole: source-side claims have the promotion gate
(unrefuted_load_bearing → gate switch), but nothing forced idea candidates
through an adversarial pass. Measured on real data (query-generation vault cycle
2): the agent that generated three ideas surfaced zero of its own bugs; a
separate adversarial executor found all three. Self-inspection is where laziness
hides. A separate executor + a required artifact + a machine signal is the
forcing function.

## What it is (and is not)
- It is an active adversarial SWEEP, not a checklist of self-doubt. The auditor
  reads the idea candidate hunting for a breaking condition, but the sweep is
  two-sided: if it instead finds evidence that strengthens the idea, it records
  that. The output is one of three values, not a pass/fail.
- It is NON-BLOCKING. It enriches a candidate; it never blocks the candidate's
  existence. Speculation stays cheap (idea-yield inversion). The gate that DOES
  block is the adoption-time promotion gate (full refutation for load-bearing,
  promotion-gate.md) ── audit is its cheap candidate-stage counterpart, not a
  replacement.
- It runs every cycle, on every idea candidate created or updated that cycle.
  Backfilled candidates (already audited in a past cycle) do not re-run unless
  updated.

## Independence (the core rule)
- The auditor MUST be a separate executor from whatever generated the idea.
  Inline self-audit (the generator auditing its own idea) is structurally
  forbidden and does not count. The `audited_by` frontmatter field records that
  separation (e.g. `separate-adversarial-opus`); an idea whose `audited_by`
  marks its own generator is treated as unaudited.
- The auditor is opus, pinned explicitly (never inherit Fable). It may read
  ideas/ (unlike projection/query executors) because its job is to read this
  idea adversarially ── but it is still a different executor from the generator.

## The three values
Settled into the idea's `audit` frontmatter (vault-schema.md):
- `guarded`: a breaking condition was found. Fold a guard into the idea page
  (the condition under which it fails, and the narrowed scope where it still
  holds). The idea stays `candidate`, now hardened. This is the common outcome.
- `strengthened`: no fatal break; the sweep surfaced supporting evidence instead.
  Record that evidence on the page. The idea stays `candidate`, better-grounded.
  A single `strengthened` is the proof that the two-sided sweep works (it can add
  support, not only subtract).
- `killed`: a fatal breaking condition ── the idea's core does not survive the
  owner's constraint set. Move `status` to `rejected` and log the kill reason to
  the vault decisions ledger (prevents re-proposal, symmetric to a killed-donor).

## Auditor prompt craft (the four rules; global reference/llm-executor-prompts.md)
1. No prompt-induced bias. Do not tell the auditor the idea is good, load-bearing,
   or the owner's favorite; do not frame the expected outcome. State the task
   neutrally: find the condition under which this mechanism breaks in the owner's
   environment; if you instead find evidence it holds, record that.
2. Eval integrity. Do not feed the auditor our own conclusion about the idea, the
   projection-survival tally, or any "expected verdict". Give it the idea page,
   its seeds, and the constraint set ── nothing that reveals what we hope it says.
3. No overfitting. Do not encode "idea X → killed" pairs or a target kill rate.
   Keep any example abstract (one at most).
4. Termination and verification spec. Define done: return exactly one of
   {guarded, strengthened, killed} with (for guarded) the breaking condition +
   the guard text, (for strengthened) the supporting evidence, (for killed) the
   fatal condition. Allowed inputs: the idea page + seeds + constraint set. On a
   read failure, return the value `blocked` with what was unreachable rather than
   guessing. Positive alternative for every prohibition (e.g. instead of "do not
   pass abstract ideas", state "audit at the seed grounding recorded; note if the
   seed is too thin to audit").

## Machine signal and reporting
- gaps.py emits `unaudited_idea_candidate` (status candidate + no `audit`
  record). It is symmetric to source `refute` / `unrefuted_load_bearing` but is
  NON-blocking and NOT counted into `frontier_size`. Audited candidates drop off
  the list.
- The cycle report's `idea audit` line and the next P0 frontier list the
  unaudited remainder. gate.py never blocks on idea audit (Q1=A). Three
  consecutive cycles of all-`killed` is a signal to re-examine donor quality or
  the auditor's adversarial strength (send to grill), not normal churn.

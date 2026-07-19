# promotion-gate

The promotion gate to load-bearing. The doctrine (scope, assumption-audit, primary acquisition, deep-strict refutation) is all in SKILL.md, but prose procedures get skipped in the heat of execution. So make it a gate that blocks progress, plus machine signals.

## When to pass it
- Before making a claim/source load-bearing (a premise conclusions depend on).
- Before a convergence declaration, a big conclusion, or a recommendation to the owner.

## Four conditions (all required)
0. Every claim carries a quote that is actually in the original (reference/vault-schema.md "Quoted citation"). This is condition ZERO because it is the only one the machine can re-derive: conditions 1-3 below are fields an executor writes about itself. `scripts/quotes.py` re-checks each verbatim span against the localized original; `quote_not_found` means the claim was written from memory, not read off the primary. A claim you cannot locate in the original does not clear this gate at any grounding level.
1. grounding ≥ pdf-full / code-read (on the canonical grounding ladder in reference/vault-schema.md; `pdf_read` and below do not clear it). arxiv = the full text at `raw/arxiv/<id>.md`, HF/GitHub = clone-read. There is no abstract-level rung to promote from (`abstract` was removed from the ladder: the full text is local, so it described a choice not to open a file already at hand). Localization itself (arxiv = save PDF / HF and GitHub = clone) is the unconditional invariant at ingest time and does not wait for a load-bearing judgment ── what this condition checks is how far the locally held original has been read (grounding). The trawl receipt's `localization` value (`pdf-saved:<path>` / `cloned:<path>` / `unavailable:<reason>`) is the canonical string to paste into the frontmatter `localization` field; do not hand-write a path.
2. It went through a refutation pass and survived (refute-before-trust). deep-strict adversarial + per-claim grounding. Optimism and pessimism can both be inflated when a claim is taken from a summary; only the original text separates robust conclusions from fragile numbers. Only surviving claims become load-bearing.
3. Framing premises are surfaced in the assumptions register. No load-bearing on assumptions the owner has not committed to. Reversals persist via `superseded_by` (method) / register updates, not rewrites.

## The refute field (a record so machines can measure)
After running a refutation pass, record the result in the source's frontmatter:
- `refute: survived` withstood refutation without overturning. May be load-bearing.
- `refute: weakened` partly exaggerated/conditional. Lower the verdict or state the conditions in the body.
- `refute: refuted` overturned. Remove from load-bearing; superseded/out-of-scope.
- No record = refutation not run. With inbound≥2, `unrefuted_load_bearing` fires.
- `refute_by:` REQUIRED whenever `refute` is set ── names the SEPARATE executor that settled the verdict (the phase-close principle: a phase closes only on a separate executor's artifact). Without it, a self-stamp and a separate-executor verdict are indistinguishable after the fact. Machine check: `refute_missing_provenance` (gaps.py) + lint's `refute_no_provenance`.

## Fanout-independent invariant (a positive claim needs primary grounding)
The `unrefuted_load_bearing` / `assumption_risk` machine signals only fire at inbound≥2, so a LOW-fanout node can carry `verdict: confirmed` or `refute: survived` on weak grounding and pass unseen. That is a real hole (a confirmed+survived node at inbound<2 grounded on nothing primary). So one invariant does NOT gate on fanout:
- `verdict: confirmed` requires grounding ≥ `pdf_read`/`code-read` (no confirmed from a summary).
- `refute: survived` requires grounding ≥ `pdf_read`/`code-read` (a refutation pass cannot be *survived* without the original ── it was never run).
Violation → machine signal `grounding_claim_violation` (gaps.py), which the gate turns into a `switch` (re-ground, or re-grade to `verdict: reference` if the source carries no own result). Fix by reading the localized original to primary depth, or by re-grading; never by leaving the label.

## Machine gate (not executor discretion)
Before a big conclusion / convergence declaration, always run:

    python3 scripts/gaps.py --vault <v>

Confirm the following are empty or explicitly dispositioned. Never declare convergence while non-empty:
- `assumption_risk` (weak grounding × dependency): raise to primary.
- `missing_grounding` (depended on but grounding unset): write the grounding.
- `unrefuted_load_bearing` (depended on, no `refute` record): send to a refutation sweep; survivors get `refute: survived`.
- `grounding_claim_violation` (fanout-independent: `confirmed`/`survived` on non-primary grounding): re-ground to primary depth or re-grade to `reference`. This one is checked regardless of inbound, so it also blocks a big conclusion built on a low-fanout confirmed-from-abstract node.
- `quote_not_found` (a cited span that is not in the original): the strongest signal here, because it is re-derived rather than self-reported. Re-open the original and re-quote, or withdraw the claim. Never "fix" it by loosening the quote until it matches something.
- `claim_without_quote` (a ledger line with no quote) / `quote_unresolvable` (the original cannot be resolved, e.g. a clone quote missing its `q@<path>`): fill the citation.
- `unlocalized` (a source whose original is not localized): a primary-acquisition violation. arxiv = save the PDF / HF and GitHub = clone, then fill `localization`. If unreachable, state `unavailable:<reason>` (cannot be load-bearing).
- `refute_missing_provenance` (a settled `refute` with no `refute_by`): a phase-close-audit signal. Reported (and lint-surfaced) as backfill; not yet a hard convergence block, so legacy nodes do not wall the loop ── flip it into the pre-conclusion guard (gate_rules.json) once backfilled.

## Caution (the register surfaces; it is not a scorer)
The assumptions register and the disconfirmation discipline exist to make belief-incongruent premises visible. Do not turn them into a scoring machine that auto-eliminates the candidate with the most refutations ── refutation-count elimination diverges from Bayes under non-uniform priors and induces base-rate neglect, a known failure (empirical evaluations of ACH). A few cited refutations suffice; they do not override priors. Past pinnings (premises nobody committed to) may not even be nodes and cannot be caught by machine, so run condition 3's judgment layer (P5 critic + the Scope section) alongside the machine signals.

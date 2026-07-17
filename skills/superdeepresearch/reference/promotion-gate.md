# promotion-gate

The promotion gate to load-bearing. The doctrine (scope, assumption-audit, primary acquisition, deep-strict refutation) is all in SKILL.md, but prose procedures get skipped in the heat of execution. So make it a gate that blocks progress, plus machine signals.

## When to pass it
- Before making a claim/source load-bearing (a premise conclusions depend on).
- Before a convergence declaration, a big conclusion, or a recommendation to the owner.

## Three conditions (all required)
1. grounding ≥ pdf-full / code-read (on the canonical grounding ladder in reference/vault-schema.md; `pdf_read` and below do not clear it). Abstract-level load-bearing is not allowed (SKILL "Primary-acquisition discipline"). arxiv = PDF body, HF/GitHub = clone-read. Localization itself (arxiv = save PDF / HF and GitHub = clone) is the unconditional invariant at ingest time and does not wait for a load-bearing judgment ── what this condition checks is how far the locally held original has been read (grounding). The trawl receipt's `localization` value (`pdf-saved:<path>` / `cloned:<path>` / `unavailable:<reason>`) is the canonical string to paste into the frontmatter `localization` field; do not hand-write a path.
2. It went through a refutation pass and survived (refute-before-trust). deep-strict adversarial + per-claim grounding. Optimism and pessimism can both be inflated when abstract-sourced; only the original text separates robust conclusions from fragile numbers. Only surviving claims become load-bearing.
3. Framing premises are surfaced in the assumptions register. No load-bearing on assumptions the owner has not committed to. Reversals persist via `superseded_by` (method) / register updates, not rewrites.

## The refute field (a record so machines can measure)
After running a refutation pass, record the result in the source's frontmatter:
- `refute: survived` withstood refutation without overturning. May be load-bearing.
- `refute: weakened` partly exaggerated/conditional. Lower the verdict or state the conditions in the body.
- `refute: refuted` overturned. Remove from load-bearing; superseded/out-of-scope.
- No record = refutation not run. With inbound≥2, the gate is not passed.

## Machine gate (not executor discretion)
Before a big conclusion / convergence declaration, always run:

    python3 scripts/gaps.py --vault <v>

Confirm the following four are empty or explicitly dispositioned. Never declare convergence while non-empty:
- `assumption_risk` (weak grounding × dependency): raise to primary.
- `missing_grounding` (depended on but grounding unset): write the grounding.
- `unrefuted_load_bearing` (depended on, no `refute` record): send to a refutation sweep; survivors get `refute: survived`.
- `unlocalized` (a source whose original is not localized): a primary-acquisition violation. arxiv = save the PDF / HF and GitHub = clone, then fill `localization`. If unreachable, state `unavailable:<reason>` (cannot be load-bearing).

## Caution (the register surfaces; it is not a scorer)
The assumptions register and the disconfirmation discipline exist to make belief-incongruent premises visible. Do not turn them into a scoring machine that auto-eliminates the candidate with the most refutations ── refutation-count elimination diverges from Bayes under non-uniform priors and induces base-rate neglect, a known failure (empirical evaluations of ACH). A few cited refutations suffice; they do not override priors. Past pinnings (premises nobody committed to) may not even be nodes and cannot be caught by machine, so run condition 3's judgment layer (P5 critic + the Scope section) alongside the machine signals.

# donor-projection

Project mechanisms from other fields (donors) onto the topic's constraints and decide adopt/kill. Donors are the main source of ideas; take them from other fields, not from past cases.

## Donor nodes
`donors/<slug>.md` is an idea-source mechanism from another field; it is not evidence. Frontmatter: type: donor, field (origin field), mechanism. Body: the core of the mechanism and why it might apply to this topic. Donors are discovered via cross-domain search (WebSearch fan-out).

## Two donor slices (near / far)
Donors come from two slices, and a cycle draws from both ── never both from one slice:
- near = fresh in-domain mechanisms: recent agent-domain papers (the harvest recent-arrivals slice plus WebSearch). Tradeoff: high transplant fit (already in the topic's idiom, low projection distance) but lower novelty ── it can drift toward the echo chamber if it becomes the only slice.
- far = other-field mechanisms: a mechanism from a genuinely different field. Tradeoff: high novelty and the strongest echo-chamber breaker, but higher projection mortality (more constraints to violate) and more work to find the in-field version.
Allocation between the slices leans by measured idea yield (projection survival, and downstream owner adoption) with a floor on each ── never zero either. Zeroing far collapses into the echo chamber; zeroing near starves the loop of transplantable-today mechanisms.

## Projection lens
The constraint set you project against is the owner's environment reality: personal setup, the existing skills, a single Mac ── not an abstract or industrial deployment. An idea is a mechanism that survives THAT constraint set. Hand donor mechanism M to opus and ask: does this constraint set admit a version of M; where does it break (which constraints does it violate); what is the in-field version (the concrete form)? If it survives, promote it to idea candidate and write a new page in ideas/. If it dies, record it as a killed-donor in the decisions ledger (prevents re-proposal; do not accumulate won't-dos in TODO).

## Mandatory per-cycle minimum
Projection is not optional. Every cycle projects at least 2 donor mechanisms (drawn across both slices), and each projection terminates in exactly one artifact: an ideas/ page (survived) or a killed-donor decisions entry (died). A cycle with zero projections has skipped the primary deliverable. The killed-donor ledger is unchanged ── same append-only decisions entry, same re-proposal guard.

## Bias prevention
Never let the projection executor read the existing ideas/. Reading them makes it converge on our own answers, circularly. The executor sees only the donor and the concept layer (constraints) and projects independently. After survive/die, main cross-checks against existing ideas.

## Examples
vision→audio (transplanting cross-attention), protein→design rules (argmax selection breaks lossless), 1990s speech cache→drafter. Each is a cross-field donor that survived constraint projection.

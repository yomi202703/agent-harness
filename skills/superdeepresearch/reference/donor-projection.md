# donor-projection

Project mechanisms from other fields (donors) onto the topic's constraints and decide adopt/kill. Donors are the main source of ideas; take them from other fields, not from past cases.

## Donor nodes
`donors/<slug>.md` is an idea-source mechanism from another field; it is not evidence. Frontmatter: type: donor, field (origin field), mechanism. Body: the core of the mechanism and why it might apply to this topic. Donors are discovered via the zeitgeist firehose and cross-domain search.

## Projection lens
Hand donor mechanism M to opus and ask: does this topic's constraint set admit a version of M; where does it break (which constraints does it violate); what is the in-field version (the concrete form)? If it survives, promote it to idea candidate and write a new page in ideas/. If it dies, record it as a killed-donor in the decisions ledger (prevents re-proposal; do not accumulate won't-dos in TODO).

## Bias prevention
Never let the projection executor read the existing ideas/. Reading them makes it converge on our own answers, circularly. The executor sees only the donor and the concept layer (constraints) and projects independently. After survive/die, main cross-checks against existing ideas.

## Examples
vision→audio (transplanting cross-attention), protein→design rules (argmax selection breaks lossless), 1990s speech cache→drafter. Each is a cross-field donor that survived constraint projection.

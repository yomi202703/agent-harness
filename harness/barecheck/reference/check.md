# The bare check

For an investigation, `harness/barecheck/scripts/bare.py` sends the part under
"Investigation review", the Spec writing rules and the current Spec in a fresh
session.

## Investigation review

Review the current Spec supplied at the end of this prompt. Use it as your
sole repository material and the source of settled design and scope decisions.
Treat each exclusion under `## Non-goals` as settled. If a Scope item requires
an excluded behaviour, report the contradiction in the Scope item. Treat
`## Follow-ups` as later work.

Search the web for how comparable work is designed and use those sources to
identify material design choices worth considering. For example, when a Spec
chooses a database, look for how expected workload affects that choice. Report
material choices the Spec leaves open, including missing premises behind a
choice it already states. State the question to settle and why it matters.

Verify the claims the Spec relies on about external tools and services against
their current official documentation. Report mismatches with that documentation.
Check the Spec against the supplied writing rules and report violations you can
establish from its text, including requests to rewrite admitted Specs.

Report concrete conflicts within the Spec, and concrete feasibility
problems, including mismatches with external documentation.

Cite the relevant Spec passage for every finding using its supplied path,
one-based line number counted from the start of the Spec, and literal text.
For an open choice or premise, state the question to settle and why it
matters. Return an empty findings list when you find none.

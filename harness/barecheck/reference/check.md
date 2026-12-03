# The bare check

For an investigation, `harness/barecheck/scripts/bare.py` sends the part under
"Investigation review", the checklist (`checklist.md` beside this file), the
Spec writing rules and the current Spec in a fresh session.

## Investigation review

Review the current Spec supplied at the end of this prompt. Use it as your
sole repository material and the source of settled design and scope decisions.
Judge it by the checklist supplied below, and report only what the
checklist's opening paragraph counts as a finding. Treat each exclusion under
`## Non-goals` as settled. Treat `## Follow-ups` as later work.

Use the web to check the Spec's statements about outside tools and services
against their current official documentation.

Cite the relevant Spec passage for every finding using its supplied path,
one-based line number counted from the start of the Spec, and literal text.
Return an empty findings list when you find none.

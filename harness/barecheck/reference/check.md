# The bare check

For an investigation, `harness/barecheck/scripts/bare.py` sends the part under
"Investigation review", the checklist (`checklist.md` beside this file), the
Spec writing rules and the current Spec in a fresh session, beside a copy of
the repository.

## Investigation review

Review the current Spec supplied at the end of this prompt. It is the source of
settled design and scope decisions. The directory `repository` in your working
directory shows the repository as it stands before the work: list, search and
read it. Judge the Spec by the checklist supplied below, and report only what
the checklist's opening paragraph counts as a finding. Treat each exclusion
under `## Non-goals` as settled. Treat `## Follow-ups` as later work.

Use the web to check the Spec's statements about outside tools and services
against their current official documentation.

Answer with two lists. In `findings`, give for every finding its sentence and,
as `line`, the number of the line of the Spec where it applies or, for
something missing, where it belongs; leave the list empty when you find none.
In `checked`, give for each statement of the Spec about an outside tool or
service its `line` and, as `url`, the address of the official page you checked
it against, or null when you found none.

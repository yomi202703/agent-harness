# The bare check

For an investigation, `harness/barecheck/scripts/bare.py` sends the part under
"Investigation review", the checklist (`checklist.md` beside this file), the
Spec writing rules, the lists of the Specs given and the current Spec in a fresh
session, beside those Specs.

## Investigation review

Review the current Spec supplied at the end of this prompt. It is the source of
settled design and scope decisions. Your working directory holds other Specs of
the same system, in two directories, and nothing else. List, search and read
them; the lists of their files are supplied below.

- `adopted` holds the Specs adopted before this one. Together they say what the
  system does. Where two of them differ, the one listed first holds, and the
  Spec under review is later than all of them.
- `drafts` holds the Specs of investigations that run beside this one. A draft
  can still change.

It is a finding when the Spec under review breaks what an adopted Spec still
says without saying that this changes, and when it and a draft contradict each
other and neither says that what the other holds changes. To say that a
behaviour is replaced or removed is enough; the Spec that says so need not name
the Spec that holds it. Such a finding names the other Spec by its path in your
working directory.

Judge the Spec by the checklist supplied below, and report only what the
checklist's opening paragraph counts as a finding and, as findings besides,
these two contradictions.
Treat each exclusion under `## Non-goals` as settled. Treat `## Follow-ups` as
later work.

Use the web to check the Spec's statements about outside tools and services
against their current official documentation.

Answer with two lists. In `findings`, give for every finding its sentence and,
as `line`, the number of the line of the Spec where it applies or, for
something missing, where it belongs; leave the list empty when you find none.
In `checked`, give for each statement of the Spec about an outside tool or
service its `line` and, as `url`, the address of the official page you checked
it against, or null when you found none.

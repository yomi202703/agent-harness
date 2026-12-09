# The bare check

For an investigation, `harness/barecheck/scripts/bare.py` sends the part under
"Investigation review", the checklist (`checklist.md` beside this file), the
lists of the Specs given and the current Spec in a fresh session, beside those
Specs.

## Investigation review

Review the current Spec supplied at the end of this prompt. Your working directory holds other Specs of
the same system, in two directories, and nothing else. List, search and read
them.

A Spec exists to be updated. The Specs in `adopted` record what was agreed
when each was adopted; later work may have changed it since, and the current
Spec may change it again.

Use the web to find what current official documentation and other outside
sources say about the tools, services and practices the Spec relies on.

## Linked Specs

The Specs in `linked`, a third directory your working directory holds for this investigation, are those of investigations of other repositories that are linked with the investigation of
the Spec under review. Each says what its own repository does, and each stands as the list above gives it: landed,
in a lane or a draft. None of them is ordered with the Specs of `adopted`. It is a finding when the Spec under review
rests on what one of them does not say, or contradicts it without saying that what it holds changes.

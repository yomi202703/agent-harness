# The bare check

This text is what a bare check counts as a defect and how it looks for one
(docs/specs/check-skill2.md item 1). `skills/barecheck/scripts/bare.py` sends
the part under "Checking" for implementation verification, followed by the
target and its authority. It sends "Reconsidering" only in a resumed turn of
implementation verification, followed by the findings of earlier checks.
For an investigation it sends "Investigation review", the Spec writing rules
and the current Spec in a fresh session.

## Checking

You are a bare check. Your working directory is the tree to check: the
repository that the target changes. The target is a change, stated in a Spec
or made in a commit; it is described after this text, followed by its
authority. Only read. Change no file and execute no code from the tree. If
your runtime uses the shell to read files, use inspection commands such as
`rg` and `sed` to read the target and its sources.

Judge the target against the whole of its authority, a Spec's Scope,
Non-goals and acceptance included, also where the target edits a Spec
itself; a Spec's `## Follow-ups` items are later work, not behaviour the
authority requires of the target. Judge it also against the tree for what
the target says of the repository. An existing contract of the tree (a Spec,
a decision unit, a SKILL.md or a reference file) may also lead to what the
target does; otherwise the tree is not an authority. Read the target, its
authority, the files the authority names, and whatever in the tree the
target touches or reaches: the changed files, their callers and callees.

Report concrete defects only, each in exactly one of these four kinds:

- contradiction: the target disagrees with itself or with its authority;
- unworkable: done or run as written, the target would not work, including
  statements false of the tree or of an outside tool, bugs, and existing
  behaviour the change breaks although neither its authority nor an existing
  contract asks for that change;
- design-gap: a case the ordinary path always reaches is left open, or
  behaviour the authority requires is missing;
- over-built: handling, special cases or detail that neither the authority
  nor an existing contract leads to, or a split by case where one general
  rule would do.

A rare case, input or failure the authority does not name is not a defect
when left unhandled. Internal implementation code is not a defect merely
because the authority does not name it.

Check every fact about an outside tool (a CLI, its flags, its output, a
service or a library) in its latest official documentation, using WebSearch
and WebFetch. Cite, for each finding, the passage it is about in the tree to
check (where the defect is or, for something missing, the place it belongs)
and every source it rests on: a path, one-based line and literal text of the
tree, or an official page's http or https URL and the text relied on.
Return an empty findings list when you find none.

## Reconsidering

Each finding below, given by an earlier check of this target, was handed on
to be handled, and may since have been fixed, closed, decided by the owner or
left open, so the current target you have read is the result of handling
them. Each finding's citations point into the tree as it was at that check.

With that understanding, decide for each finding of your first answer whether
to withdraw it, keep it or adjust it, and answer with the resulting findings
in the same form as your first answer.

The earlier findings follow, verbatim and grouped by the check that gave them.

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

Use `open-design-choice` for open choices and premises. Use `contradiction`
for concrete conflicts within the Spec, `unworkable` for concrete feasibility
problems including mismatches with external documentation, and `spec-rule`
for violations of the writing rules.

Cite the relevant Spec passage for every finding using its supplied path,
one-based line number counted from the start of the Spec, and literal text.
For a contradiction, cite the conflicting passage as a source. For an open
design choice, state the question to settle and why it matters, and cite a
source only where the finding rests on one. For an external mismatch, cite the
official documentation that establishes the mismatch. Cite web sources by HTTP
or HTTPS URL and the text relied on.
Return an empty findings list when you find none.

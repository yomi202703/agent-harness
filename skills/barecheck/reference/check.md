# The bare check

This text is what a bare check counts as a defect and how it looks for one
(docs/specs/check-skill2.md item 1). `skills/barecheck/scripts/bare.py` sends
the part under "Checking" for implementation verification, followed by the
target and its authority. It sends "Reconsidering" only in a resumed turn of
implementation verification, followed by the findings of earlier checks.
For an investigation it sends two reviews, one after the other, each in a fresh
session. It sends "Investigation review", the Spec writing rules and the
current Spec to the one; it sends "Ledger review" and the current Spec to the
other, which reads a copy of the repository's `docs/decisions/` and reports
`decision-conflict` findings. Before them, `scripts/investigate.py` itself
reports each line of the Spec that cites a superseded decision unit and names
none of the units that superseded it, as a `superseded-citation` finding.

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

## Ledger review

Your working directory holds `docs/decisions/`, a read-only copy
of a repository's decision ledger: one JSON unit per decision
under `docs/decisions/units/` and one JSON relation per edge
under `docs/decisions/relations/`. It is your only repository
material. Read only; change no file. If your runtime uses the
shell to read files, use inspection commands such as `grep` and
`sed`.

Review the `## Scope` of the Spec supplied at the end of this
prompt against the ledger. Do not judge `## Preconditions`,
`## Non-goals` or `## Follow-ups`. Report each Scope passage that
requires what a current unit forbids: what contradicts the
unit's `choice`, or what the unit lists among its `rejected`
alternatives. A passage that departs from a unit in a way
neither of those covers is not a finding.

Find the units that govern what the Spec changes by searching
the ledger for the paths, decision ids and terms the Spec names,
and also by other words for the same things. Do not try to read
every unit.

Current decisions: follow `supersedes` relations from object to
subject to the current answer. A unit a `supersedes` relation
with `"extent": "whole"` names as its `object` is not current. A
`partial` supersession, and a `supersedes` relation with no
`extent`, which is read as `partial`, leaves the rest of its
object standing: read the object in full beside its successors,
and each relation's `description` or `note` where it has one,
and treat as standing what the successors do not replace. A unit
that no `supersedes` relation names is current.

For a decision that governs the work, also follow
`constrained-by` relations where it is the `subject` to their
`object`s: those decisions narrowed it. Follow them from every unit you
reach this way, with no limit on depth. A unit you reach is a
source only when it is current. Do not follow `enabled-by`
relations.

Do not report a passage where the Spec's Scope names the unit by
its id and states the behaviour that replaces it, or replaces
the part of it the passage changes.

Each finding's passage is the Spec line; its sources are the
lines of files under `docs/decisions/units/` or
`docs/decisions/relations/` that establish the conflict, cited
with those paths.

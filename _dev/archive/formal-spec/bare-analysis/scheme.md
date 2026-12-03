# Classifying bare check findings

Input: `NAME-input.json` in this directory, a list of findings of one
investigation's bare checks in run order. Each has `id`, `run`, `finding`,
`passage` (the quoted Spec text it points at) and `line`. The bare check saw
only the Spec under review and reported what it found wrong or open.

Read every finding. Do not open any other file (no repository files, no
Specs, no git). Judge from the finding and its passage only.

Write `NAME-out.jsonl` in this directory: one JSON object per line, one per
input finding, in input order, with these keys:

- `id`: as in the input.
- `kind`: exactly one of
  - `inconsistency`: two places of the same Spec say incompatible things
    (Scope vs Preconditions, Scope vs Non-goals, one item vs another, a
    statement vs its own example or citation).
  - `ambiguity`: one passage can be read in more than one way, a term or
    referent is undefined, or it is unclear whether something already exists
    or must be built, or which of several things is meant. The fix is wording,
    not a new design choice.
  - `tree_fact`: about the repository's current code, files, records or
    scripts (a claim the Spec makes about the tree is doubted or wrong, or
    the checker asks what the tree does).
  - `outside_fact`: about an outside tool, service, API, OS or library and
    how it behaves (documentation, versions, defaults).
  - `ordering`: concurrency, interleaving, ordering of steps, crash or
    restart in the middle, retries, races, deadlock, a state that never ends
    or never progresses.
  - `design_gap`: a case or behaviour the Spec leaves undecided that is not
    an ordering matter (what happens on input X, which default, who owns it).
  - `scope`: whether something belongs in this work at all, priorities,
    cost or time budget, what is out of scope, what must wait for later.
  - `spec_rules`: breaks a Spec writing rule (a test case written in the
    Spec, Follow-ups or Non-goals in the wrong form, a replacement that does
    not name the old version or the .md files describing it, editing an
    admitted Spec).
  - `other`.
  Pick the kind of the root of the concern. If a finding fits two kinds,
  pick the one whose fix would remove it, and name the other in `also`.
- `also`: a second kind or null.
- `prevent`: what could have settled it before the bare check ran, exactly
  one of
  - `model`: a TLA+ model of the design checked by TLC.
  - `tree_script`: a script checking facts the Spec states about the tree.
  - `experiment`: running or reading the outside tool or its docs.
  - `write_once`: stating the thing in one place only, or a fixed form for
    it (a defined term, a marker for existing/new/removed).
  - `owner`: only the owner's decision.
  - `none`: nothing short of the bare check's reading.
- `repeat_of`: the `id` of an earlier finding of this same input that raises
  essentially the same concern about the same thing, or null.
- `tag`: 2 to 5 words naming the subject (e.g. "lock on lane removal").
- `why`: one short sentence for the kind and prevent chosen.

Then write `NAME-summary.md`: counts by kind, by prevent, and of repeats;
for each kind, the two clearest examples by id with one line each; and, in
at most 10 lines, what you noticed about the `ambiguity` and
`inconsistency` findings: what wording or structure caused them (two
sections stating the same fact, an undefined term, a long sentence with
nested conditions, a citation, and so on), with ids.

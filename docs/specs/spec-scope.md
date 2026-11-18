# spec-scope

## Scope

- `scripts/investigate.py` `SPEC_RULES` states that a Spec's `## Scope`
  holds only work that a lane's worker can finish in the lane's worktree
  without anyone acting while the lane runs. Work that needs a person's act
  or choice, or that reaches outside the lane's worktree (another
  repository, a push, a pull request, another worktree or the machine's
  shared setup; running or measuring on a real outside service, deploying,
  and an outside service's permissions; anything that arrives from outside;
  something that has to happen first on main or in another lane), is a
  Scope item only when everything it needs from a person or from outside is
  in place before the lane starts. A person's act or choice is done during
  the investigation, such as the owner choosing between ways, allowing a
  push or a change in another repository, or providing a permission or an
  input, and the Spec states it as done. Another row's work that has to
  land first is done on main before the investigation ends, and the Spec
  states it as done there.
- `SPEC_RULES` states where the rest goes. What the work needs that can
  only be done after the work lands, such as the owner running the built
  thing on a real outside service, is a `## Follow-ups` item, never a Scope
  item, and no Scope item states its result as part of the finished work
  (owner, 2026-11-18: 「人間の対応が必要なもののうち、事前に対応できるものは事前にやる、そうでないものはfollow upかmainエスカレーションだって感じか？」).
  An `after` row made from that item is never handed to a lane; it becomes
  an `idea` row once this Spec's row is done, and reaches a lane only
  through an investigation of its own, under these same rules
  (`docs/specs/followups.md`). Anything else out of the worker's reach that
  the Spec speaks of is stated in `## Non-goals` as work the Spec does not
  do.
- `SPEC_RULES` states that a premise of the work that the investigate agent
  can confirm during the investigation, by reading or running something
  without changing anything, is confirmed then, before the Spec rests on
  it, and is not left for the lane to find out. Among them are what an
  outside service allows, what another repository or the main branch holds,
  and whether an input the work reads exists where the lane will run.
- `scripts/investigate.py` `bare_check` hands the bare check, as part of the
  target's authority after what the work was asked to do and the failure
  records, the rules a Spec is written by: the text of `SPEC_RULES` as the
  investigate agent receives it. The bare check then judges a Spec by those
  rules, among them the three above and the rule that no Spec under
  `docs/specs/` is named for rewriting.
- The handling of a Spec that has left the tree is removed, since no Spec
  leaves it: in `scripts/todo_v3.py` the validation that skips reading the
  absent Spec of a done or dropped row, so every row's Spec is read and an
  absent one fails as any unreadable Spec does; in `scripts/todo_v3.py`
  `parent_of` the fallback that gives no parent when the row's Spec is not
  among the read Specs, so it reads the row's own Spec; in
  `scripts/investigate.py` `start` the refusal of a NAME whose
  `docs/specs/NAME.md` a row names but the fetched main lacks. The comments
  and docstrings that speak of a Spec leaving the tree (`todo_v3.py`
  `parent_of`, `replaces_field`) no longer say so.

## Non-goals

- The work deletes no Spec, and no separate work deletes one: the Spec
  deletion that code-audit moved to a separate lane (t-ah-20261114-043504,
  merged into this row) is not done. A Spec describes the implementation
  its work led to, so a done or dropped row's Spec stays in `docs/specs/`
  as it was adopted (owner, 2026-11-18: 「終わった行の Spec を消す必要ってあるの？本来それが実装を全て説明するものになるはずだけど」),
  and neither `scripts/records.py` `carry` nor
  `harness/farm/integrate.py` `record_commit` deletes one.
- The work does not change how a lane stops or escalates, nor what the
  main session does with an escalation: an escalation is how a lane raises
  what the investigation could not see beforehand, such as a bug in the
  implementation or an oversight. A lane stopped by main's state or the
  machine's state rather than by its Spec is not this work.

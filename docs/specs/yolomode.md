# A yolo investigation: the agent runs its own bare checks

## Scope

A yolo investigation is chosen by the owner when it starts. Its agent writes
the Spec from the main session's understanding and runs the Spec's bare
checks itself, without the owner's `/barecheck`, until a check finds nothing.
It is meant for work whose failure is already clear. Adoption stays the
owner's `/adopt NAME` (or `/adopt NAME yolo`), unchanged.

Finished:

1. The owner starts one with `/investigate NAME yolo`. `investigate.py start`
   reads NAME as the first word of the owner's `/investigate` arguments as
   the session passes them with `--args`, as `adopt` reads it from `/adopt`,
   and the word `yolo` after it
   makes the investigation yolo: `status.json` records `"yolo": true`.
   Without that word an investigation is as today.
2. The main session's understanding of a yolo investigation holds a
   `## Goal` section: the completion condition of the work as an observable
   result, such as "this failure no longer occurs". `start` of a yolo
   investigation refuses an understanding without a nonempty `## Goal`
   section. The Spec the agent writes states that goal as its completion
   condition.
3. A yolo investigation's agent writes the Spec from the understanding, the
   repository and the records the failure left, and runs
   `investigate.py idle --name NAME` itself when it judges the Spec ready and
   again after it has fixed findings. `idle` takes no `--transcript` for any
   investigation; for any other investigation the session runs it only on the
   owner's `/barecheck NAME`, as `skills/barecheck/SKILL.md` states, and no
   code checks that (docs/specs/discard-words.md item 5). Each run's findings reach the
   agent's tab as today, except that the note on a Spec edited while the
   check ran tells a yolo agent to run `idle` again itself, not to wait for
   the owner's `/barecheck NAME`.
4. The agent fixes the findings the owner's words, a source it read or
   existing behaviour settles, and asks the owner the rest in its tab, as
   every investigation's agent does. It stops when a bare check of the
   current Spec finds nothing; the owner then types `/adopt NAME`.
5. `skills/investigate/SKILL.md` names `/investigate NAME yolo` and the
   `## Goal` section; `skills/barecheck/SKILL.md` states that a yolo
   investigation's agent runs `idle` itself, the one exception to the
   owner-only bare check; and the agent's role in `brief.md` for a yolo
   investigation states items 3 and 4 in place of the owner-run bare check,
   and in place of "You do not aim to finish; the owner decides when the
   investigation ends".

Relevant files: `scripts/investigate.py`, `skills/investigate/SKILL.md`,
`skills/barecheck/SKILL.md`.

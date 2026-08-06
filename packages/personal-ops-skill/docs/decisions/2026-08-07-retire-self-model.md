# 2026-08-07: Retire self-model, delete its data

## Context

The owner asked why `self-harness` and `self-model` were still kept while auditing
what enters a session's context at startup. Both sit at `name-only` in
`skillOverrides`, which hides the description but keeps the name, so the question
was what each one is still for.

`self-harness` answered easily: `2026-07-19-self-harness-autoroute-retirement.md`
(in the parent repository) records that its automated improvement loop was retired
and its collection, redaction, normalization and derivation layer was kept because
that layer is what made the loop's own diagnosis possible. It runs nightly under
`com.ivymee.personal-ops-self-harness.daily`, and
`~/.local/share/personal-ops-harness/normalized/` was written the morning of this
entry.

`self-model` did not answer. Measured while the question was open:

- None of its three LaunchAgents (`.daily`, `.weekly`, `.chatgpt`) appear in
  `launchctl list`.
- All three plists carry
  `/Users/<user>/Projects/agent-harness/packages/personal-ops-skill/skills/self-model/scripts/...`
  in `ProgramArguments`. That directory stopped existing when the checkout moved to
  `~/harness/agent-harness`, and `launchctl` reports nothing about a job whose
  program is absent.
- The last device-local pack under `~/.local/share/personal-ops-self-model/packs/`
  is dated 2026-07-23. Fifteen days of silence, unnoticed.

The cause was already known. `2026-08-03-stream-residue-sweep.md` and the parent's
`d-ah-20260803-012` both recorded the stranded plists as found-and-not-fixed, with
a retrigger reading "When the self-model automation is next attempted, because the
plist finding recorded here is the thing to try first." Nobody attempted it.

The asymmetry has a single cause. `2026-07-21-relocation-safe-self-harness-delivery.md`
repointed the self-harness job at the stable `~/.agents/skills/self-harness` link
so that a checkout move would not strand it. The three self-model plists were never
given the same treatment.

## Decision

Retire `self-model`. Owner's ruling, one word: 退役.

Removed:

- `skills/self-model/` and its two test modules
  (`tests/test_self_model.py`, `tests/test_self_model_automation.py`). The suite
  goes from 107 tests to 98, still OK.
- The `[skills.self-model]` block in the parent's `registry.toml`, and the runtime
  symlinks under `~/.claude/skills` and `~/.agents/skills`.
- The three LaunchAgent plists. `launchctl bootout` returned
  `No such process` on all three, confirming they were not loaded.
- `~/.local/share/personal-ops-self-model/` (packs, logs, and the unpacked ChatGPT
  extension) and `~/.config/personal-ops-self-model/chatgpt-token`.
- `~/personal-ops/30-reviews/self-model/`, 31 files, on the owner's explicit choice
  of "delete everything" over "keep the compiled features as frozen history".

The skill's `_dev/TODO.md` was deleted rather than archived. The
`2026-07-23-four-skill-retirement` precedent moves gitignored `_dev` ledgers into
`docs/archive/`, but that precedent exists to preserve reasoning that lives nowhere
else, and this file held two headings and no content.

Instruction documents swept in the same change, per the retrigger
`d-ah-20260803-012` set for exactly this case: `SETUP.md` (install, collection and
verify sections), `AGENTS.md`, `docs/STATUS.md`, `docs/TODO.md`,
`skills/self-harness/SKILL.md`, `skills/self-harness/references/ownership.md`, the
parent's `docs/STATUS.md` and `skills/rika-chan/MEMORY.md`, and `FROZEN.md` in the
data root. `git grep self-model` outside the records now returns nothing.

## What the deletion does and does not do

`~/personal-ops` is a git repository with a private GitHub remote, and all 31 files
were tracked and pushed. Deleting them from the working tree does not remove them
from history or from `origin`. This entry records a working-tree deletion, not an
erasure. Removing them from history is a rewrite and a separate decision.

`FROZEN.md` previously opened with "Nothing here was deleted." That sentence is now
qualified rather than removed: this is the one exception, and it is named as such
so a reader does not infer a general practice of deleting from a frozen tree.

## Consequence

Nothing owns user-tendency inference. `ownership.md` and `AGENTS.md` state the gap
rather than leaving a dangling name, which is the same treatment the stream
retirement gave the roles it dropped.

Nothing reads `~/.claude/history.jsonl` on a schedule any more. The ChatGPT loopback
collector is gone with its token; the unpacked browser extension it fed must be
removed by hand from whichever Chromium-compatible browser loaded it, because
nothing here can reach browser state.

The open address-pattern question narrows from two implementations to one.
`d-ah-20260806-015` in the parent records it against both `self_harness.py:108` and
`collect_claude_sessions.py:14`; the second went with this skill, so the owner's
pending ruling now covers `self_harness.py` alone.

The package now holds one skill, which strengthens the deferred rename item rather
than closing it.

## Process note worth keeping

The defect that killed this skill was recorded twice, in two ledgers, four days
before it was acted on, with a retrigger naming exactly what to try first. What
moved it was not the record. It was the owner asking an unrelated question about
startup context and getting an answer that could not justify the skill.

This is the same shape the autoroute retirement recorded about self-harness: a
self-improvement loop cannot audit the detector it is built on. Here the ledger
could not audit its own backlog. A found-and-not-fixed entry with a retrigger is a
note to a reader who may never arrive, and fifteen days of silence produced no
signal anywhere that a human or a scheduler would see. Nothing currently checks
that a LaunchAgent named in a SETUP document is actually loaded.

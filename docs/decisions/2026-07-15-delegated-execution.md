# Delegated execution

## 2026-07-15

`orchestrate` is the general delegate-first loop. Main owns requirements,
tasking, decisions, evidence checks, acceptance, and integration; workers own
implementation and fixes, with fresh review before acceptance.

`yolo` is the continuous executor for an already approved plan. It keeps the
same implementer-reviewer separation while running tasks without routine
owner check-ins. Its imported Superpowers contract and local adaptations remain
traceable through the pinned upstream reference and license inside the skill.

Both skills are canonical packages in this repository and are exposed to
Claude and Codex from the same source. Neither depends on the retired Ivy ADE
runtime.

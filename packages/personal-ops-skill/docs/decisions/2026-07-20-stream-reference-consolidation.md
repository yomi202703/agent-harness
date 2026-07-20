# 2026-07-20: Consolidate stream references to one route inventory

## Context

Follow-up to the same day's pattern-coach retirement, prompted by the owner
asking whether stream needed six reference docs for what looks like a simple
skill. Measurement: SKILL.md 70 lines, references 364 lines across 6 files
(~2700 words), so the conditional layer was five times the front page.

The real defect was not volume but a split inventory. The routes were listed in
two places that disagreed:

- SKILL.md named nine routes: Capture, Wall, Promote, Execute, Decide,
  Investigate, Review, Scheduled review, Attention feed.
- `workflows.md` named six: Capture, Wall, Promote, Resume, Daily review,
  Weekly review.

Resume and Weekly review existed only in `workflows.md`; Execute, Decide,
Investigate, and Attention feed existed only in SKILL.md. Reading either file
alone left real routes invisible. Separately, "do not infer productivity"
appeared in four locations, so no single edit could change the rule.

## Decision

Keep one route inventory in SKILL.md and let references hold only what the front
page cannot.

- `workflows.md` is deleted. Resume and Weekly review become routes in SKILL.md;
  the Capture, Wall, and Promote bullets absorb the detail that was only in the
  reference; the daily-review projection list moves to `ingestion.md`, which
  already owns that pipeline.
- `hooks.md` is deleted. It was install-time content (settings JSON, LaunchAgent
  label, second-machine guidance, ActivityWatch import) living in a runtime doc.
  It moves to the package `SETUP.md` under "Lifecycle collection", with its two
  runtime claims relocated: cursor and `EVIDENCE` creation semantics to
  `ingestion.md`, and the "`UserPromptSubmit -> Stop` is not attention" rule to
  `investigation.md`, where evidence is interpreted.
- `investigation.md`, written earlier the same day, is cut from 99 to 55 lines.
  It had duplicated the SKILL.md command block and invariants.
- Categorical prohibitions consolidate into the SKILL.md invariants: no
  inference of laziness, addiction, personality, or medical state; leisure is
  not wasted unless the user says so; no obligation without explicit acceptance.

Result: 6 references and 434 total lines become 4 references and 310 lines.
`schema.md` and `ingestion.md` are unchanged in role and stay: they document
storage shape and the journaled recovery protocol, which are genuinely complex
and were earned by real failures.

## Consequence

The rule this establishes: a reference doc justifies itself by holding what the
front page cannot, not by expanding what it already says. A route belongs to
exactly one inventory. Install-time material belongs in SETUP.md, not in a
runtime reference the model loads while working.

Note on process: the over-trim was caught by grepping the rule text across the
skill after cutting, not by rereading the diff. The first cut silently dropped
the laziness and medical-state prohibitions because they lived only in the file
being shortened. Deleting a doc requires checking which rules existed nowhere
else before, not after.

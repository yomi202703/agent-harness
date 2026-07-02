# foundation — encode the teardown ROI/targeting analysis into the skill

Branch-point context for a cold pickup. Doc-only task: no mining, no dict edits.

## Where the full history already lives (point, don't re-read me)
- `~/.claude/scar-dict/sources.md` — append-only ledger. The whole 2026-07-02/03
  arc is there: the human-out-of-loop design change, the independent-review
  subagent, three BridgeSpace mining runs, and the ROI analysis. The last line
  (2026-07-03 DEEP-DIVE) carries the ROI findings (1)–(5) verbatim — that line
  is the source material for this task.
- `~/.claude/skills/teardown/SKILL.md` — the skill being edited. Note the
  mechanism/scars modes already have a "step 0" re-mine guard and a binary
  strings protocol; the new targeting doc composes with those, does not replace.
- `~/.claude/skills/teardown/reference/review-pass.md` — the reviewer-subagent
  prompt, an existing reference file to mirror in shape/voice.
- `~/.claude/scar-dict/schema.md` — supply tiers + weights the ROI order cites.

## What this conversation decided that no file states as an instruction
The ROI analysis was accepted by the operator as an initial investment: turn the
findings into a reusable targeting rule so future runs are steered by rule, not
by recall. It must be a `reference/` file (read-at-decision knowledge), not body
bloat, per skill-shape. Four things to encode, all grounded in measured yield
(BridgeSpace promoted-per-run 3→4→3→1, all weight ≤0.5; tabby own_bugfix 12 at
1.0):
1. Namespace anchor — in a binary, search first-party module namespaces
   (`<app>_::<module>::`) plus self-authored reject/abort/recover/timeout
   strings; exclude vendored namespaces (tauri_plugin_*, cargo/registry,
   ajv/zod, rustls/hyper). Generic-verb greps return vendored noise.
2. Numeric stop-condition — track new-promotions per subsystem; after two
   consecutive subsystems yield 0 new (post-dedup), stop mining that target.
3. Dedup-first — before authoring a candidate, check whether it merely
   corroborates an existing entry's guard invariant; if so, merge as an
   occurrence, do not author (two REFUTE/merge outcomes this cycle were
   avoidable authoring the independent reviewer had to catch).
4. Evidence-type ROI order + strategic note — own_bugfix 1.0 > first-party
   guard comments 0.5–0.8 > first-party binary strings 0.1–0.5 > binary comment
   net 0.1; external mining is capped at 0.5 with a fast-flattening curve, so
   the highest-ROI work is own_bugfix capture + audit-against-own-diff, not more
   teardowns.

## Shape / constraints
- skill-shape governs: forward instruction voice, no history, no emphasis
  markers, no hard-wrap, WHY ≤ one clause. Present the SKILL.md reference line
  and the new file as a diff for operator ratification (do not silently ship).
- The reference file is targeting/stop-condition guidance; SKILL.md gets one
  reference line near the mechanism/scars step 0, naming what the file holds and
  when to open it.
- scar-dict is its own git repo; the skill lives in the ~/.claude repo. This is
  a skill edit, so it lands in the ~/.claude working tree, not the dict repo.

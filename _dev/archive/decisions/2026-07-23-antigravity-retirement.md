# 2026-07-23 antigravity retirement

## What happened

Owner ruling, immediately after the four-skill retirement earlier the same day
(`2026-07-23-four-skill-retirement.md`): 「antigravity も使ってないから削除で
OK」. The audit had recorded one explicit `/antigravity` invocation in the
10,121 records of `~/.claude/history.jsonl` since the skill was added on
2026-07-15.

Removed with `git rm -r`: `skills/antigravity` (SKILL.md, scripts, agents), its
`registry.toml` block, its `~/.claude/skills/` runtime symlink, and its
`skillOverrides` entry in `~/.claude/settings.json`. The skill had no `_dev`
ledger to archive.

Live references rewired in the same commit:

- `WINDOWS.md`: the "does not run on Windows" bullet is dropped.
- `skills/veins/video.py`: two operator-facing error strings offered
  `/antigravity` as a manual fallback when `yt-dlp` is absent or a video has no
  subtitles. Both now stop at the actionable instruction. veins itself never
  called antigravity in code, so no behavior changed.

Frozen `_dev/archive/` trees and `skills/matlab-editor/_dev/decisions.md` keep
their mentions as history, per the append-only convention.

## Known consequence for an open plan

`_dev/plan/harvest-family.md` twice names antigravity and claude-desktop as the
existing skills whose CDP and accessibility descent order the planned
`reference/seams.md` was to be copied from, explicitly "from the real thing, not
guessed". Both skills are now gone as of today, so that plan's stated method no
longer has a live donor. Left unedited: it is an open owner-authored plan, and
rewriting its method is the owner's call, not a side effect of this cleanup.
Recovery is a `git show` away if the plan proceeds.

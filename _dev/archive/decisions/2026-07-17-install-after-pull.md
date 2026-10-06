# Install is an absolute post-pull step

## 2026-07-17

superdeepresearch was added and refined through PRs #1 and #2 and sits fully
tracked on `migrate-agent-skills`, yet it was unusable on mac-main: the Skill
runtime never saw it. The cause was not a missing pull. A pull only moves
source into `skills/`; the runtime surfaces (`~/.claude/skills`,
`~/.agents/skills`) are per-skill symlinks that `harnessctl install` creates.
No install had run on this machine since the skill landed, so no symlink
existed and the skill could not fire. `audit` confirmed it: `status=missing`
on both claude and codex targets.

Rule adopted: after any pull that lands new or changed skills, running
`harnessctl install` is an absolute step, not a discretionary one. Recorded in
AGENTS.md as an execution rule so main reads it every session.

The install must carry the machine identity (`--machine mac-main`, or
`AGENT_HARNESS_MACHINE`). The first attempt omitted it and failed on a
collision against `~/.codex/hooks.json`. The renderer defaults the machine to
the hostname when none is given (`harnessctl.py` line 186), and the hostname
`ivymeenoMacBook-Air.local` differs from the installed device label `mac-main`
purely in the `--device` field of the rendered hook commands. That one-field
delta reads as surface drift and blocks install with a collision that demands
`--replace`. Replacing would have rewritten the device identity in the codex
and claude hook configs for no reason. Passing `--machine mac-main` made the
render match the installed surface, cleared the phantom drift, and let install
link only the genuinely missing skill. Post-install audit: both targets
`ok-link`, no surface drift.

Lesson: a "missing skill after PR" symptom on a source repo is an install gap,
not a sync gap; and machine identity is load-bearing for every harnessctl
mutation, because the device name is baked into rendered output and any
mismatch masquerades as drift.

# Current status

- One canonical skill remains: self-harness. `stream` and its `personal-ops` alias were
  retired on 2026-07-23, taking pattern-coach with them; `self-model` was retired on
  2026-08-07 (`docs/decisions/2026-08-07-retire-self-model.md`).
- The `~/personal-ops` data root is frozen. Its `FROZEN.md` names which paths have no writer
  and the one that is still live: `90-system/harness/`. `30-reviews/self-model/` was deleted
  from the working tree with the retirement and survives only in that repository's git
  history.
- The Claude Code lifecycle hooks and the 03:00 LaunchAgent that fed `00-inbox/` were removed
  from `~/.claude/settings.json` and `~/Library/LaunchAgents`. Backups of both sit in
  `~/.claude` with a `.bak` suffix.
- The package is integrated into `~/harness/agent-harness`; the parent registry owns Claude
  and Codex installation. Codex reads the shared `~/.agents/skills` surface rather than
  `~/.codex/skills`, so the skill is linked from `~/.agents/skills` and `~/.claude/skills`.
- Codex and Claude Code trajectory collection and daily harness evaluation have a macOS
  installer. The stream review installer went with that skill; the self-model automation
  installer, which wrote three LaunchAgents, went with self-model.
- Self-harness classifies proposals through a durable fail-closed state machine, auto-applies
  only the narrow managed-skill description allowlist, recovers or isolates interrupted
  mutations, and supports immediate explicit approval with backup and rollback.
- Proposals stamp a falsifiable `predicted_impact`; the `verify` command grades it against
  later trajectory evidence into a keep|revert|partial verdict artifact, without mutating any
  target or the proposal state.
- `deliver-next` gives Codex automations one idempotent daily boundary; a separate monthly
  automation asks for behavior corrections without taskifying the answer.
- Raw evidence stays machine-local; bounded derived state uses the personal-ops data root.
- The self-model automation's two known defects were closed by retiring the skill rather than
  by repair: `self_model_automation.py daily` failed at its `claude` CLI call, and all three
  LaunchAgents carried `/Users/<user>/Projects/agent-harness/...` in their `ProgramArguments`,
  a path that stopped existing when the checkout moved on 2026-07-21. `launchctl` reported
  nothing about the stranded jobs, so the outage ran fifteen days from the last written pack
  on 2026-07-23 until it was noticed. `com.ivymee.personal-ops-self-harness.daily` was
  reinstalled after that move, points at `~/.agents/skills/self-harness/scripts/self_harness.py`,
  and is loaded and running.
- The parent repository has a configured `origin` remote. SETUP.md's first-machine section
  still describes adding one, because it addresses a machine that does not have one yet.
- The retired skill's residue was swept out of `SETUP.md` and `AGENTS.md` on 2026-08-03; the
  dormant stream-routing code inside `self_harness.py` is deliberately untouched and stays in
  `docs/TODO.md` behind its own trigger.

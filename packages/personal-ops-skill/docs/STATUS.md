# Current status

- Two canonical skills remain: self-model and self-harness. `stream` and its `personal-ops`
  alias were retired on 2026-07-23; pattern-coach was retired into stream earlier and went
  with it.
- The `~/personal-ops` data root is frozen, not deleted. Its `FROZEN.md` names which paths
  have no writer and which two are still live: `30-reviews/self-model/` and
  `90-system/harness/`.
- The Claude Code lifecycle hooks and the 03:00 LaunchAgent that fed `00-inbox/` were removed
  from `~/.claude/settings.json` and `~/Library/LaunchAgents`. Backups of both sit in
  `~/.claude` with a `.bak` suffix.
- The package is integrated into `~/harness/agent-harness`; the parent registry owns Claude
  and Codex installation. Codex reads the shared `~/.agents/skills` surface rather than
  `~/.codex/skills`, so both skills are linked from `~/.agents/skills` and `~/.claude/skills`.
- Codex and Claude Code trajectory collection, daily self-model compilation, ChatGPT prompt
  collection, and daily harness evaluation have macOS installers. The stream review installer
  went with the skill.
- Self-harness classifies proposals through a durable fail-closed state machine, auto-applies
  only the narrow managed-skill description allowlist, recovers or isolates interrupted
  mutations, and supports immediate explicit approval with backup and rollback.
- Proposals stamp a falsifiable `predicted_impact`; the `verify` command grades it against
  later trajectory evidence into a keep|revert|partial verdict artifact, without mutating any
  target or the proposal state.
- `deliver-next` gives Codex automations one idempotent daily boundary; a separate monthly
  automation asks for behavior corrections without taskifying the answer.
- Raw evidence stays machine-local; bounded derived state uses the personal-ops data root.
- Known broken, and unrelated to the retirement: `self_model_automation.py daily` fails at its
  `claude` CLI call, and the three self-model LaunchAgents are not loaded. Its last written
  observation is dated 2026-07-20. The not-loaded half now has a measured cause: all three
  plists in `~/Library/LaunchAgents` carry `/Users/<user>/Projects/agent-harness/...` in their
  `ProgramArguments`, a path that no longer exists, because they were written before the
  checkout moved. `com.ivymee.personal-ops-self-harness.daily` was reinstalled after the move,
  points at `~/.agents/skills/self-harness/scripts/self_harness.py`, and is loaded.
- The parent repository has a configured `origin` remote. SETUP.md's first-machine section
  still describes adding one, because it addresses a machine that does not have one yet.
- The retired skill's residue was swept out of `SETUP.md` and `AGENTS.md` on 2026-08-03; the
  dormant stream-routing code inside `self_harness.py` is deliberately untouched and stays in
  `docs/TODO.md` behind its own trigger.

# Sources

Material that came from outside this repo: what it is, where it came from, and whether it was borrowed or deliberately passed over. Not a changelog ── git holds what was changed locally.

## Borrowed

- `harness/quota/statusline.py` and `harness/quota/agent-quota.py` ── github.com/yzhao062/anywhere-agents (Apache-2.0). Arrived 2026-07-15 as a side effect of that project's bootstrap running against the live `~/.claude`, not as a choice. See `_dev/archive/decisions/2026-07-15-anywhere-agents-removal.md` and `_dev/archive/decisions/2026-07-15-statusline-consolidation.md`.
- `packages/tabby-claude-status/` ── private repo yomi202703/tabby-claude-status (Tabby terminal plugin monorepo). Flat-imported 2026-07-17 as a tracked-file copy; the source repo's own history (decisions, bugs ledger, design spikes) stays frozen at `~/Projects/tabby-claude-status`, not carried into this repo's git log.

## Passed over

- About thirty comparable agent-config projects ── cloned to `/private/tmp/agent-harness-research-20260715/` on 2026-07-15 as a competitive sweep. None adopted; the closest in scope was `anywhere-agents`. The clone directory is temporary and will not survive, which is the reason the sweep is worth a line here.
- `NousResearch/hermes-agent` ── MIT. Cloned (blob:none) to `~/Projects/hermes-agent` as a reference read of an external agent framework; nothing adopted, clone disposed 2026-07-16. Ongoing tracking stays with the graft watchlist entry (`skills/graft/watchlist.json`), which references the GitHub repo, not the clone.
- `obra/superpowers` Subagent-Driven Development ── MIT, pinned commit `d884ae04edebef577e82ff7c4e143debd0bbec99`, upstream skill `skills/subagent-driven-development/`. Adopted as the `yolo` skill, run once on a real plan, then retired: `orchestrate` already carried the requirement, and the imported ceremony was the cost rather than the value. Nothing of it remains in the tree. See `_dev/archive/decisions/2026-07-15-delegated-execution.md`.

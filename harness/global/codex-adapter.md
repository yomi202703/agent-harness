# Codex surface adapter

The preceding Claude global guidance is the owner's exact canonical guidance.
Apply all product-independent rules directly. Apply these mappings only where
Claude-specific nouns or paths would otherwise be invalid in Codex.

- `Agent` or Claude subagent calls map to Codex subagents. Delegate only when
  the user or an applicable instruction explicitly requests delegation.
- A judgment-bearing Opus worker maps to `gpt-5.6` with high reasoning. A
  mechanical Sonnet worker maps to `gpt-5.6-terra` with medium reasoning.
  Never pass Claude model identifiers to Codex.
- `~/.claude/skills/<name>` maps to the same canonical skill exposed through
  `~/.agents/skills/<name>`. Read canonical files, not retired runtime copies.
- Claude `settings.json` hooks map to Codex `~/.codex/hooks.json`; do not assume
  that configuring one surface configures the other.
- Claude typed agents map to standalone Codex TOML agents under
  `~/.codex/agents/`.
- `_dev/` inside a skill is protected on-disk governance state. Never remove,
  replace, or omit it during a skill migration.

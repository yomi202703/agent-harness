# Harness ownership and policy boundaries

Date: 2026-10-07. Scope: shared skill installation, native settings, ownership,
retirement and audit. The owner approved the common boundary with `go` after
reviewing the inventory in the shown ChatGPT conversation.

Current status (2026-10-08): this maps the implementation and its intended
contracts. Eight reproduced findings remain open; the shared skill task is
unfinished. See the [current handoff](../skill-policy-handoff.md) for scoped
review results, evidence, pending owner decisions and the separate structural
investigation. Entries below are not guarantees that all boundaries hold.

> 同じものでも別々に登録されている,をまず検出しないと局所最適が止まらない

## State sources

| State | Owner | Meaning |
| --- | --- | --- |
| Desired skills | `registry.toml` | Name, current source, common ON/OFF, dependencies and physical targets |
| Previous ownership | `managed/surfaces.json` | `managed_skills` and `skill_discovery` retain current source/discovery identities for OFF skills; `skill_history` retains tombstones and old aliases; `paths` records installed links and other surfaces |
| Operation identity | `scripts/skill_identity.py:SkillContext` | Current and previous source/discovery aliases, desired state, retirement; one instance shared before filesystem mutation |
| Native client participation | `scripts/skill_policy.py:CLIENTS` | Client, discovery target, native destination, format, projection and owned observation |
| Native observations | Each client's settings | Existing owned representations mixed with foreign settings |
| Recovery preimages | Transaction manifests and groups | Mutation ownership and rollback evidence |

## Native client map

Discovery roots come from registry targets; native paths below come from CLIENTS.

| Client | Target | Native format / representation | Adapter |
| --- | --- | --- | --- |
| Claude | claude | `.claude/settings.json`; exact name, `skillOverrides`; applicable local settings | `merge_claude`, `owned_claude`, `clear_local_switches` |
| Codex | codex | `.codex/config.toml`; file paths, `skills.config` | `merge_codex`, `owned_codex` |
| Gemini | codex | `.gemini/settings.json`; case-folded names, `skills.disabled`; master-OFF conflict refused | `merge_gemini`, `owned_gemini` |
| Grok | codex | `.grok/config.toml`; exact names, `skills.disabled` | `merge_grok`, `owned_grok` |
| Pi | codex | `.pi/agent/settings.json`; signed source/discovery file or directory paths | `merge_pi`, `owned_pi` |
| OpenCode | codex | Discovery only; no separate native settings written | Physical link install/audit and actual catalog probe |

All native identity lookups use SkillContext. NativePlan compares owned
observations before/after the adapter's projection, so audit has no separate
ON/OFF matcher. Installation checks convergence with the same operation context
while retaining historical ownership for projects not yet visited. The physical installer and desired path
ledger use the same context's discovery destinations.

## Implemented consolidation

| Previously independent policy | Common owner |
| --- | --- |
| Codex/Pi and audit reconstructed source/discovery identity | SkillContext path/name ownership |
| Caller passed old sources only for retired Codex names; Pi had names only | One context includes old aliases for retirement and source moves |
| Merge and audit used separate native state conditions | NativeClient.prepare and NativePlan owned differences |
| Native participation and destination declarations repeated in installer/audit | CLIENTS, traversed by native_plans and audit_native |
| Pi hard-coded `.agents/skills` | Adapter target resolves the registry discovery destination |

## Remaining surface boundaries

These are inventoried responsibilities, not newly demonstrated defects.

| Resource | Declaration / ownership | Current parity mechanism |
| --- | --- | --- |
| Global guidance and custom agents | SurfaceEntry, recorded fingerprints | `_surface_status`, safe retirement and journal recovery |
| Claude hooks | hooks.toml; managed_hook_group marker | Merge and audit share owned hook projection |
| Owned Claude setting keys | settings.toml | merge_settings and settings_key_matches remain separate |
| Claude MCP | mcp.toml; names and previous values | Value comparisons and collision-checked retirement |
| Codex MCP | mcp.toml; marked block | Block replacement and rendered block audit |
| Mutation journals | Group coordinator and child installers | Shared mutation_guard; child constructors remain separate |

A broader refactor of MCP or governance surfaces needs its own evidence and
owner scope. The common skill context does not replace collision fingerprints.

## Executable coverage

Claude project enrollment lives in `managed/claude-projects.json`.
`scripts/claude_skill_guard.py` runs on first use and gates later prompts, skill
invocation and settings changes. Startup policy repair blocks the current
session ID; continuity across clear/compact/fork IDs is an open finding.
Claude 2.1.292 was observed to cache native switches before SessionStart, and
`reloadSkills` alone did not refresh those switches. Native cache transitions
across those other events remain unmeasured. Explicit hook-disabling client
modes bypass this integration.


- `scripts/check_skill_policy.py`: unique complete client declarations, declared
  targets and callbacks; rejects known raw-source/history, path and audit bypasses.
  This is a source-boundary check, not a general semantic clone detector.
- `tests/test_skill_policy_adapters.py`: every native adapter crosses ON/OFF,
  retirement and moved source with supported aliases; tests foreign preservation,
  idempotence, retirement cleanup and audit/write agreement.
- `tests/test_skill_identity.py`: historical aliases after file/link removal,
  changed roots, disabled state, current ownership priority and ambiguity refusal.
- `tests/test_skill_lifecycle.py`: real transactions, source moves, retired Pi
  aliases, post-write convergence, rollback and process-death recovery.
- The existing lifecycle command, Stop hook and staged Git gate include the
  source-boundary check without a skill invocation or model call.

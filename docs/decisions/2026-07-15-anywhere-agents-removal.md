# anywhere-agents removal

## 2026-07-15

The competitive research sweep for this harness cloned about thirty comparable projects into `/private/tmp/agent-harness-research-20260715`, including `yzhao062/anywhere-agents` at 15:15 JST. Its user-level bootstrap was then run against the live `~/.claude` between 15:19:09 and 15:19:55, bracketed by a clean Bash call at 15:19:09 and the first hook failure at 15:19:55. This was a side effect of research, not a decision. No ADR authorized it.

The bootstrap did not merely add a hook. It applied the upstream `user/settings.json` template wholesale. Verified against upstream `main`: `permissions.allow`, all twenty-one `permissions.ask` entries, `env`, and `statusLine` were identical to the template. The three deployed scripts were byte-identical to upstream as well (`guard.py` SHA256 `bb4cb5119d1c5c85b4f7961deb33c0fd02085d459de8fa24b1650f28ae77bc2c`, 64232 bytes, zero diff lines). The install was faithful and the project itself is sound: Apache-2.0, actively maintained, credible author. The defect was that it was never chosen.

The registration preceded the scripts, so every Bash call emitted exit 127 for forty minutes while failing open. A recovery clone at 16:08 deployed the scripts, the guard went live at 16:09:32, and the first real block landed at 16:15:11. The mechanism was invisible to review throughout: the `~/.claude` gitignore allow-list excludes both `hooks/` and `settings.json`, so sixty-four kilobytes of behavior-changing code sat outside version control.

Concrete harm was already realized. `env.CLAUDE_CODE_EFFORT_LEVEL=max` silently overrode the owner's own `effortLevel`. The symptom surfaced at 15:56 when `/effort` reported that max was overriding the session, with no visible cause.

Removed: the `env` block, both `PreToolUse` registrations of `guard.py`, the `SessionStart` registration of `session_bootstrap.py`, and the three scripts. `statusLine` was reverted from the `_python` shim to plain `python3` and verified working. Retained: `permissions`, whose rules match the owner's operating posture and whose removal would leave the surface bare now that the destructive classifier is gone.

A backup sits at `~/.claude/retired-anywhere-agents-20260715/`, holding the pre-removal `settings.json` and the three scripts. The scripts are recoverable from upstream regardless; the settings snapshot is not, because `~/.claude` does not track it.

Of the guard's four checks, two were inert under the shipped registration. The writing-style gate needs `Write`/`Edit`/`MultiEdit`, which upstream never wires, and the banner gate needs a `.agent-config/` directory that exists nowhere. Compound-cd blocking was pure friction. Only the destructive classifier carried value, and it largely duplicated rules already present.

The one capability worth salvaging is that classifier's wrapper piercing, which sees through `ssh`, `bash -c`, and `docker exec` to a depth native string patterns cannot reach. If wanted, it should be vendored into this harness deliberately under its own ADR rather than left as an unmanaged orphan.

`agent-harness` is canonical for both runtime surfaces going forward. `harnessctl probe` returns ok and `audit` reports no drift after the removal.

## 2026-07-15 (correction: the residue included the quota scripts)

The Removed and Retained lists above cover the settings blocks and the three hook scripts, and are correct on both. They are not the whole residue. The same accident also left `statusline.py` and `agent-quota.py`, upstream's under Apache-2.0 like the three, and those two were retained rather than removed: `9e22236` folded them into `harness/quota/`, where they are this repository's live quota surfaces. A reader of this file alone would take `permissions` for the only thing kept from upstream. Two files of upstream code were kept as well, and they are the part still running.

The `statusLine` sentence above is that gap in miniature. This entry verified that the `statusLine` block was identical to the upstream template, then reverted the `_python` shim to plain `python3` without asking where the script that block names had come from. It had come from the same place.

Nothing above is withdrawn. The three scripts named are the three that were removed, they were byte-identical as recorded, and the quota pair was never in that set. The provenance of those two, the verification against the research clone, and the settled attribution policy are recorded in the statusline-consolidation topic; both files now carry a provenance line. The origin index is `_dev/sources.md`.

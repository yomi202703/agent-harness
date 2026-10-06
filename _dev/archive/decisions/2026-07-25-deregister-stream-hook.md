# 2026-07-25 deregister the stream (personal-ops) collection hook

## What happened

The stream skill was retired on 2026-07-23 (plan
`packages/personal-ops-skill/docs/plan/stream-necessity.md`): Phase 3 deleted
`packages/personal-ops-skill/skills/stream/`, including
`scripts/hook_collect.py`. But the retirement was left half-done. Three
declarations outlived the code they named:

- `harness/config/hooks.toml` still declared `[[hooks]] id = "personal-ops"`
  pointing at the deleted `hook_collect.py`.
- `registry.toml` still declared `[skills.personal-ops]` and `[skills.stream]`
  with source dirs that no longer exist.
- `harness/machines/default.toml` still declared `device`,
  `personal_ops_home`, and `telemetry_home`, which only ever fed that hook.

## Why it surfaced now

Two failure modes, one root cause:

- `render_harness.hook_invocation` (`scripts/render_harness.py:209`) checks that
  a `script` hook's file exists and raises `hook script missing` when it does
  not. So every `harnessctl render / install / audit` aborted, and 23 tests
  went red. The harness could not be re-installed at all.
- The Codex surface was never re-installed after the 2026-07-23 hand-cleanup.
  `~/.codex/hooks.json` stayed a symlink to the 2026-07-23 rendered file, which
  still ran `hook_collect.py` on `SessionStart` and `UserPromptSubmit`. Every
  Codex session printed `can't open file '...hook_collect.py': [Errno 2]`. The
  Claude surface did not show this because its live `settings.json` had the
  hook removed by hand during the retirement (`.bak-pre-stream-retire` still
  carries the old entries); Codex was the asymmetric straggler.

This is the same incomplete-retirement shape the 2026-07-23 stocktake entry
warned about: a declaration that names a deleted thing is not inert, it is a
tripwire.

## Decision

Deregister, not restore. The stream retirement was deliberate and recorded;
the hook is orphaned cruft from finishing it incompletely. Completing the
retirement is the fix.

- Removed the `personal-ops` `[[hooks]]` block (and its `[hooks.timeouts]` /
  `[hooks.status_messages]` subtables) from `hooks.toml`, leaving a comment in
  its place so the next reader knows why the gap is there.
- Removed `[skills.personal-ops]` and `[skills.stream]` from `registry.toml`
  (they were the `status=missing` lines in audit).
- Removed the three dead keys from `machines/default.toml`. They named no
  consumer once the hook was gone, which is exactly the config-lies-about-use
  pattern that caused this. `machine_context` still renders any scalar key, so
  a future machine value drops straight back in; only the dead intent left.
- Ran `harnessctl install --replace` so both live surfaces re-render without
  the hook. `~/.codex/hooks.json` now points at a fresh render with no codex
  hooks at all (exec-guard and tabby are both claude-only), and the live error
  stops for new Codex sessions.

## What was NOT changed

- `scripts/harnessctl.py:63` keeps the `hook_collect.py in command` clause in
  `managed_hook_group`. It is the marker that lets a future `install` recognize
  and strip a stale hand-written personal-ops hook on any machine that still
  carries one, rather than preserving it as a foreign group. Retiring it is a
  separate cleanup with its own blast radius (other machines), out of scope
  here.
- No data under `~/personal-ops` or `~/.local/share/personal-ops-telemetry`
  was touched. This entry is about declarations, not the frozen archive.

## Tests

Two tests asserted on the retired hook's rendered output and were rewritten to
the post-retirement truth (not deleted, so the behavior they guard survives):

- `test_render_harness.py`:
  `test_runtime_render_uses_machine_overlay_and_isolated_home` ->
  `test_runtime_render_resolves_repo_root_and_leaves_codex_hookless`. It now
  checks the claude exec-guard hook resolves under the repo ROOT and codex
  renders an empty hook set, since device/home no longer surface in any hook.
- `test_e2e_harness.py`:
  `test_real_repo_installs_probes_and_rolls_back_in_isolated_home` now asserts
  the seeded stale `hook_collect.py` command is stripped and the repo's own
  Stop hook (tabby) takes its place, instead of matching the ROOT-based
  personal-ops command.

## Side effect: TODO item 28 (deferred install re-run) is closed

The `install --replace` run above was the exact action a deferred TODO item was
waiting on: "Re-run `harnessctl install` on mac-main to render right-research,
hn-pulse, and the new `logic` skill from the registry and prune the five
context-integrated skills' stale managed symlinks", blocked on
`[personal-ops stream-hook migration lands]`. That trigger is now cleared and
the re-run happened. right-research, hn-pulse, and logic are all in
`registry.toml`; audit reports `ok-link` for logic and right-research on both
surfaces and exits 0 with no dangling/stale/drift, so the interim hand symlinks
are now managed and the item is removed from TODO.

## PyYAML (adjacent, same session)

The remaining 20 test failures were unrelated: the skill-creator validator
`skillctl.py` runs under `/usr/bin/python3` (Apple system Python, chosen for
stability) and that interpreter had no PyYAML, so `quick_validate.py` crashed
on `import yaml`. Owner approved installing it. PyYAML 6.0.3 installed into both
the Homebrew python (user site) and `/usr/bin/python3` (user site). Full suite
is 190 passed.

# Portable reconcile

## 2026-07-15

The repository remains the single declarative source, but runtime files are
one-way rendered through client adapters. Shared instructions and skills stay
native; agents, hooks, and MCP use client-specific representations.

Machine paths, Python launchers, and device identifiers belong to overlays.
Credentials, trust, history, cache, telemetry, and mutable runtime state never
enter the repository. Runtime-to-repository flow remains an explicit adopt.

Claude settings are not owned wholesale. The installer replaces only hook
groups identified by the `AGENT_HARNESS_HOOK` marker and migrates the prior
personal-ops collector command. Codex hooks use a versioned rendered artifact.
All writes keep transaction backups and rollback restores the complete prior
file.

Git is only the transport layer. Pull is fast-forward-only and refuses dirty
trees. Client reconciliation happens after pull, never as a two-way filesystem
sync.

## 2026-07-15 (settings ownership: declared keys are seized, not merged)

The rule above names hook groups as the only thing the installer replaces in
Claude settings. That is now too narrow. `harness/config/settings.toml`
declares two keys beyond the hook groups, `env` and `statusLine`, and the
installer takes a declared key outright: the declared value is the whole
value, and an empty declaration claims the key and says it must carry
nothing. Audit reports one row per declared key rather than one for the file,
because a seized status line and an injected `env` are different incidents
and the row has to name which. Every undeclared key is still left alone.
`permissions` and the other keys the Claude UI writes are rejected from the
declaration at render, as is `hooks`, which `hooks.toml` owns through the
marker merge.

The plan for this work said identification should follow the
`AGENT_HARNESS_HOOK` marker idea and preserve other writers' entries. That
was reversed deliberately, and the reversal is the load-bearing judgment on
the branch. The marker is not the mechanism; it is a consequence of one.
Hooks need a marker because their list is a shared surface by design:
unrelated projects legitimately co-register on the same event and none of
them is wrong to be there, so the harness marks its own entries and preserves
the rest. `env` and `statusLine` hold one value between all comers. Nothing
can mark them, nothing can share them, and the only real question is who owns
the key. If the harness owns it, a foreign value is drift and audit says so.
If the harness preserved foreign values, any writer could seize the key and
the harness would call it fine. On a single-writer key, foreign-preservation
is not politeness but blindness, and it reproduces the accident this exists
to detect: the injected `CLAUDE_CODE_EFFORT_LEVEL=max` would have been read
as foreign, preserved, and left silent for the same forty minutes. Ownership
has to be of the key, not of entries within it, which is also why a
declaration listing only the variables the harness wants was rejected for
`env`.

This widens install's blast radius, and that is a real behavior change rather
than a refinement. Install now writes `statusLine` on a machine that never
carried it, where previously the harness wrote nothing into settings.json but
hook groups, and it now deletes a declared-empty key it never wrote, which is
how `env` returns to absent instead of to `{}`. Both follow from one
invariant: audit reports drift on a key exactly when install would change the
file. The counterweight is scope. Owning a key means writing it on every
install, which is right for mechanism and unacceptable for anything the UI
writes, because `permissions.allow` grows whenever the owner clicks "always
allow" and the harness would overwrite a choice made by hand. That boundary
is a render-time rejection rather than a comment, so it is a contract.

The removal entry's line that the wrapper-piercing classifier should be
vendored under its own ADR stands alongside the settled rule that a borrow
needs no ADR, because the two speak about different acts: adopting a
capability is a design decision and earns an entry for what it changes to the
harness, while the settled rule rejects only the provenance ceremony of an
ADR per borrow.

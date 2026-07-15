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

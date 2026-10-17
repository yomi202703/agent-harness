# Parallel runs

The [canonical caller procedure](../SKILL.md) defines execution, allocation and recovery. This page explains resource usage.

Each conversation occupies a window protected by a process-wide `flock` keyed by instance and target id. Separate callers therefore spread across available windows. A reply also locks its conversation id because the same conversation can be visible in several windows.

Windows share one Chromium process. A separate instance costs roughly 1.5 GB in the measured builds but isolates its draft state and session. Headless instances have no menu bar or AeroSpace room. The allocator scans running managed instances deterministically before growth; the allocation lock covers the cap check, port selection and launch. The cap and growth/wait controls are defined in the skill and executable configuration.

An unresolved attempt whose composer may hold text consumes capacity deliberately: its composer and app state may be needed for reconciliation. An issued attempt with a clean composer is reconciled by fetching its id and does not hold its instance. Non-mutating graph fetches can still use a held instance under its window lock without resetting its conversation. A process exit, missing window or elapsed idle interval does not release that evidence hold. Maintenance and owner resolution are described in the skill.

For sizing a batch, count simultaneously active conversations and unresolved holds. Queue work when the available capacity is exhausted. Poll invocation records without starting replacement sends. A long response occupies its instance until the original deadline even though its id has already been returned.

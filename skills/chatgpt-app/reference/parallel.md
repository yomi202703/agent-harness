# Parallel runs

The [canonical caller procedure](../SKILL.md) defines execution, allocation and recovery. This page explains resource usage.

Each conversation occupies a window protected by a process-wide `flock` keyed by instance and target id. Separate callers therefore spread across available windows. A reply also locks its conversation id because the same conversation can be visible in several windows.

Windows share one Chromium process. A separate instance costs roughly 1.5 GB in the measured builds but isolates its draft state and session. Headless instances have no menu bar or AeroSpace room. The allocator scans running managed instances deterministically before growth; the allocation lock covers the cap check, port selection and launch. The cap and growth/wait controls are defined in the skill and executable configuration.

Discovery, startup, opening windows and idle shutdown take the same per-instance lifecycle lock. A claim acquires its window lock before releasing the lifecycle lock, so shutdown cannot remove an instance between target discovery and attachment. The reaper rechecks idle age while locked, avoiding stale idle decisions after an instance has been used or restarted.

For sizing a batch, count simultaneously active conversations. Attempt records consume no allocation capacity after their operation ends. Queue work when the available capacity is exhausted. Poll invocation records to inspect ongoing sends. A long response occupies its window until the original deadline even though its id has already been returned.

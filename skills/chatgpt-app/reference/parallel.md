# Parallel runs

The [canonical caller procedure](../SKILL.md) defines execution, allocation and recovery. This page explains resource usage.

Each conversation occupies a window protected by a process-wide `flock` keyed by instance and target id. Separate callers therefore spread across available windows. A reply also locks its conversation id because the same conversation can be visible in several windows.

Windows share one Chromium process. A separate instance costs roughly 1.5 GB in the measured builds but isolates its draft state and session. Managed instances have visible windows, a native menu bar and an AeroSpace room. They launch with `CODEX_ELECTRON_START_IN_BACKGROUND=1`, an internal, undocumented app variable that selects `showInactive()` rather than startup `show()`/`focus()` (investigated 2026-10-19, Electron 42.3.0). This preserves keyboard focus; it does not hide the windows.

`--headless=new` did not suppress the windows, but it did affect their management: on build 26.1021.31345 the same managed profile started with that flag reported `ApplicationType="BackgroundOnly"` and had no windows in `aerospace list-windows --all`; without it the process reported `Foreground` and AeroSpace listed its window, while startup preserved keyboard focus and the focused workspace (measured 2026-10-28). This comparison does not establish that `BackgroundOnly` itself causes the exclusion. Managed ports 9336–9339 therefore omit the flag even when a caller requests it. AeroSpace assigns their workspace using the owner's existing configuration. Only deliberate `signin` and `show` focus that workspace.

The allocator scans running managed instances deterministically before growth and reuses completed chats through CDP navigation. It never opens a native New Window, which can take keyboard focus. If every window is occupied, it grows within the cap or follows the existing wait/busy behavior. Only direct `new-window` maintenance uses it, and it puts the previous focus back. The allocation lock covers the cap check, port selection and launch. The cap and growth/wait controls are defined in the skill and executable configuration. Deliberate `signin` and `show` still raise a window for the owner.

Discovery, startup and idle shutdown take the same per-instance lifecycle lock. A claim acquires its window lock before releasing the lifecycle lock, so shutdown cannot remove an instance between target discovery and attachment. The reaper rechecks idle age while locked, avoiding stale idle decisions after an instance has been used or restarted.

For sizing a batch, count simultaneously active conversations. Attempt records consume no allocation capacity after their operation ends. Queue work when the available capacity is exhausted. Poll invocation records to inspect ongoing sends. A long response occupies its window until the original deadline even though its id has already been returned.

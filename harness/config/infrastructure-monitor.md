# Infrastructure observations

`python3 harness/infrastructure/monitor.py once` probes TCP `1.1.1.1:443`
(Cloudflare's public resolver) with a three-second timeout. It records Mach
continuous and absolute clocks and `kern.bootsessionuuid` on macOS. Fully
overridden observations also work on other platforms. No worker action follows
an observation.

The default persistent store is `~/.local/state/agent-harness/infrastructure`,
shared across worktrees and harness restarts. `--state-dir DIR` isolates a store.
`status` reads `state.json` without probing; it returns `UNKNOWN` after 300
seconds without an observation. A missing store also returns `UNKNOWN` with
null `checked_at` and `boot_id`. `status` also prints `reboots`: the reboot
events in `history.jsonl`, oldest first, each with its `at` time and its
`previous_boot_id` and `boot_id`.

Three failed probes confirm an outage beginning at the first failure. One
successful probe closes it. One or two failures followed by success create no
outage. Observation gaps alone never count as failed probes, and a sleep
interval or reboot restarts an unconfirmed failure streak. A confirmed outage
is split around sleep; a failed wake probe resumes it at wake without counting
the unobserved sleep as a network outage. Each confirmed
outage has one JSONL history record with `end: null` until recovery; recovery
atomically replaces that record with its end time. Sleep intervals and reboot
events have their own records. A pending-observation journal and stable event
ids recover interrupted state/history writes on the next `once` invocation.
An exclusive observer lock serializes writes; state and history replacements
use flushed same-directory temporary files. Sleep differences of 10ms or less
are ignored to avoid recording latency between the two clock reads as sleep.

The resident Supervisor (`harness/supervisor/supervisor.py serve`) runs `once`
every 60 seconds; no launchd job of its own schedules it
(docs/specs/supervisor-owns.md item 1). When the Supervisor starts it boots
out the retired launchd jobs `local.agent-harness.infrastructure-monitor` and
`com.ivymee.explore-sweep` if they are loaded, and removes their plist files
from `~/Library/LaunchAgents`. While the Supervisor is not running no
observation is made and `status` reports `UNKNOWN`, never a stale `ONLINE`.
Reboot detection happens on the first observation after the Supervisor starts.

`monitor.py excluded --state-dir DIR --since ISO8601 --until ISO8601 --kind work`
returns the union of recorded network and sleep intervals clipped to that window,
as `excluded_seconds`. Open network intervals run through `--until`, but no further than
`STALE_SECONDS` after the last observation; reboot events
are not exclusions. `--kind local` returns zero. The reader never probes.
`AGENT_HARNESS_INFRA_STATE_DIR` overrides the shared directory for the monitor and
its consumers, including isolated checks.

A round's writer and reviewer have no deadline. A round stops `died` only when a
worker's pane or process is gone, or when its launch never started a process. A
failed read of a pane that overlaps a recorded interval is held as
`infrastructure_hold` while the round goes on watching the worker; one still gone
after recovery stops the round so. Overlap does not establish a cause. The
Supervisor, which runs the farm, does not re-run a stopped round: it escalates
the stop to the main session, and the answer starts the lane's next round in the
same round directory, whose workers are told the stop and the answer
(docs/specs/escalation.md item 5). A round that crossed a reboot is stopped as
`infrastructure_hold` with code `reboot_recovery` and escalated the same way; no
reboot is recovered in place.

A live worker stops no round, whatever herdr shows it doing
(docs/specs/worker-alive.md). One not seen `working` for 10 s of time the Mac was
awake, `blocked` included, rests: the main session is escalated to while the
round goes on waiting, and its answer is sent to that same worker, after `esc`
when herdr shows it `blocked`. A failed read that overlaps a recorded interval is
no rest. No permission is approved automatically.

Clock semantics follow Apple's
[Mach clock declarations](https://github.com/apple/darwin-xnu/blob/main/osfmk/mach/mach_time.h)
and [absolute clock documentation](https://developer.apple.com/documentation/kernel/1462446-mach_absolute_time).

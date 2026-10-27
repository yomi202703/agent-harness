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

The optional `infrastructure-monitor.plist` runs `once` every 60 seconds and
at load. It lets macOS sleep normally. To install it after choosing the stable
repository checkout, run the following from that checkout with the Python
interpreter that launchd should use:

```sh
python3 - <<'PY'
import pathlib, plistlib, sys
root = pathlib.Path.cwd().resolve()
source = root / 'harness/config/infrastructure-monitor.plist'
job = plistlib.loads(source.read_bytes())
job['ProgramArguments'][:2] = [sys.executable, str(root / 'harness/infrastructure/monitor.py')]
destination = pathlib.Path.home() / 'Library/LaunchAgents/local.agent-harness.infrastructure-monitor.plist'
destination.parent.mkdir(parents=True, exist_ok=True)
destination.write_bytes(plistlib.dumps(job))
print(destination)
PY
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/local.agent-harness.infrastructure-monitor.plist"
```

The template is inert until rendered and bootstrapped. Installing it changes
machine state outside this tree, so the owner runs these steps once, after this
monitor lands on main; no harness command installs it. Until then no observation
is scheduled and `status` reports `UNKNOWN`, never a stale `ONLINE`. It schedules observations
while the user is logged in; reboot detection happens on the first observation
after login.

`monitor.py excluded --state-dir DIR --since ISO8601 --until ISO8601 --kind work`
returns the union of recorded network and sleep intervals clipped to that window,
as `excluded_seconds`. Open network intervals run through `--until`, but no further than
`STALE_SECONDS` after the last observation; reboot events
are not exclusions. `--kind local` returns zero. The reader never probes.
`AGENT_HARNESS_INFRA_STATE_DIR` overrides the shared directory for the monitor and
its consumers, including isolated checks.

Writer/reviewer deadlines in `round.py` exclude those recorded seconds. Local commands and herdr calls keep their local
timeouts. A failure overlapping a recorded interval is held as
`infrastructure_hold`; after recovery, `round.py --retry` rechecks the existing
report and worker without spending the normal retry; the farm controller runs
that retry itself once the outage closes. It preserves an existing
live attempt and its deadline. Overlap does not establish a cause.
A round that crossed a reboot is held as `infrastructure_hold` with code
`reboot_recovery`. The farm controller does not retry it on its own: it parks
the lane for an acknowledgement, after `herdr --resume`, and then runs
`--retry`. That retry only rechecks worker identity, and a reboot spends no
normal retry.
A herdr `blocked` worker returns exit 12 with stop state `blocked`; resolve input
or approval externally and use `--resume`. No permission is approved automatically.

Clock semantics follow Apple's
[Mach clock declarations](https://github.com/apple/darwin-xnu/blob/main/osfmk/mach/mach_time.h)
and [absolute clock documentation](https://developer.apple.com/documentation/kernel/1462446-mach_absolute_time).

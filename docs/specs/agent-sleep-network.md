# Agents survive a network drop or machine sleep

## Scope

The owner said: 「あと、wifi接続できないorsleepみたいなケースでagentが落ちてしまうみたいなケースの解決策を考えるをtodoに残しておいて.」 Earlier the owner said: 「私が止めることはない,あるとすればwifiが途切れたかsleepになったくらいだ。私がlaneを止めることは絶対にないと思っていい」

Observed so far (2026-10-18 to 2026-10-19):

- At 15:19:44-49 JST on 2026-10-19 the display turned off and the Mac entered idle sleep on battery; three concurrent ChatGPT outside-check sends on ports 9336-9338 ended within the same second with "CDP socket closed" (`_dev/explore/outside-timeout/report.md`, from `pmset -g log`). The sends go through `skills/chatgpt-app/scripts/ask.py`, called by `skills/herdr-ops/scripts/outside_check.py`.
- A read-only investigation worker stalled for about 10 hours while the network was down (the owner: 「ネット切れてた」); its round machinery kept polling.
- An investigation of failure times found three failures matching a network drop or sleep and two that did not (2026-10-18, summary only; its directory was deleted).
- `skills/herdr-ops/scripts/round.py` treats a lost worker as `died` and allows one counted retry; a second loss is `exhausted`.

On 2026-10-20 the owner pasted a draft spec, "Spec v3 Draft: Infrastructure Failure Awareness", and said: 「B. 分けてOK」, choosing to split it into three rows by its phases and to verify each with a one-off check through a named entry point instead of kept tests. This row is Phase 1. Phase 2 (deadline correction, retry preservation, ChatGPT failure detail) and Phase 3 (reboot recovery) are separate rows that use this monitor.

Finished behaviour (Phase 1: Infrastructure Monitor, persistence, network, sleep and reboot detection):

1. Create `harness/infrastructure/monitor.py`, shared by the whole harness. It only observes; it never restarts, retries or judges a worker or report. `round.py`, `wait_any.py` and `outside_check.py` do not grow their own network monitors.
2. `python3 harness/infrastructure/monitor.py once --state-dir DIR` makes one observation and records it:
   - network: a reachability probe of an outside host. The state is `ONLINE`, `OFFLINE` or `UNKNOWN`. Three consecutive failed probes make it `OFFLINE`; one successful probe makes it `ONLINE`. An outage starts at the first failed probe of the streak and ends at the successful probe.
   - sleep: the gap between the macOS continuous clock (counts sleep) and the awake clock (does not) since the previous observation of the same boot is a sleep interval, recorded as ending at this observation. A gap with no observation during sleep is not recorded as a network outage.
   - reboot: a changed boot identifier is a reboot event. Clock values from another boot are never compared with this boot's.
   - For a check without a real outage or sleep, `once` accepts overrides: `--now ISO8601`, `--probe ok|fail`, `--continuous SECONDS`, `--awake SECONDS`, `--boot-id TEXT`. Without them it reads the real values.
3. `DIR/state.json` holds the current state and is replaced atomically. `DIR/history.jsonl` keeps one JSON line per state change (network outage start and end, sleep interval, reboot), with ISO8601 `start`/`end` or `at` and a `kind` of `network`, `sleep` or `reboot`. History survives monitor and harness restarts.
4. `python3 harness/infrastructure/monitor.py status --state-dir DIR [--now ISO8601]` prints one JSON object with at least `network`, `checked_at` and `boot_id`. When the last observation is older than 300 seconds at `--now` (default: the real time), `network` is `UNKNOWN`: an old success is never reported as current `ONLINE`.
5. Without `--state-dir`, the monitor uses a default directory outside the repository, chosen by the implementer and named in Execution notes. How the monitor is run periodically (for example a launchd job) is the implementer's choice, also named in Execution notes.

Non-goals are the draft's: no `caffeinate`, no progress watchdog, no transcript watching, no CPU or memory checks, no agent hooks, no cause inference, no event delivery, no external database, no automatic re-instruction, no timeout unification.

Do not add kept tests.

## Owned paths

- `harness/infrastructure/monitor.py`
- `harness/config/**`

## Acceptance

`python3 -c 'import sys,json,tempfile,subprocess as s,datetime as D;d=tempfile.mkdtemp();M=[sys.executable,"harness/infrastructure/monitor.py"];T=lambda h,m,x=0:"2026-01-01T%02d:%02d:%02dZ"%(h,m,x);P=lambda v:D.datetime.fromisoformat(v.replace("Z","+00:00"));o=lambda now,pr,c,a,b="b1":s.run(M+["once","--state-dir",d,"--now",now,"--probe",pr,"--continuous",str(c),"--awake",str(a),"--boot-id",b],check=True,capture_output=True);st=lambda now:json.loads(s.run(M+["status","--state-dir",d,"--now",now],check=True,capture_output=True,text=True).stdout);H=lambda k:[e for e in map(json.loads,open(d+"/history.jsonl").read().splitlines()) if e["kind"]==k];o(T(14,0),"ok",0,0);assert st(T(14,0,10))["network"]=="ONLINE";o(T(14,1),"fail",60,60);o(T(14,1,10),"fail",70,70);assert st(T(14,1,15))["network"]=="ONLINE";o(T(14,1,20),"fail",80,80);assert st(T(14,1,25))["network"]=="OFFLINE";o(T(14,5),"ok",300,300);assert st(T(14,5,5))["network"]=="ONLINE";n=H("network");assert len(n)==1 and P(n[0]["start"])==P(T(14,1)) and P(n[0]["end"])==P(T(14,5)),n;assert st(T(15,0))["network"]=="UNKNOWN";assert not H("sleep");o(T(14,10),"ok",600,600);o(T(14,30),"ok",1800,1200);z=H("sleep");assert len(z)==1 and P(z[0]["end"])==P(T(14,30)) and P(z[0]["start"])==P(T(14,20)),z;assert len(H("network"))==1;o(T(14,40),"ok",10,10,"b2");assert len(H("reboot"))==1 and len(H("sleep"))==1;assert st(T(14,40,5))["boot_id"]=="b2"'`

## Execution notes

Admitted 2026-10-19 on the owner's word as a row to think about; the controller escalates it as acceptance-missing until its behaviour is settled.

Implemented 2026-10-20 (lane 223110-1):

- Default state directory: `~/.local/state/agent-harness/infrastructure`, outside every worktree and shared by them.
- Periodic run: the launchd agent template `harness/config/infrastructure-monitor.plist` runs `monitor.py once` at load and every 60 seconds without preventing sleep. Installing it writes `~/Library/LaunchAgents` outside this tree, so the owner installs it once from the stable checkout with the steps in `harness/config/infrastructure-monitor.md`. Until then nothing observes on a schedule and `status` reports `UNKNOWN`, never a stale `ONLINE`.
- The probe is one TCP connection to `1.1.1.1:443` with a three-second timeout; sleep uses the Mach continuous and absolute clocks; the boot identifier is `kern.bootsessionuuid`.

Reconciliation 41817ff3bcb9ea328b40c808126a9463e9476cbe t-ah-20261019-223110 DONE: Landed 223110-1 at 2e6af7807e8f3ab6819e6e3a9a6fd222d7b967e4


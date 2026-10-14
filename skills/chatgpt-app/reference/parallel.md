<!-- chatgpt-app ── placing and capping concurrent runs: windows, instances, headless growth, cleanup. Open from SKILL.md when a run must sit on a named window or instance, when the ceiling is wrong, or when growth must be off. -->

# parallel

A conversation needs a window, and a window belongs to an app instance. Every run takes an flock on the window it uses, keyed by port and target id, so concurrent callers in separate processes and separate sessions spread over free windows instead of sharing one composer. Nothing below is needed for an ordinary run: a bare `ask.py "<prompt>"` finds a free window, grows one when it has to, and releases it at exit.

## Three ways to have more than one conversation

- Another window in the running app: `ask.py new-window` opens one through the app's File menu and prints its target id. This is the only route that touches the screen, and it puts the screen back. Cheap, shares one process, and on a workspace account it is the route that can refuse (see `faq.md`).
- Another instance: `ask.py up --port 9335 --profile DIR` starts a second app with its own Chromium profile and debug port, driven with `--port 9335`. The ChatGPT session does not live in the Chromium profile, so the profile directory is scratch; it lives in CODEX_HOME. A hand-started instance like this runs on the owner's `~/.codex` and comes up signed in, sharing the owner's new-chat draft, so only a send pinned to its port uses it. A managed port (9336-9339) is never started this way: `ask.py up --port N` starts it on its own home as growth does, and `--profile` naming a managed profile exits 2. A second instance needs its own `--user-data-dir`: without one, `open -n` hands the arguments to the app already running.
- Another instance with no screen: add `--headless` to that launch. The instance has no window, no menu bar and no AeroSpace room, and CDP drives it the same. Reach for this when a run must not touch what the owner is looking at.

Windows are cheap and share a process; an instance is a whole Chromium at roughly 1.5GB but is independent of the others. When `new-window` refuses, an instance is the way through.

## Growth, which is the default

An unpinned run takes windows only on managed instances started on their own homes, never in the owner's app; one that finds every such window busy starts a headless managed instance rather than queueing, prints one line to stderr naming the port, and claims a window there. Managed instances live on ports 9336-9339 with profiles under `~/Library/Caches/chatgpt-app/instance-<port>`, all four managed ports (9336 to 9339) at a time. Each runs on its own CODEX_HOME, `~/.local/state/chatgpt-app/homes/home-<port>` (0700, outside the purgeable cache), which the owner signs in once with `ask.py signin --port <port>`; its draft state is removed before every start (ui-contract.md, each managed port's own CODEX_HOME).

- `--max-instances N` moves that ceiling; `--no-grow` refuses to grow at all and waits instead.
- `--wait N` bounds how long a run queues for a window before exit 6. The send's `--timeout` bounds the queueing too, since it covers the whole send from the claim on; a queue it ends first exits 5 (2026-10-13).
- A pinned `--port` or `--window` turns growth off for that run: it named a place and waits for it.
- Growth runs under one allocation lock: the cap is checked, a port chosen and the instance launched while it is held, so callers arriving together never pass `--max-instances`.
- `--meta` records the port that answered, which is not always the port that was asked for.
- The owner's app is on port 9334 unless `CHATGPT_APP_CDP_PORT` says otherwise, and `--port` overrides both for one run.

## Placing and inspecting

```bash
ask.py windows                    # every window of one instance: id, live, busy, model
ask.py --window 52A0062A "…"         # that window, on whichever instance holds it; waits while it is busy, refused if it holds a conversation it cannot reset
ask.py close-window 52A0062A
ask.py instances                  # owner's app and every managed one, with busy counts
ask.py down                       # quit the managed instances
```

`ask.py down` quits managed instances only and refuses the owner's app; `--port N` limits it to one. The viewer that `show` starts on port 9340 is left up by a bare `down`, because the owner may be reading it; `ask.py down --port 9340` quits it. No send runs there and no claim navigates it. A headless instance is invisible and keeps a signed-in session listening on 127.0.0.1, so a fetch quits its managed instance when it returns and no other run holds a window there; the conversation stays on the account for `fetch ID`. Since 2026-10-13 every send leaves shutdown to the detached reaper so teardown cannot delay its return past `--timeout`. A managed instance quits after 30 idle minutes (`IDLE_SECONDS`, by the reaper growth starts); `down` is for quitting them sooner. Quitting a managed instance (`stop_instance`, and `down` through the same step, `_quit_with_helpers`) also stops its crashpad helpers, which outlive it: crashpad's launcher leaves them in a session of their own with launchd as their parent, so a signal to the app pid never reaches them. `down --port 9340` stops the viewer's own pair the same way; `stop_instance` keeps refusing the viewer, so no automated route (reaper, retire, `quit_if_free`, signin) quits it. One `ps` before the quit only proposes pids: those whose command is a crashpad handler with `--database` exactly that instance's own profile and which started no earlier than it did. What a pid is is decided only when it is signalled (finding 9:1): one step (`_signal_if_helper`) reads its start time to the microsecond (`proc_pidinfo` `PROC_PIDTBSDINFO`, `pbi_start_tvsec`/`pbi_start_tvusec`), its whole command, and its start time again, and signals it only if both reads are equal, the command is a crashpad handler of that instance's profile, and it started no earlier than the instance (read the same way before the quit). So a listed pid that went to any other process, at any moment and within the same second too, is spared; one that went to another crash helper of that same profile is itself a helper of it and is stopped. One gap remains, and it is a macOS limit accepted by d-ah-20261011-121027, not a defect: between the second start read and the signal, two system calls apart, a helper can exit and its pid go to a new process, which is then signalled (as is a helper that execs another program in place between the command read and the signal). macOS gives an unprivileged process no way to signal a process by identity rather than by pid (no pidfd; a task port needs entitlements, and crashpad leaves the process group by setsid). Older orphans, other instances' helpers, the viewer's (while it is not the one quit) and the owner's app's are left alone. Helpers of an instance that died some other way (a crash, an outside kill) are not collected by any later quit. The profile directories stay behind and make the next growth faster, except one retired for the attestation challenge, which is deleted.

`windows` marks a window `live: false` when its page outlives the native window; a claim skips those and `close-window` clears them.

## Where the windows sit

ChatGPT.app is a normal AeroSpace switcher slot. Sending still goes over CDP, so a window does not need to be focused. MCP / axi Chrome stays on workspace `auto`.

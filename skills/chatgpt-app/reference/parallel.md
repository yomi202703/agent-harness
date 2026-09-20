<!-- chatgpt-app ── placing and capping concurrent runs: windows, instances, headless growth, cleanup. Open from SKILL.md when a run must sit on a named window or instance, when the ceiling is wrong, or when growth must be off. -->

# parallel

A conversation needs a window, and a window belongs to an app instance. Every run takes an flock on the window it uses, keyed by port and target id, so concurrent callers in separate processes and separate sessions spread over free windows instead of sharing one composer. Nothing below is needed for an ordinary run: a bare `ask.py "<prompt>"` finds a free window, grows one when it has to, and releases it at exit.

## Three ways to have more than one conversation

- Another window in the running app: `ask.py new-window` opens one through the app's File menu and prints its target id. This is the only route that touches the screen, and it puts the screen back. Cheap, shares one process, and on a workspace account it is the route that can refuse (see `faq.md`).
- Another instance: `ask.py up --port 9335 --profile DIR` starts a second app with its own Chromium profile and debug port, driven with `--port 9335`. It comes up already signed in, because the ChatGPT session does not live in the Chromium profile, so the profile directory is scratch. A second instance needs its own `--user-data-dir`: without one, `open -n` hands the arguments to the app already running.
- Another instance with no screen: add `--headless` to that launch. The instance has no window, no menu bar and no AeroSpace room, and CDP drives it the same. Reach for this when a run must not touch what the owner is looking at.

Windows are cheap and share a process; an instance is a whole Chromium at roughly 1.5GB but is independent of the others. When `new-window` refuses, an instance is the way through.

## Growth, which is the default

A run that finds every window busy starts a headless managed instance rather than queueing, prints one line to stderr naming the port, and claims a window there. Managed instances live on ports 9336-9339 with profiles under `~/Library/Caches/chatgpt-app/instance-<port>`, two of them at a time.

- `--max-instances N` moves that ceiling; `--no-grow` refuses to grow at all and waits instead.
- `--wait N` bounds how long a run queues for a window before exit 6.
- A pinned `--port` or `--window` turns growth off for that run: it named a place and waits for it.
- `--meta` records the port that answered, which is not always the port that was asked for.
- The owner's app is on port 9334 unless `CHATGPT_APP_CDP_PORT` says otherwise, and `--port` overrides both for one run.

## Placing and inspecting

```bash
ask.py windows                    # every window of one instance: id, live, busy, model
ask.py --window 52A0062A --new "…"   # that window, waiting for it if it is busy
ask.py close-window 52A0062A
ask.py instances                  # owner's app and every managed one, with busy counts
ask.py down                       # quit the managed instances
```

`ask.py down` quits managed instances only and refuses the owner's app; `--port N` limits it to one. Quit them when a fan-out is over: a headless instance is invisible, keeps a signed-in session listening on 127.0.0.1, and does not go away when the owner closes windows. The profile directories stay behind and make the next growth faster.

`windows` marks a window `live: false` when its page outlives the native window; a claim skips those and `close-window` clears them.

## Where the windows sit

AeroSpace parks every `com.openai.codex` window on room 10, the automation room, through `~/.aerospace.toml`. Nothing here depends on that: sending goes over CDP, so a window drives from a room nobody is looking at, and a managed instance has no window at all.

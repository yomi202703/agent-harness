---
name: chatgpt-app
description: Ask the signed-in ChatGPT desktop app and capture its reply; not browser automation or tool-using agents.
---

# chatgpt-app

Send a prompt to the ChatGPT desktop app and read the reply back, over the Chrome DevTools Protocol the app exposes when launched with a debug port. CDP is the only route: the app's AppleScript dictionary is not wired.

## Invariants

- `S=~/.claude/skills/chatgpt-app/scripts`, and every command below is `python3 $S/ask.py …`. macOS only.
- Every prompt is a real conversation on the owner's account and workspace, and one window is one conversation.
- The app must be launched with the debug port, and a running app cannot be given one afterwards. When the owner's app is already open without one - the ordinary case - `ask.py up` and every prompt leave it alone and start a headless instance instead. Never ask the owner to quit their app.
- **One dead port is not an outage.** `--port` names a single instance and is not how the app is reached: a prompt with no `--port` claims a window on whatever instance is live, including the headless ones this script starts. Only `status` and `windows` answer about one port, and they say `alive_elsewhere` when another is up. Never conclude from a single `alive: false` that ChatGPT is unusable, and never ask the owner to quit their app before checking that field.
- Nothing here takes the owner's screen, and no change may make it. Launches go through `open -g`, sending and temporary chat are DOM over CDP, and the one route that needs the menu bar puts the previous frontmost process and AeroSpace room back.
- Write the prompt in English whatever the conversation's language, and ask for one JSON object; read the last balanced object in the reply, because the turn's text carries code-fence chrome with it.
- Every run sets the reasoning effort to 極高 (`max`) unless `--effort none|medium|high|keep` says otherwise; the locked Pro stop is never used. The model is whatever the picker has checked (usually 最新) and is not pinned from here, so pass `--meta PATH` on every run and let the ledger record `model` and `effort`.

## Run

1. `ask.py up`, once per app launch. `ask.py status` says whether it is needed.
2. `ask.py --new --timeout N --meta /tmp/meta.json "<prompt>"`. Add `--temporary` to keep the run out of the account's history; it is entered over the DOM, headless and without focus. seats and exsource run `--new` alone, so their chats stay in the history (d-ah-20260915-009, superseded by d-ah-20260918-001, d-ah-20260915-011). Size `--timeout` to the task: a reasoning model sits for minutes with no text before it answers.
3. Read the exit code, not stdout alone: 0 reply printed, 1 app or window not reachable, 2 usage, 3 not signed in, 4 temporary chat could not be entered, 5 timed out with partial text printed, 6 every window was busy.
4. `ask.py down` when a fan-out is over, if any run printed that it started an instance.

`--new` is a claim, not a click: it takes a window that carries no turns, otherwise navigates a managed instance's window whose conversation has finished back to the index page (which is a clean chat), and opens a window only when neither is to be had, so a prompt never lands in the owner's open thread (d-ah-20260930-190529). The sidebar's New chat button is not a route ── it is found and clicked and the conversation does not clear (measured on 26.924 and 26.928). On 26.928 File > New Window opens nothing on a headless instance either, which is what the navigation is for: a managed window holds a conversation after one prompt, and without a way to clear it `--new` finds nothing clean and waits out its whole `--wait`. The owner's own windows are never navigated. When nothing clean can be had, the run exits 1 and names the window it refused rather than sending.

Parallel callers need nothing extra: each run locks the window it takes and starts a headless instance of its own when every window is busy, so separate sessions get separate conversations.

`ask.py` returns when the reply has settled - a new assistant turn, no stop button, no streaming marker, and the same text three reads running - so wait for it to print rather than polling the app yourself. When a capture fails, rerun with `--new`; there is no reload step.

## Callers in other skills

A skill that runs ask.py from code imports `scripts/client.py` through a relative symlink, `<skill>/scripts/chatgpt_client.py -> ../../chatgpt-app/scripts/client.py`, and names `chatgpt-app` in its `requires` in registry.toml; `skillctl validate` refuses a link out of a skill that does not. seats and exsource do this (d-ah-20260930-020741). The client holds the argv, the `--meta` reading, the exit-code meanings and the reply repair, so when ask.py changes, change the client and leave the callers alone. A caller's docs name only its own choices and point here for the rest.

## Reference

- `reference/parallel.md` - how windows, instances and headless growth relate, the flags that place or cap them, and the cleanup. Open it to put a run on a named window or instance, to change the ceiling, or to turn growth off.
- `reference/faq.md` - symptom to cause to move, for every failure this app produces. Open it when a run exits non-zero, hangs, or returns something that is not an answer.
- `reference/ui-contract.md` - the DOM and CDP hooks the script is coupled to. Open it when the app updates and a run returns empty or truncated text.

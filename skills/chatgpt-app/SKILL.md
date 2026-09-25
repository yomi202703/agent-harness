---
name: chatgpt-app
description: Ask the signed-in ChatGPT desktop app and capture its reply; use for "ask ChatGPT", "chatgpt app に聞いて", or `/chatgpt-app`, not browser automation or tool-using agents.
---

# chatgpt-app

Send a prompt to the ChatGPT desktop app and read the reply back, over the Chrome DevTools Protocol the app exposes when launched with a debug port. CDP is the only route: the app's AppleScript dictionary is not wired.

## Invariants

- `S=~/.claude/skills/chatgpt-app/scripts`, and every command below is `python3 $S/ask.py …`. macOS only.
- Every prompt is a real conversation on the owner's account and workspace, and one window is one conversation.
- The app must be launched with the debug port; a running app cannot be given one afterwards. `ask.py up` launches it and refuses to kill an app that is already up.
- **One dead port is not an outage.** `--port` names a single instance and is not how the app is reached: a prompt with no `--port` claims a window on whatever instance is live, including the headless ones this script starts. Only `status` and `windows` answer about one port, and they say `alive_elsewhere` when another is up. Never conclude from a single `alive: false` that ChatGPT is unusable, and never ask the owner to quit their app before checking that field.
- Nothing here takes the owner's screen, and no change may make it. Launches go through `open -g`, sending and temporary chat are DOM over CDP, and the one route that needs the menu bar puts the previous frontmost process and AeroSpace room back.
- Write the prompt in English whatever the conversation's language, and ask for one JSON object; read the last balanced object in the reply, because the turn's text carries code-fence chrome with it.
- The model is whatever the app's picker shows and cannot be pinned from here, so pass `--meta PATH` on every run and let the ledger say what answered.

## Run

1. `ask.py up`, once per app launch. `ask.py status` says whether it is needed.
2. `ask.py --new --timeout N --meta /tmp/meta.json "<prompt>"`. Add `--temporary` to keep the run out of the account's history. Size `--timeout` to the task: a reasoning model sits for minutes with no text before it answers.
3. Read the exit code, not stdout alone: 0 reply printed, 1 app or window not reachable, 2 usage, 3 not signed in, 4 temporary chat could not be entered, 5 timed out with partial text printed, 6 every window was busy.
4. `ask.py down` when a fan-out is over, if any run printed that it started an instance.

Parallel callers need nothing extra: each run locks the window it takes and starts a headless instance of its own when every window is busy, so separate sessions get separate conversations.

`ask.py` returns when the reply has settled - a new assistant turn, no stop button, no streaming marker, and the same text three reads running - so wait for it to print rather than polling the app yourself. When a capture fails, rerun with `--new`; there is no reload step.

## Reference

- `reference/parallel.md` - how windows, instances and headless growth relate, the flags that place or cap them, and the cleanup. Open it to put a run on a named window or instance, to change the ceiling, or to turn growth off.
- `reference/faq.md` - symptom to cause to move, for every failure this app produces. Open it when a run exits non-zero, hangs, or returns something that is not an answer.
- `reference/ui-contract.md` - the DOM and CDP hooks the script is coupled to. Open it when the app updates and a run returns empty or truncated text.

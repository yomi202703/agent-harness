---
name: chatgpt-app
description: Drive the signed-in ChatGPT desktop app from a Claude session over its Chrome DevTools debug port - send a prompt, capture the reply - so a consumer ChatGPT with its product search layer can answer or check something, at no API cost. Fires on "ask ChatGPT", "chatgpt app に聞いて", "/chatgpt-app", and as the launcher behind the seats `outside` seat. Not a browser automation and not an agent runtime with tools you can restrict.
---

# chatgpt-app

Send a prompt to the ChatGPT desktop app and read the reply back, through the Chrome DevTools Protocol the app exposes when launched with a debug port. Use CDP, not AppleScript: the app's AppleScript dictionary is not wired.

## Hot path

- The app must be launched with the port; a running app cannot be given one afterwards. `python3 scripts/ask.py up` runs `open -a ChatGPT --args --remote-debugging-port=9334` and waits for a chat window. If the app is already running without the port it refuses and tells you to quit it: this script never kills the app.
- Port 9334 by default (`CHATGPT_APP_CDP_PORT` overrides). The chat window is the page target whose URL is exactly `app://-/index.html`; the mascot overlay and the detached side panel are separate page targets with no composer and are skipped.
- One app, one conversation at a time. Do not open extra windows through `Target.createTarget`; they come up blank. Parallel callers serialise; `skills/seats/scripts/chatgpt.py` holds a process-wide lock for exactly this.
- Every prompt is a real conversation on the owner's account and workspace. `--temporary` enters a temporary chat first so a scripted run does not land in the history; it goes through the app's File menu via System Events, needs the Accessibility permission for the terminal, and acts on the frontmost window. The script verifies the DOM indicator, never the click.
- Phrase prompts in English whatever the conversation's language, and ask for the answer as a single JSON object. The reply is the turn's `innerText`, so a code block's header chrome comes with it; take the last balanced JSON object rather than trusting the whole string.
- The app's model is whatever the picker shows. It cannot be pinned from here; always pass `--meta PATH` so the picker value is recorded beside the reply and a ledger can say what ran.

## Use it

```bash
S=~/.claude/skills/chatgpt-app/scripts
python3 $S/ask.py up                                   # once per app launch
python3 $S/ask.py status                               # {alive, window, composer, login, temporary, model, ...}
python3 $S/ask.py --new "Reply with exactly the single word PONG."
python3 $S/ask.py --new --temporary --timeout 600 --meta /tmp/meta.json "..."
```

Exit codes: 0 reply printed, 1 app or window not reachable, 2 usage, 3 not signed in, 4 temporary chat could not be entered, 5 timed out (partial text is still printed, so read the code and not only stdout).

## Waiting for the reply

Wait for `ask.py` to print: it polls until a new assistant turn exists, no stop button is shown, no turn carries `data-markdown-animated`, and the text has been identical on three consecutive reads. A reasoning model can sit for minutes with the stop button up and no text; wait it out, it is not a stall. Size `--timeout` to the task: a long answer takes a few minutes. There is no reload step; when a capture fails, rerun with `--new`.

The whole coupling to the UI is the constants at the top of `ask.py`: composer `.ProseMirror[role=textbox]`, send button labelled 送信 / Send (appears once text is present; Enter is the fallback), user turn `[data-markdown-text-tone="user-message"]`, assistant turn `[data-markdown-text-style="assistant-message"]`, streaming marker `data-markdown-animated`. Repair drift there and nowhere else.

## When a run misbehaves

- Ended in a second with exit 1: the app is up without the port, or only the mascot window exists. `ask.py status` says which.
- Exit 3: the window shows a login prompt. Sign in once in the app; the app keeps it.
- Exit 4: Accessibility is off for the terminal (System Settings → Privacy & Security → Accessibility), or the chat window is not frontmost.
- Empty or truncated reply with exit 0: the selectors drifted. Probe with `python3 -c 'import cdp; ...'` against the main target and update the constants at the top of `ask.py`. Probe the app, not chatgpt.com: the site's hooks are not the app's.

## Limits

- The debug port is bound to 127.0.0.1; quit the app when the run is over rather than leaving the signed-in session listening to every local process.
- No tool allow list and no cost figure: ChatGPT decides for itself whether to search, and the reply carries no token count. A caller that needs a claim checked asks for the URL and verifies the URL itself.
- macOS only (`open -a`, System Events).

<!-- chatgpt-app ── symptom to cause to move, for the failures this app produces. Open from SKILL.md when a run exits non-zero, hangs, or returns something that is not an answer. -->

# faq

Each entry is a symptom, what it is, and the move. `ask.py status` and `ask.py windows` answer most of the first question; both are read-only and never queue behind a running prompt.

## The run ended in about a second with exit 1

The only page targets are the mascot overlay and the detached side panel, or no headless instance could start. `ask.py status` says which. An owner's app open without a debug port is not this failure: `ask.py up` and every prompt leave it alone and start a headless instance on 9336-9339, so never ask the owner to quit it.

## `--new` sits for the whole `--wait` and exits 6, although `windows` shows nothing generating

Every reachable window holds a conversation and none could be made clean. A managed window holds one after a single prompt, File > New Window opens nothing on a headless instance (app 26.928), and the managed cap is met, so the claim has `reset_chat` as its route: it navigates a managed window with a finished conversation back to the index page, which is a clean chat. Run `ask.py windows --port 9336` (and 9337): a window marked `generating: true` is somebody's live run and is left alone, and a window that keeps its turns after the claim means the navigation did not take ── probe it as `ui-contract.md` says.

## The reply is an answer to something nobody asked

The prompt went into a conversation that was already open, and what came back was that conversation's last message. Two causes, both fixed 2026-09-30 and both worth knowing because the symptom is silent: `--new` used to click the sidebar's New chat button and carry on whether or not it landed, and the reply capture used to fall back to the page's last assistant message when the send drew no new turn. `--new` now claims a window with no turns and opens one when it must, and a send that draws no turn returns empty. If this is seen again, the window was named with `--window`, which means the caller chose it: `--new` does not override a named window.

## `status` says `alive: false`, but the app is plainly open and working

Read the `alive_elsewhere` field before you believe the `reason`. `status` answers about **one** port — the default, or the one `--port` named — while a prompt claims a window on any live instance, including the headless ones this script starts on 9336-9339. A default port that is dead while 9336 is up is the normal state after any parallel run, and prompts keep working through it. `ask.py instances` lists every one. The failure this entry exists for is a caller who passed a `--port` copied out of a usage example, read one `alive: false`, and reported the app as down — or worse, asked the owner to quit it.

## Exit 3, not signed in

The window is showing a login prompt. Sign in once in the app by hand; the app keeps the session, and a second instance inherits it.

## Exit 4, temporary chat could not be entered

The composer-bar toggle was not found and the File menu fallback did not take, which means the terminal lacks the Accessibility permission (System Settings, Privacy & Security, Accessibility). Grant it, or drop `--temporary` and let the run land in the history.

## Exit 5 with no text, although the send registered

The window was closed with Cmd+W. Its page target outlives the native window and still answers CDP - the composer is in the DOM, the prompt lands, the send registers - but nothing ever generates. `ask.py windows` marks such a page `live: false` because its header renders no model, a claim skips it, and `close-window` removes it.

## The reply is a wall of HTML ending in 再試行

The app's device attestation hit a Cloudflare challenge and the request never reached a model; `backend-api/ios/attestation_challenge` appears in the text. It is per-instance and transient, and pressing the retry button does not bring a stuck instance back. Quit that instance and launch a fresh one with a new `--profile`; sibling instances keep answering while one is stuck.

## `new-window` says the window stayed blank

The workspace-policy acknowledgment a new window runs at boot failed, and the app shows a "Couldn't complete the workspace policy acknowledgment" modal over an empty page. `ask.py` presses its retry button, and closes the window when that does not take, so nothing dead is left behind. It is server-side and comes and goes: reach for a second instance rather than retrying in a loop.

## The composer is blocked and the page shows a workspace-policy modal

Same acknowledgment, on a window that was already open. Any run claiming that window presses retry before sending, so this resolves itself; when it does not, the instance is stuck and wants replacing.

## Empty or truncated reply at exit 0

The selectors drifted, which happens when the app updates. Repair them in the constants at the top of `ask.py` and nowhere else; `reference/ui-contract.md` says what each one is for. Probe the app, not chatgpt.com: the site's hooks are not the app's.

## `--meta` says `temporary: false` on a run that was temporary

It should not: the flag is recorded from the state verified before the send, because the app removes the temporary-chat control as soon as the conversation has a turn. If the field is false, the toggle never took and the run is in the history. The account's own sidebar is the ground truth - a temporary run leaves nothing in it.

## Every run queues instead of running in parallel

Growth is off for that run: either `--no-grow` was passed, `--max-instances` is 0, or the run pinned a `--port` or `--window` and is waiting for that one place. Exit 6 means the `--wait` window closed with nothing free.

## The screen moved during a run

That is this skill failing an invariant, not a preference. Every launch is `open -g`, and the one menu-bar route restores the previous frontmost process and AeroSpace room. Report which command did it rather than working around it.

## Instances are still running after the work is done

`ask.py down` quits the managed ones; `ask.py instances` lists what is up. A headless instance is invisible and does not close with the owner's windows, so nothing else will clean it up. The owner's own app is never quit by this skill.

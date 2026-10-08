<!-- chatgpt-app ── putting a conversation in front of the owner, and reading back what they see there. Open from SKILL.md only when the owner asks to see a conversation, to talk with ChatGPT themselves, or to have its output read. -->

# owner-view

`ask.py` below is `python3 ~/.claude/skills/chatgpt-app/scripts/ask.py`.

Every other route in this skill keeps the owner's screen still. This one is for the times the owner says they want to see the conversation, or to carry it on themselves, or asks you to read what ChatGPT wrote there. Do not reach for it on your own judgement.

## Writing the prompt

The owner reads this reply, not a program, so it is a message to them. The JSON-object convention in SKILL.md is for replies a program parses; leave it out here, and say nothing about the reply's shape unless the owner did. The prompt is still in English.

## Showing

```bash
ask.py --show "<prompt>"                               # ask, then show it
ask.py show --window ID                                # a run's window, any instance
ask.py show CONVERSATION_ID                            # any conversation on the account
```

- A conversation is shown by its id in the **viewer**: one visible instance on port 9340, started by the first `show`. The viewer is raised and the owner is moved to it, AeroSpace room included, and nothing is put back. This holds whichever instance answered, the owner's own app on 9334 included: a raise reaches the app's process and then its first window, and every window is titled "ChatGPT", so raising the run's window once showed the owner a different, empty chat.
- `show --window ID` refuses a window locked by another run. Otherwise it reads that window's current conversation under its lock; a window id does not identify an earlier run's conversation. Use the conversation id recorded by your run when showing its answer later. A window with no conversation id is raised itself only when its instance has a screen and exactly one window. With more windows, or on a headless instance, it is refused, and the `NEXT:` line says to show it by conversation id once one exists.
- `--show` acts once the reply has settled, because a first turn has no conversation id until the server saves it. A reasoning model takes minutes, so tell the owner it appears when the answer is done. `show --window ID` refuses during the run's lock; wait for the run's conversation id and show by that id.
- `--show` uses only the conversation id captured by the run. After a settled first turn it waits up to 10s for that id. If it remains unavailable, it prints `ERROR: could not show` and a `NEXT: ask.py show CONVERSATION_ID` recovery instruction, without looking up the reusable source window. A failed show does not change the run's exit code: the reply is already printed. A managed instance with no saved id is left for the idle reaper rather than quit immediately.
- A temporary chat has no conversation id to carry, so `--show --temporary` exits 2.
- Every run that is not temporary prints `chatgpt-app: conversation <id>` on stderr, `--show` or not, and `--meta` records the same `conversation_id`. Only `--show` and `--meta` wait (up to 10s) for a first turn to be saved; a plain run takes the id if it is already there, and a timed-out run does not wait. That id is what `show` and `read` take, and it outlives the window: a run's instance may be quit, and a window on the owner's app may be moved on, before anyone asks for the conversation again. The `shown` line on stderr carries it too.

## Sending into the conversation the owner is reading

When the owner asks you to send a follow-up into the conversation they are looking at, send it in the viewer: `ask.py --continue --window ID --timeout N "<prompt>"`, with the id from `ask.py windows --port 9340`. It lands in front of them as they watch, and the reply comes back like any run's. `--continue` is the only way a prompt reaches the viewer.

## Reading what the owner sees

```bash
ask.py read CONVERSATION_ID                  # that conversation's latest reply
ask.py read --all CONVERSATION_ID            # every rendered turn, with turn delimiters
ask.py read --window ID CONVERSATION_ID      # only if that window still holds this conversation
```

- After `--show`, read by the conversation id in your run's `chatgpt-app: conversation` line or `--meta` file. The owner may switch to another conversation in parallel. `read` with no conversation id refuses before touching the app, including `read --all` and `read --window ID`.
- `read --window ID CONVERSATION_ID` refuses if that window is locked or holds another conversation. For a run's saved conversation after its window has been reused, omit `--window`.
- Exit 5 means a reply is still being written; the text so far is printed. Read again when it settles.
- `read CONVERSATION_ID` locks the viewer, reloads the requested conversation even if the viewer already names it, reads it, and restores what the viewer showed before. It refuses while another operation holds the viewer's lock or a different conversation is generating. The requested conversation's own partial reply can be read without reloading while it generates. If the conversation id changes during capture, no text is returned. Reading never raises the viewer.
- The owner's own ChatGPT app, when it runs without a debug port, cannot be read. What they did there is reachable only by its conversation id, through `read CONVERSATION_ID`.

## The viewer

No prompt takes a new chat in it, no claim navigates it, and a bare `down` leaves it up because the owner may be reading it. `ask.py down --port 9340` quits it. A conversation is opened in it by navigating to `app://-/index.html?initialRoute=%2Fc%2F<id>` (see `ui-contract.md`), so any conversation the account holds can be shown, not only recent ones.

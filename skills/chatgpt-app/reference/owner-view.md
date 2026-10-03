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

- A run's window is headless and has nothing to raise, so its conversation is opened in the **viewer**: one visible instance on port 9340, started by the first `show`. The viewer is raised and the owner is moved to it, AeroSpace room included, and nothing is put back.
- `--show` acts once the reply has settled, because a first turn has no conversation id until the server saves it. A reasoning model takes minutes, so tell the owner it appears when the answer is done; if they want to watch it being written, `show --window ID` on the claimed window works mid-run (the id is in `ask.py windows --port N`, on the window that is `busy`).
- A failed show does not change the run's exit code: the reply is already printed.
- A temporary chat has no conversation id to carry, so `--show --temporary` exits 2.
- The `shown` line on stderr carries the `conversation_id`, which is what `show` and `read` take.

## Sending into the conversation the owner is reading

When the owner asks you to send a follow-up into the conversation they are looking at, send it in the viewer: `ask.py --continue --window ID --timeout N "<prompt>"`, with the id from `ask.py windows --port 9340`. It lands in front of them as they watch, and the reply comes back like any run's. `--continue` is the only way a prompt reaches the viewer.

## Reading what the owner sees

```bash
ask.py read                       # the viewer's latest reply
ask.py read --all                 # every turn, "===== turn N: user|assistant =====" between them
ask.py read CONVERSATION_ID       # that conversation, then the viewer goes back to what it showed
ask.py read --window ID           # another instance's window instead of the viewer
```

- The owner goes on typing in the viewer, so `read` with no id is the answer to "read ChatGPT's output": it takes whatever the viewer shows, including turns the owner added, and never raises anything.
- Exit 5 means a reply is still being written; the text so far is printed. Read again when it settles.
- `read CONVERSATION_ID` navigates the viewer and then restores it. It refuses while the viewer is writing a reply, because that is the owner's conversation in progress.
- The owner's own ChatGPT app has no debug port and cannot be read. What they did there is reachable only by its conversation id, through `read CONVERSATION_ID`.

## The viewer

No prompt takes a new chat in it, no claim navigates it, and a bare `down` leaves it up because the owner may be reading it. `ask.py down --port 9340` quits it. A conversation is opened in it by navigating to `app://-/index.html?initialRoute=%2Fc%2F<id>` (see `ui-contract.md`), so any conversation the account holds can be shown, not only recent ones.

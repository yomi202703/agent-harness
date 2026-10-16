<!-- chatgpt-app ── putting a conversation in front of the owner, and reading back what they see there. Open from SKILL.md only when the owner asks to see a conversation or to have its output read. -->

# owner-view

`ask.py` below is `python3 ~/.claude/skills/chatgpt-app/scripts/ask.py`.

Every other route in this skill keeps the owner's screen still. This one is for the times the owner says they want to see the conversation, or asks you to read what ChatGPT wrote there. Do not reach for it on your own judgement.

## Writing the prompt

The owner reads this reply, not a program, so it is a message to them. The JSON-object convention in SKILL.md is for replies a program parses; leave it out here, and say nothing about the reply's shape unless the owner did. The prompt is still in English.

## Showing

```bash
ask.py --show "<prompt>"          # send, then show the new conversation
ask.py show CONVERSATION_ID       # a conversation a send issued
```

- A conversation is shown by its id in the viewer: one visible instance on port 9340, started by the first `show`. The viewer is raised and the owner is moved to it, AeroSpace room included, and nothing is put back.
- `--show` acts once the reply has settled, so tell the owner it appears when the answer is done. The id is issued and printed earlier, at registration; a send whose reply had not settled by its deadline (exit 11) shows nothing, and its `NEXT:` line names `ask.py show <id>` for after the fetch returns it. A failed show does not change the run's exit code: the id is already printed, and the `NEXT:` line says how to show it again.
- `show` takes only an id a send printed. Any other id exits 10 before the app is touched.

## Follow-ups

An ordinary send opens a new conversation; only `ask.py reply ID` adds a turn to one, after proving its earlier turns unchanged (`SKILL.md`). When the owner wants to carry on a shown conversation, they type into it themselves. A later `fetch` or `read --all` of that id returns the conversation as one finished snapshot taken during that read, their turns included. Until a reply has continued it, their edits are returned too; once one has, it is returned only while the turns saved before are unchanged, and an edited or regenerated earlier turn exits 9. Plain `read` returns the latest reply the viewer shows.

## Reading what the owner sees

```bash
ask.py read CONVERSATION_ID          # that conversation's latest reply, as the viewer shows it
ask.py read --all CONVERSATION_ID    # every turn, from the same snapshot as fetch, with turn delimiters
```

- `read` takes only an id a send printed; any other exits 10, and no id exits 2, before the app is touched.
- Plain `read`: exit 5 means a reply is still being written; the text so far is printed. Read again when it settles.
- `read --all` is the fetch's snapshot (`faq.md`): it runs in a worker window, never touches the viewer, and exits 1 with nothing on stdout when the snapshot is not proven, never with part of the conversation.
- Plain `read` locks the viewer, reloads the requested conversation even if the viewer already names it, reads it, and restores what the viewer showed before. It refuses while another operation holds the viewer's lock or a different conversation is generating there. If the conversation id changes during capture, no text is returned. Reading never raises the viewer.

## The viewer

No send runs in it, no claim navigates it, and a bare `down` leaves it up because the owner may be reading it. `ask.py down --port 9340` quits it. A conversation is opened in it by navigating to `app://-/index.html?initialRoute=%2Fc%2F<id>` (see `ui-contract.md`).

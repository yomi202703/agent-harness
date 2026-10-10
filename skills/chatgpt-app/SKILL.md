---
name: chatgpt-app
description: Ask the signed-in ChatGPT desktop app and capture its reply; not browser automation or tool-using agents.
---

# chatgpt-app

Send a prompt to the ChatGPT desktop app, then fetch the conversation it opened. Every prompt is a real conversation on the owner's account.

```bash
python3 ~/.claude/skills/chatgpt-app/scripts/ask.py "<prompt>"      # stdout: the conversation id, nothing else
python3 ~/.claude/skills/chatgpt-app/scripts/ask.py fetch <id>      # stdout: that conversation as JSON
```

Every send opens a new conversation, waits for the reply, checks it, and prints its id. The fetch returns the conversation under that id as one finished snapshot, as `{"conversation_id", "turns": [{"user", "assistant", "user_id", "assistant_id", "turn_exchange_id", "update_time"}], "settled": true}`; the reply is the last turn's `assistant`, as the model wrote it (markdown source). A fetch that cannot prove the conversation complete, unchanged while read and finished exits 1 with nothing on stdout; fetch again later. `fetch`, `read` and `show` take only an id a send printed. You choose only what the run means:

- The prompt: English, whatever the conversation's language, with the owner's own words quoted as they wrote them. Ask for one JSON object only when a program parses the reply; otherwise ask for no format.
- `--timeout N` (seconds, default 300) when the task needs longer thought. A reply that has not settled by then issues no id, so the conversation cannot be fetched.
- `--show` only when the owner asked to see the conversation; never on your own. Anything else on the owner's screen: `reference/owner-view.md`.

On a non-zero exit, stderr says what happened and ends with a `NEXT:` line; do that. Do not pick a port or window, inspect the app, or ask the owner to quit it, unless you are repairing this skill.

## Reference

- `reference/owner-view.md` - showing a conversation to the owner and reading it back. Only on the owner's request.
- `reference/faq.md`, `reference/parallel.md`, `reference/ui-contract.md` - for repairing this skill or placing runs by hand; a caller does not need them.
- A skill that calls this from code goes through `scripts/client.py`, which holds the send and fetch argv, `--meta`, `--effort` and the exit codes.

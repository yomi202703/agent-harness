---
name: chatgpt-app
description: Ask the signed-in ChatGPT desktop app and capture its reply; not browser automation or tool-using agents.
---

# chatgpt-app

Send a prompt to the ChatGPT desktop app and print its reply. Every prompt is a real conversation on the owner's account.

```bash
python3 ~/.claude/skills/chatgpt-app/scripts/ask.py "<prompt>"
```

The script prepares a clean conversation, manages the app, waits for the reply to finish and prints it. You choose only what the run means:

- The prompt: English, whatever the conversation's language, with the owner's own words quoted as they wrote them. Ask for one JSON object only when a program parses the reply; otherwise ask for no format.
- `--timeout N` (seconds, default 300) when the task needs longer thought.
- `--temporary` when the run must not stay in the account's history.
- `--show` only when the owner asked to see the conversation; never on your own. Anything else on the owner's screen: `reference/owner-view.md`.

On a non-zero exit, stderr says what happened and ends with a `NEXT:` line; do that. Do not pick a port or window, inspect the app, or ask the owner to quit it, unless you are repairing this skill.

## Reference

- `reference/owner-view.md` - showing a conversation to the owner, sending into the one they are reading, reading it back. Only on the owner's request.
- `reference/faq.md`, `reference/parallel.md`, `reference/ui-contract.md` - for repairing this skill or placing runs by hand; a caller does not need them.
- A skill that calls this from code goes through `scripts/client.py`, which holds the argv, `--meta`, `--effort` and the exit codes.

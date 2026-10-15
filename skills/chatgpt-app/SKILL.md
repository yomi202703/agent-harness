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

Every send opens a new conversation, waits for the reply, checks it, and prints its id. The fetch returns the conversation under that id as one finished snapshot, as `{"conversation_id", "turns": [{"user", "assistant", "user_id", "assistant_id", "turn_exchange_id", "update_time"}], "settled": true}`; the reply is the last turn's `assistant`, as the model wrote it (markdown source). Conversation reads retry HTTP 429 and other transient failures with backoff, honoring Retry-After within the send's deadline. A send that spends its deadline checking an already sent prompt exits 5, names the check stage, and says the prompt was sent. A send whose outcome is not proven also exits 5, never 9, and is never resent before checking (d-ah-20261015-133924): a click whose answer was lost, or a refused retry, is settled by looking at the page for the new user turn (a turn continues the send; a page that cannot be read is unknown), and a check that cannot prove one finished snapshot names the conversation when its id is known. Exit 9 means only that the stored prompt was read and refused: a different prompt, or a conversation not this send's own. Fetch retries within `--timeout N` seconds of conversation reading (default 300); if it still cannot prove a finished, unchanged snapshot, it exits 1 with nothing on stdout. Fetch again later. `fetch`, `read` and `show` take only an id a send printed. You choose only what the run means:

- The prompt: English, whatever the conversation's language, with the owner's own words quoted as they wrote them. Ask for one JSON object only when a program parses the reply; otherwise ask for no format.
- `--prompt-file PATH` (`-` for stdin) in place of the argument when the prompt is large: an argument above the OS argv limit (1 MiB) never starts (2026-10-13).
- Both argv and prompt-file input have leading and trailing whitespace removed before sending, exactly as JavaScript `String.prototype.trim` does (including U+FEFF and U+3000). When anything is removed, stderr reports only the leading and trailing character counts. An input empty after trimming exits 2 before sending. The stored prompt must equal that trimmed text exactly; markdown, code, links, inner blank lines and indentation stay as typed.
- `--timeout N` (seconds, default 300) when the task needs longer thought or the prompt is large. It bounds the whole send, from prompt loading and window discovery to the final check and requested showing (2026-10-13); a send that has not finished by then exits 5 and prints no id. Its stderr names the stage and what completed; follow its NEXT line before resending.
- `--show` only when the owner asked to see the conversation; never on your own. Anything else on the owner's screen: `reference/owner-view.md`.

Each managed instance runs on its own CODEX_HOME, so the owner signs in once per managed port (the four managed ports, 9336 to 9339) with `python3 ~/.claude/skills/chatgpt-app/scripts/ask.py signin --port N`, and again when that session expires; a send on an unsigned port exits 3 and its `NEXT:` line names the command. Never run `signin` yourself: it is the owner's sign-in. A send runs only on those managed instances, never in the owner's own app, so the owner's new-chat draft neither blocks it nor receives its prompt.

On a non-zero exit, stderr says what happened and ends with a `NEXT:` line; do that. Do not pick a port or window, inspect the app, or ask the owner to quit it, unless you are repairing this skill.

## Reference

- `reference/owner-view.md` - showing a conversation to the owner and reading it back. Only on the owner's request.
- `reference/faq.md`, `reference/parallel.md`, `reference/ui-contract.md` - for repairing this skill or placing runs by hand; a caller does not need them.
- `ask.py render-check <id>` compares an issued conversation's last answer, as markdown source, with the app's rendering of it (read-only; `reference/ui-contract.md`).
- A skill that calls this from code goes through `scripts/client.py`, which holds the send and fetch argv, `--meta`, `--effort` and the exit codes.
- `scripts/tests/test_e2e_two_cases.py` sends two real conversations through ask.py and runs only with `CHATGPT_APP_E2E=1` (d-ah-20261013-223844, d-ah-20261014-133351): one small prompt holding every content shape with whitespace, a BOM and U+3000 around it, and one of 5000 characters or more, with one `SEND_PAUSE_S` (60 seconds) pause between them to pace conversation reads. A change to how a prompt is loaded, inserted, sent or checked is done only when it passes, its receipt naming the conversation ids it prints. The guards beside it run without the app, each with its ground in `scripts/tests/EVIDENCE.jsonl`.

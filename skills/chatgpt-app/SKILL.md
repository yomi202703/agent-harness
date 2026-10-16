---
name: chatgpt-app
description: Ask the signed-in ChatGPT desktop app and capture its reply; not browser automation or tool-using agents.
---

# chatgpt-app

Send a prompt to the ChatGPT desktop app, then fetch the conversation it opened. Every prompt is a real conversation on the owner's account.

```bash
python3 ~/.claude/skills/chatgpt-app/scripts/ask.py "<prompt>"      # stdout: the conversation id, nothing else
python3 ~/.claude/skills/chatgpt-app/scripts/ask.py fetch <id>      # stdout: that conversation as JSON
python3 ~/.claude/skills/chatgpt-app/scripts/ask.py reply <id> --prompt-file PATH  # verified continuation
```

An ordinary send opens a new conversation and prints its id as soon as the stored prompt is proven to be the one typed, before the reply settles (d-ah-20261016-114849); it then waits for the reply inside the same deadline. Run a send in the background (the foreground shell stops a command at 10 minutes) and fetch its id later. The fetch returns the conversation under that id as one finished snapshot, as `{"conversation_id", "turns": [{"user", "assistant", "user_id", "assistant_id", "turn_exchange_id", "update_time"}], "settled": true}`; the reply is the last turn's `assistant`, as the model wrote it (markdown source). A fetch asks again every 30 s while the reply is still being written, up to its `--timeout` (default 1200 s); run it in the background too.

The outcomes: exit 0 is an id printed and its reply settled (fetch: the conversation printed). Exit 11 is **unsettled**: a send printed its id but the reply had not settled by its deadline, or a fetch's reply was still being written when its `--timeout` passed (nothing printed); its `NEXT:` line says to fetch the id again later. Unsettled is never a refusal and never resent. Exit 5 is a send that met its deadline or an unknown outcome before an id was issued, and exit 9 a send's stored prompt that was read and refused; on a send neither prints an id (a reply's or fetch's exit 9 below keeps the id issued), and neither is resent before the owner checks (d-ah-20261015-133924). `fetch`, `read` and `show` take only an id a send printed. You choose only what the run means:

- The prompt: English, whatever the conversation's language, with the owner's own words quoted as they wrote them. Ask for one JSON object only when a program parses the reply; otherwise ask for no format.
- `--prompt-file PATH` (`-` for stdin) in place of the argument when the prompt is large: an argument above the OS argv limit (1 MiB) never starts (2026-10-13).
- Both argv and prompt-file input have leading and trailing whitespace removed before sending, exactly as JavaScript `String.prototype.trim` does (including U+FEFF and U+3000). When anything is removed, stderr reports only the leading and trailing character counts. An input empty after trimming exits 2 before sending. The stored prompt must equal that trimmed text exactly; markdown, code, links, inner blank lines and indentation stay as typed.
- `--timeout N` (seconds, default 1200, 20 minutes) only to wait less or more. It bounds the whole send, from prompt loading to the reply and requested showing; a send whose id is printed and whose reply has not settled by then exits 11, one that met it earlier exits 5 with stderr naming the stage. Follow the NEXT line.
- `--show` only when the owner asked to see the conversation; never on your own. It shows an issued conversation whose reply settled; after exit 11 the NEXT line names `ask.py show <id>`. Anything else on the owner's screen: `reference/owner-view.md`.

`reply ID --prompt-file PATH|-` (or `reply ID "prompt"`) continues an issued conversation for a rally (d-ah-20261013-210432; t-ah-20261013-210903, body sentences 1–4). Its only selector is the issued id; it refuses `--port` and `--window`. It checks every earlier stored message and its ancestry against the saved history before typing, immediately before clicking, and when the new user turn is registered. The document and composer guard also stays on that conversation, armed again after the recheck so the click never meets one that has expired; a recheck that refuses arms again to take the typed reply back out of the composer, and says so when it could not. Its new stored user turn must equal the trimmed prompt exactly. A possibly delivered click is never repeated. The same `--timeout` covers prompt loading, opening, all checks, the send, its reply and requested showing. Once registration is proven, it prints the same conversation id and waits: exit 0 when the reply settles, 11 when it remains unsettled, and 9, the id already printed, when the settled conversation contradicts what was sent. Fetch, read and show keep accepting that id. Code callers use `client.reply_command(id, prompt, meta_path, timeout, effort=None)`.

History proofs live beside the issued record in `issued.jsonl.history/`. A finished send saves the selected ancestry through its own turn, so an owner's later turn neither unsettles it nor joins its proof; a finished fetch saves the whole selected ancestry (a send or reply that cannot save it exits 11 and names the fetch; a fetch still prints the conversation and says so); a registered reply saves its new user message before waiting for its answer. If an issued conversation has no settled history yet (including an id issued by an older version), fetch it first. Fetch can establish its first proof and can extend an existing proof; once a reply has registered it refuses changes to earlier saved messages, and before that it returns them without replacing the proof, so a reply still refuses them. A foreign id exits 10; changed earlier turns or a different stored reply exits 9; so does a conversation that only gained turns after its proof, whose NEXT line names the fetch that saves them, after which the reply may go ahead; render-check exits 9 when its fetch refuses; a composer that does not take the text exits 8. Reply refusals retain the already issued id; follow their NEXT line before retrying.

Each managed instance runs on its own CODEX_HOME, so the owner signs in once per managed port (the four managed ports, 9336 to 9339) with `python3 ~/.claude/skills/chatgpt-app/scripts/ask.py signin --port N`, and again when that session expires; a send on an unsigned port exits 3 and its `NEXT:` line names the command. Never run `signin` yourself: it is the owner's sign-in. A send runs only on those managed instances, never in the owner's own app, so the owner's new-chat draft neither blocks it nor receives its prompt.

On a non-zero exit, stderr says what happened and ends with a `NEXT:` line; do that. Do not pick a port or window, inspect the app, or ask the owner to quit it, unless you are repairing this skill.

## Reference

- `reference/owner-view.md` - showing a conversation to the owner and reading it back. Only on the owner's request.
- `reference/faq.md`, `reference/parallel.md`, `reference/ui-contract.md` - for repairing this skill or placing runs by hand; a caller does not need them.
- `ask.py render-check <id>` compares an issued conversation's last answer, as markdown source, with the app's rendering of it (read-only; `reference/ui-contract.md`).
- A skill that calls this from code goes through `scripts/client.py`, which holds the send, reply and fetch argv, `--meta`, `--effort` and the exit codes.
- `scripts/tests/test_e2e_two_cases.py` sends two real conversations through ask.py and runs only with `CHATGPT_APP_E2E=1` (d-ah-20261013-223844, d-ah-20261014-133351): one small prompt holding every content shape with whitespace, a BOM and U+3000 around it, and one of 5000 characters or more, with one `SEND_PAUSE_S` (60 seconds) pause between them to pace conversation reads. A change to how a prompt is loaded, inserted, sent or checked is done only when it passes, its receipt naming the conversation ids it prints. The guards beside it run without the app, each with its ground in `scripts/tests/EVIDENCE.jsonl`.

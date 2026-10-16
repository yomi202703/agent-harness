# chatgpt-app: issue at registration, wait in the background

Decision d-ah-20261016-114849, TODO row t-ah-20261016-114849. Prompts themselves follow d-ah-20261016-114850.

## Owner's words

- 2026-10-16: 「返答がなければ確認するのをsession側にする、実行はbackgroundでtimeout20分、定期的に確認する仕組みに変更する」
- 2026-10-15: 「画面をCDP経由で記載あるか、時間切れの時は確認するみたいなのは？」

What happened: on 2026-10-16 a 19,680-character prompt registered after about 13 s, and its reply stage ran 524.2 s into the 540 s deadline unsettled. The send exited 5 and named conversation 6ad18afb-99cc-83ec-aab0-743da5de00f5 unissued, so `fetch` refused it (exit 10) and the session could not read a reply the owner's account held.

## What changes

1. **Issuance at registration.** After the click registers, the send reads the conversation's graph through the app's request service until its first user turn on the selected branch is stored. When that stored text equals the typed (trimmed) prompt, the id is written to the issued record and printed on stdout at once, before the reply is awaited. The comparison stays the gate: a stored text that differs is exit 9; an id issued before, or a window that changed conversation, is exit 9; a graph that cannot be read by the deadline is unknown, exit 5, with the conversation named when its id is known.
2. **Background send, one 1200 s deadline.** `--timeout` defaults to 1200 s (20 minutes) and still bounds the whole send. A caller runs the send in the background (the foreground shell caps a command at 10 minutes). After issuance the send keeps waiting for the reply inside the same deadline and says on stderr whether it settled.
3. **Fetch polls.** `fetch <id>` (default `--timeout` 1200 s) reads the issued conversation as a bracketed snapshot every 30 s until two reads agree and every message on the branch is finished, or the timeout passes. Reads keep `app_get`'s backoff and Retry-After. A graph that is malformed (not one tree, reshaped, request module missing, HTTP 404) ends the fetch at once with exit 1; only a reply still being written, a conversation that moved during the read, or a transient read failure is polled.
4. **Unsettled is its own outcome**, exit 11, for a send (id on stdout, reply not proven settled) and for a fetch (nothing on stdout). Its `NEXT:` line says to fetch again later. It is never exit 9 and never printed as a reply.
5. **No automatic resend.** The attestation-challenge resend on a fresh instance is removed: the challenged instance is still retired (managed, unnamed), but the prompt is not sent again; exit 1 tells the caller to report before sending again.

`--show` acts only on an issued id, and only after the reply settled (exit 0); on exit 11 the NEXT line names `ask.py show <id>`.

## Guarantees restated (test-reset-design.md section 4, chatgpt-app)

4.1 and 4.2 are unchanged. New wording where the meaning changes:

- **4.3 Outcomes.** A send ends as one of: issued and settled (id printed, exit 0); issued and unsettled (id printed, exit 11); a real stored mismatch (exit 9, nothing issued); or unknown (sent, the stored prompt not read; exit 5, nothing issued). Unknown is never reported as a mismatch, and unsettled is never reported as a mismatch or as a reply.
- **4.4 No automatic resend.** One send operation is never repeated automatically, the attestation case included. An unknown outcome is checked against the conversation, not resent; an unsettled one is fetched later.
- **4.5 One deadline.** `--timeout` (default 1200 s) bounds the whole send on a monotonic clock: start, typing, sending, issuing, waiting for the reply, settling, showing. Issuance happens inside it as early as the stored prompt can be read.
- **4.6 Bounded retry.** A transient read failure after sending is retried inside the deadline; before issuance, past it the outcome is unknown (5); after issuance, past it the reply is unsettled (11).
- **4.7 Settled snapshot, polled.** fetch returns a conversation only when two reads agree and the reply is finished. It asks again every 30 s until its `--timeout`; a reply still being written by then is unsettled (exit 11, nothing on stdout).
- **4.8 Issued ids only.** fetch, read and show accept only an id in the durable issued record. An id is issued once its stored first prompt is proven equal to the typed prompt, at registration, whether or not the reply has settled.

## Exit codes and stderr

| exit | send | fetch | stdout | NEXT |
| --- | --- | --- | --- | --- |
| 0 | issued, reply settled | settled snapshot | id / JSON | none |
| 11 | issued, reply unsettled at the deadline | reply unsettled at `--timeout` | id / nothing | fetch `<id>` again later; never resend |
| 5 | deadline or unknown before issuance | - | nothing | do not resend before the owner checks |
| 9 | stored prompt read and refused | - | nothing | report to the owner |
| 1 | app unreachable; attestation (not resent) | malformed graph, unreachable | nothing | as the ERROR line says |
| 10 | - | id not issued | nothing | use an issued id |

2, 3, 6, 7 and 8 are unchanged. Stage lines on stderr: `input claim prepare insert click register check reply settle show`; `check` is issuance, `settle` the final snapshot. After issuance the send writes `chatgpt-app: issued <id>`, then `chatgpt-app: reply settled` or `chatgpt-app: reply unsettled ...`. A fetch that polls writes `chatgpt-app: fetch poll <n>: <why>` with no text.

## What stays with the owner

Signing in each managed port (`signin`), and the owner's own app window: sends and fetches run only on managed instances (9336-9339). A stored mismatch (9) and an unknown outcome (5) are still reported to the owner before any resend.

## Proving case

Conversation 6ad18afb-99cc-83ec-aab0-743da5de00f5 is adopted through the same issuance function the send uses, against the prompt file `_dev/explore/gpt-tests23-prompt.md` (trimmed as a send trims it), by a disposable script under `_dev/explore/`; then `ask.py fetch` polls it. No resend, no other conversation, no `signin`, managed instances only.

## Reply of conversation 6ad18afb (appended by the session)

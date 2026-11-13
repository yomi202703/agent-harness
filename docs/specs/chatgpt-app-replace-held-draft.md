# chatgpt-app: a composer that already holds text is replaced, with the old text saved

## Scope

On 2026-10-20 a `reply` to an issued conversation (invocation b7921636e82ab4f30c661213b8f2deff, managed port 9337, freshly started) stopped with exit 8: "that conversation's composer already held text before the reply was typed, which is left as it is; nothing typed or sent". The rule behind it is in `skills/chatgpt-app/SKILL.md`: "Agents never erase text that they have not proven belongs to their attempt." Nothing could be sent to that conversation until someone cleared the composer by hand. The owner said: 「削除するor範囲選択してその上にペーストする仕組みを作って」.

Finished behaviour:

- When a `send` or `reply` on a managed instance finds the composer already holding text before it types, it no longer refuses. It first reads that text and saves it whole to a private file (mode 0600) beside the attempt record, and records in the attempt the file path, the text's character count and its sha256. Only after the save succeeds does it select the composer's whole content and put the prompt in its place (select-all then insert or paste over the selection, or delete then insert; whichever the composer proves reliable). The existing exact check that the composer holds exactly the prompt still runs before the single click, and the existing document guard still binds the conversation.
- If the held text cannot be read or saved, nothing is replaced and the command refuses as it does today (exit 8, composer left as it was, a `NEXT:` line).
- stderr says, on one line, how many characters of earlier composer text were replaced and where they were saved. Attempt and invocation inspection expose the same fields. No held text is printed to stdout or stderr.
- Everything else stands: the owner's personal app and the visible viewer are never allocated; a possibly executed click is never repeated; take-back of this attempt's own partial text after a refused insertion works as before.
- `SKILL.md` and any reference document that says agents never erase text they have not proven is theirs describe the new rule: held text is replaced only after it is saved, and where the saved copy is.
- The guard `test_a_reply_into_a_composer_holding_a_draft_does_not_claim_the_draft` and its EVIDENCE line are replaced by guards for the new contract: a held draft is saved byte for byte before it is replaced, for both send and reply; a failed save leaves the composer untouched and refuses; the sent prompt is exactly the prompt, with no remnant of the held text. EVIDENCE lines cite this Spec.

The work is in `skills/chatgpt-app/scripts/ask.py` (send and reply insertion, attempt records), `skills/chatgpt-app/scripts/outcomes.py`, `skills/chatgpt-app/scripts/agent.py` (invocation inspection), `skills/chatgpt-app/scripts/tests/test_send_guards.py`, `skills/chatgpt-app/scripts/tests/EVIDENCE.jsonl`, `skills/chatgpt-app/SKILL.md` and `skills/chatgpt-app/reference/ui-contract.md`. The first lane opened from this Spec (150938-1) was abandoned because its derived ownership left out the runtime and tests.

## Owned paths

- `skills/chatgpt-app/**`

## Acceptance

`bash -c 'env -u CHATGPT_APP_E2E python3 -m pytest -q skills/chatgpt-app/scripts/tests && ! grep -q "Agents never erase text that they have not proven belongs to their attempt" skills/chatgpt-app/SKILL.md && ! grep -q "already held text before the reply was typed, which is left as it is" skills/chatgpt-app/scripts/ask.py'`

## Non-goals

No real send or reply as part of the work or its checks; the `CHATGPT_APP_E2E=1` tests are run by the session after landing, with the owner's go, because they create real conversations. No change to the owner's own ChatGPT app or `~/.codex`. No change to how issued ids, effort selection or completion are proven.

## Execution notes

Reconciliation c859fba99bf09b9b42fa4df9138f599f344041c8 t-ah-20261020-150938 DONE: Landed 150938-3 at cc7bc02a051720cc0defe2bddbec38bbc2c83a96


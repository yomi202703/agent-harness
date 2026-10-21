---
name: chatgpt-app
description: Ask the signed-in ChatGPT desktop app and capture its reply; not browser automation or tool-using agents.
---

# chatgpt-app

Every send creates a real conversation on the owner's account. Use the supported agent launcher at `scripts/agent.py`; `scripts/ask.py` is the direct CLI for owner operations and maintenance.

## Caller procedure

1. Write the prompt in English, quoting the owner's own words verbatim. Request one JSON object only when a program consumes the answer. Otherwise leave its format to the conversation. Do not translate or rewrite a supplied prompt file.
2. Start `agent.py send --prompt-file PATH`. It saves a private invocation and prompt, detaches the send, and immediately returns an `invocation_id`. Save that reference.
3. Inspect with `agent.py invocation INVOCATION_ID`. It returns the child's stdout, stderr, exit code when finished, issued id, attempt records and the compatibility field `owner_action_required` (false). Inspection never sends again. A running invocation with no id is still the original operation; wait and inspect it.
4. Once an id is issued, use `agent.py fetch ID` to obtain a finished conversation snapshot. Foreground inspection is bounded to 300 seconds over allocation and reading. Repeat fetch of that same id later when the response remains unsettled.
5. Follow the final `NEXT:` line on failure. Preserve every issued id and attempt reference. Inspect ambiguous outcomes before deciding on a separate submission.

```bash
python3 ~/.claude/skills/chatgpt-app/scripts/agent.py send --prompt-file /path/prompt.txt
python3 ~/.claude/skills/chatgpt-app/scripts/agent.py invocation INVOCATION_ID
python3 ~/.claude/skills/chatgpt-app/scripts/agent.py fetch CONVERSATION_ID
python3 ~/.claude/skills/chatgpt-app/scripts/agent.py reply CONVERSATION_ID --prompt-file /path/follow-up.txt
```

A canonical prompt is: `Review the proposed change for correctness. The owner's request was: 「元の依頼をここにそのまま引用」. Explain the defects and the required corrections.` Add `Return one JSON object with ...` only when the consuming workflow parses that object.

The launcher keeps the detached child's stdout and stderr in private files and its exit status in an atomic invocation record beside the issued state. Do not restart a send because its caller shell disappeared. A supervisor that dies leaves its last state and logs for inspection; the durable attempt record still shows its last known state. A later invocation is a separate operation; the tool never repeats a possibly executed click within an operation. Inspecting an invocation returns JSON; the direct send's successful stdout remains exactly one conversation id.

## Inputs, proof and outcomes

Use one prompt argument or `--prompt-file PATH` (`-` for stdin). Both routes trim only the leading and trailing characters removed by JavaScript `String.prototype.trim`, including U+FEFF and U+3000. Removed character counts go to stderr. Empty or oversized prompts are refused before app allocation. Internal whitespace, Markdown, links and code are compared exactly against the stored user message.

The default whole-send deadline is 1200 seconds, reasoning effort is `max`, and the executable prompt limit remains in `prompt_refusal`. `--timeout`, `--effort`, `--meta`, `--wait`, `--max-instances` and `--no-grow` retain their direct CLI meanings. The deadline starts before prompt loading and includes allocation, insertion, the single possible click, proof, output and requested showing. The launcher charges prompt spooling and supervisor startup against that deadline. Effort selection is verified, including a fresh read immediately before the click. `--effort keep` is an explicit caller choice; recovery never silently changes effort.

An id is durably registered and printed as soon as its exact stored prompt is proven, before the answer finishes. Exit 0 means the response passed completion verification. **Exit 11 means an id was issued, but the assistant response was not proven settled: fetch the existing id later; never resend that operation.** Exit 5 means an unknown send outcome before proof; inspect the attempt and conversation before deciding whether to submit again. Exit 9 means the stored prompt or conversation snapshot contradicted its check; any issued id remains valid for inspection. Attempt records remain durable across process restarts and instance changes and do not prevent a new send or reply.

The runtime numeric definitions, CLI help and state-dependent recovery formatter live in `scripts/outcomes.py`. Every nonzero direct command ends stderr with one actionable `NEXT:` line. A pre-click refusal records whether the composer is clean or may contain text. When a managed composer already holds text, the runtime saves its exact UTF-8 text in a private mode-0600 `.json.composer.txt` file beside the attempt record before replacing it with the prompt. If reading or saving fails, the draft is too large to carry with the prompt in one checked step, or it changes before the paste, it refuses with exit 8 and leaves the composer untouched. Stderr reports the replaced character count and saved path without printing the text. Attempt and invocation inspection expose `saved_composer_path`, `saved_composer_length` (Unicode characters) and `saved_composer_sha256` (UTF-8 bytes). `ask.py attempt ATTEMPT_ID` inspects a record without changing it. After the pre-click effort check succeeds, each send or reply's attempt records the observed level under `effort`, including the level read for `--effort keep`. Attempt and invocation inspection expose it without requiring `--meta`.

`fetch` returns `{"conversation_id", "turns": [{"user", "assistant", "user_id", "assistant_id", "turn_exchange_id", "update_time"}], "settled": true}`. The last turn's `assistant` is the model's Markdown source. It proves one whole graph between stable stream/history brackets. It prints no partial snapshot. Exit 12 means HTTP 429 blocked fetching and no snapshot was returned; it does not establish whether the reply settled. All reads in one fetch share a retry counter and backoff schedule. Its final `NEXT:` gives a concrete wait based on Retry-After when supplied (otherwise the read backoff); wait before fetching the same id again. Only ids from this tool's issued ledger are accepted by fetch, read, show and reply.

`reply ID` opens the issued conversation as it is now, types the prompt, clicks once and confirms that the new last user message stores the prompt exactly. It can continue a conversation that gained turns in the app without a fetch first. The document guard binds the current conversation and last user message id and is refreshed before the click. Completion checks the sent exchange. A possibly executed click is never repeated or rolled back. The word `reply` is reserved as a subcommand; send that literal prompt by file.

## Managed instances and owner authority

The executable configuration in `ask.py` owns the four managed ports, 9336–9339, and default cap of four. The allocator chooses an available ready managed instance, uses another running instance before growing, then follows `--wait`/busy behavior at capacity. Fetch rechecks ready workers under the allocation lock before growth, reports why a new instance was needed, and leaves its worker available for reuse until the idle reaper stops it. Each managed instance has its own CODEX_HOME and draft state. The owner's personal app is outside send allocation, and the visible viewer is outside worker allocation. Ordinary agent operations reject port and window selectors. Explicit read-only repair uses `agent.py repair status|windows --port MANAGED [--window ID]` and records the selected target.

Managed windows may remain visible: the app ignores `--headless=new`. Managed launches set `CODEX_ELECTRON_START_IN_BACKGROUND=1` to start inactive. Send, reply, fetch and allocation do not raise these windows or use native New Window; allocation reuses completed chats through CDP, grows within the cap or waits. Only direct `new-window` maintenance uses the native menu, and it puts the previous focus back. Deliberate `signin` and `show` still raise a window for the owner. The app variable is internal and undocumented; measured behavior is described in [parallel.md](reference/parallel.md).

Each managed instance needs its own sign-in. Signing in is the owner's action: the direct `ask.py signin --port N` opens that home's window for the owner to complete sign-in. Agents never initiate it. Agents may use `agent.py show ID` to open an issued conversation in the visible viewer. The launcher refuses `signin`, `--show`, plain `read` and `render-check` (the latter two use the visible viewer; `read --all` does not). Without a trusted action-specific authorization channel the owner invokes these actions directly. A flag, environment variable or terminal is not proof of owner identity; the boundary enforces the supported workflow under a shared OS account, not an authentication system.

Owner-specific screen instructions are in [owner-view.md](reference/owner-view.md). Resource scheduling is explained in [parallel.md](reference/parallel.md); UI assumptions and proof details are in [ui-contract.md](reference/ui-contract.md). [faq.md](reference/faq.md) explains common underlying conditions.

## Maintenance and code callers

The direct CLI retains synchronous send/reply and owner maintenance commands. Repair must stay within managed worker isolation. `reap` is internal maintenance: the existing detached reaper owns idle shutdown and only stops unused managed instances with no active operation. A send or reply on a managed instance durably records its click before making it and clears that record once its composer is proven clean or its click is proven not to have run; after a send ends, or is killed, with the record left (its click possibly executed and its composer uncertain), no send claims or clicks on that instance, though a fetch may still read it, and the reaper stops it without the idle delay; the next start clears its draft, and attempt and issued records stay as they are. Discovery, claiming, startup and idle shutdown share an instance lifecycle lock; the reaper rechecks idle age or that pending restart under that lock. It leaves the owner's app and viewer alone. Direct `down` and `close-window` are deliberate maintenance actions, never automatic uncertainty recovery.

Code callers retain `client.send_command(prompt, meta_path, timeout, effort=None)`, `reply_command(id, prompt, meta_path, timeout, effort=None)` and `fetch_command(id)`. They retain their argv, prompt-file route, metadata and output formats; the caller owns process execution. Interactive agents use the detached launcher procedure above. The client imports outcome meanings from the runtime registry. `render-check ID` compares the last answer's Markdown source with its rendering; it sends nothing and uses the same snapshot fetch.

## Verification when repairing this skill

Run the retained guards without the app using `env -u CHATGPT_APP_E2E python3 -m pytest -q skills/chatgpt-app/scripts/tests`. Their current owner-approved guarantees and distinct behaviors are indexed in `scripts/tests/EVIDENCE.jsonl`.

A change to prompt loading, insertion, sending or verification is complete only after the existing real-app tests pass with `CHATGPT_APP_E2E=1`: `scripts/tests/test_e2e_two_cases.py` checks every content shape with trimmed edge whitespace and a prompt over 5000 characters; `test_e2e_reply.py` checks a long reply followed by a second reply guarded by its message id. Record the conversation ids printed in their receipts. These tests create real conversations and are explicitly opt-in, disabled during routine checks. Do not add permanent tests without separate owner authorization.

# chatgpt-app redesign prompt

Sent 2026-10-17 through chatgpt-app; conversation 6ad266b8-8724-83ee-81a0-9cd7daa71771. Verbatim.

---

I want a reviewed redesign specification for a small tool, written so that one implementer can carry it out in a single pass. Below is everything you need; you will not see the code.

## What the owner asked

The owner wrote (Japanese, quoted as written):
- 「cahtgpt appについては、全て完了後 /chatgpt-app に実装をreview &冗長性改善 + 手順のより厳密なスクリプト化をさせてください」 (have chatgpt-app review its implementation, improve redundancy, and script its procedure more strictly)
- 「chatgpt app skill自体の冗長性+改善点洗い出す」 (list the skill's own redundancy and points to improve)
- On tests: 「テストを作らせないという意思決定にしたはず」 (we decided not to have tests created). The standing rule: do not add permanent tests unless explicitly delegated to implement a guard for an owner-approved guarantee; "temporary experiments ... do not justify permanent tests"; missing tests, coverage gaps and hypothetical failures without a reachable path are not defects.

## What the tool is

"chatgpt-app" is a command-line skill that an AI coding agent calls to send a prompt to the ChatGPT desktop app (an Electron app driven through the Chrome DevTools Protocol) and read the answer back. Every send is a real conversation on the owner's account. It runs only on up to four "managed" app instances (ports 9336-9339, each with its own app home directory), never in the owner's own app window.

Size today: the main script is 5,608 lines (257 KB). A client module for other programs is 438 lines. A UI-contract document is 276 lines (80 KB). One guard-test file is 2,332 lines (107 KB, 71 test functions, 132 cases with parameters). An evidence ledger (one JSON line per kept test, giving the reason it exists) is 108 KB with 74 test lines: 26 justify a test by an owner-approved contract, 48 by a past finding. Two end-to-end tests drive the real app and only run when an environment flag is set. Whole skill: about 654 KB.

### Commands and exit codes

- send (prompt as argument or `--prompt-file`): prints the new conversation id as soon as the stored prompt is proven to equal the typed prompt, then waits for the reply inside the same deadline (default 1200 s). Flags: `--timeout`, `--effort` (default max), `--meta FILE`, `--show` (show the conversation to the owner), `--window`, `--port`, `--wait`, `--max-instances` (default 4), `--no-grow`.
- reply ID: continues a conversation this tool issued; refuses window/port selectors.
- fetch ID: one settled snapshot of the conversation as JSON; polls every 30 s up to its timeout.
- read ID, read --all ID, show ID, render-check ID (compare the answer's markdown source with the rendered page).
- Maintenance: signin --port N (owner only), up, status, windows, instances, down, new-window, close-window, reap (reap is undocumented).

Exit codes: 0 done; 1 failure; 2 bad command line; 3 not signed in; 5 deadline or unknown outcome before an id; 6 lock busy; 7 effort could not be set; 8 refused before the click (page or composer not in the expected state); 9 stored text is not what was sent, or history contradicted; 10 id not issued by this tool; 11 id printed but reply not settled ("fetch later, never resend"). Every non-zero exit ends stderr with a `NEXT:` line telling the caller what to do. There are 59 places that set a custom NEXT line and 15 named NEXT constants, beside a 10-entry default table.

### How a send runs

1. A deadline clock bounds everything (alarm signal plus a bound on each DevTools call).
2. Load and trim the prompt (JavaScript trim semantics), refuse empty or over the 100 MiB transport limit.
3. Claim a managed instance and a window (lock, connect, dismiss policy modal, force the right mode, reset a used window or open a new one, grow by one instance if allowed, else wait).
4. Check signed in; set reasoning effort twice; read the model name if meta is wanted; snapshot state.
5. Insert at most twice: arm a token in the page only on an empty new chat, then paste in 4,000-character chunks with a proof between chunks; the composer must equal the prompt.
6. Click send up to 10 times, only while the composer equals the prompt.
7. Wait up to 10 s for the app to register the send; three distinct outcomes (refused with no click -> 8; unknown click and unreadable page -> 5; no sign -> 1).
8. Read the stored first user message every 3 s until it equals the trimmed prompt exactly; record the id in an append-only "issued" file under a lock; print the id.
9. Poll until three identical reads with nothing generating, take a bracketed snapshot of the conversation tree, save a history proof, exit 0, or 11 if the deadline came first, or 9 if the proof is refused.
10. Show if asked, release the lock, start the reaper, retire an instance whose state is uncertain.

A reply follows the same frame but adds: the saved history must end on an assistant turn; navigate to the conversation; check the page history extends the saved one; arm a guard tied to the last user turn's key; recheck and re-arm; write a "replied" mark before clicking (removed again on failure, with a take-back of typed text); after the click, prove the next stored node is exactly the prompt and the earlier prefix is unchanged.

### Guards by risk (counts of exits and NEXT sites)

A wrong command line or prompt (19 exits, 9 NEXT); B unissued id (2, 1); C owner's app or wrong/unready instance (12, 7); D unrequested effort (4, 0); E wrong page or composer on send (6, 1); F stored prompt differs or conversation reused (3, 2); G unfinished or contradicted reply reported as done (5, 4); H continuing a changed conversation on reply (24, 15); I saved proof changed or unreadable (7, 8); J deadline leaving unknown state (7, 3); K resend after an uncertain send (shares F and G).

### Measured redundancy

Code (within the main script):
- The same error chain (unread -> 1, refused -> 9, signed out -> 3, wrong mode -> 1) written three times (fetch, render-check, send).
- An identical nested "late now" helper defined three times and inlined four more.
- Effort enforcement written twice (send, reply); printing the id at issuance written four times.
- A "take back typed text and report" block written five times in the reply path; the reply pre-check and guard-arming each run twice with separate refusal blocks.
- Walking the conversation tree from current node to root written three times; cutting a path at the next prompt three times; the snapshot -> turn check -> save-proof loop twice (send, reply); the exact stored-text proof twice; token arm/parse/disarm twice; a one-line wrapper function; parsing of the issued file twice; window-id prefix matching three times.

Documents: the same fact is stated in up to 6 places among the skill page, an FAQ, an owner-view page, a parallel-runs page, the UI contract, the script's docstring and the client. Examples: managed ports and per-port sign-in (about 13 places), exit 11 meaning (about 12), the full exit-code table written out three times in code (docstring, client table, NEXT table). Some copies have drifted: the UI contract says the default instance cap is 2 while the code says 4; it names two test files that no longer exist; the default NEXT text for exit 9 says "no id was issued", but two paths exit 9 after printing an id.

Tests: of the 71 test functions, 17 groups check the same behaviour more than once (for example "a deadline hit while the server rate-limits gives 5, not 9" three times; "a local file fault after registration gives 11, not 9" five times; one helper and two harness blocks copied verbatim between tests). No test covers the client's JSON-repair parsers, the render-check module or the DevTools transport module.

### Steps left to the caller's judgement (prose only, no code holds them)

- Run a send in the background and fetch later (the agent's foreground shell stops at 10 minutes).
- Never resend after 5, 9 or 11 before the owner checks. Nothing refuses a repeated prompt; only the NEXT text says so.
- The prompt is in English with the owner's words quoted; ask for JSON only when a program parses the reply.
- `--show` and `show` only when the owner asked. Both are accepted from any caller.
- Never run signin (the owner's act). It runs for any caller.
- Do not pick a port or window unless repairing the skill. send accepts both; only reply refuses them.
- After exit 8 with "text may be left in the composer", report that to the owner.
- Quit a spare instance with down once unused; prefer a second instance over a retry loop.
- Every "report to the owner", "never resend" and "fetch later" step reaches the caller only as a NEXT string.

## What I ask you for

A specification, not code, with these parts:

1. Redundancy: for each code, document and test duplication above, say whether to merge it, how (the single owner of the fact or code path), or why to keep it. Name the one place each repeated documentation fact should live.
2. Stricter scripting: for each caller-judgement step above, say whether a script should enforce it and how (refuse, require a flag, record and check), or why it must stay prose. Keep the owner's authority intact: signin, showing the owner a conversation and resending after an uncertain outcome are the owner's calls.
3. Tests: given the owner's rule, say which of the 74 kept tests to keep (contract-ground first), which to merge into one, and which to delete, by behaviour group. Do not propose new tests.
4. Anything in the procedure above you see as a real defect (a reachable path to a wrong result), stated with the path. Do not list hypothetical risks.
5. An order of work and what "done" means for each step, checkable by a command where possible.

Do not widen the tool's scope or propose features beyond the owner's request. Answer in English, in plain prose and lists; no fixed format.

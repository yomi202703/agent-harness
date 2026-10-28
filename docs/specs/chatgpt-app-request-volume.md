## Scope

The owner said: 「明らかに、chatgptに対するリクエスト数過多だったわ。これも解決するようTODOに残しておく必要がある。」

Observed on 2026-10-19 and 2026-10-20:
- `skills/chatgpt-app/scripts/agent.py fetch` and `read --all` failed repeatedly with HTTP 429 from ChatGPT.
- Up to three managed instances (ports 9336-9338) ran at once, serving outside checks from `skills/herdr-ops/scripts/outside_check.py`, this session's fetches and another session's fetches.
- Retry logs restarted their counts mid-run, which suggests separate read paths retrying independently. Row t-ah-20261020-032829 (`docs/specs/chatgpt-app-fetch-429.md`) fixes that inside one fetch.
- The owner then stopped ChatGPT use in every session with the file `~/.local/state/chatgpt-app/off` (commit 59d86c71).

Finished:
1. Every ChatGPT request made by `skills/chatgpt-app/scripts/ask.py` in any session on this machine passes one shared, cross-process limit on how many requests are made per minute.
2. After any HTTP 429, no session makes another ChatGPT request until the wait the server gave (Retry-After), or a fixed wait when none was given, has passed. Callers are told how long remains.
3. Execution notes give the number of ChatGPT HTTP requests one send, one reply and one fetch made before and after the change, counted from the client's own log.
4. The owner's off file keeps working.

Do not add kept tests.

## Owned paths

- `docs/failures/f-ah-20261020-165211.md`
- `docs/failures/f-ah-20261021-194649.md`
- `docs/failures/f-ah-20261023-012151.md`
- `docs/failures/f-ah-20261023-020448.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-035125.md`
- `docs/failures/f-ah-20261023-122153.md`
- `docs/failures/f-ah-20261023-142406.md`
- `docs/failures/f-ah-20261023-145302.md`
- `docs/failures/f-ah-20261024-142626.md`
- `docs/failures/f-ah-20261026-014340.md`
- `docs/failures/f-ah-20261026-022907.md`
- `docs/failures/f-ah-20261026-041029.md`
- `docs/human-input.jsonl`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-no-focus.md`
- `docs/specs/chatgpt-app-replace-held-draft.md`
- `docs/specs/chatgpt-app-reply-contradicted.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-request-module-minors.md`
- `docs/specs/chatgpt-app-request-module.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/outside-check-split-material.md`
- `docs/specs/outside-check-split-threshold.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/t-ah-20261013-210908.md`
- `skills/chatgpt-app/SKILL.md`
- `skills/chatgpt-app/reference/owner-view.md`
- `skills/chatgpt-app/reference/ui-contract.md`
- `skills/chatgpt-app/scripts/agent.py`
- `skills/chatgpt-app/scripts/ask.py`
- `skills/chatgpt-app/scripts/cdp.py`
- `skills/chatgpt-app/scripts/client.py`
- `skills/chatgpt-app/scripts/outcomes.py`
- `skills/chatgpt-app/scripts/render_check.py`
- `skills/chatgpt-app/scripts/script_ownership.json`
- `skills/chatgpt-app/scripts/tests/EVIDENCE.jsonl`
- `skills/chatgpt-app/scripts/tests/test_e2e_two_cases.py`
- `skills/chatgpt-app/scripts/tests/test_send_guards.py`
- `skills/herdr-ops/reference/ops/hot-path.md`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `tests/test_failure_guards.py`

## Acceptance

`env -u CHATGPT_APP_E2E python3 -m pytest -q -p no:cacheprovider skills/chatgpt-app/scripts/tests`

## Execution notes

Owned paths re-derived on readmission: Owner lifted the 2026-10-24 stop on ChatGPT rows

Reconciliation 8bd83e9d9489031d9968a8e6b71908138178b232 t-ah-20261020-035535 CONTINUE: Owner 2026-10-27 「再開してOK」 lifts the hold 「chatgpt系のtodoは全部停止にしてほしい」 recorded in 8bd83e9d; the off file is gone

Implementation and validation (2026-10-27):

- The native HTTP service used by conversation reads and UI send streams now shares one machine-wide admission state across ports and processes. The executable cap is 60 starts per rolling minute with one-second spacing. A permit remains exclusive through response headers; HTTP 429 publishes Retry-After (numeric or HTTP-date), or a 60-second fallback, before another permit is issued. Waiting callers receive remaining-time diagnostics. A fetch waiting on another process's 429 also exits 12 with a concrete retry wait.
- A dedicated CDP binding connection pumps admission and header events while the command waits synchronously. The owner-off check remains before app access and runs again at each admission. Readiness and read-only status probes leave the native service alone; the app's own launch traffic precedes the first connection.
- Native automatic 401 retries are disabled to prevent an unaccounted second dispatch. Application-level retries pass admission normally. Native authentication failures can therefore surface as 401 instead of being hidden by the service's automatic retry.

Measured native HTTP dispatches from the client's own log, with one short send, one short reply and a fetch of the resulting two-turn conversation (`effort=none`, every command exit 0):

| Operation | Before | After | After: first-to-last start | After: shortest start interval |
| --- | ---: | ---: | ---: | ---: |
| Send | 31 | 38 | 47.447 s | 1.001 s |
| Reply | 25 | 20 | 23.424 s | 1.002 s |
| Fetch | 6 | 5 | 4.018 s | 1.003 s |

The before client was copied from HEAD into disposable scratch and instrumented at native dispatch without admission waits. Its send/reply start spans were 14.145/15.398 seconds, with simultaneous starts. The after counts use unique request tokens from the gate log. Counts include native background activity observed during each command, which varies with command duration; the shared cap governs request rate. Baseline conversation: `6ae08643-594c-83ee-85c7-b4345ab43195`. Limited conversation: `6ae086d3-0e84-83e8-a634-bf6e75b4b8ab`. The sidebar was kept visible as a measurement precondition because the existing id discovery depends on its rows.

Acceptance: `env -u CHATGPT_APP_E2E python3 -m pytest -q -p no:cacheprovider skills/chatgpt-app/scripts/tests` passed (102 passed, 3 skipped). No kept tests were added. The existing socket fixture now stubs the native HTTP bridge, which its composer transport simulator does not implement.

Disposable checks passed for six-process admission, serialization through headers, rolling-minute accounting, shared server/fallback cooldowns, numeric/date/missing Retry-After, response-body preservation, cancellation before dispatch, owner-off refusal before app access, and fetch outcome propagation from another session's cooldown.

Real-app verification: the existing `test_e2e_two_cases.py` and `test_e2e_reply.py` passed together (3 passed in 580.07 seconds), with a disposable helper keeping the sidebar visible and pytest's `--basetemp` pointing into worker scratch. Receipts: every-shape send `6ae088d4-3470-83ee-81d2-8c1ff89b79b4`; 6,844-character send `6ae0893f-14dc-83e8-a6d1-7d4f11a1208c`; three-turn reply rally `6ae089b9-66b8-83e8-bd9b-4da05b7d42c1`, including a 5,878-character reply. All prompts were fetched and compared exactly.

An initial live run incorrectly relocated the runtime lifecycle locks by setting TMPDIR. It stopped with exit 11 after issuing `6ae087a0-158c-83e8-b128-41182afdea21`; that id was preserved and subsequently fetched as one settled turn. The corrected run preserved the normal runtime lock directory and used pytest's `--basetemp` for its artifacts. The environment premise was filed as `docs/failures/f-ah-20261027-204143.md` after answer `ad7926424d62482599d5e2dc873abfdc` authorized `docs/failures/f-*.md`.

Round 7 (2026-10-28), replacing the per-navigation `NAVIGATE` admission:

- Every new document that `ask.py`'s connection sees (a navigation or reload) gets the gate before the app's own scripts run. The registered script watches the Cap'n Web `MessagePort` the app hands the host in its `connect-app-host` message and admits each `httpFetch.fetch` call individually, reporting status and Retry-After from the call's answer. Pushes take import ids in send order, so a held fetch holds later pushes; pulls, releases and answers naming no held import pass. The first fetch also wraps the loaded service; later requests wait in that wrapper without holding other RPC.
- Two premises of the previous rounds did not hold on build 26.1021.313 (measured on port 9336): `Page.addScriptToEvaluateOnNewDocument` ran nothing until `Page.enable`, and a `Runtime.addBinding` binding was absent from a reloaded document unless its connection had enabled Runtime. Both are now enabled, so the new-document hook runs and the bootstrap requests are counted in the log.
- With bootstrap gated at one start per second, a clean chat took 47 s after `reset_chat` (it took about 6 s before). Navigation readiness now waits up to 90 s, still bounded by the command deadline.

Measured after round 7 from the gate log (`effort=none`; each count is the unique tokens of all starts during the command, including the app's background traffic):

| Operation | Starts | First-to-last start | Shortest start interval | Result |
| --- | ---: | ---: | ---: | --- |
| Send, with a gated `reset_chat` navigation | 78 | 108.1 s | 1.001 s | registered after the click; id not proven (exit 5 at the 300 s `--timeout`) |
| Reply, with a gated `open_conversation` navigation | 78 | 82.3 s | 1.002 s | exit 0 in `6ae086d3-0e84-83e8-a634-bf6e75b4b8ab` |
| Fetch of that conversation | 6 | 5.0 s | 1.005 s | exit 0 |

The send counts now include its navigation's bootstrap, which earlier rounds left ungated and uncounted. The send's conversation was created and answered. Its id could not be read because that instance's sidebar had no conversation rows, the id-discovery precondition the earlier measurement satisfied with a helper. An earlier send on 9336 (no navigation) also answered without a proven id; it was stopped by hand. Acceptance: `env -u CHATGPT_APP_E2E python3 -m pytest -q -p no:cacheprovider skills/chatgpt-app/scripts/tests` passed (102 passed, 3 skipped). The real-app e2e tests were not rerun this round.

Round 8 (2026-10-28):

- `reset_chat` and `open_conversation` now pause admission on the page and wait up to 3 s for its held permits' headers before `Page.navigate`. A permit lost with the old document had held every session for the 60 s lease plus a 60 s fallback cooldown, longer than the 90 s navigation wait.
- A wire-classified fetch keeps the app's own options unless it is admitted; uncontrolled requests had lost their native 401 retry.

Comparable counts from one session on port 9336 (and 9337, which the after reply launched), `effort=none`, sidebar shown by a disposable click. Before is the base commit `0197f607` run while a disposable observer held the current gate in count-only mode (every admission immediate), so its counts include navigation bootstrap like the after counts from the gate log. Launch traffic precedes any gate in both and is not counted.

| Operation | Before: starts / span / shortest interval | After: starts / span / shortest interval |
| --- | --- | --- |
| Send, clean window (no navigation) | 42 / 12.7 s / 0.0 s, one 429; exit 0 `6ae10869-76c4-83ee-bb80-b74ac47ba24a` | 22 / 41.1 s / 1.205 s; exit 0 `6ae105c4-0d38-83ec-8a4a-eb10453bb3ad` |
| Reply, with `open_conversation` navigation | 138 / 24.9 s / 0.0 s; exit 0 | 90 / 153.9 s / 1.002 s, one 429 honored; exit 0 |
| Fetch of that conversation | 5 / 1.8 s / 0.311 s; exit 0 | 5 / 4.0 s / 1.005 s; exit 0 |

A send that first navigated with `reset_chat` ended exit 5 at the 300 s `--timeout` in the check stage on both clients: before with 92 starts and no 429, after with 63 starts and three server 429s whose 60 s cooldowns the gate enforced. The base client's identical failure places the unproven id in the existing id discovery, not in the limit.

Round 10 (2026-10-28, fixing review):

- A connection that reuses a live bridge, such as a reconnection to the same target, registers the new-document gate on its own CDP session too; CDP drops a session's registered scripts when it detaches.
- The host's 401 token refresh works again under the gate (the host resends unless `retry` is `never`, app.asar). The wrapper sends first with `retry: never` and sends a 401 the caller allowed again under a fresh id and a permit counting two starts. A wire-admitted fetch keeps its options and counts two starts unless it says `retry: never`. This supersedes the round-1 note that native 401 retries are disabled.
- Acceptance passed (102 passed, 3 skipped). The real-app e2e tests and request counts were not rerun this round.

Round 11 (2026-10-28, fixing review):

- A permit counting two starts now stamps its second start at its headers or cancel, the latest moment the host's unseen 401 resend can have left; both were stamped at the first dispatch, so a late resend escaped the rolling minute and the next admission's one-second spacing. Acceptance passed (102 passed, 3 skipped). The real-app e2e tests and request counts were not rerun this round.

Round 13 (2026-10-28, fixing review):

- A request that asked a controller whose answer timer fired after its beats went stale (a sleep between ask and timer) now fails as one waiting under a lost controller; it had passed ungated. A controller already stale before a request asks it is dropped without asking, so the app's and owner's own requests still pass once every `ask.py` is gone.
- Before a navigation the drain repeats 3 s quiesce slices until the page's permits report headers, for up to the 60 s lease, not a single 3 s wait as Round 8 says; `ui-contract.md` now says so. Acceptance passed (102 passed, 3 skipped). The real-app e2e tests and request counts were not rerun this round.

Round 14 (2026-10-28, fixing review):

- A headers or cancel report answered with a wait (another process held the state lock) keeps its permit open, so the drain before a navigation waits for the retried report instead of navigating with the permit uncommitted.
- Another session's 429 cooldown gives a fetch exit 12 only when none of its own reads ended; a fetch whose read returned a final error or an unsettled reply keeps its own outcome. Acceptance passed (102 passed, 3 skipped). The real-app e2e tests and request counts were not rerun this round.

Round 15 (2026-10-28, fixing review; real-app e2e rerun):

- Up to four admitted requests await headers at once; a 429 still commits its shared cooldown before the next admission. One permit at a time made each request wait out every earlier one's latency, and a send's check stage took 118 s.
- The cap is now 240 starts per rolling minute, spaced 0.25 s. At 60 a minute a reply's `open_conversation` bootstrap (90 requests, 92 s) outran the 90 s navigation wait (exit 8, nothing sent). At 120 a later reply's navigation and the app's background traffic filled the minute (174 starts) and its stream queued past the 200 s deadline (exit 5).
- At 240, `test_e2e_reply.py` passed (1 passed in 379 s; conversation `6ae1a736-ad04-83ee-928b-8df89b68e543`, all three prompts fetched equal) with no 429. Its navigating sends made 134 and 127 starts in about 46 s each.
- `test_e2e_two_cases.py`: every_shape passed twice (`6ae1a151-7dec-83e8-8f90-107b9b90d283`, `6ae1a92d-e968-83e8-aed5-06258d18e8c4`) and once ended exit 5 in the check stage. The long case ended exit 5 in the check stage in both runs that reached it. A page probe showed the window's gate idle (nothing held, open or asking) while no sidebar row became current for 3 minutes, so the id never appeared. The base commit `0197f607` failed the long case the same way (a control run, exact copy of base). This is in id discovery, not in the limit.
- Acceptance passed (102 passed, 3 skipped). The review's worktree-local test `_dev/explore/kept-tests/test_two_start_late_resend.py` (git-ignored, not a tracked kept test; it leaves with the worktree) now derives its full minute from `cdp.REQUESTS_PER_MINUTE`. It still fails with the round-11 restamp removed.

Round 17 (2026-10-28, fixing review):

- A permit whose admission answer reached the page after its timer, so the page asked again with the same token, was granted unconditionally; a 429 reported in between let it dispatch during the shared cooldown. The undispatched permit is now dropped and the caller waits out the remaining cooldown. Acceptance passed (102 passed, 3 skipped). The real-app e2e tests and request counts were not rerun this round.

Reconciliation 1a4938401ba3a4801dfeb7d1ecad67fddc67af93 t-ah-20261020-035535 DONE: Landed 035535-2 at 31ffed7eb5e0ba8bfb72c20f6b2ba0899ddb369f

## Source text

# Too many requests to ChatGPT

## Scope

The owner said: 「明らかに、chatgptに対するリクエスト数過多だったわ。これも解決するようTODOに残しておく必要がある。」

Observed on 2026-10-19 and 2026-10-20:
- `skills/chatgpt-app/scripts/agent.py fetch` and `read --all` failed repeatedly with HTTP 429 from ChatGPT.
- Up to three managed instances (ports 9336-9338) ran at once, serving outside checks from `skills/herdr-ops/scripts/outside_check.py`, this session's fetches and another session's fetches.
- Retry logs restarted their counts mid-run, which suggests separate read paths retrying independently. Row t-ah-20261020-032829 (`docs/specs/chatgpt-app-fetch-429.md`) fixes that inside one fetch.
- The owner then stopped ChatGPT use in every session with the file `~/.local/state/chatgpt-app/off` (commit 59d86c71).

Finished:
1. Every ChatGPT request made by `skills/chatgpt-app/scripts/ask.py` in any session on this machine passes one shared, cross-process limit on how many requests are made per minute.
2. After any HTTP 429, no session makes another ChatGPT request until the wait the server gave (Retry-After), or a fixed wait when none was given, has passed. Callers are told how long remains.
3. Execution notes give the number of ChatGPT HTTP requests one send, one reply and one fetch made before and after the change, counted from the client's own log.
4. The owner's off file keeps working.

Do not add kept tests.

## Owned paths

- `skills/chatgpt-app/scripts/ask.py`
- `skills/chatgpt-app/scripts/cdp.py`
- `skills/chatgpt-app/scripts/client.py`
- `skills/chatgpt-app/SKILL.md`

## Acceptance

## Non-goals

Changing which rounds use ChatGPT for outside checks.

## Execution notes

## Source text

「明らかに、chatgptに対するリクエスト数過多だったわ。これも解決するようTODOに残しておく必要がある。」

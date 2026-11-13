# chatgpt-app: a send that reached ChatGPT and was answered gets its id issued

## Scope

The owner said (2026-11-03): 「送信は ChatGPT に届いていて、回答も来ているのを私が目視で確認した。それでも send は check 段階で issued_id を得られず、締め切りまで待ち続けて click_unknown で終わる。」 and asked for 「原因の切り分け(窓が隠れていることによる描画の停止か、アプリの版か)と、届いて回答も来ている送信を確実に受け取れるようにする Spec」.

Observed:
- The owner, from a read-only investigation: the send stops in `conversation_id(ws)` of `skills/chatgpt-app/scripts/ask.py`. The selected sidebar row of the window that sent keeps the app's local id (`LOCAL_PREFIX`, `local-chatgpt:`) and never moves to the server's id, while the server created the conversation within seconds of the send. Until 10/22 the check stage took 3.5–15.5 s; since 10/26 it takes 60 s to 38 min, and no send that timed out ever read an id. `conversation_id` and `await_issue` did not change in that period; what changed is that managed windows stopped running with `--headless=new` (10/26, 10/28) and the app build. On 10/28 one send took another conversation's row and ended contradicted.
- `await_issue` asks `conversation_id` every `ISSUE_EVERY_S` (3 s) until the send's deadline (`DEFAULT_TIMEOUT`, 1200 s). `conversation_id` reads only the sidebar row holding `[aria-current="page"]`, then the URL; a row still keyed `local-chatgpt:` gives no id, and `issue()` then returns exit 5. A deadline met there ends the attempt as `click_unknown` (`finish_attempt`). The `LOCAL_PREFIX` comment records, from 26.1007.30912, that the app moves every key to the server's id once the server sends it during the stream. Once a stored prompt is read, `issue()` returns exit 9 when it differs from the typed prompt or when the window's `conversation_id` is no longer the one checked.
- The owner, from the same investigation (2026-11-03, round 2): the sends that timed out since 10/26 are invocations 3179bad7… (10/26), 2125dad2… (10/28), a123495c… (10/29), b709cb21… (10/29) and e6c67ab6… (11/03); the 10/28 send that took another conversation and ended contradicted is 0d7e8ddb…. Records since 10/26 show build 26.1021.31345; the build installed now is 26.1027.61615.
- `docs/specs/chatgpt-app-windows-in-aerospace.md` (execution notes, 2026-10-28, build 26.1021.31345): `launch_command` omits `--headless=new` for ports 9336–9339 even when requested, keeping `CODEX_ELECTRON_START_IN_BACKGROUND=1` and background `open -g`.
- `docs/specs/chatgpt-app-request-volume.md` (execution notes, 2026-10-28) records the same failure: a send's id "could not be read because that instance's sidebar had no conversation rows"; the 10/27 measurement kept the sidebar visible "because the existing id discovery depends on its rows"; in round 15 the long case ended exit 5 in the check stage in both runs while "no sidebar row became current for 3 minutes" with the window's request gate idle, and the base commit failed the same way.

Finished:
1. Cause. The owner allows real sends from managed instances for this work (2026-11-03: 「管理窓から実際に送ってよい」), at most four at a time and any number in total, on the condition that each one's landing is clearly confirmed (2026-11-03, round 3: 「並列数は最大4個.回数的には何回でも問題ない。ただ着地していることを明確に確認していることが条件」). For every real send this work makes, before and after the change, execution notes name the server conversation it created and show that conversation's stored first user message is that send's prompt; a send whose landing is not shown that way is reported as such, never counted as landed. The cause split runs on the installed build only; the older build is not reinstalled, and the named invocations' records stand for it (2026-11-03, round 3: 「足りる」). Execution notes say, from real sends on managed instances (ports 9336–9339) on build 26.1027.61615, whether the sending window's selected row moves from `local-chatgpt:` to the server id, and how many seconds after the click, in each of these cases: the window visible on the owner's screen; the window started inactive and covered or on another AeroSpace workspace; the sidebar collapsed or showing no conversation rows. For invocations 3179bad7…, 2125dad2…, a123495c…, b709cb21…, e6c67ab6… and 0d7e8ddb… they give, from their records, the build and the window and sidebar state each ran in, as far as the records hold them. They name which of window visibility, sidebar rows and app build decides the outcome, or state that none of them was shown to.
2. Issuance. A send whose click created a conversation the server holds, with the send's prompt stored as its first user message, has that conversation's server id issued and printed by the check stage within the send's deadline, whether or not its sidebar row has moved off the local id. The owner left it to the work whether managed windows are shown on screen (2026-11-03: 「表示してもしなくてもどちらでもいい」); this holds in the arrangement managed windows are run in after the change, and a window kept on screen still takes no keyboard focus.
3. The id taken is the conversation this send's click created. Another conversation's row or route is not taken for it, so it neither is issued nor ends the send as contradicted (exit 9).
4. Unchanged: the issued id is a server id, never a `local-chatgpt:` one; `issue()` still compares the stored first prompt exactly with the typed prompt and refuses an id issued before (d-ah-20261016-114849); exit 9 stays only for a stored prompt read and found different, and a check that cannot read one is exit 5 (d-ah-20261015-133924); there is no second click and no resend; managed instances still do not take keyboard focus (`docs/specs/chatgpt-app-no-focus.md`), still omit `--headless=new` and stay listed by AeroSpace (`docs/specs/chatgpt-app-windows-in-aerospace.md`); the shared request limit stays (`docs/specs/chatgpt-app-request-volume.md`).
5. `skills/chatgpt-app/reference/ui-contract.md` (sidebar key and local id) and `skills/chatgpt-app/reference/parallel.md` describe what item 1 measured and how a send finds its conversation's id after the change.
6. Execution notes give, for real sends before and after the change, how many reached the check stage, how many were issued, and the check stage's seconds for each.

Do not add kept tests.

## Non-goals

Issuing sends that already ended `click_unknown`; the owner limited the work to sends made after the change (2026-11-03: 「変えた後の送信だけでいい」).

## Owned paths

- `docs/failures/f-ah-20261020-165211.md`
- `docs/failures/f-ah-20261023-122153.md`
- `docs/failures/f-ah-20261026-014340.md`
- `docs/failures/f-ah-20261026-022907.md`
- `docs/failures/f-ah-20261028-030007.md`
- `docs/failures/f-ah-20261028-045112.md`
- `docs/failures/f-ah-20261029-184731.md`
- `docs/failures/f-ah-20261029-191323.md`
- `docs/failures/f-ah-20261031-150626.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-no-focus.md`
- `docs/specs/chatgpt-app-replace-held-draft.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-request-module-minors.md`
- `docs/specs/chatgpt-app-request-module.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-herdr-ops.md`
- `skills/chatgpt-app/SKILL.md`
- `skills/chatgpt-app/reference/faq.md`
- `skills/chatgpt-app/reference/owner-view.md`
- `skills/chatgpt-app/reference/parallel.md`
- `skills/chatgpt-app/reference/ui-contract.md`
- `skills/chatgpt-app/scripts/agent.py`
- `skills/chatgpt-app/scripts/ask.py`
- `skills/chatgpt-app/scripts/cdp.py`
- `skills/chatgpt-app/scripts/client.py`
- `skills/chatgpt-app/scripts/outcomes.py`
- `skills/chatgpt-app/scripts/render_check.py`
- `skills/chatgpt-app/scripts/tests/EVIDENCE.jsonl`
- `skills/chatgpt-app/scripts/tests/test_e2e_two_cases.py`
- `skills/chatgpt-app/scripts/tests/test_send_guards.py`

## Acceptance

`env -u CHATGPT_APP_E2E python3 -m pytest -q -p no:cacheprovider skills/chatgpt-app/scripts/tests`

## Execution notes

2026-11-04, lane 221822-1.

Implemented issuance from the native completion stream, bound to the guarded click and its outgoing user-message id. The server graph still decides exact first-prompt equality and duplicate issuance. The selected sidebar row and URL are not candidates for a new send. Missing UI registration no longer ends observation early: after the single possible click, its stream and graph can still prove registration within the original deadline. The observer delegates the original request and callback once, above the existing shared HTTP gate; it adds no send, retry, native focus action or navigation. Managed launch flags, AeroSpace membership and request limits are unchanged. No kept tests were added; the existing stand-in now models completion observation separately from its selected conversation.

Cause measurements used installed build **26.1027.61615** on managed ports 9336–9339. A disposable copy of the base `ask.py` supplied the before runs. A read-only stream tap retained request user ids and conversation ids; full graph reads confirmed every landing below by exact first-user text. Row samples were taken every approximately 0.5 seconds from immediately before the guarded click. Times therefore describe the first sampled observation, not the exact instant of a UI update. The visible cases moved only the created managed window to the currently focused AeroSpace workspace, without focusing it; inactive cases left it on workspace 3. No older app build was installed.

| Before case | Port | Server conversation | Check seconds | Issued | Selected row observation |
| --- | --- | --- | ---: | --- | --- |
| Initial inactive/collapsed probe (prompt label says “visible”) | 9336 | `6ae9fa2e-cfb0-83ee-911d-f0ae0b2cf4f4` | 70.8 | No, deadline 75 s | No current row in the post-click probe; no transition timing retained |
| Inactive/collapsed, stream probe | 9337 | `6ae9fa6a-d17c-83e8-a89a-c2b4c1bb3233` | 116.3 | No, deadline 120 s | No current row; no transition timing retained |
| Visible, collapsed sidebar | 9338 | `6ae9fb37-55dc-83ec-92e3-af9684d1471a` | 92.6 | No, deadline 100 s | No current row through 93.56 s; ten older rows remained in hidden DOM |
| Inactive, collapsed sidebar | 9339 | `6ae9fb70-bf04-83ee-b258-278098cc2679` | 93.1 | No, deadline 100 s | No current row through 93.51 s; ten older rows remained in hidden DOM |
| Visible, expanded sidebar | 9336 | `6ae9fbed-afd4-83e8-935c-127f14b1f6d5` | 7.7 | Yes | Local key at 0.60 s; server key first sampled at 5.94 s |
| Inactive, expanded sidebar | 9337 | `6ae9fc12-6724-83ec-9762-73f7f42c40b8` | 8.0 | Yes | Local key at 0.62 s; server key first sampled at 7.39 s |

All six before sends reached check; two were issued. All six landed, including the four unissued sends: graph reads returned these exact stored first-user prompts, respectively:

1. `Issue wait baseline visible 1342899e. Reply with OK.`
2. `Issue wait baseline inactive second 1342899e. Reply with OK.`
3. `Issue wait before visible 1342899e. Reply with OK.`
4. `Issue wait before collapsed 1342899e. Reply with OK.`
5. `Issue wait before visible-expanded 1342899e. Reply with OK.`
6. `Issue wait before inactive-expanded 1342899e. Reply with OK.`

**The controlled variation that decided the old reader's outcome on this build was sidebar state.** Expanding it produced a local-to-server row transition both on screen and on another workspace. Keeping a window on screen did not make a collapsed sidebar supply a current row. In the collapsed cases there was no selected local row to time, rather than an observed local row changing late. The stream supplied a saved server id independently. These observations do not establish a build-change cause or exclude every possible visibility effect; the older records lack the matching state measurements.

Historical receipts were read from `~/.local/state/chatgpt-app/issued.jsonl.invocations/<invocation>/` and matching `issued.jsonl.attempts/*.json`. The Spec's investigation records build 26.1021.31345 during this period; the invocation and attempt receipts themselves carry **no build field**. That period evidence must not be represented as an individual version measurement, particularly for the 11/03 invocation. None of these receipts retains exact occlusion, workspace or sidebar collapse state. The managed inactive launch/no-headless arrangement is documented in the earlier windows/no-focus Specs; it is not a per-attempt visibility snapshot.

| Invocation | Port / target prefix | Check seconds | Recorded result and sidebar evidence |
| --- | --- | ---: | --- |
| `3179bad72b8ae25f15c393c0ee380d64` | 9336 / `03C0AD47` | 318.4 | Exit 5, no known id; new managed instance launched; sidebar state not retained |
| `2125dad2e1791bc08c4d9aa1da2df07b` | 9337 / `03F9362F` | 1194.5 | Exit 5, no known id; sidebar state not retained; contemporaneous failure records other live workers on these instances |
| `a123495c0d46ea508f5200818372832f` | 9337 / `BD56F454` | 1180.6 | Exit 5, no known id; new instance launched and repeated shared cooldowns; sidebar state not retained |
| `b709cb21e532943713f6dcda3b354780` | 9338 / `A1D3387F` | 2314.8 | Exit 5, no known id; sidebar state not retained |
| `e6c67ab63a7cff995b7bbe81cbd6df82` | 9338 / `621C555B` | 1075.5 | Exit 5, no known id; new instance launched; sidebar state not retained |
| `0d7e8ddb0d4415b46165049404b3ac21` | 9336 / `8452261C` | 839.2 | Exit 9 after selecting unrelated `6ae086d3-0e84-83e8-a634-bf6e75b4b8ab`; exact row/route snapshot not retained |

No historical `click_unknown` conversation was issued by this work. The before measurement sends likewise remain unissued where they timed out.

Two initial implementation probes hit a JavaScript name error before the click and produced no completion request or confirmed landing: `Issue wait after visible 1342899e. Reply with OK.` ended in registration (no check), and `Issue wait after collapsed-stale 1342899e. Reply with OK.` entered check because its deliberate unrelated-row injection looked registered, then spent 190.4 seconds there and ended exit 5. Neither is counted as landed or as a real click. Their absence of stream requests was observed; no claim is made that a server conversation was found for them. The contradicted implementation premise is recorded in `docs/failures/f-ah-20261104-002426.md`. The corrected implementation uses the guard's `g.token` in the actual click evaluation.

| Corrected implementation case | Port | Server conversation | Check seconds | Selected row observation |
| --- | --- | --- | ---: | --- |
| Visible, expanded | 9336 | `6ae9fcb4-8f74-83e8-a4d6-3f22ba7cb94f` | 3.6 | Local key, then server key at 4.59 s |
| Inactive, expanded | 9337 | `6ae9fc9c-6738-83ee-b5eb-b4c9c4a03ff2` | 9.7 | Local key, then server key at 10.81 s |
| Inactive, collapsed with stale URL | 9339 | `6ae9fcee-b734-83ec-a899-6e63d032cd47` | 3.7 | Zero rows and no current row throughout the 14.06 s sampled interval; issued despite a URL naming `6ae9fbed…` |
| Inactive, collapsed with unrelated current row and stale URL | 9339 | `6ae9fdcf-483c-83ee-8048-ecd455cb7687` | 6.8 | Disposable DOM injection selects another conversation and URL; issuance follows this click's stream instead |

The four corrected measurement sends reached check and were issued within their original 200-second budgets. Their full graph reads matched these exact first-user prompts, respectively:

1. `Issue wait after visible-expanded 1342899e. Reply with OK.`
2. `Issue wait after inactive-expanded 1342899e. Reply with OK.`
3. `Issue wait after collapsed-fixed-stale 1342899e. Reply with OK.`
4. `Issue wait after collapsed-row-stale 1342899e. Reply with OK.`

The focus process and workspace immediately before/after each corrected click remained `Google Chrome`, workspace `2`; no corrected click focused ChatGPT. The visible-window move did not focus it. The stale URL named `6ae9fbed…`; the unrelated row named `6ae9fd60…`. Neither was issued for these sends or produced exit 9. At most two send operations ran concurrently in these measurements, below the owner's four-send cap. Shared HTTP cooldowns remain in force and were observed in both before and after work.

Disposable JavaScript checks exercised the actual observer with pre-click requests, existing-conversation requests, local ids, conflicting stream ids and callback forwarding; a disposable graph check exercised first-message identity, exact mismatch, local-id refusal and absence of row/route fallback. Those checks passed. A disposable check also forced UI registration to remain absent and confirmed issuance from the click-bound stream with one click. These are scratch checks, not kept tests.


### Final validation and ancillary live receipts

Specified Acceptance passed: `env -u CHATGPT_APP_E2E python3 -m pytest -q -p no:cacheprovider skills/chatgpt-app/scripts/tests` (scratch `--basetemp` supplied), **104 passed, 3 skipped**, 27.00 seconds on the final functional code. `git diff --check` and failure-record validation passed. Subsequent code edits only corrected UI lookup docstrings; they do not change execution.

The existing every-shape live case passed in the first run, including a settled fetch and exact prompt comparison. The remaining large-prompt and three-turn reply cases subsequently passed together: **2 passed in 425.43 seconds**. Their final fetches matched the complete expected strings, not just rendered text or lengths. All three existing live cases therefore have passing observations across runs; no claim is made that an uninterrupted combined invocation passed.

Ancillary verification created these additional new conversations. Each reached check and was issued; stored first-user equality was confirmed by a successful fetch or the explicit full-graph first-prompt read noted below. The every-shape input trims to 398 characters; its internal content remains unchanged.

| Verification send | Server conversation | Check seconds | Exact stored first-user proof |
| --- | --- | ---: | --- |
| Initial every-shape case | `6ae9fd60-509c-83ec-b64d-2e23cfeda13e` | At most 52, as far as its records hold it (send began 00:26:43, `issued.jsonl` issued_at 00:27:35) | Existing case fetched and compared `EVERY_SHAPE` exactly |
| Re-measured every-shape send (final code, port 9336) | `6aeb024a-34c8-83ee-8886-e21d1e9c1cb3` | 4.0 | Fetch settled; stored first user text equalled the 398-character `EVERY_SHAPE` exactly (SHA-256 below) |
| Initial reply-case first send | `6ae9ff90-cc98-83ee-a990-dac332530283` | 5.0 | Full graph returned `Remember the word APPLE. Reply with the single word OK.` |
| Later every-shape case | `6aea1d03-62e4-83ee-a719-54b2f81bde2c` | 9.7 | Send settled; final successful fetch matched the 398-character `EVERY_SHAPE` exactly |
| 6,844-character case | `6aead015-294c-83ee-a299-ffe82577414f` | 6.8 | Existing case fetched and compared `LONG` exactly |
| Successful reply-case first send | `6aead076-bcf0-83ec-b491-9c88c2f2c217` | 15.9 | Final three-turn fetch matched `REPLY_FIRST` exactly |

Expected and fetched SHA-256 values agreed for the complete strings:

| Fixture | Stored characters | SHA-256 |
| --- | ---: | --- |
| `EVERY_SHAPE` | 398 | `f95e4d1d8e147223996063e98127e1cd81ee7fdffb254f0c280977e6d9734211` |
| `LONG` | 6844 | `655e426a21c92c5dfea7f18cb17fddd46b1ca6b65235222139d50a8b9fa6f5e7` |
| `REPLY_FIRST` | 55 | `887907969a06cb47bad8432ba6b36371f4cdebc63f1743c327db87e8f70d64ca` |
| `LONG_REPLY` | 5878 | `649465b49c9a1c2915fee48d5b6def9557467d2b97009d1e4b056841ec8b9cb2` |
| `REPLY` | 136 | `d4afeabcc4135678b622548bb178e2fe59dc06bc0aa429c46b57947187410ac3` |

The successful reply case also made two follow-up clicks into `6aead076…`, returning that same already issued id. Their stored new last-user prompts were confirmed in the existing reply registration stage (5.0 and 6.6 seconds respectively), and the final fetch compared all three turns exactly. These follow-ups created no new conversations and have no separate new-send check stage.

The first combined live run stopped when the long case timed out during claim, with its attempt recording no click. A reply-case run later stopped on `CDP socket closed` during claim; that reply attempt also recorded no click. Another combined run issued and settled `6aea1d03…`, but subsequent fetches met repeated network errors and the long case again stopped during claim without clicking. The later successful read of that same issued id and the successful remaining cases resolved those verification gaps without resubmitting an ambiguous click. One disposable harness initially imported the two prompt tests before setting their opt-in environment, so those two cases were skipped in that invocation; those skips were not counted as passing live checks.

Totals: before, **6 real new sends reached check / 2 issued / 6 server landings confirmed**. Corrected implementation measurements, **4 / 4 / 4**; ancillary live verification, **5 / 5 / 5**; plus the re-measured every-shape send **1 / 1 / 1**; combined after runs, **10 / 10 / 10**, plus the two successful follow-ups. Non-click failures are listed separately above. The initial uninstrumented every-shape helper did not preserve its check-stage duration: stage times go only to stderr, and its attempt receipt (`4adbbc08…`) has no invocation or stage log. Only the bound above is recoverable; that single ancillary duration is given as far as its records hold it, not reconstructed, and the every-shape case was sent again with stage logging to measure it. Later instrumented receipts retain stage logs. The controlled before/after matrix retains every check duration.

Round 4 (2026-11-04): the observer no longer compares the request's text with the typed prompt; it binds the first new-conversation user-text request after the guarded click, and `issue()` alone compares the stored first prompt exactly, so a click that stored other text ends 9 rather than 5 at the deadline (d-ah-20261015-133924). A disposable Node check bound a different-text request to its streamed id and forwarded its event. Acceptance passed again (104 passed, 3 skipped). The every-shape case was then sent once more on this code: check 4.0 s, issued `6aeb024a…`, landing confirmed above.

Implementation and receipts are committed on the lane only. TODO, decisions, contract files and main were not changed; no push, merge, rebase or landing was performed.

Reconciliation 3635d85f672fab2b0557867889cc9fcb5833bac5 t-ah-20261103-221822 DONE: Landed PR #3 for 221822-1 at 8f7f01c8eddf8bfec96a55cec52fba3b9a62770e

## Source text

chatgpt-app の send が会話 ID を受け取れず待ち続ける件。
  送信は ChatGPT に届いていて、回答も来ているのを私が目視で確認した。それでも send は check 段階で issued_id
  を得られず、締め切りまで待ち続けて click_unknown で終わる。
  読み取り専用の調査 worker の報告では、止まっているのは ask.py の conversation_id(ws)
  で、送った窓のサイドバーで選ばれている行の印が local-chatgpt: の仮 ID のまま、サーバーの ID
  に切り替わらない。サーバー側では送信から数秒で会話ができている(会話 ID の頭 8 桁の時刻で確認)。10/22 までは check が
  3.5〜15.5 秒だったが、10/26 からは 60 秒〜38 分になり、時間切れの回は一度も ID を読めていない。その間 conversation_id や
  await_issue のコードは変わっておらず、変わったのは管理窓を headless で動かすのをやめたこと(10/26,
  10/28)とアプリの版。10/28 には別の会話の行を拾って contradicted で終わった例もある。
  原因の切り分け(窓が隠れていることによる描画の停止か、アプリの版か)と、届いて回答も来ている送信を確実に受け取れるようにする
  Spec を作ってほしい。

chatgpt-issue-wait の続き。
  質問 1 は OK。管理窓から実際に送ってよい。
  質問 2 は、管理窓を画面に表示してもしなくてもどちらでもいい。やりたい方に従う。
  質問 3 は調査 worker の報告にある。10/26 以降に時間切れになった送信の invocation は
  3179bad7…(10/26)、2125dad2…(10/28)、a123495c…(10/29)、b709cb21…(10/29)、e6c67ab6…(11/03)。10/28 に別の会話を拾って
  contradicted で終わったのは 0d7e8ddb…。アプリの版は 10/26 以降の記録に 26.1021.31345 が出てきて、今入っているのは
  26.1027.61615。
  質問 4 は変えた後の送信だけでいい。

1並列数は最大4個.回数的には何回でも問題ない。ただ着地していることを明確に確認していることが条件。 2足りる

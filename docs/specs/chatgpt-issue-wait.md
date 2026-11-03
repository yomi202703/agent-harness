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

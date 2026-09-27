# exsource-jev implementation plan

**Goal**: exsource's search role becomes one disposable jev worker per source row,
each of which browses the real site through jev-browser, operates its buttons,
judges relevance itself, and leaves the body, image and video material it found on
disk outside the shelf repo — while `main` only ever summarises.

**Approach**: add a fifth bind, `jev`, to the source table and implement it as a new
driver (`scripts/jevworker.py`) that `dispatch.py` calls in exactly the place it
calls grok today. The driver never types: the query comes out of the wave's
`queries.json` and is baked into a per-row `query-url` template, so jev-browser only
clicks, scrolls, goes back and stops. Every judgement the driver makes — is this
relevant, what is the date, which sentence is the claim, are these two items the
same thing — is a typed `jev` call, never generated prose. `run.py`'s existing
parallel job pool and `canon.py` key/project dedup stay unchanged; a new run-level
stage (`scripts/merge.py`) adds the claim-level merge the artefact-level dedup cannot
do. This supersedes the founding decision `d-ah-20260906-001` in one respect only —
"driven by the main session calling the grok CLI directly" becomes "driven by the main
session calling jev-browser per source" — and leaves its other four parts (one skill,
the per-source table at the centre, the independent git shelf, no resident fleet)
exactly as they are.

**Input frame** (grill slot table, verbatim):

- **outcome**: exsourceの検索役をソースごとの並列jevワーカーにし、webサイトとsnsの閲覧・ボタン操作・関係があるかの判断をjevが担い、まとめる役はmainのみにする(例: 1ソース分をjevワーカー1本が閲覧・判断し、mainがその結果だけを受け取ってまとめる)。ただしxはjevワーカーが閲覧せず、ownerがrun前に手で見つけたurlを1ファイルで置き、runはそれを手掛かりとして飲む。そのurlが指す先の一次ソースはjevワーカーが閲覧・判断する。加えて、ownerがrun前に置いた優良ページ一覧のうち今の候補source軍24行が覆っていなかった件を、ownerが書いた url・サイト名・なぜ良いか をそのまま写して候補source軍への指摘として出す成果物を持つ(例: ownerがあるブログ記事を優良として置き、24行にそのサイトが無いとき、その1件が棚repoのそのrunのディレクトリに指摘として残る)。候補source軍を実際に書き換えるのはこの仕事の外
- **constraint**: jevは使い捨てなので、関係ありと判定した件の本文・画像・動画(動画はurlとページ上の文字起こし。文字起こしはページが既に描いているテキストを取るだけで再生はせず、開くためのボタンは状態を変えないものだけ。動画ファイル自体は落とさない。対象は他のソースのページに埋め込まれている動画だけで、動画専用のソース行は増やさない)を閲覧中に取得して残す。残した材料を読むのは統合判定のjevだけで、mainは読まない。置き場は棚repoの外の作業用ディレクトリ(例: community-x の1件について本文と画像をそこに残し、new.jsonのその件はそこへのパスだけを持つ)。jevのapi以外のapiは使わない: 鍵や契約の公式エンドポイント(github・x・検索api)、gh CLI、github MCP、fetch MCP、ページやメディアurlへの直GET・curlは全て不可。可なのはplaywrightMCP(jev-browser)経由のブラウザ操作と、repoのgit cloneだけ。
- **out_of_scope**: mainが本文・画像・動画を読むこと。動画を再生して内容を判断させること。ログインや投稿など状態を変えるボタン操作。jevワーカーがxを閲覧すること(xはownerが手で見てurlをrun前に置く役割に変わったので、ログイン状態で動くワーカーはこの仕事に存在しない)。codexとgrokを検索役に戻すこと(grillのregenエンジンとしてのcodex既定・grok可は別の面で、この仕事の外)。
- **done_criteria**: 1回のrunを最後まで回し、次の4つが確認できること: (1)互いにリンクも出典も無い2件が1件に統合されている (2)mainが本文を一度も読んでいない (3)jevのapi以外のapi呼び出しが0 ── ここまではrunのログだけで機械的に決まる。 (4)runを走らせる前にownerが自分で検索して選んだ優良ページの一覧を棚repoのそのrunのディレクトリに置く。1件ごとに url・サイト名・なぜ良いか・その件を拾うべきだった候補source軍の行名 の4項目をownerが書き、行名が書かれた件が勝敗の母数、行名に該当なしと書かれた件が候補source軍の覆っていない分。機械は覆う覆わないを推測せず、ownerが書いた行名をそのまま母数の線として使う。母数の全件に、runが同等のもので到達していること。「同等」は同じページ、または別urlでも同じ一次ソースに畳み込まれたもの。1件の取りこぼしで不合格。ownerの主観による「より優れている」の上乗せ判定は入れない。覆っていない分はownerが書いた url・サイト名・なぜ良いか の3項目をそのまま写して候補source軍への指摘として同じディレクトリに出す(mainはページを開かず文字を移すだけ)。ownerが手渡しでrunに入れた件(xの一覧)は、勝敗の母数にも入れず、覆っていない分の指摘にも出さない。渡したものに到達したのは当然なので数に入れない。測るのは欠けだけで、そのrunで何も拾わなかったソース行は誤りとしない。この照合は一覧が置かれたrunだけで動き、置かれていないrunは今までどおり終わる(例: 棚の既存run r-20260917-attack-guards と同じ問い・同じ期間指定でjev構成で回し、ownerが手で選んだ一覧と突き合わせる。既存runの採用行との3指標比較は行わない)

## Global Constraints

- G1. `jevのapi以外のapiは使わない`. Forbidden: keyed or contracted official endpoints
  (github, x, search APIs), the `gh` CLI, the github MCP, the fetch MCP, and any direct
  GET or `curl` on a page or media URL. Allowed: browser operation through jev-browser,
  and `git clone` of a repository.
- G2. Exactly three binaries may make a network call on exsource's behalf: `jev-browser`
  (the acquisition layer), `jev` — the command `jevctl` installs, and both spellings are
  allowed in the log — (the judgement layer), and `git` for a clone. Every invocation of
  any of them is appended to `<shelf>/runs/<run-id>/api-calls.jsonl`.
- G3. The worker environment carries no provider key other than the jev key. That key is
  read from **either** name, `TYPESAFE_API_KEY` or `JEV_API_KEY`, and exported by
  `worker_env()` under **both**. Measured on this machine 2026-09-23, with the packages
  installed: the client reads `TYPESAFE_API_KEY` only — `jev config` lists that name and
  never `JEV_API_KEY` — while the shell provides the key under `JEV_API_KEY`. The mapping
  is what bridges them. The failure it closes was measured the same day and is not
  hypothetical: bare `jev config` on this machine prints `provider auto → openrouter`,
  `TYPESAFE_API_KEY unset`, `openrouter key source env`. Out of the box, with a valid jev
  key present under the other name, every call would have gone to OpenRouter and nothing
  would have errored.
  `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`,
  `GOOGLE_GENERATIVE_AI_API_KEY`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`,
  `AI_GATEWAY_API_KEY`, `GH_TOKEN` and `GITHUB_TOKEN` are removed from it, and
  `JEV_PROVIDER=typesafe` is pinned. Records name credential env vars by name, never
  by value.
- G4. Typing is off on every jev-browser call (`--no-typing`). Measured 2026-09-23 from
  the installed copy, `@jkudish/jev-browser@0.4.1` README line 157: "Jev never generates
  text. … that string comes from a small model you choose. This is the only place a second
  model is involved, and it runs at most once or twice per task, about 48 tokens per call."
  That second model is an api under G1. The keyless fallback is rejected on the same
  file's measurement rather than on principle — line 181: "With no provider at all, typing
  falls back to a keyword heuristic built from the task text. … it is meaningfully worse:
  in testing its queries buried a target article eight results pages deep." Every query
  this plan issues is therefore baked into a per-row `query-url` in Phase 2 and jev only
  clicks.
- G5. Material root is `~/.local/state/exsource/material/<run-id>/<source>/`, outside the
  shelf repo. `~/Projects/exsource-shelf/.gitignore` line 15 is `!runs/**`; measured
  2026-09-22, `git check-ignore -v runs/r-20260922-exsource-jev/waves/01/dispatch/scratch/literature/`
  prints `.gitignore:15:!runs/**` and exits 0 — the negation rule matched, and the path is
  in fact tracked, as the run's own `git add runs/<run-id>` commit that day proves.
  Material must not go there.
- G6. `main` reads no material file — no body, no screenshot, no page video. `new.json`
  carries the material's path and never its content.
- G7. Shared-shelf rules stay: stage by pathspec only (`git add runs/<run-id>` and, in
  adopt, `index.md` plus each touched `rows/<id>.json`); never `git add -A`, `git add rows`,
  `git clean`, `git stash`, or `git checkout` of paths this session did not write. Select a
  run by its id, never by "the newest dir under runs/". Another session's run may be live.
- G8. Every record stores home paths in `~/...` form; the shelf's leak-check hook rejects
  absolute home paths.
- G9. English in SKILL.md, scripts, tests, templates and registry comments. Only
  `templates/explain.md`, `templates/qa.md` and `templates/study.md` keep Japanese headings.
- G10. Node.js 20 or newer is required by `@jkudish/jev-browser`. Measured on this machine
  2026-09-22: `node v22.23.2`, `npm 10.9.8`, Playwright chromium already cached under
  `~/Library/Caches/ms-playwright`. `jevctl@0.2.3` and `@jkudish/jev-browser@0.4.1` were
  installed 2026-09-23 and land on `PATH` as `~/.local/bin/jev` and
  `~/.local/bin/jev-browser`; the `jevctl` package installs its command as **`jev`**, and
  there is no `jevctl` executable.
- G11. Model limits. The model id was confirmed by one live call on 2026-09-23 —
  `jev classify` under `JEV_PROVIDER=typesafe` returned `"model": "jev-1.13.0"`,
  `"provider": "typesafe"`, and `usage` of 315 input / 34 output tokens for a
  one-sentence input, so the per-call state overhead is real and the 32k cap below is not
  generous. The rest is from the vendor's own models page (shelf row
  `r-20260922-exsource-jev-web-general-003`, `docs.typesafe.ai/models`, adopted 2026-09-22):
  jev-1.13.0 is aliased `jev-latest` / `jev-preview`; input $0.042/MTok, output free;
  250k tok/s and **1200 rpm**; **64k per request and 32k for state plus the longest
  question**. Every jev call this plan makes stays under the 32k state cap — the
  `--max-chars 16000` body cap in Phase 4 is the mechanism — and the worker pool stays
  under 1200 rpm. When that ceiling binds, Phase 1's local-weights alternative applies.
- G12. The same row states CJK is **not** handled equally well. The five `chinese-*` rows
  and any Japanese body therefore keep their existing `ceiling` and never `raise` on a jev
  judgement alone, and Phase 3 sends a CJK body to the fan-out call in windows of at most
  three sentences rather than as one numbered list of the whole body.
- G13. jev returns typed answers only. No string in any record this plan writes is
  generated by a model: a claim, a shipped-artefact name or a date is always a span that
  code sliced out of the page, with jev choosing which span. This is the shape the vendor's
  own citation-check cookbook ships (shelf row `r-20260922-exsource-jev-literature-003`,
  `docs.typesafe.ai/cookbooks/citation_check`, crawler date 2026-09-20): "exact quote
  locate in code, then Choice supports/contradicts/says_nothing with confidence gate 0.8".
  G16's wave 00 is the one place a generative model's output enters the run, and this is
  the line it may not cross. A string produced by `web-chatgpt` may become **a query** and
  may become **a URL to visit**. It may never become the value of `claim`, `why`,
  `master.shipped`, `published` or `updated` in any record. Those stay spans of a page a
  jev worker actually loaded. Mechanically: **wave 00 is never adopted** — no `run.py
  adopt --wave 00` is issued on either side of Phase 8, and Phase 7b's `no_foreign_api`
  sibling check `wave0_unadopted` fails the gate when any shelf row's `run`+`wave` pair
  names wave 00. `needs-chase: true` is *not* the enforcement: `cmd_adopt` (`run.py:2212`
  onward) filters on `grade in AB` and never reads `needs-chase` (verified 2026-09-24),
  so a grade-B wave-00 document would be adopted if adopt were called on that wave. Not
  calling it is the whole fence.
- G14. No jev-browser run may take a state-changing action. Three fences, in order of how
  much they are trusted.
  First, the package's own surface, measured 2026-09-23 from the installed
  `@jkudish/jev-browser@0.4.1`. README line 149 ends: "Actions: click, type, select a
  native dropdown, scroll, back, done." — six, and no submit among them. A re-read of the installed
  `dist` on 2026-09-24 found exactly three element-suffixed actions, all at
  `dist/navigate.js:342` — ``chosen === `click_${e.id}` || chosen === `type_${e.id}` ||
  chosen === `select_${e.id}` ``. With `--no-typing` (G4) removing `type`, what remains is
  click, select, scroll, back and done, and no keystroke path to a form.
  **`submit` is not an action, but it is reachable through `click`, and an earlier draft of
  this plan wrongly said the package contains no `submit` at all.** Measured 2026-09-24 in
  the installed 0.4.1: `dist/navigate.js:159` classifies an element as clickable when its
  `type` attribute is one of `["submit", "button", "checkbox", "radio"]`, and a clickable
  element is executed by the generic `await page.click(selectorFor(element), …)` at
  `dist/navigate.js:382`. So an `<input type="submit">` **is** offered to the model and
  **is** clickable, and `<button>` is clickable by tag name at line 157 whatever its
  `type`. The package fences nothing here, and `out_of_scope`'s
  「ログインや投稿など状態を変えるボタン操作」 does not rest on it. What it rests on is three
  things that are real, each checkable — and the third is the one that does most of the work:
    1. The G14 tail on **every** `jev-task` and `jev-task-doc` string —
       `Read only: do not log in, do not post, do not submit a form.` — which Phase 2's
       Validation asserts mechanically on every jev row (`tailless` must be empty), so no
       row can ship a task without it.
    2. `--no-typing` (G4) on every run, recorded in `api-calls.jsonl`'s `argv` and so
       auditable after the fact. Nothing can be entered into a field, so a form this plan
       could submit would carry only what the page already held — there is no path by
       which a credential or a post body reaches one.
    3. **No worker is authenticated** (G17). Every browser this plan starts is anonymous:
       there is no session to act under, so a Like, Repost, Follow, Bookmark, upvote or
       subscribe control either is not rendered at all or leads to a login wall, which is a
       page the worker records and leaves. A form it submits acts as nobody. This is the
       one fence that holds without depending on the model obeying an instruction, and it
       holds because the row that needed a session — `community-x` — is handed to the owner
       instead (G19).
  **These three are preventive and they come first on purpose.** The `executed_action`
  inspection described below is **detection, not prevention**: it reads a step record after
  the step ran, so a click it objects to has already happened and whatever that click
  changed is already changed. It is there to make such a click visible in the record and
  to fail the run that made one — never to stop it. Anything this plan actually prevents,
  it prevents by 1, 2 and 3 above, before the model is offered the element.
  **The residual is stated rather than hidden**: `<input type="submit">` and a `<button>`
  inside a form both stay clickable, because this plan patches nothing (G18) and a blanket
  rule against `<button>` would take away the「次へ」and「もっと見る」buttons the whole
  browsing design depends on. A form-membership test and a denylist over button labels were
  both considered and rejected — the first because pagination lives inside forms on some
  sites, the second because a label list goes stale silently. Dropping `"submit"` from
  `dist/navigate.js:159` in a forked build was the fourth option and the owner rejected it
  with the fork on 2026-09-25. The honest boundary is therefore 3 first, with 1 and 2
  narrowing it, and not a package that cannot submit.
  README line 187 — "Password and file inputs are never offered. … are out of scope **for
  v0.1**" — is scoped to v0.1 and this plan does not rest on it. What the installed build
  does was measured instead, 2026-09-24: v0.4.1 ships `dist/password.js`, a 335-line
  credential fill facility that reads a secret from stdin, from a one-shot mode-0600 file
  in a mode-0700 handoff directory, or from a `JEV_PASSWORD_*` environment variable, binds
  it to one exact origin and redacts it from model-facing output. It is **not wired into
  the shipped CLI**: no module imports it. The supporting grep is narrower than an earlier
  draft claimed — `grep -rn "password" dist/*.js` outside `password.js` does **not** return
  nothing. Re-measured 2026-09-24, it matches three lines, and all three argue the same way
  this paragraph does: `dist/lib.js:43-44`, the comment "Never offer to type into password
  or file inputs." and the guard that implements it, and `dist/navigate.js:161`, which
  excludes `password` from the `typeable` set. What is true is the import claim — and `dist/cli.js`'s argument loop has cases for
  `--format`, `--max-chars`, `--max-steps`, `--max-seconds`, `--no-typing`, `--screenshot`,
  `--no-screenshot`, `--record` and `--help` and **no** `--password-file`. The one
  occurrence of that flag name in all of `dist` is inside an error string at
  `dist/password.js:125`. So the facility is present, unreachable, and off. This plan keeps
  it off by three means anyway, because a later version may wire it up:
  `--password-file` is never passed, no `JEV_PASSWORD_*` name is ever set, and
  `worker_env()` drops every variable whose name begins with `JEV_PASSWORD_` (a prefix
  rule, not an exact name — `readSecretFromEnv` accepts any name with that prefix).
  Second, the task sentence: every row's `jev-task` and `jev-task-doc` ends with
  `Read only: do not log in, do not post, do not submit a form.`
  Third, the driver's own stop rule, which is the only one this plan relies on, because
  the two above are the package's promises and not ours. A run is stopped when a step's
  `executed_action` is a click whose element text matches
  `log ?in|sign ?in|submit|post|送信|ログイン`, case-insensitively, on the element label the
  trace records for that step (jev-browser selects elements from the DOM, so this is the
  visible label, not an accessibility-tree name). A click is the one action still able to
  change state — the README's own worked example (line 15) is a run that "Filled a contact
  form and stopped without submitting it" — so that is where the fence sits. The
  `executed_action` value is compared after stripping an element suffix
  (`re.split(r'_e\d+$', name)[0]`), since the trace spells actions on a specific element
  `type_e7` and `select_e3` rather than as a bare word.
- G15. When Phase 7 ends, no `active` or `partner` row in `sources.json` carries bind
  `web`, `x`, `shell` or `mixed`. Every document-adopting row is bind `jev` or bind
  `local` (`shelf`); anything that cannot be reached that way is a `stub` with a recorded
  skip-reason. **Bind `chatgpt` is the one exception, and it is the owner's decision
  (said, 2026-09-23: 「YES, chatgpt探索でクエリ生成の候補を取得後、それを元に他sourceで、だ
  な。」).** The `web-chatgpt` row stays `active` as wave 00's lead generator under G16.
  It was never named in the frame's `out_of_scope`, which names codex and grok; the
  earlier form of this constraint was the planner's generalisation, not the owner's word.
  The row adopts nothing: it is already `pointer-only: true` in the registry, and G13's
  boundary holds it there. The grok code paths stay in `dispatch.py` because the shelf's 1,349
  historical rows were produced by them (measured 2026-09-22: `ls rows/*.json | wc -l` is
  1398, of which 49 are this run's) and the tests cover them, but nothing dispatches to
  them.
- G16. The run has two dispatched waves plus the chase exsource already runs inside a
  wave, and the order is the point. Measured 2026-09-23: of the
  24 registry rows, **all 14 `active` rows are query-dependent** — each carries `<q>` or
  `<terms>` in `send-shape.template`, or states the same dependency in prose
  (`web-chatgpt`, `shelf`). The only query-independent rows are the four `partner` chase
  rows, which are already second-wave by construction, consuming pointer URLs. Nothing
  fed **vocabulary** back; only URLs flowed. That left every one of the 14 betting on
  queries `main` wrote before reading anything.
  - **Wave 00 — leads.** `web-chatgpt` (its own search layer, given the run's question
    loosely rather than as a crafted query) and `shelf` (local grep, no model call, no
    cost). Neither adopts a document. Both exist to yield two things: candidate query
    terms, and pointer URLs.
  - **Wave 01 — acquisition.** The jev workers, one per row, all parallel, over
    `query-url`. Each row runs `main`'s original queries **plus** queries built from
    wave 00's terms. Additive only: an enriched query is appended, never substituted, so
    a wrong term cannot reduce recall below what wave 01 would have had alone.
  - **Chase — inside wave 01, not a third wave.** The four `partner` rows are reached
    the way exsource already reaches them: `cmd_wave` `continue`s every `partner` before
    `to_dispatch` is built (`run.py:1283-1284`) and then chases them in the same call from
    `chase_prep` / `_run_chase_jobs` (`run.py:1467-1490`), both verified 2026-09-24. There
    is no wave 02 and no `wave: 2` row; a third `run.py wave` would have no `queries.json`
    and would dispatch nothing.
  The wave-01 injection point already exists: `run.py:1106-1116` writes wave 00's
  `queries.json`, and `run.py:1126-1127` makes `run.py queries` refuse a wave below 1 —
  wave 01 is exactly where an externally supplied query set belongs. **Wave 00 is the one
  place that needs a change to `run.py`**, and it is two lines. The first: `cmd_wave`
  hardcodes `wanted = {"shelf"}` for wave 0 (`run.py:1272-1273`, verified 2026-09-24),
  which would skip `web-chatgpt` as `wave-0-shelf-only`. Phase 7 replaces that line with
  `wanted = {r["id"] for r in sources if r.get("wave") == 0} or {"shelf"}`, which yields
  `{"shelf", "web-chatgpt"}` against the Phase 2 table; against any table whose rows carry
  no `wave` field — the legacy copy Phase 2 keeps as its revert path, and every table older
  than this plan — the comprehension is **empty** and the `or` arm restores today's
  `{"shelf"}`, so such a run behaves exactly as it does now, by construction rather than by
  a flag. The literal with `or` is the form Phase 7 installs and the form `test_wiring.py`
  asserts; the comprehension alone would leave that run's wave 0 dispatching nothing at all,
  `shelf` included.
  The second line suppresses chase on wave 0. `chase_prep` iterates `to_dispatch`
  (`run.py:1397`, verified 2026-09-24) and skips a row only when its `chase` is unset or
  its `effective_bind` is `local` — which is why today's shelf-only wave 0 never chases,
  the `shelf` row being `bind: local`. `web-chatgpt` is `bind: chatgpt`, `chase:
  web-chase`, `pointer-only: true` (measured in `reference/sources.json`, 2026-09-24), so
  putting it in wave 0's `to_dispatch` would fire up to twenty chase workers whose
  documents land in a `new.json` G13 never adopts. Phase 7 makes the first statement of
  that loop `if wave_n == 0: continue`. What the lift then reads is stated exactly, because
  `new.json` is **not** written before the chase: `cmd_wave` writes it at `run.py:1673`,
  after the chase merge at 1485-1556 (verified 2026-09-24). With the chase suppressed,
  wave 00's `new.json` therefore holds `web-chatgpt`'s pointer documents **unreplaced** —
  their titles, urls and `why` lines — and those, with `dispatch/web-chatgpt.json`, are
  what `jevterms.py` lifts terms from. A chased wave 00 would not lift *nothing* — the
  merge at `run.py:1549-1556` replaces each pointer with the chase document, so the
  terminal page's own title, url and `why` would go into the same cut and yield **different
  terms**. The reason to suppress it anyway is price against purpose: wave 00 is a lead
  wave whose documents G13 never adopts, and buying a second set of terms with up to twenty
  chase workers is a whole wave's worker budget spent on material only `jevterms.py` will
  ever open. Pointer titles and urls are what a lead wave needs; the terminal pages are
  reached in wave 01 by the sources that own them, where their documents can be adopted.
  So the lift is not identical to a chased wave 00 — it is the cheaper of two real lifts,
  and the one whose cost matches what wave 00 is for.
  **Wave 00 is a lead source, not a source substitute.** It carries no date window. The
  registry already records this on the `web-chatgpt` row's `date` field: `operator` null,
  `result-field` null, note "ChatGPT's search exposes no date field; … The window is
  applied after the fact." A row whose value is recency therefore cannot be replaced by
  wave 00, and no later reader should try (owner, 2026-09-23:
  「chatgptでは十分返らないですよ.時間軸での絞り込みができないからです.」).
  **When it does not work**: `ask.py status --port <p>` reporting `alive false`, or a
  wave 00 that returns no terms, drops wave 01 to `main`'s queries alone. That is the
  plan without G16 and it is a degradation, not a failure; the run continues and the
  comparison in Phase 8 records which mode it ran in.
- G17. **No worker authenticates, and no worker arrives authenticated.** Every browser
  this plan starts is anonymous. The frame bars 「jevワーカーがxを閲覧すること」, and with
  that the one row that needed a session is gone, so nothing in this plan holds, refreshes
  or detects a credential. Concretely: no `--password-file`, no `JEV_PASSWORD_*` name (G14
  strips the whole prefix), no Playwright storage state file, and no login url anywhere in
  the plan. The owner's credentials never enter any process this plan starts, and there is
  no state file for a later reader to find, copy or leak.
  **x is supplied, not browsed.** After `run.py new` has created the run directory and
  before the first wave, the owner searches x by hand and writes the urls they found to
  `<shelf>/runs/<run-id>/x-leads.json`. **Phase 7 states the single point at which it
  enters**: `chase_prep` appends each line to `community-x-chase`'s pointer file on wave 1,
  and from there it is an ordinary pointer Phase 4 step 7 already knows how to judge. Those urls are leads, not documents: no worker opens an x page, and the
  primary artefacts the urls point at — a repository, a paper, a release — are reached by
  the rows that own them, which is what the frame already calls the thing that matters.
  This is the owner's ruling of 2026-09-25 (「xに関しては人間がやる、というのも１つの手段では、
  ある..」 followed by `e1`).
  **What this closes.** `out_of_scope`'s 「ログインや投稿など状態を変えるボタン操作」 is now
  satisfied by structure and not by a fence: with no authenticated worker anywhere, a Like,
  Repost, Follow or Bookmark control either is not rendered or leads to a login wall, and a
  login wall is a page the worker records and leaves. The action-surface entry above
  therefore needs no allowlist and no denylist over `<button>`, and `<button>` stays
  clickable by tag name so pagination and load-more keep working on every other row.
  **When it does not work**: no `x-leads.json` is present for a run → the run proceeds with
  no x leads, exactly as it proceeds today with `community-x` dispatched and empty. Visible
  condition: the path does not exist when Phase 4 starts. This is a degradation, not a
  failure, and Phase 8's check excludes handed-over items from its denominator either way.
- G18. **jev-browser is installed from npm, stock and pinned, and this plan patches
  nothing.** The package is used exactly as published: `npm i -g @jkudish/jev-browser@0.4.1`.
  There is no clone, no local branch, no build, and no `PATH` that has to be proved to point
  at one copy rather than another.
  The measurement that used to justify a clone still stands and is now a *reason* rather
  than a problem: 0.4.1 cannot reuse a session, measured 2026-09-23 at
  `dist/navigate.js:260-263` — `chromium.launch({headless})` then `browser.newContext({
  viewport, ...recordVideo })`, no `storageState`, no `userDataDir`, no persistent context,
  and `NavigateOptions` (`dist/navigate.d.ts`) has no passthrough; a grep of `dist` for
  `storageState|userDataDir|launchPersistentContext|connectOverCDP` returns nothing.
  **Every run is a fresh anonymous browser**, which is precisely what G17 now requires.
  Two patches were planned and both are gone. `--storage-state` went with the session
  (G17): nothing replays a state file any more. Dropping `"submit"` from the `typeAttr`
  clickable list at `dist/navigate.js:159` was put to the owner on 2026-09-25 as the only
  remaining reason to keep a fork, and the owner chose to drop the fork. What that gives up
  is one preventive measure — an `<input type="submit">` is still offered to the model as a
  clickable element — and what makes the trade acceptable is stated where the action surface
  is: with no authenticated worker anywhere, a submitted form acts as nobody, and `--no-typing`
  means it can carry only values the page already held.
  **When it does not work**: the npm install exits non-zero with `EACCES` on the global
  prefix → install into the skill (`npm i --prefix ~/.claude/skills/exsource/.node
  @jkudish/jev-browser@0.4.1`) and put that `bin` first on the worker `PATH`; the version
  assertion in Phase 1 is unchanged and is what proves either install is the pinned one.
  Visible condition: `npm i -g` exits non-zero and its stderr names `EACCES`.
- G19. The two SNS rows are separated, because measurement showed they fail differently.
  Both lost their recorded date operator to G1 independently of any access question:
  `community-x`'s is `x_semantic_search(..., from_date={since}, to_date={today})` — the
  grok x_* tools, an X API — and `community-reddit`'s is `&after={since}` on
  `arctic-shift.photon-reddit.com`, a third-party API. Neither survives
  「jevのapi以外のapiは使わない」. Neither row is dispatched in this plan, and the two
  reasons are different: one is handed to the owner, the other is blocked at the network.
  - **`community-x` becomes a `stub`**, `skip-reason: owner-supplies-x-leads`. The owner
    browses x by hand and places the urls in `<shelf>/runs/<run-id>/x-leads.json` (G17), so
    no worker opens an x page and no session exists to replay. Two measurements this
    retires, and neither is asserted anywhere in this plan any more: that
    `since:`/`until:` still filter inside an authenticated session, and that a storage
    state replayed into a fresh context is accepted rather than challenged as a new device.
    What stays measured is why the row cannot simply be browsed anonymously instead:
    logged out, `x.com/search` redirects to `/i/jf/onboarding/web?...&mode=login` and
    returns the login chooser, 611 chars, no posts (2026-09-23).
    `community-x-chase` **stays `partner`**, and it never opens x either — the registry's
    route for it is "Consumes destination URLs from community-x needs-chase pointers; do
    not search X again" — so the artefact an x lead points at is fetched by the partner and
    graded by its terminal class, exactly as a chase always has.
  - **`community-reddit` becomes a `stub`**, `skip-reason:
    network-blocked-and-no-date-operator`. Measured 2026-09-23: `old.reddit.com/search`
    returns "You've been blocked by network security." **before** any login state is
    consulted, and `www.reddit.com` destroys the execution context on navigation. A
    session would not obviously fix a network-level block, and even if it did, the
    registry's own note records that Reddit's remaining controls are
    `t=hour|day|week|month|year|all` — too coarse for a `{since}` window, with the precise
    route (arctic-shift) forbidden. Reddit content is reached only as it arrives: through
    wave 00's leads and through `community-reddit-chase` following outbound links to the
    primary artefact, which the frame already calls the thing that matters.
    Reopening Reddit is its own question and is not folded into the X decision.
- G20. **Every worker runs headless.** No row asks for a visible window: the one row that
  would have — `community-x`, to replay a captured session — is a `stub` under G19, and
  nothing else needs a watched browser. The guard against a headed run by accident stays,
  because it is the environment and not this plan that could cause one:
  `dist/navigate.js:260` reads
  `chromium.launch({ headless: process.env.JEV_BROWSER_HEADED !== "1" })` (measured
  2026-09-24), so one variable is the whole switch, and `JEV_BROWSER_HEADED` is in
  `STRIP_KEYS` — a value left in the owner's shell cannot turn every worker headed.
  `worker_env()` never sets it.

## Rejected alternatives

**A local jev on Apple silicon for the browsing side.** Three shelf artefacts were checked
as a local stand-in for Phase 4's browsing call, which is the one call in this plan that
sends a screenshot, and all three fail on the same point. Both MLX builds of
`hf:openjev/openjev` are "text only … No screenshot input in this build" (README.md's
Formats table) and `shim_mlx.py` asserts it ("MLX stand-in: text-only prompts with
logprob_token_ids"). Row `-hf-004`'s `hf:SargeDev/jev-gate-student-b` is a "Qwen2.5-0.5B
LoRA reading yes/no logits as P(relevant) for memory gating". Row `-hf-005`'s
`hf:apus-ailab/APUS-OpenJev-v1` publishes a contract that "validates
id/group_id/state/instructions/primitive/criteria", with no image field among them. (Each
quoted from that row's own `claim`, read 2026-09-24.) An option that cannot take the input
the call sends is not a fallback, and naming one as though it were is the half-alternative
this plan's own rule rejects. The vLLM build does take an image — which is why Phase 1's
local route carries `--limit-mm-per-prompt '{"image":1}'` — but it needs the H100 SERVE.md
measured on, so on the owner's Mac the local route serves the merge side only and a
browsing-side ceiling is answered by `EXSOURCE_PARALLEL=1` instead.

- **jev as the A/B/C grading layer, grok keeping the search.** Killed by the owner's own
  correction: `exsourceを, jevのみを検索役としてほぼ使い、（実際にwebサイトやsnsを閲覧,判断する役)まとめる役はmainのみにする` (said #2).
- **A typing provider (OpenAI / OpenRouter / Anthropic / Google) so jev-browser can fill
  search boxes.** Killed by `jevのapi以外のapiは使わない` (said #11); the package README
  names the typing model as a second model with its own key.
- **The keyless typing fallback.** Killed on measurement, not on principle: the README says
  that with no provider "typing falls back to a keyword heuristic built from the task text
  ... it is meaningfully worse: in testing its queries buried a target article eight results
  pages deep."
- **OpenRouter, Cloudflare Workers AI or the Vercel AI Gateway as the jev provider.**
  Same sentence: they are third-party contracted endpoints, and `JEV_PROVIDER=auto`
  silently falls through to them when no jev key resolves.
- **`gh` CLI / github MCP for `code-github`.** Killed by `gh CLI、github MCP ... は全て不可`.
- **Arctic Shift for login-free Reddit bodies** — the route `d-ah-20260916-007` measured and
  adopted. It is an API. Killed by the same sentence.
- **`web-chatgpt` as an ordinary search row.** Killed by `jevのみを検索役として`: as a
  row that finds and adopts documents it is a second model doing the searching. This
  reverses that half of `d-ah-20260915-010`; the video rows the same decision made stubs
  stay stubs, for the reasons it measured. What survives is narrower and is **not** this
  corpse: under the owner's 2026-09-23 said the row stays `active` as wave 00's **lead
  generator**, adopting nothing and producing only query terms and pointer URLs (G15, G16).
  Adopting from it is the dead route; reading leads off it is the live one.
- **URL-based deduplication alone.** Killed by `urlというよりも内容ベースかもなぁ ...
  ソース言及なしだったり変な表現しているけど実際は同じことを言っているみたいなケースも
  あるからそういうのは統合できるような判断を可能にしたい` (said #5).
- **Keeping the fetched material inside the shelf repo, under
  `runs/<run-id>/waves/NN/dispatch/scratch/<source>/`.** Killed by the owner's
  `置き場は棚repoの外` and by G5's measurement: that path is git-tracked, so screenshots and
  page videos would enter the shelf's history (`.git` 28M against `runs/` 407M today).
- **Downloading the video file itself.** Killed by `動画を再生して内容を判断させること`
  being out of scope, and by jev-browser's `--record` recording the *page*, not the
  site's media file. Video is kept as url plus the page's own transcript text where the
  page offers one behind a control that changes no state.
- **The screenshot as the video's サムネ.** The constraint's first form said 動画はurlとサムネ
  and this plan satisfied it by declaring the final-page `--screenshot` to be the thumbnail.
  Killed by the owner on 2026-09-25 (「サムネは必要ないだろうな」, and 「youtubeは正直文字起こし
  で十分だと思う」): the word named no artefact the plan did not already produce for every
  candidate, and the thing the merge jev actually needs from a video is text. A clipped
  `<video>` box was considered and rejected with it — jev-browser 0.4.1 has no
  element-scoped screenshot flag (`dist/cli.js`'s argument loop, measured 2026-09-24), so it
  would have cost a patch to produce a picture that is usually a play button.
- **Reopening `video-youtube` with a browser route.** Considered once the transcript became
  the material, and rejected: the retirement ruling `d-ah-20260915-010` rests on redundancy,
  not on readability — "every project a video pointed at was already found by literature,
  web-general or code-github" — and a transcript does not change that. Its recorded route
  is dead here in any case (YouTube Data API v3 with `$YOUTUBE_API_KEY`, or `yt-dlp`, both
  G1-forbidden). Videos reach a run only as they are embedded in the pages other rows open.
- **A persistent logged-in browser profile for X and Reddit.** Killed by
  `ログインや投稿など状態を変えるボタン操作` being out of scope.
- **`old.reddit.com` as the Reddit surface.** Killed on measurement: `d-ah-20260916-007`
  probed it on 2026-09-16 and recorded "old.reddit.com 302 to `/login/?reason=lor2`".
- **Deleting `canon.py` / `project_key` / the fingerprint dedup and letting jev do all of
  it.** Refused on cost: artefact-level dedup is exact, free and already written
  (`canon.py`, `run.py:408 fingerprint_urls`, `run.py:437 url_dup_of_known`). jev is
  added *after* it, on what it cannot decide.
- **`superagents-lab/jev-search` wholesale** — the closest shipped prior art, and it does
  exactly this job: `src/lib/typesafe.ts inferIntent` asks Choice for window/query/entity
  and a Noul per source, `rerank()` sends one Noul per result in batches of 40,
  `src/lib/merge.ts` folds the same URL (shelf rows
  `r-20260922-exsource-jev-code-github-001`, `published 2026-09-17` / `updated 2026-09-20`,
  and `-literature-009`, undated). Killed by its acquisition layer: it runs "concurrent
  Search1API engines". A search API is exactly what `jevのapi以外のapiは使わない` forbids.
  Its *judgement* shapes are adopted below; its search layer is replaced by the browser.
- **`browser-use/jev-ultrafast`, `Ying-Kai-Liao/jev-browser` or `tontoko/jev-browser` as
  the acquisition layer.** All three are real, shipped Playwright+jev acquisition layers
  with CLI and MCP surfaces of their own (`-code-github-010`/`-literature-005`,
  `-code-github-011`/`-literature-006`, `-code-github-012`/`-literature-007`), and
  `jev-ultrafast` is the best-measured: 7073 ms Zürich→London on Google Flights, an indexed
  DOM element table, one request for operation+target. They are rejected on one missing
  capability, not on shape: the owner requires the worker to **keep the image and the
  video** it saw (`本文取得や画像、動画取得までやらせる`, said #7), and only
  `@jkudish/jev-browser` ships `--screenshot <path>` and `--record <path>` on its one-shot
  CLI. `jev-ultrafast` independently confirms G4 — it too uses "a small LLM only for
  TYPE_TEXT".
- **A separate grok chase phase after the jev workers.** Killed by G15 and by the shape of
  the work: the jev worker already opens each candidate page, so following a pointer is one
  more `jev-task-doc` run inside the same worker, not a second dispatch to another runtime.
  Phase 2 turns the partner rows into `jev` rows; the chase machinery in `run.py` stays and
  simply routes to a `jev` partner.
- **Proving the run by comparing it to an existing exsource run.** What it was: nine
  metrics over **two** runs made inside Phase 8 — a same-week baseline dispatched against
  `reference/sources.legacy.json` and the jev candidate — with three of the nine gated
  against the 67 adopted rows of `r-20260917-attack-guards`, the run done_criteria named.
  Killed by the owner on 2026-09-24: 「変えよう.私が実際にざっと検索してみる。同様のソースを
  使って。それでわたしが主観で見つけた優れていると思うソースと同じ orより優れているものを
  検知したらこのskillの勝ち」. It was already broken on measurement, which is worth keeping
  because the same shape can be re-invented: the historical run's 67 rows are **still in the
  shelf**, so a candidate run that re-finds one of its documents hits `seen-in-shelf`,
  appends a section to that existing row and creates **no** row of its own
  (`run.py:2244-2264`), while `gate.rows_for_run` counts only rows carrying
  `row["run"] == <this run>` (`gate.py:115-126`). The candidate was therefore counted on
  novelty and the historical column on totality — penalised precisely for agreeing with the
  shelf. The replacement compares against nothing in the shelf, so the asymmetry cannot bite.
- **The same-week baseline run.** It existed only as the other column of that comparison:
  the route's own contribution, isolated from a week's drift in the web. With no column to
  sit beside, a second full two-wave sweep buys one number nobody reads, at a full run's
  cost. `reference/sources.legacy.json` survives it as Phase 2's revert path.
- **Deciding by machine whether the source table covers a url.** The replacement criterion
  needs a denominator — which of the owner's picks the table was expected to reach — and the
  obvious implementation is to test each pick's domain against the rows' `route` strings.
  Killed on measurement, 2026-09-25: of the 24 rows, **11** name a domain in `route` and
  **13** do not, and the 13 include `web-general` (open-web search) and `web-chatgpt` (its
  own search layer). Read one way every url is covered and the 指摘 file is empty forever;
  read the other way almost nothing is, and the denominator collapses to arXiv and GitHub.
  The owner draws the line instead, in a fourth field per pick, and the machine counts
  (owner, 2026-09-25: `c`).
- **The owner's subjective 「より優れている」 as a fifth criterion.** The frame-change
  utterance included 「同じ orより優れているもの」, and the option of scoring the run on
  whether it found something the owner judged *better* than their own picks was put to the
  owner on 2026-09-24 with a recommendation to include it. The owner chose not to
  (`b`), which is why all four criteria are decidable from files without the owner
  grading anything a second time.
- **x browsed by a jev worker under a replayed session.** What it was: `community-x` as an
  `active` `jev` row, a Playwright storage state file the owner produced by hand,
  `--storage-state` threaded through a forked jev-browser, a headed Chromium for that row
  because the public evidence on replaying a captured X session headless is negative, and
  two unverified facts measured before any other X work. Killed by the owner on 2026-09-25
  (「xに関しては人間がやる、というのも１つの手段では、ある..」, then `e1`). What it bought:
  `out_of_scope`'s 「ログインや投稿など状態を変えるボタン操作」 stops resting on a model
  obeying an instruction, because with no authenticated worker anywhere there is no session a
  Like or a Follow could act under. What it cost: the row's leads are now the owner's to
  assemble by hand before each proving run, and `outcome`'s 「snsの閲覧」 is not demonstrated
  by this work.
- **Dropping x entirely instead of handing it to the owner.** Considered beside `e1` as
  `e2`: no `x-leads.json`, no x in the table, and no contamination question to answer in
  done_criteria. Rejected by the owner in the same breath — an x post is often the only place
  a release is announced, and a lead costs the owner one paste.
- **A forked jev-browser build.** What it was: `git clone` of `github.com/jkudish/jev-browser`
  at `v0.4.1` into `~/.local/src/jev-browser`, a local branch with four edits, `npm ci && npm
  run build && npm i -g .`, and a `PATH` assertion proving the patched copy was the one in
  use. Two of the four edits were `--storage-state` and went with the session above. The
  remaining one dropped `"submit"` from the `typeAttr` clickable list at
  `dist/navigate.js:159`. Put to the owner on 2026-09-25 as the only surviving reason to
  maintain a fork, and rejected (`a`): with no authenticated worker a submitted form acts as
  nobody, and `--no-typing` means it can carry only values the page already held, so the one
  preventive the fork bought is worth less than a global npm install that has to be kept
  pointing at the right copy forever.

### Phase 1: the jev runtime and its fence

**Targets**:
- create `~/.claude/skills/exsource/scripts/jevenv.py`
- create `~/.claude/skills/exsource/scripts/tests/test_jevenv.py`
- modify `~/.claude/skills/exsource/SKILL.md` (Invariants: the jev bind's env rules)
- modify the global npm prefix `~/.local/lib/node_modules` — two pinned packages,
  `jevctl@0.2.3` and `@jkudish/jev-browser@0.4.1`, both installed stock (verified 2026-09-24:
  `npm root -g` is `~/.local/lib/node_modules` here, and 0.4.1 is installed there now). The one
  target outside a repository, acceptable because nothing about it is local: the two version
  strings in this phase reproduce it exactly, and G18 patches nothing.
- run `_dev/plan/exsource-jev/checks/phase1.sh`, and `checks/install.sh` in that directory after
  the install; on the local-jev alternative below read `_dev/plan/exsource-jev/local-jev.md`.
  All three are plan-side files, already written: they assert and never edit, so none is created.

**Interfaces**:
- Consumes: nothing from an earlier phase.
- Produces:
  - `jevenv.STRIP_KEYS: frozenset[str]` = `{"OPENAI_API_KEY", "OPENROUTER_API_KEY",
    "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_GENERATIVE_AI_API_KEY",
    "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "AI_GATEWAY_API_KEY",
    "GH_TOKEN", "GITHUB_TOKEN", "JEV_BROWSER_TYPE_MODEL", "JEV_BROWSER_TYPE_PROVIDER",
    "JEV_BROWSER_TYPE_BASE_URL", "JEV_BROWSER_TYPE_API_KEY", "JEV_BROWSER_HEADED"}`. The
    typing model's own provider triple and key are in there (README lines 170-172 and 200,
    measured 2026-09-23); `--no-typing` should make them inert, but a name that can point a
    second model at a second endpoint does not stay in a G1 environment on the strength of
    a flag. `JEV_BROWSER_HEADED` is in there because `dist/navigate.js:260` treats the value
    `"1"` as headed, so a variable left set in the owner's shell would open a window for
    every worker of every row. Stripping it here means **no worker can ever run headed**:
    no row asks for one, and `worker_env` has no argument that would set it (G20).
  - `jevenv.STRIP_PREFIXES: tuple[str, ...]` = `("JEV_PASSWORD_",)`. `worker_env()`
    removes every name beginning with one of these as well as every name in `STRIP_KEYS`.
    The prefix form is required because `dist/password.js:readSecretFromEnv` accepts **any**
    `JEV_PASSWORD_*` name — an exact-name list cannot close it (measured 2026-09-23).
  - `jevenv.PIN_ENV: dict[str, str]` = `{"JEV_PROVIDER": "typesafe",
    "JEV_BROWSER_MODEL": "jev-latest", "JEV_BROWSER_SKIP_BROWSER_DOWNLOAD": "1"}`.
  - `jevenv.ALLOWED_BINARIES: frozenset[str]` = `{"jev-browser", "jev", "git"}` — three, not
    four: `jevctl` is a package name, not an executable, so a fourth entry spelled that way
    could never match a logged `binary`.
  - `jevenv.MATERIAL_ROOT: Path` =
    `Path(os.environ.get("EXSOURCE_MATERIAL_ROOT") or Path.home()/".local"/"state"/"exsource"/"material")`.
    Unset, it is the G5 path exactly. The override exists so a test can point the material
    root at a throwaway copy: Phase 7b's planted negative for `sources_fetchable` breaks a
    `.visit.json` and must not break the real one.
  - `jevenv.material_dir(run_id: str, source_id: str) -> Path` —
    `MATERIAL_ROOT / run_id / source_id`, created with `parents=True, exist_ok=True`.
  - `jevenv.worker_env(base_url: str | None = None) -> dict[str, str]`
    — `os.environ` copied, every name in `STRIP_KEYS` removed, every pair in `PIN_ENV`
    set, then `TYPESAFE_BASE_URL` set to `base_url` when that argument is not `None`.
    There is **no** `headed` argument: no row asks for a window (G20), so the function has
    no way to produce one and the strip is the whole of it.
    `base_url` exists for one case and is `None` everywhere else: it is how the
    Apple-silicon local route below points the merge calls at its shim while the browsing
    workers keep the hosted endpoint.
  - `jevenv.log_call(run_dir: Path, binary: str, argv: list[str], seconds: float,
    exit_code: int) -> None` — appends one JSON object per line to
    `<run_dir>/api-calls.jsonl`: `{"ts": <iso8601>, "binary": <basename of argv[0]>,
    "argv": <argv, tildified>, "seconds": <float>, "exit": <int>}`. Under an exclusive
    `fcntl.flock`, because the worker pool is concurrent. Five keys and no sixth: there is
    no `headed` field, because the variable is stripped from every worker environment and no
    code path sets it, so "did any run go headed" is answered by this phase's fence and not
    by reading a log.
  - `jevenv.merge_base_url() -> str | None` — `os.environ.get("EXSOURCE_JEV_MERGE_BASE_URL")
    or `None` when it is unset or empty. It is read in the **calling** process, and the
    only caller is Phase 6's stage 3. `worker_env` copies the variable into a child like
    any other, where nothing reads it; what reaches a worker as an endpoint is
    `TYPESAFE_BASE_URL` and nothing else.
  - `jevenv.JEV_BROWSER_VERSION: str` = `"0.4.1"`, and
    `jevenv.jev_browser_is_pinned() -> bool` — resolves `jev-browser` with `shutil.which`,
    follows the symlink with `Path(...).resolve()`, walks parents until a `package.json` whose
    `name` is `@jkudish/jev-browser` is found, and returns whether its `version` equals
    `JEV_BROWSER_VERSION`. It reads a file and starts no process, so it answers the same
    whether the install landed in the global prefix or G18's `EACCES` fallback. `preflight()`
    calls it and adds the blocking reason
    `jev-browser on PATH is not @jkudish/jev-browser@0.4.1 (G18: npm i -g @jkudish/jev-browser@0.4.1)`
    when it is false, including when no such `package.json` is found above the resolved binary
    — the shape a hand-rolled shim on `PATH` would take.
  - `jevenv.KEY_NAMES: tuple[str, ...]` = `("TYPESAFE_API_KEY", "JEV_API_KEY")`.
    `worker_env()` reads the first of these set in the calling shell and exports the value
    under **every** name in the tuple, so the client finds it whichever it looks for. Both set
    and differing is a blocking `preflight()` reason rather than a guess.
  - `jevenv.preflight() -> list[str]` — the empty list when `jev-browser` and `jev` are both
    on `PATH` **and** one of `KEY_NAMES` is set **in the environment**; otherwise one line per
    blocking reason. A key `jev config` reports from the keychain or a 0600 file is **not**
    enough and gets its own blocking reason,
    `TYPESAFE_API_KEY resolves from <source> but not from the environment; jev-browser
    reads only the environment (provider.js:18) — export it in the shell that runs this
    run`. Measured 2026-09-24: `jev auth status` prints one row per provider with its source
    (`env`, `keychain`, `file`, `none`) and a masked key, which is how the source is read
    without handling the value; on this machine that row reads `typesafe env`. The distinction
    is not cosmetic: the `jev` CLI resolves the keychain itself, so a keychain-only machine
    passes every `jev` call here and fails every jev-browser one — the worst shape a preflight
    can let through. `preflight()`'s first run prints which name and source the key came from.
- Install, once, pinned: `npm i -g jevctl@0.2.3 @jkudish/jev-browser@0.4.1`. Those are the two
  **package** names; the executables they put on PATH are **`jev`** and **`jev-browser`** —
  `jevctl`'s `package.json` declares `"bin": {"jev": "dist/cli.js"}`, so no `jevctl` executable
  exists and nothing may look for one. Both come from npm, stock, at those versions and nowhere
  else; nothing is cloned, built or linked. Then `bash _dev/plan/exsource-jev/checks/install.sh`,
  whose last line is `INSTALL-OK`: it reads each package's own `package.json` for its version,
  0.4.1's argument loop having no `--version` (measured 2026-09-24; `install.sh`'s header lists
  the nine cases it does have), checks both binaries are on `PATH`, and calls
  `jevenv.jev_browser_is_pinned()`.

**Acceptance**: `jevenv.preflight()` returns `[]` on this machine, and `worker_env()`
contains `JEV_PROVIDER=typesafe` and none of `STRIP_KEYS` even when those keys are set in the
calling shell — `JEV_BROWSER_HEADED` included, there being no argument that could put it
back (G20). `worker_env`'s `base_url` sets `TYPESAFE_BASE_URL` when given and leaves the
calling shell's value untouched when `None`; `merge_base_url()` reads
`EXSOURCE_JEV_MERGE_BASE_URL` or returns `None`.

**Validation**: `bash _dev/plan/exsource-jev/checks/phase1.sh` — its last line is
`PHASE1-PASS` and its exit status is 0. Any other outcome, including a `FENCE-FAIL` line,
fails the phase. That script is the Target listed above: it carries every assertion and the
reason each one is shaped the way it is, so this phase carries the command and not the
body.

**Escalation**: the jev key is the owner's to create (console.typesafe.ai/settings/keys)
and to put where the run can see it. `jev auth`'s keychain or 0600 file is enough for the
`jev` CLI and **not** for jev-browser, which reads `TYPESAFE_API_KEY` from the environment
and throws without it (`provider.js:18`); so what this phase asks the owner for is that key
exported in the shell that runs the run, and `worker_env()` copies it to every `KEY_NAMES`
name from there. That is the one call to a human here: the executor never writes a key into
a file, a record or the chat, and never reads one out of the keychain to print.

**When it does not work**:
- `npm i -g` exits non-zero with `EACCES` → install into the skill instead and have
  `jevenv.worker_env()` prepend `~/.claude/skills/exsource/vendor/node_modules/.bin` to
  `PATH`. One command, the same two pinned packages:
  `npm i --prefix ~/.claude/skills/exsource/vendor jevctl@0.2.3 @jkudish/jev-browser@0.4.1`.
  The version loop above then reads `~/.claude/skills/exsource/vendor/node_modules` in place
  of `$(npm root -g)`, and `jevenv.jev_browser_is_pinned()` needs no change at all, because
  it resolves whatever `jev-browser` `PATH` actually finds. EACCES changes where the two
  binaries land, never which build they are. Visible condition: `npm i -g` exits non-zero
  and its stderr names `EACCES`.
- `ls ~/Library/Caches/ms-playwright | grep -c chromium` prints `0` → drop
  `JEV_BROWSER_SKIP_BROWSER_DOWNLOAD` from `PIN_ENV` for the install only, then restore it.
  Visible condition: that count is `0` before the install and non-zero after.
- No `KEY_NAMES` name is set in the environment and the owner is not present →
  `preflight()` returns its reason, every jev dispatch writes `hole: no TYPESAFE key` and
  the run stops. A hole stays a hole; do not fall back to a **hosted** provider (G3).
  This covers the keychain-only machine too: `jev auth status` showing `typesafe keychain`
  is preflight's blocking reason and not an accepted source, and the executor does **not**
  work around it by reading the key out of the keychain itself — moving a stored secret
  into a process environment is the owner's call, and the remedy the reason prints is
  addressed to them.
- The owner does not want a hosted key at all, or the account's rate ceiling (1200 rpm,
  G11) is reached, or `jev` returns HTTP 429 → run jev **locally**, which is not an api
  under G1. The shelf holds the artefact: `hf:openjev/openjev` (shelf row
  `r-20260922-exsource-jev-hf-001`, grade A, lastModified 2026-09-21) ships bf16 weights
  plus `helper/shim.py` and `serve/SERVE.md` implementing a TypeSafe-shaped
  `POST /v1/systemone`, and its card measures **84.0% on 10k text questions against hosted
  jev's 85.4%**. The procedure — the `git lfs install` clone, both arms, the bounded waits,
  the `unset SHIM_TOKEN`, the keyless placeholder and the endpoint export — is
  `_dev/plan/exsource-jev/local-jev.md`, written out there in full so no executor has to
  design it. What this phase decides, and that file does not:
  - **Which arm.** Visible condition: `uname -m`. `x86_64` on the H100 SERVE.md measured
    takes the vLLM arm, which serves both sides. `arm64` takes the MLX arm, which is
    text-only (`shim_mlx.py`: "MLX stand-in: text-only prompts with logprob_token_ids")
    and therefore serves the **merge** side only: it exports
    `EXSOURCE_JEV_MERGE_BASE_URL` and leaves `TYPESAFE_BASE_URL` alone, because Phase 4's
    browsing call sends a screenshot and one exported base url would send both sides to
    the same endpoint.
  - **Which of the three triggers each arm answers.** The MLX arm answers the two rate
    ones and **not** the keyless one: browsing stays hosted on that arm, and hosted
    browsing needs the hosted key, so a Mac whose owner has no key cannot finish a run
    however cleanly the shim starts.
  - **What proves it up.** Two checks, both already defined here: `python3 -c "import
    jevenv; print(jevenv.preflight())"` prints `[]`, and `jev config` reports the local
    base url as the active endpoint — except on the MLX arm, which never points
    `TYPESAFE_BASE_URL` at the shim, so there `jev config` is evidence of nothing and
    `shim_mlx.py --selfcheck` stands in its place.
  - **When the launch fails** — `LOCAL-JEV-PORTBUSY`, `LOCAL-JEV-DEAD`,
    `LOCAL-JEV-TIMEOUT`, or preflight not printing `[]` — the answer depends on which
    trigger brought the executor here. Entered on a rate ceiling or a 429: the alternative is
    abandoned and the hosted endpoint stands, because a shim that will not start has not
    removed a ceiling, and nothing else in this plan changes. Entered because the owner has
    no hosted key at all: there is nothing to fall back to, so report the failing token and
    the last 40 lines of the log that arm wrote (`~/.local/state/exsource/vllm.log` and
    `shim.log` on the vLLM arm, `shim-mlx.log` on the MLX one) and wait. It is the single
    place in this plan where a failed alternative has no second, because the thing that is
    missing is the owner's to supply.
- The ceiling binds on the **browsing** side, where no local route reaches **on this
  machine** → re-run the wave serially. The browsing jev is the one call in this plan that
  sends an image, and no Apple-silicon artefact on the shelf takes one, so there is nothing
  to serve locally here (the three that were considered and why each fails are under
  Rejected alternatives). What is left is the wave's request rate, and the knob already
  exists in the code this plan edits: `run.py:1354` reads `EXSOURCE_PARALLEL`
  (`DEFAULT_PARALLEL = 4`, `run.py:28`) and `_run_jobs` takes a fully sequential branch at 1
  (`run.py:1205`, `return [_dispatch_one(job) for job in jobs]`, read 2026-09-24). Re-run
  the wave with `EXSOURCE_PARALLEL=1`: that takes the pool from four workers to one, so the
  peak is divided by **four and not by the row count** — the rows beyond the fourth were
  already queued behind the pool, not in flight. That is the whole size of this knob, and it
  costs no call, no flag and no line of this plan. Visible condition: `jev-browser` prints
  HTTP 429 and the run's `api-calls.jsonl` carries `jev-browser` rows with a non-zero
  `exit` — that file records `exit` and not the message (`log_call`'s shape, above), so the
  code is read off the terminal and the trail off the file. If a serial wave still takes
  429, that is a hole: report the row, the call count and the window, and wait.

---

### Phase 2: the jev rows and the query-url measurement

This phase comes before the worker because the worker reads these fields.

**Targets**:
- modify `~/.claude/skills/exsource/reference/sources.json`
- create `~/.claude/skills/exsource/reference/sources.legacy.json`
- create `~/.claude/skills/exsource/scripts/measure.py`
- create `~/.claude/skills/exsource/scripts/tests/test_measure.py`
- modify `~/.claude/skills/exsource/scripts/tests/test_sources.py` — and the edit is
  named, because this phase's Validation runs that file and would otherwise inherit a
  count no phase controls: **`self.assertEqual(len(rows), 24)` at lines 26 and 56** is
  replaced, in both places, by a derived check — every row carries a non-empty `id`, and
  `len({r["id"] for r in rows}) == len(rows)`. The table has 24 rows today (counted
  2026-09-24) and this plan adds none, but a literal registry size is exactly the
  session-movable expected value this plan's own validation rule forbids: one row added by
  any other session fails Phase 2 for a reason Phase 2 is not about.

**Interfaces**:
- Consumes: `jevenv.worker_env`, `jevenv.log_call`, `jevenv.preflight` (Phase 1).
- Produces `reference/sources.legacy.json` — a byte-for-byte copy of `sources.json` taken
  **before** this phase's first edit (`cp reference/sources.json
  reference/sources.legacy.json`, once, as the phase's first action). It is the revert path
  and nothing else reads it: `SOURCES_PATH` is a module constant in both `run.py:20` and
  `dispatch.py:21`, so without a copy the edited table would be the only one that exists and
  an executor who needed the pre-plan table back would have to reconstruct it from git.
  **No phase dispatches it.** An earlier draft had Phase 8 run a same-week baseline against
  it; the owner replaced that frame and Rejected alternatives carries why.
- Produces, on every row whose bind becomes `jev`, **seven** fields — `query-url`,
  `query-url-alt`, `jev-task`, `jev-task-doc`, `candidates`, `record` and `wave`. Seven is
  the **vocabulary** and every `active` row carries all of it; the two shapes are written
  out here because a block that gave only the count left the per-row shape to be inferred:
  | row | keys present | notes |
  |---|---|---|
  | `active` | all **seven**: `query-url`, `query-url-alt`, `jev-task`, `jev-task-doc`, `candidates`, `record`, `wave` | `query-url-alt` may be `null`; the key is still written |
  | `partner` | `jev-task-doc`, `wave` and **`record`**, with `query-url` and `jev-task` present and **`null`** | a partner is never given a query, so it is never measured; `record` is present because Phase 4 step 4 reads `row["record"]` on every chase, a partner's included |
  There is no third shape. An earlier draft had one — `community-x` alone carried
  `storage-state` and `headed` — and G17 and G19 removed both: that row is a `stub` whose
  leads the owner supplies by hand, so no row in this table needs a session or a window.
  A `stub` row carries whatever it had plus `skip-reason`; it is dispatched to nobody and
  Phase 2's Validation does not check its jev fields. An earlier draft said "five new
  fields plus one optional", which is the count Phase 4's Consumes list has contradicted
  since:
  - `query-url`: a `str.format` template taking `{q}` (the query, `urllib.parse.quote_plus`
    applied by the caller), `{since}` (`YYYY-MM-DD`) and `{today}`.
  - `query-url-alt`: a second template of the same shape, or `null`. Tried once when the
    first returns no candidates. **The key is written on every `active` row**, carrying
    `null` where the row has no second template, because Phase 2's own Validation tests
    key presence (`k not in r`) and Phase 4 reads the key unconditionally: a row that
    simply omits it would pass no check and raise at dispatch time instead.
  - `jev-task`: the task sentence handed to jev-browser for the **list** page. Every one
    ends with `Read only: do not log in, do not post, do not submit a form.` (G14).
  - `jev-task-doc`: the task sentence for a **candidate** page. Same ending.
  - `candidates`: integer, the shortlist size. Default 30.
  - `record`: boolean. `true` only on a row whose items carry video. Written on **every**
    `active` and `partner` row — `false` where there is no video — because Phase 4 step 4
    reads it as `row["record"]` on every chase, a partner's pointer chase included, and an
    absent key is a `KeyError` there rather than a falsy default.
  - `wave`: integer, `0` or `1`, per G16 — the wave whose `run.py wave` call reaches the
    row. Every `active` and `partner` row carries one. Wave 0 is `web-chatgpt` and `shelf`
    and nothing else. Every other `active` row is wave 1, and so are the four `partner`
    rows: `cmd_wave` `continue`s a partner before `to_dispatch` and then chases it in the
    same call (`run.py:1283-1284`, `1467-1490`), so a partner is reached **during** wave 1
    and there is no wave 2. `run.py` reads this field in exactly one place — the wave-0
    `wanted` line G16 names; wave 1 keeps using `wanted_active_ids(question)`, so the
    field never becomes a second, competing class filter.
  The grok-era fields `canary`, `canary-note` and `deny` become `null` / `[]` on a `jev`
  row: they are grok's containment, and `jev` has no `--tools` allow-list to void. `date`
  keeps its `{operator, result-field, note}` shape (`d-ah-20260909-002`); the operator's
  text is folded into `query-url` rather than into the query string.
- Produces `measure.py`, whose two commands are written out in full in
  `_dev/plan/exsource-jev/rows.md` § "measure.py, in full". The contract:
  - `measure.py --out <file> [--rows <csv>] [--log-dir <dir>]` — one jev-browser run per
    **active** `jev` row against `query-url.format(q="jev typed decision model",
    since=<90 days ago>, today=<today>)` with `--no-typing --format markdown --max-chars 8000
    --max-steps 8 --max-seconds 60`, under `jevenv.worker_env()` and logged via
    `jevenv.log_call`. **There is no session flag and no window flag to pass**: every row is
    measured in the same anonymous headless browser a run uses (G17, G20). `--log-dir` exists
    because `log_call`'s first parameter is a **run** directory and at Phase 2 time there is no
    run; it defaults to `~/.local/state/exsource/measure/<YYYYMMDD>/`. A partner has a null
    `query-url` and is never measured — `--rows` naming one exits 2
    `PARTNER-NOT-MEASURABLE`. It writes a JSON array of `{"id", "template", "verdict",
    "status", "candidates", "measured"}`, the verdict being one of `serves`, `login-wall`,
    `no-results`, `window-ignored`, `error`. **`window-ignored` carries no threshold and parses
    no dates**: the same query runs against two windows that do not overlap in time and the
    candidate sets are compared after `canon.key` — a post has one publication date, so a
    non-empty intersection proves the operator was ignored — and because promoted or pinned
    content can honestly appear in both, the pair runs twice and a single intersecting pair
    re-runs.
  - `measure.py --apply <file>` — writes each verdict into `sources.json`. `serves` keeps the
    row `active`; `login-wall` and `no-results` (after `query-url-alt` was tried) set
    `status: "stub"` with `skip-reason: "<verdict>, logged-out browsing only (measured
    <date>)"`; `window-ignored` keeps the row `active` but rewrites its `query-url` with
    `+since:{since}+until:{today}` removed and extends its `date.note` with `window not
    honoured, measured <date>` — the row still serves documents, it just cannot be trusted to
    serve them from inside the window, which is then applied after the fact by the worker's own
    `published` date. **No row is exempt**: `community-x` is a `stub` before this script runs
    (G19), so `--apply` never measures it and never reaches a verdict about it.
- The two task sentences, written out rather than left to the executor. Both are
  composed from one template plus a per-row noun, so a new row is one word of work:

  - `jev-task` (the **list** page) —
    `Find links on this page to <ITEM> about the topic in the page's own search box
    results. Scroll to load more results if the list is short. Do not follow any link.
    Read only: do not log in, do not post, do not submit a form.`
  - `jev-task-doc` (a **candidate** page) —
    `Read this page and decide whether it is about the topic. If it points at a primary
    source elsewhere (<POINTER>), follow that one link and read that page instead.
    Expand any "show more", "read more" or collapsed section so the full text is visible.
    Read only: do not log in, do not post, do not submit a form.`

  The transcript clause Phase 4 step 4 names is appended to **every** row's `jev-task-doc`,
  before that read-only tail. `<ITEM>` and `<POINTER>` per row, the starting `query-url`
  template per row, `web-chase`'s union pointer (it is the one partner several actives share,
  so it cannot take "its parent's" noun) and `api-probe`'s own one-sentence task are tabulated
  in `_dev/plan/exsource-jev/rows.md` § "the per-row values". The `query-url` values are
  **starting values this phase measures**, not facts. One is a measured decision rather than a
  default and is stated here: `community-reddit` is `www`, **not** `old.reddit.com`, because
  `d-ah-20260916-007` measured the latter on 2026-09-16 as "old.reddit.com 302 to
  `/login/?reason=lor2`". That probe also called the `www` thread HTML "a 200 that is an 8 KB
  client-rendered shell with no body" — but that was a raw HTTP fetch, and jev-browser drives
  real Chromium, which renders that shell. Which holds for a browser is what this phase
  settles.
- The partner rows (`web-chase`, `community-x-chase`, `community-reddit-chase`,
  `api-probe`) become bind `jev` with `query-url: null`, `jev-task: null` and a
  `jev-task-doc` only: a partner is never given a query, it is given pointer URLs, and each
  one is a candidate-page run. `video-bilibili-chase` stays a stub.
- `web-chatgpt` **stays `active`**, bind `chatgpt`, `wave: 0`, per G15 and G16. It is the
  run's lead generator: it adopts nothing, it is already `pointer-only: true`, and G13's
  boundary holds its output to queries and URLs. Its `date` field keeps its recorded null
  operator — wave 0 has no window and is not a substitute for a row that needs one (G16).
  It gains `jev-task`/`jev-task-doc`: `null`, because no jev worker runs it.
  `shelf` keeps `bind: "local"`, `wave: 0`: it browses nothing.
- `community-x` becomes `status: "stub"`, `skip-reason: "owner-supplies-x-leads
  (owner ruling 2026-09-25)"`, per G17 and G19. Its jev fields are `null`: no worker runs
  it, so it carries no `query-url` and no task. Its `date` operator keeps a `note`
  recording that the grok route was an X API and died with G1 rather than with the access
  question, so a later reader does not reopen the row believing the old route is available.
  `community-x-chase` **stays `partner`**, `wave: 1`: it consumes destination urls from
  x pointers wherever they come from — wave 0's leads, and the owner's `x-leads.json` —
  and its registry route already says "do not search X again".
- `community-reddit` becomes `status: "stub"`,
  `skip-reason: "network-blocked-and-no-date-operator (measured 2026-09-23)"`, per G19.
  `community-reddit-chase` **stays `partner`**, `wave: 1`: it is chased inside wave 1
  like every other partner, it consumes pointers from wherever they come from, and wave 0
  still produces reddit pointers.
- `code-github`'s `route` changes from the `gh` CLI to browsing plus `git clone <url>` for
  the repository body, which G1 allows.

**Acceptance**: `sources.json` validates; every **active** `jev` row carries all seven
required new fields — `query-url` through `wave`, `query-url-alt` among them — and has a
`measure.py` verdict; every **partner** `jev` row carries a `jev-task-doc` with the G14
ending and null `query-url` / `jev-task`, and is not measured, because a partner is never
given a query. Every `active` and `partner` row carries a `wave`; wave 0 is exactly
`{web-chatgpt, shelf}`. **Both SNS rows are `stub`s with skip-reasons** — `community-reddit`
for the network block, `community-x` for the owner's hand-supplied leads (G19) — and no row
anywhere in the table carries a `storage-state` or a `headed` field, those two names having
left the vocabulary with G17 and G20.

**Validation**: `bash _dev/plan/exsource-jev/checks/phase2.sh` — `PHASE2-PASS` is its last
line **and** its exit status is 0. Both halves matter: the script's `--apply` step and its
`verdicts:` measurement both print before the row check, so the row check is its last command
and the exit status is that check's. The script carries the assertions and the reason each is
ordered the way it is.

**Escalation**: none from this phase. Every verdict it can reach is disposed of by
`measure.py --apply` or by an alternative below, all of them edits git can undo. (The
escalation an earlier draft carried was about `community-x`; that row is a `stub` by the
owner's own ruling before this phase runs, so there is no verdict about x.com left to reach.)

**When it does not work**:
- `verdict: "login-wall"` on any row → `measure.py --apply` stubs
  it with its skip-reason, and its coverage moves to `web-general`. That move is one
  concrete edit, made by `measure.py --apply` in the same pass that writes the stub and by
  nothing else: it appends `+site%3A<domain>` to **`web-general`'s `query-url-alt`**, where
  `<domain>` is the stubbed row's own `query-url` host, and leaves `web-general`'s primary
  `query-url` untouched. `query-url-alt` and not `query-url`, because the alt is already
  the field the worker tries when the first returns no candidates (Phase 2's field
  contract), so a site-scoped retry needs no new mechanism; and appending rather than
  replacing, so two stubbed rows both land. Phase 2's Validation sees it as an ordinary
  row change and its `need` check is unaffected. Logging in is out
  of scope. `old.reddit.com` is not a fallback for Reddit: `d-ah-20260916-007` already
  measured it redirecting to `/login/?reason=lor2`.
- `verdict: "no-results"` → `measure.py` retries once with `query-url-alt` before writing
  the verdict. If `query-url-alt` is `null` or also returns nothing, the row is stubbed
  with `skip-reason: "query-url serves no results (measured <date>)"`.
- A row's page needs a typed query and has no query URL at all → it becomes a stub. Do not
  enable a typing provider: that is G4.
- `verdict: "error"` with `status: "timeout"` on the first pass → re-measure that one row
  once at `--max-seconds 120`. A second `error` stubs the row with the status in its
  skip-reason.
- `verdict: "window-ignored"` on any row → no executor action: `measure.py --apply`,
  which the Validation chain now runs, rewrites that row's `query-url` to the same
  template with `+since:{since}+until:{today}` removed and extends its `date.note` with
  `window not honoured, measured <date>` (its contract above). The row keeps
  `status: "active"` and stays in the run; the window is applied after the fact by the
  worker's own `published` date. Visible condition: the verdict line printed by the
  `verdicts:` block.
---

### Phase 3: the typed judgement — relevance, dates, the claim span

**Targets**:
- create `~/.claude/skills/exsource/scripts/jevjudge.py`
- create `~/.claude/skills/exsource/scripts/tests/test_jevjudge.py`
- create `~/.claude/skills/exsource/scripts/tests/fixtures/claim-body.md` (the body the
  claim test slices) and `tests/fixtures/shelf/` — a throwaway shelf directory holding
  `rows/r-fixture-jev-x-001.json`, whose `claim` is the literal string `gh:owner/repo`,
  and `runs/r-fixture-jev/` with the minimum a gate check reads. **A second run beside it**
  — `rows/r-fixture-jev-ok-x-001.json`, whose `claim` is
  `jev-browser v0.4.1 shipped 2026-08-12 as an npm package`, and
  `runs/r-fixture-jev-ok/` — is the mirror the validation needs: one run the check must
  BLOCK and one it must PASS, so neither an always-PASS nor an always-BLOCK stub survives.
  That claim carries a version, a date and an artefact name, one per alternative of the
  `claim_substantive` regex this phase registers. It is never
  `~/Projects/exsource-shelf`.
- modify `~/.claude/skills/exsource/reference/output-contract.json`
- modify `~/.claude/skills/exsource/scripts/gate.py` (add `claim_substantive` to **both**
  `CHECK_NAMES`, line 40, and `CHECKS`, line 827 — `gate.py all` iterates the tuple, not
  the dict)

**Interfaces**:
- Consumes: a body string, a row dict, and `jevenv.worker_env` / `jevenv.log_call`
  (Phase 1). The row is read for exactly three fields, all of which the **pre-plan** table
  already carries, so this phase adds no row field of its own: `ceiling` and `raise` —
  `grade`'s two rules, applied unchanged to the screen verdict — and `id`, whose
  `chinese-` prefix is G12's never-raise test. `judge` is handed the whole row because it
  is the row's own task the request is built around; it assigns no field of it a meaning
  this plan does not already give. At validation time the body is
  `tests/fixtures/claim-body.md`, the row is one of Phase 2's and the run dir is a
  `tempfile.mkdtemp()`, so this phase builds and
  validates with nothing from Phase 4. At run time Phase 4 passes all three in memory.
  The two entry points that call jev take the run dir for one reason:
  they are the **most numerous** jev calls in the plan — one `judge` and one `dates` per
  candidate document, against one `jev-browser run` per page — and a call made outside
  `worker_env` carries the ambient API keys past G3's fence, while a call missing from
  `api-calls.jsonl` is invisible to done_criteria (3), which Phase 8's check (3) reads that
  file to decide. `matched_tokens`, `compose_why` and `grade` make no jev call and take
  neither.
- Produces:
  - `jevjudge.judge(body: str, question: str, row: dict, run_dir: Path) -> dict`
    — **one** jev request
    per document carrying every named question at once, which is the vendor's fan-out
    pattern: shelf row `r-20260922-exsource-jev-literature-001`,
    `docs.typesafe.ai/patterns/fan-out` — "many named questions in one request are
    evaluated in parallel against one state; code filters unused speculative heads". Code
    splits the body into sentences first and passes the numbered list as the state, so
    every answer is an index into real page text (G13). The request runs under
    `jevenv.worker_env()` and is recorded with
    `jevenv.log_call(run_dir, 'jev', argv, seconds, exit_code)`, one line
    per call. Named questions:
    - `screen` → keep / review / skip, plus the injection check, thresholds
      `--block-at 0.75 --review-at 0.25`.
    - `claim` → the index of the sentence that best answers the question.
    - `shipped` → the index of the sentence naming a concrete shipped artefact, or none.
    - `self_primary` → whether the page is itself the primary artefact.
    Returns `{"verdict": "keep"|"review"|"skip", "confidence": float,
    "claim": str, "shipped": str | None, "self_primary": bool, "calls": int,
    "est_cost_usd": float}`. `claim` and `shipped` are **slices of `body`**, produced by
    code from the indices jev returned. Under G12 a CJK body is sent in windows of at most
    three sentences and the best window's answer wins.
  - `jevjudge.dates(body: str, run_dir: Path)
    -> tuple[str | None, str | None]` — one `jev extract --json`
    call, under the same `worker_env` and recorded by the same `log_call`,
    with the builtin `date` kind plus the custom kinds
    `published=/(?:published|posted|发表于|公開)[^\n]{0,40}/:the date the item was first published`
    and `updated=/(?:updated|last modified|更新)[^\n]{0,40}/:the date the item last changed`.
    Returns `(published, updated)` as `YYYY-MM-DD` or `None`. Never invents a date. It is
    its own call because its input is a regex-narrowed slice, not the body.
  - `jevjudge.title_of(anchor: str | None, body: str, key: str) -> str` — the anchor
    stripped and cut at 200 characters when it is non-empty, else the first ATX heading of
    `body` (`^#{1,6}\s+(.+)$`) under the same strip and cut, else `key`. Pure code, no jev
    call. It lives here rather than in the worker because Phase 4 calls it once per
    document on both of its paths — the shortlisted candidate that has an anchor and the
    terminal document that never had one — and a title composed differently on the two
    paths would make `merge`'s stage-3 blocking arm depend on which path a document took.
  - `jevjudge.matched_tokens(body: str, queries: list[dict]) -> str` — the space-joined
    query tokens that occur in the body, case-folded, longest first, at most six. Pure
    code, no jev call: it is the `hits:` list `run.py:759 matched_tokens_from_why` parses
    back out, and it exists here so `compose_why` has a declared producer for its first
    argument.
  - `jevjudge.compose_why(matched_tokens: str, claim: str) -> str` —
    `"hits: " + matched_tokens + " | " + claim[:180]`, the shape
    `run.py:759 matched_tokens_from_why` already parses. The whole string stays at or under
    **200 characters**, which is the length `d-ah-20260916-005` set ("keep `why` at 200
    characters (the judgement and the one fact it rests on ...) and `master.shipped` at one
    sentence"). The schema's new `minLength: 24` is the floor this plan adds under that
    ceiling.
  - `jevjudge.grade(row: dict, judged: dict, self_primary: bool) -> str` — the row's
    `ceiling` and `raise` rules, unchanged, applied to the screen verdict. Under G12 a
    `chinese-*` row never raises on this judgement alone.
  - `output-contract.json`: `properties.docs.items.properties.why` gains
    `"minLength": 24`, and every key Phase 4 puts on a doc is declared as a document
    property: `source`, `claim`, `material`, `self-primary`, `jev` and
    `extraction_problems`. `additionalProperties` is `false` on `docs.items` (verified
    2026-09-22), so a key this list omits fails the schema on the first real payload —
    and step 5 of Phase 4 writes all six. `master.shipped` is left typed `string` and
    stays **not required**: a doc with no shipped artefact emits `master: {}` rather than
    `{"shipped": null}`, which `run.py:2162-2163` already reads as "nothing to
    transplant".
  - `gate.check_claim_substantive(shelf, run_id)` — BLOCK when an adopted row's `claim`
    equals its own canon key or is shorter than 24 characters; PASS otherwise.

**Why this phase exists**: jev returns typed answers only. Left alone, a jev worker writes
an empty `why` and a null `master`, and nothing errors — `output-contract.json` sets `why`
as `{"type": "string"}` with no `minLength`, `run.py:2243` falls the shelf row's `claim`
back to the raw canon key (which still satisfies `row.schema.json:45-48 minLength: 1`),
and `run.py:2162-2164 try_transplant` returns early on a null `shipped` (2162 reads it,
2163 tests it, 2164 is the `return row`), silently disabling
the transplant smoke. This phase makes both a schema error and a gate BLOCK.

**Acceptance**: for the fixture body, `jevjudge.judge` returns a `claim` that is a
substring of that body of at least 24 characters, and `gate.py check claim_substantive`
BLOCKs on the fixture shelf row whose claim is `gh:owner/repo`.

**Validation**:
```bash
set -e
S=~/.claude/skills/exsource/scripts
python3 -m pytest -q $S/tests/test_jevjudge.py
python3 -c "
import json
c = json.load(open('$HOME/.claude/skills/exsource/reference/output-contract.json'))
props = c['properties']['docs']['items']['properties']   # path verified 2026-09-22
need = ('source', 'claim', 'material', 'self-primary', 'jev', 'extraction_problems')
ok = props['why'].get('minLength') == 24 and all(k in props for k in need)
print('CONTRACT-OK' if ok else 'CONTRACT-FAIL')" | tee /dev/stderr | grep -qx CONTRACT-OK
python3 -c "
import sys; sys.path.insert(0, '$HOME/.claude/skills/exsource/scripts')
import gate
print('REGISTERED-OK' if 'claim_substantive' in gate.CHECK_NAMES
      and 'claim_substantive' in gate.CHECKS else 'REGISTERED-FAIL')" | tee /dev/stderr | grep -qx REGISTERED-OK
# BLOCK and the offending key must be on the SAME line: an always-PASS stub that echoed
# the fixture's claim would satisfy a bare `grep -qF 'gh:owner/repo'`, and REGISTERED-OK
# above only rules out the unknown-check BLOCK, not a stub that never blocks.
python3 $S/gate.py check claim_substantive \
  --shelf $S/tests/fixtures/shelf --run r-fixture-jev \
  | grep -E '^BLOCK' | grep -qF 'gh:owner/repo'
# and the mirror, so the check cannot be a constant BLOCK either: the same check on the
# substantive fixture run must PASS.
python3 $S/gate.py check claim_substantive \
  --shelf $S/tests/fixtures/shelf --run r-fixture-jev-ok | grep -q '^PASS'
echo PHASE3-PASS
```
Expected: the last line of output is `PHASE3-PASS`. The `REGISTERED-OK` step exists
because `gate.emit` prints `BLOCK` for an unknown check name, so a `BLOCK` line alone would
also print if the check were never registered.

**Escalation**: none.

**When it does not work**:
- `judge` answers that no candidate sentence is the claim → `why` falls back to
  `"hits: " + matched_tokens` alone and the doc's grade is capped at `C`. It is still
  emitted, and `claim_substantive` keeps it out of the shelf. Visible condition: the
  returned `claim` is the empty string.
- `jev extract` returns a date string `run.py:217 parse_published` cannot read →
  `published` is `null`, which `run.py` already treats as undated and never drops
  (`d-ah-20260909-002`), and `PUBLISHED-UNPARSEABLE` prints on stderr.
- The body is empty because the page was JavaScript-only and jev-browser extracted nothing
  → the worker sets `extraction_problems` and `needs-chase: true` on the doc and skips
  step 5 entirely, so no judgement runs on an empty body and the doc goes to the chase
  partner ungraded. Both keys are the worker's, not the judgement's. Visible condition:
  `len(doc["extraction_problems"]) > 0`.
- A body triggers `screen`'s injection block → the doc is dropped with reason
  `jev-screen blocked <confidence>` and the block is logged. That is the check working.
- The 32k state cap (G11) is exceeded by a long sentence list → send the list in windows
  of 60 sentences and keep the best answer per named question. Visible condition: `jev`
  exits 1 with a request-size error.

---

### Phase 4: the acquisition layer — one disposable worker per source

This phase fetches and persists. It makes **no** judgement: every judged key is filled by
Phase 3, which this phase calls in-process before it exits.

**Targets**:
- create `~/.claude/skills/exsource/scripts/jevworker.py`
- create `~/.claude/skills/exsource/scripts/tests/test_jevworker.py`
- create `~/.claude/skills/exsource/scripts/tests/fixtures/jev-browser-list.json` (a recorded
  jev-browser result for a list page) and `tests/fixtures/jev-browser-doc.json` (one for a
  candidate page)
- create, as run artefacts rather than source: the material tree under
  `~/.local/state/exsource/material/<run-id>/<source-id>/` that every step 4 writes into (the
  置き場は棚repoの外 the constraint names), and the throwaway shelf run this phase's own
  Validation makes. Neither is committed and neither is the skill's.
- run `checks/phase4.sh` and read `worker.md`, both under `_dev/plan/exsource-jev/` and both
  already written (plan-side files, not created here)

**Interfaces**:
- Consumes: `jevenv.worker_env`, `jevenv.material_dir`, `jevenv.log_call` (Phase 1); the row
  fields `query-url`, `query-url-alt`, `jev-task`, `jev-task-doc`, `candidates`, `record`,
  `wave` — all seven of Phase 2's vocabulary, and there is no eighth: a session path and a
  window flag were the two this phase used to read, and G17 and G20 removed them; and all six
  of Phase 3's Produces — `judge`, `dates`, `matched_tokens`, `compose_why`, `grade`,
  `title_of` — because step 5 calls every one; `test_jevworker.py` stubs `jevjudge` so this
  phase's tests run alone.
- Produces:
  - `jevworker.run(source_id: str, row: dict, queries: list[dict], question: str,
    since: str | None, run_dir: Path, pointers: list[dict] | None = None) -> dict` —
    `pointers` is `run.py`'s own shape, `[{"url", "from-post", "why"}, …]` (built at
    `run.py:1439-1444`), read from the file `--pointers` names. It returns the exsource
    payload, whose required top-level keys are `source, docs, tools_count,
    tools_list` (`d-ah-20260916-005`) — **required, not exhaustive**; that decision is quoted
    in `_dev/plan/exsource-jev/worker.md` § "the output contract". So `skip-reason` is not a
    key this plan invents: the contract already carries it as optional and this phase is what
    finally writes it: the one optional top-level key this phase adds, a string absent when
    nothing was skipped, indexed by nothing downstream. `tools_list` is the sorted distinct
    action kinds *observed* across the run's steps (each cut at its element suffix,
    `re.split(r'_e\d+$', name)[0]`) and `tools_count` its length — derived from the trace, not
    from an action-surface list the result does not carry (`worker.md` § "tools_list").
  - Each doc carries the contract's keys `url, title, grade, why, master, terminal-url,
    needs-chase, published, updated` plus seven new ones. `title` is step 3's anchor text,
    stripped and cut at 200 characters — **or, with no anchor, the fetched body's first ATX
    heading** (`^#{1,6}\s+(.+)$`, first match, same strip and cut), and the canon key when the
    body has no heading either. The second arm is not for a rare case: step 7
    skips steps 1-3 for every partner and chase document, so *every* terminal document — the
    ones `merge`'s stage 2 keeps and `adopt` writes to the shelf — arrives with no anchor, and
    the body's heading is free (already in memory at step 5, and code rather than a jev call).
    `title` is *optional* in `output-contract.json` and filled anyway, because `merge`'s
    stage-3 title-token arm and `format_doc_section` (`run.py:738`) both degrade **silently**
    without it; `worker.md` § "why title is filled" says what each loses:
    - `source`: the row id this doc came from. Phase 6 resolves every `material` path against
      `jevenv.material_dir(run_id, doc["source"])`, so a cluster spanning two rows finds both
      bodies.
    - `claim`: the span `jevjudge.judge` chose, verbatim from the body — the same text `why`
      carries after its 180-character cut, kept unabbreviated for the route it takes into the
      shelf. `adopt` does **not** read this key: `run.py:2243` takes the row's `claim` from the
      `explain.md` section's own `claim:` line, falling back to `why`, `title`, canon key — so
      it reaches the row only because Phase 7's edit 5 makes `rank` write that line, and that
      fallback is silent: leave `rank` alone and the row is claimed by a canon key, no error.
    - `master`: `{"shipped": <the shipped-artefact span>}` when there is one and `{}` when
      there is not — never `{"shipped": null}`, which `output-contract.json` rejects, typing
      `master.shipped` as `string` without requiring it. The span's one home is
      `master.shipped`, where `run.py:2162-2163 try_transplant` reads it; there is no
      top-level `shipped` key.
    - `material`: `{"body": "<rel>.md", "shot": "<rel>.jpg", "video": null|"<rel>.webm",
      "video-url": null|"<url>", "clone": null|"<rel dir>", "visit": "<rel>.visit.json"}`.
      **Every value is relative to `jevenv.material_dir(run_id, source_id)`** and is a path,
      never content (G6). `clone` is non-null only on `code-github`, from
      `git clone --depth 1 <url> <material>/<slug>/<n>.clone` (G1 allows the clone;
      `log_call` records it with binary `git`).
    - `self-primary`: boolean — **hyphenated**, because it is a payload key; the Python name
      carrying it is `self_primary`, and the two never appear in the same namespace.
    - `jev`: `{"calls": int, "est_cost_usd": float, "status": str, "typing": str | null}`,
      summed over every jev-browser and `jev` call the doc cost; `typing` is the trace's typing
      label, `null` under `--no-typing`.
    - `extraction_problems`: the list jev-browser returns, `[]` when none.
  - `<slug>` and `<n>` — the per-query directory under a run's material root for one source,
    and the candidate's 0-based index in step 3's shortlist. `<slug>` is
    `re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')[:40]` plus a 6-hex digest of
    `text + '|' + lang`: readable, and digested so two queries differing only in `lang`, in
    punctuation or past the 40th character cannot share a directory and overwrite each other's
    `list.jpg` (the function is in `worker.md` § "slug and the visit record").
  - `<material>/<slug>/<n>.visit.json` — the jev-browser result for that page, verbatim minus
    its page payload (already the `.md`): `status`, `final_url`, `elapsed_ms`, `steps`,
    `usage`, `extraction_problems`, and `console_events` — the trace's own name for that list.
    Phase 7b's `sources_fetchable` reads it. Because the success spelling belongs to the
    package and not to this plan, every consumer tests the **failure** set — `status` in
    `{"error", "stuck", "timeout"}`, or `final_url` absent — and treats anything else as a
    visit that happened.
  - `jevworker.py --source <id> --question <text> --run <run-id> --run-dir <dir> --out <file>
    (--queries <file> | --pointers <file>) [--since YYYY-MM-DD]` — the CLI `dispatch.py` shells
    out to in Phase 7, writing the payload to `--out`. `--queries` and `--pointers` are
    alternatives and exactly one is required — an active row gets queries, a partner gets
    pointer URLs (step 7) — and both or neither exits 2 `QUERIES-OR-POINTERS`.

**How it runs**, per row, for each `{text, lang}` in the wave's queries — eight steps, each
written out with its exact argv, regex and task text in `_dev/plan/exsource-jev/worker.md`.
What binds here:
1. The start URL is `row["query-url"].format(q=quote_plus(text), since=since or "",
   today=today)` — composed in code from `queries.json`; nothing is typed (G4).
2. One `jev-browser run` over that URL with `row["jev-task"]`, `--no-typing --format markdown
   --max-chars 16000 --max-steps 24 --max-seconds 180 --screenshot
   <material>/<slug>/list.jpg`, under `jevenv.worker_env()` and logged through
   `jevenv.log_call`. **There is no session flag and no window flag at this call or at any
   other**: every worker runs the same anonymous headless browser (G17, G20), so nothing has to
   be kept consistent between a row's list page and its documents and no auth state can expire
   mid-row. A login wall is still a thing a page can show, and it is handled as **content, not
   as auth** — the candidate yields nothing and the row returns `docs: []` for that query.
   Visible condition: Phase 2's `login-wall` verdict, so a row reaching it in a run has a
   stale measurement.
3. Candidates are collected from that payload by regex, deduplicated with `canon.key`, and
   **shortlisted in code before any jev call**: BM25 over the list page's own lines, keeping
   `row["candidates"]` of them as `{"url", "anchor"}`. The anchor is in hand here and becomes
   the doc's `title`, not re-derived from a page reopened for it.
4. Per candidate, a **second** `jev-browser run` with `row["jev-task-doc"]`, `--no-typing
   --format markdown --max-chars 16000 --screenshot <material>/<slug>/<n>.jpg`, plus `--record
   <material>/<slug>/<n>.webm` when `row["record"]` is true. The payload lands at
   `<material>/<slug>/<n>.md`, the result at `<n>.visit.json`, its `truncated` / `true_length`
   at `<n>.meta.json`. This is the whole of 取得: the worker is disposable, so the material is
   on disk before it exits. `material["video-url"]` is produced **here and
   only here**, by a regex over the payload (`worker.md`'s `VIDEO_URL`) — cut from text
   already fetched, so it costs no call and cannot invent a link the page lacks.
   The video's second artefact is **the page's own transcript**, and it needs no extra fetch
   and no extra jev call: Phase 2 appends one clause to every row's `jev-task-doc`, before
   G14's read-only tail, telling the worker to open a control that *only reveals text the page
   has already loaded* and to open nothing that follows, subscribes, likes, saves or posts.
   That is one `click` on an already-available action (G4 removed `type`); the video is never
   played. The transcript arrives **inside the same `<n>.md` payload** as the body, which is
   the file Phase 6's merge jev reads — no separate file and no `material` key — and **nothing
   asserts a transcript exists**, most video-bearing pages offering none.
5. The body text, still in memory, goes through Phase 3's six entry points; nothing re-opens
   the page to compute a field.
6. `doc["url"]` is `cand["url"]`; `terminal-url` is the visit's `final_url` when it differs.
7. With `--pointers` (a partner row) steps 1-3 are skipped — no list page — and each pointer
   becomes `cand = {"url": p["url"], "anchor": None}` straight into step 4.
8. The payload main receives carries no body: every body is a path under `<material>`.

**Acceptance**, in two parts, only one of which is the executor's to control:
- **Shape, decided deterministically.** `test_jevworker.py::test_material_and_shape` drives
  the whole post-fetch path with a canned jev-browser result — `_run_browser` monkeypatched to
  return the two recorded fixtures this phase's Targets create,
  `tests/fixtures/jev-browser-list.json` and `tests/fixtures/jev-browser-doc.json`, each with
  its markdown payload and `status: "ok"`, the screenshot written by the stub — and asserts
  exactly what the live check asserts: every `material` value resolves under the run and
  source's own material root, carries its declared suffix, and exists; `self-primary` is a
  bool; `title` is a non-empty string. No network, no jev key, same assertions.
- **Movement, decided live.** `api-calls.jsonl` carries a `jev-browser` line with
  `"exit": 0`, and the list page's own `material/<run-id>/<source>/<slug>/list.jpg` exists —
  the two a run produces whatever the search returns. When the query yields candidates the
  same run also leaves an `.md`, a `.jpg` and a `.visit.json` per survivor. A query that
  yields none leaves the first two and no candidate files, which is the fixture-arm branch
  below and not a failure of this phase's code. The live arm proves the worker moves, the
  fixture arm that it produces the right thing, and the fixture arm may never be skipped.

**Validation**: `bash _dev/plan/exsource-jev/checks/phase4.sh` — its last line is
`PHASE4-PASS`, or `PHASE4-PASS-FIXTURE-ARM`, and its exit status is 0 either way. Both are
passes; anything else, `PHASE4-FAIL` included, fails the phase. One empty search decides
nothing, so the script takes the second attempt itself — a second phrasing under a new run
id — rather than leaving it to the executor, and reaches the fixture arm only when both come
back empty. It carries the assertions and the reason it branches with `case` rather than the
`grep -qx` form the other phases use.

**Escalation**: none — a `status: "error"` run is a hole recorded on the doc, not a stop.

**When it does not work**:
- `PHASE4-PASS-FIXTURE-ARM` — both phrasings came back empty, so the phase is passed on its
  fixture arm: `test_jevworker.py` already decides the shape assertions without a network, and
  an acceptance that depends on what a search page returns on the day is not machine-decidable
  in the sense this plan's validation rule requires. The script has already appended a
  `LIVE-EMPTY` line naming both run ids and both queries to the first run's `notes.md`.
  Continue to Phase 5; do not escalate, do not re-run the script, and do not loosen the
  fixture arm — `worker.md` § "the fixture arm, in full" says why each of those three. Visible
  condition: the script printed that token. `PHASE4-FAIL` is a different thing and not this
  branch: it names which of `moved`, `listshot` and `material` failed, each the worker's own
  defect.
- A visit returns `status: "stuck"` or `"timeout"` → record `hole: jev-browser <status> on
  <url>`, keep the `.visit.json` (Phase 7b reads it), continue to the next candidate. Visible
  condition: the result JSON's `status` field.
- `truncated: true` with `true_length` above the cap → re-run that one candidate once at
  `--max-chars 60000`, **and send that body to `judge` and `dates` in windows**: consecutive
  windows of at most 16,000 characters cut on sentence boundaries, first window first,
  stopping at the first that returns a claim, `published` being the earliest any returns.
  Raising the fetch cap is safe; raising what reaches a jev call is not, because G11's 32k
  state cap is held by the 16,000-character body cap and nothing else. It is G12's CJK window
  at a different size and the same mechanism, so a CJK body over the cap is not windowed
  twice. Do not raise the cap for every candidate: the README notes markdown "carries
  navigation chrome". Visible condition: the payload's `truncated` flag.
- `--record` writes nothing (no video on the page, or the recorder failed) →
  `material.video` stays `null`, `material.video-url` keeps the url jev found, and the doc
  is still emitted. Visible condition: the `.webm` path does not exist after the run.
- More than 240 interactive elements on a page (the README's per-step cap) truncates the
  element list → narrow the start URL with the site's own filter parameters before raising
  `--max-steps`. Visible condition: the result's state note says the list was truncated.
- `git clone` fails on a `code-github` candidate (private, moved, or over a size cap) →
  `material.clone` stays `null` and the doc keeps only its browsed body. Visible
  condition: `git` exits non-zero; the exit code is in `api-calls.jsonl`.

---

### Phase 5: the self-primary fix — when the aggregator is itself the source

**Targets**:
- modify `~/.claude/skills/exsource/scripts/run.py` (the no-terminal branch at 1430-1438
  **only**; `cap_unchased_grade` at 451 is read while making this change and left
  untouched, because a self-primary doc stops reaching it once `needs-chase` is false —
  an earlier draft listed it as a modify target and the Interfaces block below already
  said the opposite)
- create `~/.claude/skills/exsource/scripts/tests/test_self_primary.py`

**Interfaces**:
- Consumes: the doc key `self-primary` (Phase 4 emits it, Phase 3 decides it).
- Produces: no new name. The change is to behaviour inside `run.py`'s normalisation:
  ```python
  if not dest_key or dest_key == url_key:
      if item.get("self-primary"):
          item["needs-chase"] = False
          item["terminal-url"] = url          # the page is its own terminal
          normalized.append((sid, item))
          continue
      item["needs-chase"] = True
      ...
  ```
  and `cap_unchased_grade` is left untouched: a self-primary doc no longer reaches it,
  because `needs-chase` is false.

**Why this phase exists**: today `run.py:1430-1438` treats every document whose terminal
URL equals its own URL as a pointer that failed to resolve — it sets `needs-chase`, caps
the grade, and records a `no-terminal:` skip. A post that **is** the primary artefact is
therefore capped for being primary. The owner named this case directly (said #5):
「もちろんx自体が一次です、というケースもあるけど」. Only `self-primary` distinguishes
the two, and only a reader of the page body can decide it — which is why the decision is
made in Phase 3, called from inside the worker, and not by main.

**Acceptance**: a doc with `self-primary: true` and no onward link survives normalisation
with `needs-chase` false, its original grade, and no `no-terminal:` skip; a doc with
`self-primary: false` and no onward link keeps today's behaviour exactly.

**Validation**:
```bash
set -e
S=~/.claude/skills/exsource/scripts
python3 -m pytest -q $S/tests/test_self_primary.py
grep -n 'self-primary' $S/run.py | grep -q 'item.get' && echo PHASE5-PASS
```
Expected: the last line of output is `PHASE5-PASS`. `test_self_primary.py` asserts both
directions, so a change that unconditionally clears `needs-chase` fails the second case.

**Escalation**: none.

**When it does not work**:
- A row's docs come back with `self-primary` true on nearly everything, which would turn
  the chase off wholesale → the row's `jev-task-doc` is asking the wrong question; narrow
  it to name the artefact type (`the post is itself the release/paper/dataset, not a
  report about one`) and re-run that row. Visible condition: `self-primary` is true on
  more than 60% of one row's docs in a wave, printed by the Phase 8 comparison.
- An existing shelf row has no `self-primary` key at all (every grok row, and every row
  adopted before this plan) → `item.get("self-primary")` is falsy and the old branch runs
  unchanged. No migration is needed and none is performed.

---

### Phase 6: claim-level merge — deduplication by what is said, not by where it lives

This is the phase the frame exists for: 「いかに重複除去するか、いかに整理するか、いかに
mainの負担を下げるか」. It runs after every worker has exited, over the persisted material.

**Targets**:
- create `~/.claude/skills/exsource/scripts/merge.py`
- create `~/.claude/skills/exsource/scripts/tests/test_merge.py`
- create `~/.claude/skills/exsource/scripts/tests/fixtures/merge-cluster.json` — eight docs
  across four clusters, each carrying a `source` and a `material.body`, beside an `expect` block
  naming the outcome of each by url, so the Validation asserts this phase's Acceptance by name
  and not by counting survivors. Both shapes are in `merge.md` § "The fixture, and what each
  cluster proves". The fourth cluster is the `cjk` pair, so **G12's skip is decided by a test**:
  its two documents stay separate, the survivor carries `merge-skipped: "cjk"`, and **no jev call
  is made for that cluster at all** — no stub needed, the condition being code (the row id or the
  codepoint share), not a model answer
- create `~/.claude/skills/exsource/scripts/tests/fixtures/merge-bodies/` — one `.md` per
  `material.body` the fixture names, basename-matched to the path in the doc, planted by the
  Validation under `jevenv.material_dir('r-fixture-jev', <source>)` before it calls `cluster`.
  Without them those paths point at nothing, stage 3's second call takes its `read-body: false`
  arm on every pair, and the body-reading branch — the whole reason Phase 4 persists anything —
  goes untested by the phase that owns it

**Interfaces**:
- Consumes: the wave's payloads from Phase 4 (each doc's `source`, `url`, `terminal-url`,
  `claim`, `material.body`, `self-primary`, `grade`, `published`, `title` — the blocking
  key that decides which pairs are compared at all — and `why`, which is carried onto the
  survivor's `merge-evidence` row for a folded key — `claim` is its own doc
  key, not something parsed back out of `why`), and `jevenv.material_dir` /
  `jevenv.worker_env` / `jevenv.log_call` / **`jevenv.merge_base_url`** (Phase 1) — the last of
  those because this phase is the plan's only caller of it. A body path is resolved as
  `jevenv.material_dir(run_id, doc["source"]) / doc["material"]["body"]`, which is why `source` is
  on the doc: a cluster routinely spans two rows.
- Produces:
  - `merge.cluster(docs: list[dict], run_id: str, run_dir: Path) -> tuple[list[dict], dict]`
    — the clustered docs and a stats dict, in that order. `run_id` resolves the material root
    (`jevenv.material_dir`); `run_dir` is the shelf's `runs/<run-id>/` and is a **separate**
    argument because the two are different trees and neither is derivable from the other.
    Stage 3's `jev match` calls run under
    `jevenv.worker_env(base_url=jevenv.merge_base_url())` — the one call site in the plan that
    passes that argument, `None` on every machine but the Apple-silicon local route — and are
    recorded with `jevenv.log_call(run_dir, 'jev', argv, seconds, exit_code)`: unfenced they
    would carry the ambient API keys past G3, and unlogged they would be missing from the file
    Phase 8's check (3) decides on.
    Each survivor gains `merged-from: [<canon key>, …]` (empty list when it merged with
    nothing) and `merge-evidence: [{"key": "<canon key>", "stage": 1|2|3,
    "independent": bool, "score": "same"|"unclear", "confidence": float, "read-body": bool,
    "why": "<the folded doc's own why>"}]` — `read-body` says whether the pair needed the
    second, body-reading call, and `why` is the folded document's trail, which lives here
    because `merged-from` holds canon keys only.
    `stage` is which stage folded the pair, and **`independent` is the field done_criteria (1)
    is decided on**. Both are written here and not derived later, because this is the only
    place both bodies are in hand. `independent` is computed in code, never by jev, and only
    on a `stage: 3` row — stages 1 and 2 fold on a url relation, so they are
    `independent: false` by construction. It is `true` when **all three** hold: neither body
    contains the other's `canon.key` or bare url, `canon.project_key` differs or is `None` on
    both, and **the two bodies cite no url in common** (`re.findall(r'https?://\S+')` over each
    body, **each hit stripped of trailing `.,;:)]>"'` before `canon.key`** — markdown and
    sentence punctuation ride along on a bare url and `canon.key` does not remove it, so the
    same citation written bare in one body and parenthesised in the other would look disjoint —
    then the two key sets compared). That third test reads the **bodies**,
    never a doc `source-urls` field: `source-urls` is a shelf-*row* key, the one
    `sources_fetchable` joins on, and no document here carries it, so a test written over it
    would compare two empty sets and answer `true` for every pair. 「互いにリンクも出典も無い」
    as three tests over text this function already holds; a pair failing any folds as before
    with `independent: false`. **No doc is
    deleted**: a merged doc is marked `merged-into: "<canon key>"` and dropped from the ranked
    list, so the record still shows what was folded.
    A survivor also carries `merge-skipped: "cjk"` when G12 skipped the body call for its
    cluster, and no such key otherwise. It sits on the survivor because G12 decides per cluster
    and `merge.report` is handed documents and nothing else — without this field it would have
    to re-decide G12 to emit the `skipped` key its own shape declares, the second clustering
    that interface forbids.
    The second element is `stats`: `{}` on an ordinary run, `{"capped": {"kept": <int>,
    "dropped": <int>}}` when the 400-pair cap fired, counting stage-3 pairs and not documents.
    A second return value rather than a key on a document, because the cap is a property of
    the wave and Phase 7 has no other carrier for it.
  - `merge.report(clustered: list[dict]) -> list[dict]` — the human-readable side, derived
    from `merge.cluster`'s documents and never a second clustering: one entry per cluster,
    `{"survivor": "<canon key>", "members": ["<canon key>", ...], "evidence": [<the
    survivor's merge-evidence rows>], "won-by": "url"|"pointer"|"claim"}`, where `won-by`
    names which of the three stages below folded the cluster — plus one optional key,
    `"skipped": "cjk"`, copied onto the entry from the survivor's own `merge-skipped` field
    and present exactly when that field is. Declared here and not only in the `merge.json`
    shape below, because that file's `clusters` value **is** this list.
- `merge.py --run <run-id> --wave <nn> --shelf <shelf> [--apply]` — prints `merge.report`'s
    entries; `--apply` rewrites the wave's payloads in place.
  - `<shelf>/runs/<run-id>/waves/<nn>/merge.json` — **both shapes in one file**, because two
    consumers read different things from it:
    `{"clusters": <merge.report's list>, "docs": <merge.cluster's documents>}`, plus two keys
    written **only** by the two "When it does not work" branches that produce them and absent
    otherwise — `"capped": {"kept": <int>, "dropped": <int>}` at the top level, from
    `merge.cluster`'s `stats["capped"]`, and `"skipped": "cjk"` on the **cluster** entry in
    `clusters`, per-cluster because G12 decides per cluster. They
    are declared here because a branch recording a fact into a file whose shape does not hold
    it has recorded nothing. `merge.py` and any human read `clusters`; `docs` is what
    `--apply` writes back into the wave's payloads and is the only place `merged-from` /
    `merged-into` exist before Phase 7's widened whitelist carries them into `new.json`.
    **Phase 8's check (1) reads `new.json`, not this file**, and so does its pick-reach test:
    the documents here carry no `key` yet. Why each of those holds — the `run.py:1607` keying
    loop running after the 1556 merge call, and why neither optional key may be dropped on the
    wired path — is in `merge.md` § "merge.json, in full".

**How it merges**, in four stages, cheapest first — each written out with its citations and
edge cases in `_dev/plan/exsource-jev/merge.md`:
1. **URL identity, in code.** `canon.key` on `url`, then on `terminal-url`; two docs sharing
   either key are the same document and the merge is free. This is the layer exsource already
   has (`run.py:408 fingerprint_urls`, `:437 url_dup_of_known`), kept unchanged — the owner's
   「もちろんurlは前提だが」.
2. **Primary-source folding, in code.** Where doc A's `terminal-url` canon-keys to doc B's
   `url`, A is a pointer to B: B survives and A folds into it. **A's canon key** — not its
   `why` — goes on B's `merged-from`, because `merged-from` is a list of canon keys everywhere
   else in this plan and Phase 8's done-criteria (1) assertion looks each entry up as one; A's
   `why` is carried on B's `merge-evidence` row for that key. This is the 「そのさきを把握して
   そこからurl除去」 case, and it costs nothing because Phase 4 already resolved every
   `final_url`.
3. **Claim identity, by jev.** Only for the pairs the first two stages left apart. **Code
   blocks the candidate pairs first** — same row, overlapping title tokens, or published within
   14 days of each other — so the jev call count is bounded by the block, not by `n²`. Blocking
   in code is this plan's own choice, not the vendor cookbook's instruction; `merge.md` says
   what that source does and does not supply.
   Each surviving pair is one `jev match` call over the two claim spans, returning one of its
   own three decisions — `same`, `unclear`, `different`, unrenamed. On `unclear`, or on `same`
   under confidence 0.6, the pair is re-asked with the first 2000 characters of each
   `material.body` appended to the state. **A body path that does not resolve to a file is not
   an error**: the second call is then made with the claim spans alone and the pair's
   `merge-evidence` row records `read-body: false`, because a `cluster` that raised on a
   missing file would make the merge depend on disk state nothing downstream guarantees. That
   second call is the only **judgement** that reads a persisted body, and it is what makes
   Phase 4's persistence worth its disk. One other reader exists and is not a judgement:
   Phase 7b's `main_unread` leakage clause diffs the bodies against what main wrote —
   「残した材料を読むのは統合判定のjevだけ」 excludes main, not the gate.
4. **Survivor selection, in code.** Within a cluster the survivor is, in order: the
   `self-primary` doc; else the doc whose `url` another member points at; else the best grade;
   else the earliest `published`; else the lexically smallest canon key — a total order, so
   the result does not depend on input order and `test_merge.py` can assert it.

**What main receives**: one ranked list of survivors, each with `why` at or under 200
characters and a `merged-from` count. Main reads no body, no screenshot, no video (G6): the
material is opened by two machines and no person — stage 3, and Phase 7b's `main_unread`.

**Acceptance**, split by what decides it:
- **Code, on every run.** On `merge-cluster.json` the X post that points at a paper folds
  into the paper (stage 2, no jev call), the unrelated doc merges with nothing, the `cjk`
  pair stays separate with `merge-skipped: "cjk"` on its survivor and `skipped: "cjk"` on
  `merge.report`'s entry for it, the survivor set does not change when the input order is
  reversed, and every jev call the run made is in the run dir's `api-calls.jsonl`.
- **Judgement, deterministic in the tests.** `test_merge.py` stubs `jev match` at each of
  its three decisions and asserts that `same` collapses the eight docs to five survivors
  with a `same`-scored `merge-evidence` row, `different` leaves them apart, and `unclear`
  takes the body call once and then leaves them apart. Under each of the three it also
  asserts **order stability** — `cluster(docs)` and `cluster(list(reversed(docs)))`, each
  over a freshly loaded copy of the fixture, return the same set of survivor urls. This is
  the only place order stability is decided, because with the stub the answer for a pair
  is fixed and the property is about the code; the live block below reports it and cannot
  enforce it.
- **Judgement, live and reported.** The same three properties are checked against one
  real `jev match` over the fixture's two differently-worded claims. They print
  `MERGE-LIVE-UNCERTAIN` rather than failing the phase: one model answer on one pair is
  not this phase's deliverable, and Phase 8 measures the merge on a real run.

**Validation**: `bash _dev/plan/exsource-jev/checks/phase6.sh` — its last line is
`PHASE6-PASS` and its exit status is 0. It calls `cluster` twice, the second time over the
reversed input, which is what makes the survivor rule's totality checkable rather than
asserted.

**Escalation**: none. An inconclusive pair stays unmerged, which is the safe direction: a
duplicate that survives costs main one line, a wrong merge loses a document.

**When it does not work**:
- A pair is still `unclear` after the body call — genuinely adjacent, not identical →
  they stay separate and the survivor's `merge-evidence` records the `unclear` edge with
  both keys, so the ranked list can show them adjacent without claiming they are one.
  Visible condition: the second call's decision is `unclear` too.
- The blocking step leaves more than 400 pairs in a wave → keep the **400 pairs with the
  highest title-token overlap, cross-source pairs first**, and drop the rest; `merge.json`
  records `capped: {"kept": 400, "dropped": <n>}` at the top level, the shape Produces
  declares. 400 pairs is about $0.02 at the row's own body sizes, so the cap is about latency,
  not cost. **Not** "tighten the block to same-row pairs only": that removes every
  cross-source comparison, and done_criteria (1) is exactly a fold between two documents
  sharing neither a link nor a source row, so it would leave the run unable to demonstrate the
  criterion it exists for. Visible condition: `merge.py` prints the pair count before calling
  jev.
- A cluster's claims are all CJK (G12) → stage 3 is skipped for that cluster and the docs
  stay separate; that cluster's entry in `merge.json`'s `clusters` carries
  `"skipped": "cjk"`, the shape Produces declares — on the cluster and not on the file,
  because another cluster in the same wave may be judged normally. Visible condition: the row id
  starts `chinese-` or `japanese-`, or the claim is over 30% CJK codepoints.
- The concrete-claim regex misses a claim naming an artefact rather than a number (`出荷物名`
  — a release name, a model id, a repository) → the regex carries an artefact-name alternative
  beside its numeric one (`[A-Za-z][\w.-]*\s*v?\d+(\.\d+)*` and `gh:[\w.-]+/[\w.-]+`), so a
  claim whose only concrete content is a shipped name still counts as concrete. Visible
  condition: `claim_substantive` (Phase 3) passes but the claim carries no digit.
- `material.body` is missing for one member of a pair (its worker died) → stage 3 runs on the
  claims alone and the pair's `merge-evidence` row carries `read-body: false`, which is the
  field that shape declares. Visible condition: the path does not exist.

---

### Phase 7: wiring — the wave order, the jev bind, and the terms lift

**Targets**:
- modify `~/.claude/skills/exsource/scripts/dispatch.py` (the bind→runtime chain at 713-756;
  `BIND_TOOLS` at 83-88) — **three edits, not one**, each with its before/after and its evidence
  in `_dev/plan/exsource-jev/wiring.md` § "dispatch.py: three edits, not one": (1) the argv
  branch — `BIND_TOOLS["jev"] = "jev_browser"` and a `bind == "jev"` arm shelling `jevworker.py`,
  still reading `effective_bind()` (446-450) so a row pinned to grok by `--bind` still reaches
  grok; (2) line 766 becomes `env = (jevenv.worker_env() if bind == "jev" else worker_env())`,
  because `dispatch.worker_env`'s tail calls `gh_token()` (`dispatch.py:174-190`) — `gh auth
  token`, the gh CLI the constraint names — before **every** worker launch, on a path
  `no_foreign_api` cannot see because nothing writes it to `api-calls.jsonl`; (3) lines 767-768,
  `env["HOME"] = isolated_home(...)`, are skipped for `bind == "jev"`, keeping the real `HOME`,
  without which the worker re-downloads the browser `JEV_BROWSER_SKIP_BROWSER_DOWNLOAD` told it
  not to and fails at launch. `test_wiring.py` asserts all three.
- modify `~/.claude/skills/exsource/scripts/run.py` — **eight edits**, each written out with its
  before/after in `_dev/plan/exsource-jev/wiring.md` (read, not created here) § "run.py: the eight
  edits" and § "run.py: wave order, the two changed lines". Call site and invariant, each:
  1. `cmd_wave`'s wave-0 row filter (1272-1273) becomes
     `wanted = {r["id"] for r in sources if r.get("wave") == 0} or {"shelf"}`, so wave 00 reaches
     `web-chatgpt` (G16) while a table with no `wave` field — `sources.legacy.json` — runs wave 0
     exactly as today, unchanged by construction rather than by a flag.
  2. `if wave_n == 0: continue` becomes the first statement of `chase_prep`'s loop (1397), so
     wave 0 generates leads without firing a chase worker per pointer (G16).
  3. **`<run_dir>/x-leads.json` is folded in after `chase_prep`'s loop ends, not inside it** —
     a synthetic `lead_only` prep appended to `chase_prep` for `community-x-chase`, the one place
     `x-leads.json` enters a run (G17), its leads becoming pointers with `from-post: "owner"`.
     Inside the loop it could never fire: that loop is `for row in to_dispatch:` (1397),
     `cmd_wave` excludes partners (1283-1284) and stubs beside them, `community-x-chase` is a
     partner and G19 makes `community-x` a stub (measured 2026-09-25).
  4. **that prep's chase documents are appended to `candidates`, not swapped into it.** The
     absorber (1490) replaces an existing `needs-chase` document per pointer and an owner
     lead has none, so without this arm the chase runs and its documents are discarded.
     Owner's ruling 2026-09-25, option A: G19 stands and `run.py` gains the arm.
  5. `merge.cluster` is called on the statement after `candidates = replaced` (1556) — after the
     chase replacement loop ends and before the keying loop at 1606, so the merge keys reach
     `new.json`. It returns **every** document it was handed, the same objects, so identity is
     the `(sid, doc)` pairing and no `source` is invented. The wave's report goes to
     `waves/NN/merge.json` in the shape Phase 6 declares.
  6. `format_doc_section`'s claim line (743) takes the doc's own `claim` with the old expression
     as fallback. `cmd_adopt` reads the shelf row's `claim` off that very line (2243), so without
     it the row carries the composed `why` while the doc carries the claim span, and
     `main_unread` clause 2 BLOCKs this phase's own Acceptance run.
  7. `cmd_rank` (1734-1740) reads a `live` list that skips `merged-into` documents, while
     `new_obj["docs"]` still writes the full list back. A folded doc still gets a `ranking.json`
     entry — `check_ranking_consistent` requires one — carrying `"status": "merged"`, which
     `rebuild_ranking` (1011-1012) and `cmd_adopt` (2235) both partition on: tail, never
     adopted.
  8. the `new.json` item whitelist (1615-1631) gains **eight** keys: Phase 4's `claim`,
     `material`, `self-primary`, `jev`, `extraction_problems`, plus Phase 6's `merged-from`,
     `merged-into` and `merge-evidence`. A key this list omits dies at the wave boundary, and
     every check downstream then reads nothing.
- create `~/.claude/skills/exsource/scripts/jevterms.py` and
  `~/.claude/skills/exsource/scripts/tests/test_jevterms.py` (the wave 0 → wave 1 lift)
- create `~/.claude/skills/exsource/scripts/runhelp.py`
- create `~/.claude/skills/exsource/scripts/tests/test_wiring.py`
- modify the `SOURCES_PATH` constant in all **four** scripts that define one: `run.py:20`,
  `dispatch.py:21`, `gate.py:17`, `brief.py:15` (verified 2026-09-22). `run.py` shells `brief.py`
  every wave, so missing it renders briefs from a table the run was not dispatched against;
  missing `gate.py` gates it against the wrong table.
- create, in the **real** shelf `~/Projects/exsource-shelf`: the wired smoke's own
  `runs/<smoke id>/` tree, the `rows/<id>.json` its `adopt --wave 01` writes there, and the
  `index.md` lines those rows add. The real shelf on purpose: the four checks Phase 7b adds read
  `rows_for_run` and `index.md`, and a scaffolded temp shelf would prove they pass over an empty
  directory. G7's staging rule governs it — `git add runs/<run-id>`, then in adopt `index.md`
  plus each touched `rows/<id>.json`, never `git add -A`, `git add rows`, `git clean`,
  `git stash`, or `git checkout` of a path this session did not write.

**Interfaces**:
- Consumes: `<run_dir>/x-leads.json` — **written by the owner, not by any phase** (Phase 8
  Targets), a JSON array of objects each with a required `url` and nothing else required, absent
  on an ordinary run and then `load_json_optional`'s `[]`; `jevworker.py`'s CLI (Phase 4);
  **both** of Phase 6's entry points —
  `merge.cluster` for the documents and `merge.report` for the human-readable clusters,
  because `waves/NN/merge.json` is the pair `{"clusters": <merge.report's list>, "docs":
  <merge.cluster's documents>}` and a phase that called only `cluster` would write a file
  whose `clusters` key is empty; `jevenv` (Phase 1); the row fields `bind: "jev"` and
  **`wave: int`** (Phase 2 — the wave-0 filter above reads `wave`, so it is as load-bearing
  here as `bind`); the document keys Phase 4 puts on a doc — `claim`, `material`,
  `self-primary`, `jev`, `extraction_problems` and `source` — which are what edit 8 carries
  across the wave boundary; and six more the two helpers read, `title`/`url`/`why` for
  `jevterms.py` and `grade`/`published`/`merged-into` for `runhelp.py write-order`. Why Phase 4's
  `master` is deliberately **not** a ninth key: `wiring.md` § "run.py: the eight edits".
- Produces:
  - `dispatch.py` keeps its existing `chatgpt` bind branch **unchanged and reachable** (G15):
    `web-chatgpt` is wave 0's lead generator and is still dispatched. Only `web`, `x`, `shell`,
    `mixed` stop being reached, no row binding to them; nothing is deleted.
  - the `jevworker.py` argv, in both forms, is in `wiring.md` § "dispatch.py: three edits, not
    one". Two things bind here: **`--queries` and `--pointers` are alternatives and exactly one is
    required** (`jevworker.py` exits 2 `QUERIES-OR-POINTERS` otherwise), and **both files already
    exist** — `run.py:1314-1316` and `run.py:1449` write them before the job is built, the second
    including the `lead_only` prep's — so the branch passes paths and writes neither. It must
    **not** import `source_queries` from `run.py`: `run.py:52` imports `dispatch` at module load,
    so the reverse import is circular.
  - `jevterms.py --wave0 <waves/00 dir> --question <text> --base <the wave-01 base query file
    `runhelp.py write-queries --wave 01` just wrote> --out <file>` — the lift, and the one place
    G13's boundary is enforced in code. Four properties bind the rest of the plan; the two named
    input files, the four literal regexes, the typed question's wording, the output shape and its
    three forbidden keys are all in `wiring.md` § "jevterms.py: the wave 0 to wave 1 lift".
    **The input is named, not "the returned text"**; candidate terms are cut out of it **by regex,
    never generated**, so no string jev produced reaches the file; the output is `--base`'s items
    unchanged first, so the lift is **additive by construction** (G16) and a wrong term cannot
    cost recall; and both input files missing means zero terms, G16's `wave0-absent` mode and not
    an error.
  - `runhelp.py write-order --shelf <shelf> --run <id> --wave <nn> --out <file>` — the order
    file `run.py rank --order` requires, a JSON array of document keys, written in code and not
    chosen by main, so every run is ranked by the same total order: grade `A`/`B`/`C`, then
    `published` descending with undated last, then the canon key. **A `merged-into` document is
    omitted**, the one place the merge reaches what main receives.
  - `runhelp.py write-queries --shelf <shelf> --run <id> --wave <nn> --out <file>` — a wave's
    query file in the shape `run.py queries` validates, `shared` holding **objects, not
    strings**, no `site` and no `since` key.
  - `runhelp.py write-study --shelf <shelf> --run <id> --wave <nn>` — fills the `study.<lang>.md`
    placeholders `rank` wrote from `templates/study.md` (`run.py:882-897`) out of the ranked
    survivors' own claim spans, in code, opening no material path (G6). Run **after `rank` and
    before `qa`**: `gate.py`'s `study_present` stops blocking once `qa.md` exists (`:748-753`),
    so after qa the contract cannot be asserted at all. All three shapes, and the three
    rejections they avoid: `wiring.md` § "runhelp.py: write-order, write-queries and
    write-study".
  - `SOURCES_PATH` in each of the four scripts becomes
    `Path(os.environ.get("EXSOURCE_SOURCES") or ROOT / "reference" / "sources.json")`. Unset,
    today's behaviour exactly; set, it selects an alternate table — how a run is made against
    `reference/sources.legacy.json` without reverting this plan's edits, and how a test points the
    four scripts at a fixture. `test_wiring.py` asserts all four read the override.
  - **the smoke run's id**, printed by this phase's Validation as `SMOKE-RUN <id>` on its own
    line. Phase 7b takes it as its argument: its four gate checks are asserted against this
    very run, and re-deriving the id from the date picks the wrong one on a two-smoke day.

**Acceptance**: one wired run — `new` through `adopt` on a single class — completes, leaving a
`waves/01/new.json` with documents and at least one adopted `rows/<id>.json` in the real shelf,
**and** an `x-leads.json` planted before wave 1 reaches `new.json` as a document whose `source`
is `community-x-chase` — edits 3 and 4, which nothing else in the plan exercises. This phase
builds its own run rather than reusing Phase 4's smoke, which calls `jevworker.py` directly and
has no `new.json` and no adopted row: Phase 7 is the first phase at which a real run is
possible, being the phase that wires the worker into `dispatch.py`.

**Validation**: `bash _dev/plan/exsource-jev/checks/phase7.sh` — its last two lines are
`SMOKE-RUN <id>` and `PHASE7-PASS`, and its exit status is 0. Hand that id to Phase 7b. Inside
it, `write-study` then `gate.py check study_present` run between `rank` and `qa`, in that order
and not after qa, for the reason the Produces entry gives.

**Escalation**: none — both empty-smoke causes have a named re-run below, and only exhausting
both is a hole.

**When it does not work**:
- `PHASE7-FAIL: <id> adopted no row` → the smoke ran and `adopt` wrote nothing, which has
  exactly two causes, each with its own re-run of the same script. Both are read off the run's
  `waves/01/new.json`, so the executor does not have to guess which one happened:
  - every doc carries `seen-in-shelf: true` — the shelf already holds these hits, which is
    what an earlier smoke on the same question leaves behind. Re-run with
    `Q="browser agent benchmark 2026" bash _dev/plan/exsource-jev/checks/phase7.sh`, a question
    no shelf run has used; `Q` and `CLASSES` are the script's two overridable variables.
  - every doc's `grade` is `C` — nothing reached the B that adoption requires. Re-run with
    `CLASSES=literature,code-github bash _dev/plan/exsource-jev/checks/phase7.sh`: a repo hit is
    graded off a clone rather than a search fragment and reaches B where a fragment cannot.
  Neither is an escalation and neither weakens a check: Phase 7b's four planted negatives need
  one real adopted row to plant against, and this entry says which re-run produces one. Both
  tried with the count still zero is a hole: report the two `new.json` summaries and wait.
- The `bind: jev` rows must ship before `jevworker.py` is ready → set **every** active
  `bind: jev` row's `status` to `"stub"` with a `skip-reason` of
  `jevworker-not-ready (<today>)`. This is a table edit, not one of the eight code edits, so
  the command sits here and not in `wiring.md`:
  ```bash
  python3 - <<'STUB'
  import json, pathlib, datetime
  p = pathlib.Path.home() / '.claude/skills/exsource/reference/sources.json'
  src = json.loads(p.read_text())
  hit = [r for r in src if r.get('bind') == 'jev' and r.get('status') == 'active']
  if not hit:
      raise SystemExit('no active bind:jev row to stub')
  for r in hit:
      r['status'] = 'stub'
      r['skip-reason'] = 'jevworker-not-ready (%s)' % datetime.date.today().isoformat()
  p.write_text(json.dumps(src, ensure_ascii=False, indent=2) + '\n')
  print('STUBBED', ' '.join(r['id'] for r in hit))
  STUB
  ```
  Every one of them and not a chosen one: the condition is that `jevworker.py` does not
  import, and under it no jev row can run, so the command selects them by their fields. The
  date is a JSON **value**, which is why this is a command: `$(date +%F)` inside the file
  would be stored as those nine characters. **The `partner` jev rows are left exactly as
  they are**, measured rather than omitted: `chase_prep` walks `to_dispatch` and reads the
  **naming** row's `chase` (`run.py:1397-1402`, read 2026-09-24), never the partner's
  status, so stubbing a partner would not stop one chase — and detaching the link is barred
  too, since `test_sources.py:63-64` asserts every `active` row carries a truthy `chase`.
  Nothing needs doing: a chase that cannot run is recorded rather than fatal, because
  `run_dispatch` calls `subprocess.run(cmd, check=False, …)` and returns
  `{"ok": False, "hole": "dispatch wrote no output for <id>", …}` (`run.py:603-618`).
  Stubbing the actives is still worth doing: it turns a row that would have produced a hole
  into a row the run skipped **on purpose**. Visible condition: `python3 -c "import
  jevworker"` raises, or `pytest $S/tests/test_jevworker.py` fails. **Do not set the row's
  `bind` back to `web`**: `effective_bind()` would send it to grok, and out_of_scope bars
  「codexとgrokを検索役に戻すこと」 — the slot bars the move itself, so a temporary revert is
  the forbidden thing done briefly. G15 remains: no active or partner row is left on a grok
  bind at the end of the plan, and a stub is not on one.
- Staging: this phase touches `~/.claude/skills/exsource`, which is **not** the shelf; G7's
  pathspec rules apply only to `~/Projects/exsource-shelf`, as the Targets above state.

---

### Phase 7b: the gate checks and the skill's own words

**Targets**:
- modify `~/.claude/skills/exsource/scripts/gate.py` — four checks, each registered in
  **both** `CHECK_NAMES` at line 40 and `CHECKS` at line 827: `gate.py all` iterates the
  tuple and `gate.py check` reads the dict, so a check in only one of them is silently never
  run by `all`. `http_status()` at line 262 is **removed**, not left unreferenced.
- modify `~/.claude/skills/exsource/SKILL.md` — three clauses, listed under Produces.
- create, as a genuinely throwaway shelf, the `mktemp -d` tree this phase's planted-negative
  block builds: a copy of Phase 7's smoke run and of its adopted rows, plus a copy of the
  material root, each broken in turn. It never receives an `adopt`, and nothing in it is
  staged.
- read `_dev/plan/exsource-jev/wiring.md` § "gate.py: the four checks" and § "SKILL.md: the
  sentences that change" (already written; a plan-side file in this repo, not created here)

**Interfaces**:
- Consumes: Phase 7's `SMOKE-RUN <id>` — the wired run these checks are asserted against,
  passed to this phase's Validation as its one argument; the eight document keys Phase 7's
  edit 8 carries onto `new.json`, which is what `main_unread` and `sources_fetchable` read —
  together with each document's `url`, `source` and `why`, which the two checks also read and
  which exist on every document today: `url` and `source` are the `sources_fetchable` join, and
  `why` is the span `main_unread` clause 2 measures main's own text against;
  `gate.check_claim_substantive` (Phase 3), which is not this phase's to write but sits in
  the same `CHECK_NAMES` / `CHECKS` registry — a phase that rebuilt either container instead
  of appending would silently drop it; and `jevenv.MATERIAL_ROOT` with its
  `EXSOURCE_MATERIAL_ROOT` override (Phase 1), which is how the planted `sources_fetchable`
  negative breaks a `.visit.json` without breaking the real one.
- Produces:
  - `gate.py`, four checks. Each is named here with what it BLOCKs on and the done criterion
    it establishes; `wiring.md` § "gate.py: the four checks" carries the file-and-line
    reasoning, the live-shelf censuses and the `SKIP non-jev` argument in full.
    - `no_foreign_api` — BLOCK when `<run>/api-calls.jsonl` names a binary outside
      `{jev-browser, jev, git}`, or is missing for a run with any `bind: jev` row.
      This is G1 made mechanical and it establishes done_criteria (3), but **only together
      with two things that close the gap at the source**: `jevenv.worker_env()`, which
      strips the keys so a foreign call has nothing to authenticate with (G3), and Phase 7's
      `dispatch.py` edit 2, which removes the one call this plan found that was both
      forbidden and unlogged. A check that read only the log would have reported zero
      foreign calls on a run that made one before every worker.
    - `main_unread` — three clauses, each reading a file that exists, because there is no
      transcript of main's own reads anywhere in this skill: (1) **shape** — BLOCK when any
      doc in `waves/*/new.json` carries a `body` or `text` key holding content rather than a
      path, and, on docs carrying a `jev` key only, when `why` exceeds 200 characters;
      (2) **provenance** — BLOCK when an adopted row's `claim` is not byte-identical to the
      `claim` on its `new.json` doc; (3) **leakage** — BLOCK when `waves/*/explain.md` or
      `waves/*/study.*.md` contains the material root path, or when prose main wrote
      contains a run of 200 or more characters appearing verbatim in any
      `<material>/**/*.md` of that run. Clause 3 is the one that catches a real read, and it
      is checkable only because Phase 4 persisted the bodies to compare against. It
      establishes done_criteria (2).
    - `sources_fetchable` — replaces `http_status()`, which does a `HEAD` then a `GET`
      through `urllib.request` on every adopted URL and is forbidden outright by G1. It
      reads the **wave record**, not the shelf row: `cmd_adopt` copies `claim` and `master`
      onto the row and not `material` or `jev`, so the visit path exists only on the wave
      doc, and the join is by `canon.key` from the row's `source-urls`. It BLOCKs when a
      selected visit **failed** — `status` in `{"error", "stuck", "timeout"}`, or
      `final_url` absent — testing the failure set rather than asserting a success spelling,
      because the success word is jev-browser's to choose. Liveness is established by the
      browser that actually read the page, not by a second fetch.
    - `wave0_unadopted` — G13 made mechanical. BLOCK when any row `rows_for_run`
      (`gate.py:117-126`) returns for this run carries `wave == 0`. A census of the live
      shelf on 2026-09-24 found 734 rows at wave 1, 201 at 2, 102 at 3, 35 at 4, 13 at 5, 9
      at 6, 304 at `null` and **none at 0**, so the check starts from a shelf it already
      passes and any 0 it sees is this plan's own regression. `null` is not 0 and never
      BLOCKs.
    A doc carrying no `jev` key was not produced by a jev worker — every pre-plan row and
    every document of every historical run in the shelf — and for those `sources_fetchable`
    reports `SKIP non-jev` and does not fetch, the same rule governing `main_unread`'s
    clause 1 `why` arm and its clauses 2 and 3. Without it no historical run could ever
    `GATE PASS` again, and these checks are registered globally.
  - `SKILL.md`, three clauses, with the exact replacement text in `wiring.md` § "SKILL.md: the sentences that change":
    - step 3 (line 110) stops asking main to "fill each `claim:` line": `rank` fills it from
      the doc's own `claim` (Phase 3's span), and main writes only the commentary and the
      study guide's placeholders, **never opening a material path**. Without this edit the
      skill's own instructions still ask main to do what G6 forbids, and `main_unread` would
      BLOCK a run that followed them.
    - step 2 (line 109 — **not** 110, which is step 3; line 110 also contains the phrase
      "wave 00 is the shelf-only wave", so an executor sent to the wrong line edits the rank
      paragraph) stops saying "Wave 00 dispatches shelf only" and says it dispatches the
      `wave: 0` rows, `shelf` and `web-chatgpt`, and never chases.
    - step 5 (line 112) gains "**never on wave 00**, whose documents are leads, not findings
      (G13)". Without it an executor following the skill calls `adopt --wave 00`, which G13
      names as the whole fence.
    The source-table section documents `bind: jev` with **all seven** row fields Phase 2
    adds, named: `query-url`, `query-url-alt`, `jev-task`, `jev-task-doc`, `candidates`,
    `record` and `wave` — every one required on an `active` row. Seven, not six and not
    nine: G17 and G20 took `storage-state` and `headed` out of the vocabulary before this
    phase ever wrote them down.

**Acceptance**: `gate.py all` on Phase 7's smoke run prints a PASS line for each of the four
new checks by name, and its own exit status is 0 — a BLOCK on some *other* check still fails
this phase, because a phase that shipped a run the gate rejects has not wired the gate. In a
throwaway copy of that run, a planted fault makes each of the four BLOCK in turn, and the
unplanted `wave0_unadopted` still PASSes on the real shelf.

**Validation**: `bash _dev/plan/exsource-jev/checks/phase7b.sh <the id Phase 7 printed>` —
its last line is `PHASE7B-PASS` and its exit status is 0. It plants each fault in a
`mktemp -d` copy, so the shelf's own run file and rows are never edited, and those planted
negatives are what distinguish a check that passes from a check that cannot fail.

**Escalation**: replacing `http_status` removes the liveness check `d-ah-20260909-002`
added. If `sources_fetchable` cannot be made to cover the same ground — specifically if the
`SKIP non-jev` share of a run's adopted docs is large enough that the check decides nothing
— that is a hole: report the skipped count and the two options (migrate those docs' liveness
to a one-off browsed sweep, or accept the check as jev-only) and wait. Do not restore the
HTTP fetch: it is the one thing said #11 forbids by name.

**When it does not work**:
- `gate.py all` BLOCKs `wave_records`, `ranking_consistent` or `stop_recorded` on the smoke
  run → those are the sweep's own bookkeeping, not this plan's: rank the wave,
  `qa --wave <nn> --continue`, then `qa --wave <nn> --stop --by planner`. Measured on
  `r-20260922-exsource-jev`, which went from three BLOCKs to `GATE PASS decisions=1` by
  exactly this route. Visible condition: the BLOCK names one of those three checks.
- `main_unread` clause 3 finds no persisted body to compare against (a legacy run, or a run
  whose material root was cleaned) → the clause reports `SKIP no-material` and clauses 1 and
  2 still run. Visible condition: `jevenv.material_dir(run_id, …)` holds no `.md`.
- `PHASE7B-FAIL: no run <id> in <shelf>` → the id handed over was not Phase 7's, or its run
  directory was moved. Re-read the `SMOKE-RUN` line from Phase 7's output; do not select the
  newest directory under `runs/`, which is how a different session's run gets gated instead.
- Staging: the throwaway shelf is never staged, and the real shelf follows G7 exactly —
  `git add runs/<run-id>`, and in adopt `index.md` plus each touched `rows/<id>.json`.

---

### Phase 8: the proving run — the owner's picks against what the run reached

The done criteria are not "it runs". Three of the four are read off one run's own logs; the fourth
is read against a list the owner writes **before** the run, by hand, from their own search. This
phase produces that evidence and is the phase that can fail the whole plan. Nothing here compares
this run against another run: the owner replaced that frame on 2026-09-24 (「変えよう.私が実際にざっと検索してみる」).

**Targets**:
- create `~/.claude/skills/exsource/scripts/verdict.py`
- create `~/.claude/skills/exsource/scripts/tests/test_verdict.py`
- create `~/.claude/skills/exsource/scripts/tests/fixtures/picks/` — three files: `ok.json`
  (one pick per bucket, so a stub that always passes and one that always fails both die),
  `bad-row.json` (a `row` naming an id absent from the table), `bad-shape.json` (no `why`)
- create `<repo>/_dev/plan/exsource-jev.verdict.md` — the report, committed beside this plan
- create, in the real shelf `~/Projects/exsource-shelf`, **one** run: `runs/<run-id>/`, a full
  two-wave tree, the `rows/<id>.json` its `adopt` writes, and the `index.md` lines those rows
  add. This is the phase that writes to the owner's real shelf, and G7 governs how:
  `git add runs/<run-id>`, then in adopt `index.md` plus each touched `rows/<id>.json`, never
  `git add -A`.
- written into `runs/<run-id>/` **by the owner, not by this phase**, after `run.py new` has
  created the directory and before the first wave: `owner-picks.json` and `x-leads.json`
- written into `runs/<run-id>/` by `verdict.py`: `verdict.json` and `table-gaps.json`
- read, not written: `_dev/plan/exsource-jev/verdict.md` (the owner's two file shapes, the
  coverage argument, the three `run.py` CLI facts) and `checks/phase8.sh` + `checks/report.sh`,
  the Validation's two commands

**Interfaces**:
- Consumes:
  - From the shelf: **nothing pre-existing**. No historical run is read, no baseline table is
    dispatched, and `reference/sources.legacy.json` is not opened here. The one run this phase
    makes is the whole of its evidence.
  - From the owner, at the moment this phase starts: the **question string**, the **genre** and
    the **`--since` date** they searched under, as the shell variables `Q`, `GENRE` and `SINCE`
    the Validation refuses to run without. `Q` and `SINCE` are the owner's because the picks
    are; `GENRE` because `run.py new` requires `--genre` and this phase may not invent it.
  - From the owner, as files: `owner-picks.json` and `x-leads.json` (shapes in `verdict.md`).
    `x-leads.json` is read here only to compute the `handed` bucket; the run itself consumes it
    through Phase 7's `chase_prep` addition, which turns each line into a `community-x-chase`
    pointer.
  - Phase 1: `jevenv.log_call`'s `<run-id>/api-calls.jsonl`, for its `binary` field only, and
    `jevenv.material_dir` — not to read material, but because check (2) asks the gate whether main
    read any and the gate resolves the path through it.
  - Phase 2: `reference/sources.json`, for the set of row ids and each row's `status` — whether
    an id the owner wrote exists, and whether it is a row a run can reach. Nothing else.
  - Phase 4: on every document, `url`, `terminal-url`, `source` and `master.shipped`.
  - Phase 6: on every survivor, `merged-from` and `merge-evidence`, the latter for its `stage`,
    `independent` and `score` fields — check (1) is one lookup over them.
  - Phase 7: the `EXSOURCE_SOURCES` override in all four scripts, and `runhelp.py`'s
    `write-order`, `write-queries` and `write-study`, `jevterms.py`. Phase 7b: **all four** gate
    checks — `verdict.py` names `no_foreign_api` and `main_unread` for checks (2) and (3), and
    the Validation's `gate.py all` runs `sources_fetchable` and `wave0_unadopted` beside them,
    plus Phase 3's `claim_substantive`, which is registered in the same `CHECKS` table and so
    runs under `all` whether this phase names it or not. `verdict.py` reimplements none of
    them: it runs `gate.py check <name>` and reads the first token of the line.
  - `canon.key` and `canon.project_key` (existing, unmodified), the whole of what 「同等」 means
    below.
- Produces:
  - `<run-id>/verdict.json` — the four verdicts and the run's overall pass; shape in `verdict.md`.
  - `<run-id>/table-gaps.json` — the 指摘: the owner's picks that no row in the table was expected
    to reach, each carrying the owner's own three fields and nothing added.
  - `exsource-jev.verdict.md` — the same content as a table, for the owner to read.

**The two files the owner writes.** Both live in the run directory, both are plain JSON arrays,
and both are written **by hand** — a list an executor helped assemble is not the independent
judgement done_criteria (4) asks for. Shapes, the coverage argument and the error case are in
`verdict.md` § "The two files the owner writes, in full"; what binds the rest of this phase:

- `owner-picks.json` — one object per page the owner judged excellent, four non-empty string
  fields: `url`, `site`, `why` (the three the frame names) and `row`, the owner's answer to
  「この件はどのソース行が拾うべきだったか」 — either an `id` present in `reference/sources.json`, or
  the literal `"none"`. **The machine never decides coverage**: it does not test the url's domain
  against a row's `route`. A `row` that is neither `"none"` nor an id in the table is an
  **error** — `verdict.py` exits 2 with `BAD-ROW-ID <value>` and writes nothing, a typo falling
  through to `"none"` being a pick moved out of the denominator.
- `x-leads.json` — the urls the owner found on x by hand (G17), urls only, no `site` and no `why`:
  these are leads for the run to follow, not pages being judged. An empty array is valid.

**The three buckets, in this order.** Order is load-bearing: a pick can satisfy two, and the
first match is where it lands.

1. **`handed`** — the owner gave the run this pick: `canon.key(pick["url"])` equals the canon key
   of an `x-leads.json` url, or both `canon.project_key`s are non-`None` and equal. It is
   **excluded from the denominator and from `table-gaps.json`**, per done_criteria: 「渡したもの
   に到達したのは当然なので数に入れない」 — counting it scores the run on the owner's own work.
2. **`gap`** — `row == "none"`. Copied into `table-gaps.json` with `url`, `site` and `why`
   **byte-identical** to the owner's and nothing else: no grade, no suggested row, no note. The
   指摘, produced by moving three strings between files without opening the page (G6).
3. **`graded`** — everything else. This is the denominator. Picks are deduplicated by
   `canon.key` first: two picks naming the same page are one item.

**What 「到達した」 means, exactly.** A `graded` pick is reached when **any** document in **any**
`waves/NN/new.json` of the run satisfies at least one of five tests — same `canon.key`, same
`canon.key` through `terminal-url`, equal non-`None` `canon.project_key`s, the pick's key inside
`merged-from`, or the pick's key matching `master.shipped`. Each written out with the half of
「同等」 it covers: `verdict.md` § "The five reach tests".

**Documents, and not adopted rows.** A run scored on `gate.rows_for_run` is penalised for
agreeing with the shelf, because `seen-in-shelf` appends to an older row and creates none.
`new.json` holds every document the wave produced, adopted or not, so the reach of a run is
read there and nowhere else — the two citations are in `verdict.md` § "Documents, and
not adopted rows — the two citations".

**The four checks**, each one line of `verdict.json`:

1. **`one_merge_independent`** — at least one survivor carries a `merge-evidence` row with
   `stage: 3`, `score: "same"` and `independent: true`: done_criteria (1) 「互いにリンクも出典も
   無い2件が1件に統合されている」, with the three independence tests already applied by the
   function that had both bodies (Phase 6). A `stage: 1` or `stage: 2` fold does **not** satisfy
   it — those fold on a url relation, the case the criterion exists to exclude.
2. **`two_main_unread`** — `gate.py check main_unread` prints `PASS`.
3. **`three_no_foreign_api`** — `gate.py check no_foreign_api` prints `PASS`, and
   `verdict.json` records the distinct `binary` values in `api-calls.jsonl` so the report can
   show them. Expected: a subset of `{jev-browser, jev, git}`.
4. **`four_picks`** — every `graded` pick is reached. **One miss fails.**

**`verdict.py`'s contract** — the full CLI and the `verdict.json` shape are in `verdict.md` §
"verdict.py: the CLI and the verdict.json shape". What binds here: `verdict.py --shelf <dir>
--run <run-id> [--out <file>] [--precheck]` writes `verdict.json` and `table-gaps.json` into the
run directory, prints one line per check, and exits **0** when all four pass, **1** when any
fails, **2** on malformed input, **3** on a `--precheck` stub row. `four_picks` carries `graded`,
`reached`, `missed`, `handed` and `gaps`; `missed` entries carry `url`, `row` and `site` and no
`why`, a miss list not being the 指摘.

**When `owner-picks.json` is absent**, `verdict.py` prints `NO-PICKS <run-id>`, writes nothing
and exits **0** — the frame's 「この照合は一覧が置かれたrunだけで動き、置かれていないrunは今まで
どおり終わる」, and why an ordinary run is unaffected by this phase existing. This phase's own
Validation requires the file: the proving run is the run that has one.

**The run shape**: `run.py` has no one-shot sweep command, so the sweep is its subcommands in
order, exactly as an ordinary run issues them, with `EXSOURCE_SOURCES` pointing at the edited
table (Phase 7). Three CLI facts the sweep block depends on, written out with their line
citations in `verdict.md` § "The run shape: the three CLI facts": `run.py new` takes **no
`--run`** and derives `r-<local date>-<target>`, so `--target jev-proving` fixes the id and a
`date -u` computation looks in the wrong directory for one hour a day; **`--classes` is omitted
on purpose**, because omitting it selects every `active` row in the table `EXSOURCE_SOURCES`
names and a written-out list goes stale the moment Phase 2's `measure.py --apply` stubs a row;
and **`run.py wave` takes no `--wave`** — `adopt` is the one that does, and it is called on
**wave 01 only** (G13, enforced by Phase 7b's `wave0_unadopted`).

**Validation**: two commands, in order. `bash _dev/plan/exsource-jev/checks/phase8.sh`, last
line `VERDICT-OK` at exit 0 — it asserts `four['graded'] > 0`, an `owner-picks.json` whose every
pick were `"none"` or `handed` giving an empty denominator that passes vacuously. Its sweep runs
`runhelp.py write-study` and `gate.py check study_present` between `rank` and `qa` on each wave,
in that order for the reason Phase 7's Produces gives. Then, after
main writes the report, `bash _dev/plan/exsource-jev/checks/report.sh "$RD"
_dev/plan/exsource-jev.verdict.md`, where `$RD` is **the path `phase8.sh` printed as
`VERDICT-RUN <path>`** on its own last line — the same handoff shape as Phase 7's `SMOKE-RUN`,
because an angle-bracketed run-directory name would be both a placeholder and shell redirection. Last line
`REPORT-OK` at exit 0. The second command exists because the report is a Target written
**after** `phase8.sh` passes, so that script cannot see it. It decides the property the frame
asks of the report — that main **moved** strings rather than writing them (G6): every url named
is already in `verdict.json` or `table-gaps.json`, **every gap appears whole** (its `url`,
`site` and `why`, each byte-identical), the four check names and the four counts are present,
and every `missed` url is listed.

**Then main writes `exsource-jev.verdict.md`** from `verdict.json` and `table-gaps.json` alone —
the four verdict lines, the pick counts, the `missed` list when there is one, and the gap entries
as the owner wrote them. Main opens no material file, no screenshot, no page (G6).

**Escalation**: two, and both are the owner's — both are about the done criteria, not the plan.

1. **A `graded` pick is unreached.** done_criteria (4) failing, and the frame says one miss is
   a failure. Report the `missed` list — url, `row` and `site` per entry — and wait. The
   executor does **not** edit `reference/sources.json` to reach the page, widen a `query-url`,
   or suggest moving the pick to `"none"`: each turns the test into something the plan graded
   itself on.
2. **A pick names a `row` that is a `stub`.** `verdict.py --precheck` reads `owner-picks.json`
   against the table **before** the sweep and exits 3 with `STUB-ROW <id> <url>` per such pick.
   Report and wait: the owner moves the url into `x-leads.json`, changes its `row` to `"none"`
   so it becomes a 指摘, or reopens the row — three answers, none of them an executor's to
   pick. Why `community-x` is the likely case is in `verdict.md` § "The stub-row escalation".

**When it does not work**:
- `owner-picks.json` or `x-leads.json` is absent → `phase8.sh` prints `VERDICT-PENDING` and
  stops with nothing spent. Place both files and run the **same** script again: on the second
  pass it finds the directory and skips `run.py new`, which is required and not a convenience —
  `cmd_new` dies `RUN-EXISTS <id>` on an existing run directory (`run.py:1079`). An existing
  directory alone is not enough to resume, so the script first checks that this run is **its
  own** — `question.json`'s `question`, `genre` and `since` against `Q`, `GENRE` and `SINCE` in
  the shapes `cmd_new` stored them — and refuses `VERDICT-HALFWAY` if `waves/00/new.json`
  already exists, rather than re-issuing `wave` and advancing a half-finished run.
- A pick's page has gone (moved, deleted, paywalled) between the owner's search and the run
  → it stays in the denominator and the run misses it. **Nothing opens the url to find out**:
  a direct GET is barred by G1 and reading the page is barred for main by G6. The miss is
  reported as a miss and escalation 1 hands the kind of miss to the owner (`verdict.md` §
  "Why the dead-url case is reported rather than checked").
- `table-gaps.json` is `[]` because every pick named a row → not a failure, and not evidence
  the table is complete either. The report says `gaps: 0` and nothing more.
  - Two picks canon-key to the same page → the denominator counts one and `verdict.py` prints
  `DEDUP <n>`. Visible condition: `four_picks.graded` is lower than the file's entry count.
- A wave produced no documents and `waves/NN/new.json` does not exist → that wave contributes
  nothing and the check runs over the waves that do. **No** wave writing one fails check 4 with
  every `graded` pick missed, the correct answer for a run that found nothing.
- No survivor carries a `stage: 3, independent: true` merge row → check (1) fails, with no
  alternative inside this plan and deliberately so: accepting a `stage: 1` or `stage: 2` fold
  would satisfy the criterion with exactly the case it excludes. Report it and let the owner
  decide whether to re-run under a question whose documents overlap more.
- `gate.py check no_foreign_api` prints `BLOCK` naming a binary → check (3) fails and the binary
  is in `verdict.json`. Do not filter `api-calls.jsonl` to make it pass; the log is the evidence.

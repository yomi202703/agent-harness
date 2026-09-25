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
  adopt --wave 00` is issued on either side of Phase 8, and Phase 7's `no_foreign_api`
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
  `jevctl@0.2.3` and `@jkudish/jev-browser@0.4.1`, both installed stock (verified
  2026-09-24: `npm root -g` is `~/.local/lib/node_modules` on this machine, and 0.4.1 is
  installed there now). This is the one target outside a repository and it is acceptable
  because nothing about it is local: the two version strings in this phase reproduce it
  exactly, and G18 patches nothing.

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
    `JEV_BROWSER_HEADED` is in there because `dist/navigate.js:260` treats the value
    `"1"` as headed, so a variable left set in the owner's shell would open a window for
    every worker of every row. Stripping it here means **no worker can ever run headed**:
    no row asks for one, and `worker_env` has no argument that would set it (G20).
  - `jevenv.STRIP_PREFIXES: tuple[str, ...]` = `("JEV_PASSWORD_",)`. `worker_env()`
    removes every name beginning with one of these as well as every name in `STRIP_KEYS`.
    The prefix form is required because `dist/password.js:readSecretFromEnv` accepts **any**
    `JEV_PASSWORD_*` name — an exact-name list cannot close it (measured 2026-09-23).
  - `jevenv.PIN_ENV: dict[str, str]` = `{"JEV_PROVIDER": "typesafe",
    "JEV_BROWSER_MODEL": "jev-latest", "JEV_BROWSER_SKIP_BROWSER_DOWNLOAD": "1"}`.
  - `jevenv.ALLOWED_BINARIES: frozenset[str]` = `{"jev-browser", "jev", "jevctl", "git"}`.
  - `jevenv.MATERIAL_ROOT: Path` =
    `Path(os.environ.get("EXSOURCE_MATERIAL_ROOT") or Path.home()/".local"/"state"/"exsource"/"material")`.
    Unset, it is the G5 path exactly. The override exists so a test can point the material
    root at a throwaway copy — Phase 7's planted negative for `sources_fetchable` breaks a
    `.visit.json` and must not break the real one.
  - `jevenv.material_dir(run_id: str, source_id: str) -> Path` —
    `MATERIAL_ROOT / run_id / source_id`, created with `parents=True, exist_ok=True`.
  - `jevenv.worker_env(base_url: str | None = None) -> dict[str, str]`
    — `os.environ` copied, every name in `STRIP_KEYS` removed, every pair in `PIN_ENV`
    set, then `TYPESAFE_BASE_URL` set to `base_url` when that argument is not `None`.
    There is **no** `headed` argument: no row asks for a window (G20), so the function has
    no way to produce one and the strip is the whole of it.
    `base_url` exists for one case and is `None` everywhere else: Phase 1's
    Apple-silicon local route serves the **merge** side only, because the MLX builds are
    text-only and Phase 4's browsing call sends a screenshot, and a single exported
    `TYPESAFE_BASE_URL` would send both sides to the same endpoint. With it, the browsing
    workers keep the hosted endpoint and the merge calls alone are pointed at the shim.
  - `jevenv.log_call(run_dir: Path, binary: str, argv: list[str], seconds: float,
    exit_code: int) -> None` — appends one JSON object per line to
    `<run_dir>/api-calls.jsonl`: `{"ts": <iso8601>, "binary": <basename of argv[0]>,
    "argv": <argv, tildified>, "seconds": <float>, "exit": <int>}`. Under an exclusive
    `fcntl.flock`, because the worker pool is concurrent. There is **no** `headed` field:
    an earlier draft carried one so Phase 8 could report which context `community-x` ran
    in, and that row is a `stub` now (G19). What replaces it is stronger than a record —
    the variable is stripped from every worker environment and no code path sets it, so
    "did any run go headed" is answered by this phase's fence and not by reading a log.
  - `jevenv.merge_base_url() -> str | None` — `os.environ.get("EXSOURCE_JEV_MERGE_BASE_URL")
    or `None` when it is unset or empty. It is read in the **calling** process, and the
    only caller is Phase 6's stage 3. `worker_env` copies the variable into a child like
    any other, where nothing reads it; what reaches a worker as an endpoint is
    `TYPESAFE_BASE_URL` and nothing else.
  - `jevenv.JEV_BROWSER_VERSION: str` = `"0.4.1"`, and
    `jevenv.jev_browser_is_pinned() -> bool` — resolves `jev-browser` with
    `shutil.which`, follows the symlink with `Path(...).resolve()`, walks parents until a
    `package.json` whose `name` is `@jkudish/jev-browser` is found, and returns whether its
    `version` equals `JEV_BROWSER_VERSION`. It reads a file and starts no process, so it is
    the same answer whether the install landed in the global prefix or in G18's
    `EACCES` fallback under the skill. `preflight()` calls it and adds the blocking reason
    `jev-browser on PATH is not @jkudish/jev-browser@0.4.1 (G18: npm i -g @jkudish/jev-browser@0.4.1)`
    when it is false — including when no `package.json` with that name is found above the
    resolved binary, which is the shape a hand-rolled shim on `PATH` would take.
  - `jevenv.KEY_NAMES: tuple[str, ...]` = `("TYPESAFE_API_KEY", "JEV_API_KEY")`.
    `worker_env()` reads the first of these that is set in the calling shell and exports
    the value under **every** name in the tuple, so the client finds it whichever it
    looks for. If both are set and differ, `preflight()` reports that as a blocking
    reason rather than guessing.
  - `jevenv.preflight() -> list[str]` — the empty list when `jev-browser` and `jev` are
    both on `PATH` **and** one of `KEY_NAMES` is set **in the environment**; otherwise one
    line per blocking reason. A key that `jev config` reports from the keychain or a 0600
    file is **not** enough and gets its own blocking reason,
    `TYPESAFE_API_KEY resolves from <source> but not from the environment; jev-browser
    reads only the environment (provider.js:18) — export it in the shell that runs this
    run`. Measured 2026-09-24: `jev auth status` prints one row per provider with its
    source (`env`, `keychain`, `file`, `none`) and a masked key, which is how the source
    is read without ever handling the value; on this machine that row reads `typesafe
    env`. The distinction is not cosmetic — the `jev` CLI resolves the keychain itself, so
    a keychain-only machine passes every `jev` call in this plan and fails every
    jev-browser one, which is the worst shape a preflight can let through. Its first run also prints which name and which source the key came from, so
    the name question is answered by measurement at execution time and never assumed.
- Install, once, pinned. Both binaries come from npm, stock, at the versions named here
  and nowhere else:
  ```bash
  npm i -g jevctl@0.2.3 @jkudish/jev-browser@0.4.1
  # Pinned, and proved rather than assumed. jev-browser 0.4.1's argument loop has no
  # --version (measured 2026-09-24: the cases are --format, --max-chars, --max-steps,
  # --max-seconds, --no-typing, --screenshot, --no-screenshot, --record, --help), so the
  # version comes from the installed package.json and not from the CLI.
  ROOT=$(npm root -g)
  for pkg in jevctl:0.2.3 @jkudish/jev-browser:0.4.1; do
    name=${pkg%:*}; want=${pkg##*:}
    got=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' \
            "$ROOT/$name/package.json") || { echo "INSTALL-FAIL: $name not installed"; exit 1; }
    [ "$got" = "$want" ] || { echo "INSTALL-FAIL: $name is $got, want $want"; exit 1; }
  done
  # On PATH, and the same copy the version check just read.
  for bin in jevctl jev-browser; do
    command -v $bin >/dev/null || { echo "INSTALL-FAIL: $bin not on PATH"; exit 1; }
  done
  python3 -c 'import sys; sys.path.insert(0, "'"$HOME"'/.claude/skills/exsource/scripts"); \
    import jevenv; sys.exit(0 if jevenv.jev_browser_is_pinned() else 1)' \
    || { echo "INSTALL-FAIL: jev_browser_is_pinned() is false"; exit 1; }
  echo INSTALL-OK
  ```
  Nothing is cloned, built or linked. The install is one line and the three checks after it
  are what a later phase relies on: the version is the pinned one, both binaries are on
  `PATH`, and `jevenv.jev_browser_is_pinned()` — the function every worker path consults —
  agrees with the shell about which copy that is.
**Acceptance**: `jevenv.preflight()` returns `[]` on this machine, and `worker_env()`
contains `JEV_PROVIDER=typesafe` and none of `STRIP_KEYS` even when those keys are set in
the calling shell — including `JEV_BROWSER_HEADED`, which must be absent from the returned
environment, there being no argument that could put it back (G20). `worker_env`'s
`base_url` argument sets `TYPESAFE_BASE_URL` in the returned environment when it is given
and leaves it exactly as the calling shell had it when it is `None`, and
`merge_base_url()` reads `EXSOURCE_JEV_MERGE_BASE_URL` or returns `None`.

**Validation**:
```bash
S=~/.claude/skills/exsource/scripts
python3 -m pytest -q $S/tests/test_jevenv.py \
  && OPENROUTER_API_KEY=sk-or-x ANTHROPIC_API_KEY=sk-ant-x GH_TOKEN=x \
     JEV_BROWSER_TYPE_API_KEY=x JEV_PASSWORD_X=x JEV_BROWSER_HEADED=1 python3 -c "
import sys; sys.path.insert(0, '$HOME/.claude/skills/exsource/scripts')
import jevenv
e = jevenv.worker_env()
bad = sorted([k for k in jevenv.STRIP_KEYS if k in e]
             + [k for k in e if k.startswith(jevenv.STRIP_PREFIXES)])
pre = jevenv.preflight()
# G3: the key must be exported under EVERY name in KEY_NAMES, all equal and non-empty.
# One arm and not two, because `preflight()` has already returned [] two lines below and
# preflight only returns [] when a KEY_NAMES name is set in the environment: a key that
# resolves from the keychain alone is a BLOCKING reason there, not an accepted source.
# That is not this plan's preference, it is jev-browser's: `dist/provider.js:18` (read
# 2026-09-24) throws `JEV_PROVIDER=typesafe but TYPESAFE_API_KEY is not set.`, and
# `dist/cli.js:62` states `Environment: TYPESAFE_API_KEY required`. The `jev` CLI reads
# the keychain itself; the browser does not, and this plan's workers are the browser.
# An earlier draft accepted a keychain-only configuration here, which passed the fence on
# a machine where no worker could have run.
import os
vals = {n: e.get(n) for n in jevenv.KEY_NAMES}
keyed = all(vals[n] for n in jevenv.KEY_NAMES) and len(set(vals.values())) == 1
# G18: PATH must be the pinned stock 0.4.1, and the check reads the package.json above
# the resolved binary rather than asking the CLI, which has no --version.
flag = jevenv.jev_browser_is_pinned()
# G20: headed stays off even though JEV_BROWSER_HEADED=1 is set in this very shell — that
# is what STRIP_KEYS is for, and it is the whole of the test now that no row asks for a
# window. A worker_env that merely copied the environment through would fail here.
headed_off = 'JEV_BROWSER_HEADED' not in e
# the endpoint split, both arms. A worker_env that accepted base_url and dropped it, or a
# merge_base_url that always returned None, would leave Phase 1's Apple-silicon route
# quietly sending every merge call to the hosted endpoint while this fence still printed
# PHASE1-PASS -- the same shape of miss the headed check above exists to close.
# `TYPESAFE_BASE_URL` is deliberately compared against the calling shell's own value and
# not against absence: the vLLM local route exports it, so absence is not the contract.
_before = os.environ.get('TYPESAFE_BASE_URL')
url_off = jevenv.worker_env(base_url=None).get('TYPESAFE_BASE_URL') == _before
url_on = jevenv.worker_env(
    base_url='http://127.0.0.1:3000').get('TYPESAFE_BASE_URL') == 'http://127.0.0.1:3000'
os.environ.pop('EXSOURCE_JEV_MERGE_BASE_URL', None)
mbu_off = jevenv.merge_base_url() is None
# the empty string is its own arm, because it is the one a bare os.environ.get() gets
# wrong: an exported-but-empty variable is how a shell leaves a name behind, and `''` as
# an endpoint is not None -- it is a base url of nothing, which fails at the first call
# rather than falling back to the hosted one.
os.environ['EXSOURCE_JEV_MERGE_BASE_URL'] = ''
mbu_empty = jevenv.merge_base_url() is None
os.environ['EXSOURCE_JEV_MERGE_BASE_URL'] = 'http://127.0.0.1:3000'
mbu_on = jevenv.merge_base_url() == 'http://127.0.0.1:3000'
os.environ.pop('EXSOURCE_JEV_MERGE_BASE_URL', None)
endpoint = url_off and url_on and mbu_off and mbu_empty and mbu_on
# and the flag must survive into the log line, because that line is the only record of it
# and Phase 8 reads the mode row off it. Round-tripped through a throwaway run dir rather
# than read off the signature: a log_call that accepted the argument and dropped it would
# pass every other check here and cost Phase 8 its G20 signal.
import json, pathlib, tempfile
rd = pathlib.Path(tempfile.mkdtemp())
jevenv.log_call(rd, 'jev-browser', ['jev-browser', 'run'], 0.1, 0)
# the line must carry exactly the five keys and no sixth: a log_call still writing a
# `headed` field would mean this phase was edited and its caller was not.
logged = sorted(json.loads(
    (rd / 'api-calls.jsonl').read_text().splitlines()[0]).keys()) \
         == ['argv', 'binary', 'exit', 'seconds', 'ts']
ok = (bad == []) and e.get('JEV_PROVIDER') == 'typesafe' and pre == [] and keyed and flag \
     and headed_off and logged and endpoint
print('FENCE-OK' if ok else 'FENCE-FAIL leaked=' + ','.join(bad)
      + ' keynames=' + ('ok' if keyed else 'MISSING') + '/env'
      + ' pinned=' + ('ok' if flag else 'NOT-0.4.1')
      + ' headed=' + ('ok' if headed_off else 'LEAKED')
      + ' logged=' + ('ok' if logged else 'LOG-KEYS-WRONG')
      + ' endpoint=' + ('ok' if endpoint else
                        'off:%s on:%s mbu_off:%s mbu_empty:%s mbu_on:%s'
                        % (url_off, url_on, mbu_off, mbu_empty, mbu_on))
      + ' preflight=' + '; '.join(pre))
" | tee /dev/stderr | grep -qx FENCE-OK && echo PHASE1-PASS
```
Expected: the last line of output is `PHASE1-PASS`. Any other outcome, including a
`FENCE-FAIL` line, fails the phase.

**Escalation**: the jev key is the owner's to create
(console.typesafe.ai/settings/keys) and to put where the run can see it. `jev auth`'s
keychain or 0600 file is enough for the `jev` CLI and **not** for jev-browser, which reads
`TYPESAFE_API_KEY` from the environment and throws without it (`provider.js:18`); so what
this phase asks the owner for is the key exported in the shell that runs the run, under
`TYPESAFE_API_KEY`. `worker_env()` copies it to every name in `KEY_NAMES` from there. That
is the one call to a human in this phase: the executor never writes a key into a file, a
record or the chat, and never reads one out of the keychain to print. Nothing else here
escalates.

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
  under G1 — and, in the keyless case, with step 3's placeholder, which is the line that
  lets a run with no hosted key past `preflight()` at all. The shelf holds the artefact: `hf:openjev/openjev` (shelf row
  `r-20260922-exsource-jev-hf-001`, grade A, lastModified 2026-09-21) ships bf16 weights
  plus `helper/shim.py` and `serve/SERVE.md` implementing a TypeSafe-shaped
  `POST /v1/systemone` (choice / noul / score), consuming `state.elements`, compacting and
  deduplicating identical DOM rows, and running questions with `SHIM_POOL=16`. Its card
  measures **84.0% on 10k text questions against hosted jev's 85.4%**, web next-action
  **87.4%** on unseen sites, and MiniWoB 39 tying hosted jev; FP8 and MLX builds are
  published beside it. The switch is the endpoint, not the provider enum: `JEV_PROVIDER`
  stays `typesafe` and `TYPESAFE_BASE_URL` is pointed at the local shim, the endpoint
  variable `jev config` reports as the active base URL in Phase 1's preflight output. No
  documentation file is cited for the endpoint **name**: the executor reads it off
  `jev config`, which is the one source that cannot be stale. The **procedure** is named
  here rather than left to that repo, because an alternative an executor has to go and
  design is not an alternative:
    1. `git lfs install` once, then
       `git clone https://huggingface.co/openjev/openjev ~/.local/src/openjev`. That url
       and no other: it is the row's own `source-urls[0]`, and the row records the
       exsource run cloning exactly this artefact
       (`path: ~/exsource-smoke/r-20260922-exsource-jev/…/raw/clones/openjev__openjev`).
       An earlier draft of this step wrote `git clone
       https://github.com/SargeDev/jev-shim` — a url **no shelf row names**; `SargeDev` is
       the org of rows `-hf-004`'s `hf:SargeDev/jev-gate-student-b`, and the two were
       conflated. G1 permits a repo clone, and an LFS fetch is part of cloning this repo:
       without `git lfs install` the bf16 weights arrive as pointer files and the shim
       starts on nothing.
    2. Serve it, with the two commands `serve/SERVE.md` gives. That file was **read
       2026-09-24 in the clone the shelf row already records** — the row's `path` points
       at a clone of this artefact that exists on this machine, so no fetch was needed and
       an earlier draft was wrong to say a direct GET was the only route to it. Its own
       words: "Three steps: download the weights, serve them with vLLM, run the helper in
       front of it. Every number in the model card was measured with exactly the flags and
       settings below. Change one and the numbers no longer apply." Its download step is
       `hf download openjev/openjev --local-dir openjev`, which this plan does **not**
       run — that is the Hugging Face CLI and G1 bars it; step 1's `git clone`, with
       `git lfs install` run first, is the permitted route to the same bytes. The shelf's
       own clone does **not** hold them: its twelve `model-0000N-of-00012.safetensors`
       are 135-byte LFS pointer files (`version https://git-lfs.github.com/spec/v1`,
       measured in that clone 2026-09-24) and the row's `smoke.log` reads
       `ran: head -n 40 README.md`, so that smoke read the card and never a weight byte.
       An earlier draft of this line claimed the smoke got the bytes; it did not, which is
       exactly why step 1's `git lfs install` is not optional. The other two commands,
       with the five deviations named under them:
       ```bash
       mkdir -p ~/.local/state/exsource
       M=~/.local/src/openjev
       port_free() {   # port: refuses to launch onto a port something already holds
         if python3 -c "import socket,sys; s=socket.socket(); sys.exit(0 if s.connect_ex(('127.0.0.1',$1)) else 1)"; then return 0; fi
         echo "LOCAL-JEV-PORTBUSY port=$1"; return 1
       }
       wait_port() {   # port pid deadline-seconds. Liveness is tested BEFORE the connect,
         n=0           # and every condition sits inside an `if`, which `set -e` exempts
         while :; do
           if ! kill -0 "$2" 2>/dev/null; then echo "LOCAL-JEV-DEAD port=$1"; return 1; fi
           if python3 -c "import socket,sys; s=socket.socket(); sys.exit(s.connect_ex(('127.0.0.1',$1)))"; then return 0; fi
           if [ "$n" -ge "$3" ]; then echo "LOCAL-JEV-TIMEOUT port=$1"; return 1; fi
           n=$((n+5)); sleep 5
         done
       }
       unset SHIM_TOKEN
       port_free 8000 || exit 1
       port_free 3000 || exit 1
       vllm serve $M --host 127.0.0.1 --served-model-name qwen --port 8000 \
         --enable-prefix-caching --max-model-len 16384 --gpu-memory-utilization 0.90 \
         --limit-mm-per-prompt '{"image":1}' --trust-remote-code --max-num-seqs 256 \
         --max-logprobs 64 --gdn-prefill-backend triton --quantization fp8 \
         > ~/.local/state/exsource/vllm.log 2>&1 &
       wait_port 8000 $! 900 || exit 1
       VLLM=http://localhost:8000/v1 TOKENIZER=$M READOUT_T=0.85 \
         READOUT_NOUL_T=1.829074 READOUT_NOUL_BIAS=0 READOUT_TARGETED=1 \
         READOUT_INSTR_STYLE=pyrepr SHIM_STAGGER=1 \
         python3 $M/helper/shim.py --host 127.0.0.1 --port 3000 \
         > ~/.local/state/exsource/shim.log 2>&1 &
       wait_port 3000 $! 300 || exit 1
       ```
       Five deviations from SERVE.md's two commands, and no others. (1) `<model dir>`,
       which appears twice — `vllm serve <model dir>` and `TOKENIZER=<model dir>` — and
       the relative `helper/shim.py` are resolved to step 1's clone through `M=`.
       (2) `python` becomes `python3`: SERVE.md's line 51 is `python helper/shim.py`, and
       on macOS and current Linux installs `python` is frequently absent while `python3`
       is the name that exists. (3) `mkdir -p` is added so the two redirections have a
       directory. (4) Each server is put in the background with `&` and its output
       redirected to a log there. (5) Each is waited for by `wait_port`, and both
       ports are proven free before either server starts. Every flag, every environment
       assignment and their order are SERVE.md's, unchanged, with one subtraction named
       two paragraphs below: `unset SHIM_TOKEN`.
       `port_free` is not decoration. Without it `wait_port` accepts a port something else
       already holds — the connect succeeds on the first pass, and a launch that died a
       second later is reported ready against a stale server, which is exactly what a shim
       left running by an earlier attempt produces. With both ports proven free first, and
       liveness tested **before** each connect rather than after it, an open port can only
       be this launch's.
       Both servers are **foreground**: `vllm serve` blocks, and so does the helper
       (`shim.py:354`, `ThreadingHTTPServer((a.host, a.port), H).serve_forever()`). Run as
       SERVE.md prints them, the shell never reaches the second command — vLLM's own
       endpoint on 8000 does come up, and what never comes into existence is the helper on
       3000, which is the endpoint step 3 exports and the only one this plan calls. The
       wait is a socket connect and not an HTTP GET, because G1 bars `curl` and a direct
       GET outright and this plan does not reopen that door for its own loopback. It is
       bounded because an unbounded `until` turns a failed launch into a hang instead of a
       verdict: on a dead process or a passed deadline `wait_port` prints
       `LOCAL-JEV-DEAD` or `LOCAL-JEV-TIMEOUT` and returns non-zero, which is the visible
       condition the abandonment sentence at the end of this alternative reads. 900 s for
       vLLM covers loading twelve bf16 shards and quantizing them online; 300 s for the
       helper, which loads a tokenizer and nothing else.
       `SHIM_POOL` is deliberately absent from that line, and adding it would change
       nothing either way: `shim.py:283` reads `int(os.environ.get("SHIM_POOL", "16"))`,
       and SERVE.md's knob table lists it among "Leave the rest at their defaults; none
       was set for the measured numbers: `READOUT_PERMS` (1), `SHIM_POOL` (16 questions in
       flight)…". So the shelf row's 「SHIM_POOL=16」 describes the measured configuration
       rather than naming a variable to set — 16 is the file's own default, and the line
       above reproduces the measured setup by leaving the variable alone. The helper answers on `http://localhost:3000/v1/systemone`
       (SERVE.md's own example call).
       SERVE.md pins its versions (vllm 0.29.0, torch
       2.13.0, transformers 5.17.0, peft 0.21.0, openai 3.16.2, httpx 0.28.1) and states
       the measurement was "on one H100 with online FP8 quantization" — so the block above
       is reachable on a host with such a GPU and not on the owner's Mac. **On Apple
       silicon the route is a different file in the same clone**, and it is written out
       here because "clone the MLX build instead" is the kind of half-alternative this
       plan's own rule rejects. `helper/shim_mlx.py` (in the clone, read 2026-09-24) is
       "the frozen helper (shim.py, sha 81a22f1b…) served over an MLX model on this Mac
       instead of vLLM", and its own Run line, with `<mlx dir>` resolved to step 1's
       sibling clone and `--helper` pointed at the clone's own `helper/shim.py` rather
       than the release path the file prints:
       ```bash
       git lfs install
       git clone https://huggingface.co/openjev/openjev-MLX ~/.local/src/openjev-MLX
       M=~/.local/src/openjev-MLX
       TOKENIZER=$M SHIM_MODEL=$M READOUT_T=0.85 READOUT_NOUL_T=1.829074 \
         READOUT_NOUL_BIAS=0 READOUT_TARGETED=1 READOUT_INSTR_STYLE=pyrepr \
         SHIM_STAGGER=1 python3 ~/.local/src/openjev/helper/shim_mlx.py \
         --helper ~/.local/src/openjev/helper/shim.py --model $M --selfcheck
       ```
       `SHIM_TOKEN` is absent on purpose: SERVE.md's knob table says of it "It is unset in
       the loopback setup above", and its own section heading calls exposing the helper to
       other machines a "separate, optional step". `--selfcheck` "renders + scores one
       fixed question; prints letter logprobs" and exits — that is this arm's own evidence
       that the stack answers, run once before step 3. It does **not** stand in for step
       4's `preflight()` check, which is about `PATH` and the key and is unchanged on a
       Mac. What it does replace is step 4's `jev config` reading, for the reason two
       paragraphs below: this arm never points `TYPESAFE_BASE_URL` at the shim, so `jev
       config` has nothing to say about it. An earlier draft said the selfcheck replaced
       step 4's `[]`, which left a Mac executor holding two contradictory validations of
       one step. Serving is a **second** command and not that one
       with a flag swapped: without `--selfcheck` the file falls through to
       `shim.ThreadingHTTPServer((a.host, a.port), shim.H).serve_forever()`
       (`shim_mlx.py:51`), a foreground server, so it needs the same backgrounding and the
       same bounded wait as the vLLM route. `--host` and `--port` already default to
       `127.0.0.1` and `3000` in that file (`shim_mlx.py:11-12`) and are written out
       anyway, because step 3 exports that exact host and port. `wait_port` is repeated
       here rather than referred to: an executor on this arm never runs the vLLM block,
       and this route has one server and no port 8000.
       ```bash
       port_free() {   # port: refuses to launch onto a port something already holds
         if python3 -c "import socket,sys; s=socket.socket(); sys.exit(0 if s.connect_ex(('127.0.0.1',$1)) else 1)"; then return 0; fi
         echo "LOCAL-JEV-PORTBUSY port=$1"; return 1
       }
       wait_port() {   # port pid deadline-seconds. Liveness is tested BEFORE the connect,
         n=0           # and every condition sits inside an `if`, which `set -e` exempts
         while :; do
           if ! kill -0 "$2" 2>/dev/null; then echo "LOCAL-JEV-DEAD port=$1"; return 1; fi
           if python3 -c "import socket,sys; s=socket.socket(); sys.exit(s.connect_ex(('127.0.0.1',$1)))"; then return 0; fi
           if [ "$n" -ge "$3" ]; then echo "LOCAL-JEV-TIMEOUT port=$1"; return 1; fi
           n=$((n+5)); sleep 5
         done
       }
       mkdir -p ~/.local/state/exsource
       unset SHIM_TOKEN
       port_free 3000 || exit 1
       TOKENIZER=$M SHIM_MODEL=$M READOUT_T=0.85 READOUT_NOUL_T=1.829074 \
         READOUT_NOUL_BIAS=0 READOUT_TARGETED=1 READOUT_INSTR_STYLE=pyrepr \
         SHIM_STAGGER=1 python3 ~/.local/src/openjev/helper/shim_mlx.py \
         --helper ~/.local/src/openjev/helper/shim.py --model $M \
         --host 127.0.0.1 --port 3000 \
         > ~/.local/state/exsource/shim-mlx.log 2>&1 &
       wait_port 3000 $! 600 || exit 1
       ```
       600 s because `mlx_lm.load` reads the whole build before the port opens, and the
       build is the 27 GB one.
       **This arm does not do step 3 as written.** Step 3 exports `TYPESAFE_BASE_URL`,
       which `worker_env` hands to every worker, browsing and merge alike — and this shim
       cannot take a screenshot, so that export would break Phase 4 to serve Phase 6.
       Instead export `EXSOURCE_JEV_MERGE_BASE_URL=http://127.0.0.1:3000` and leave
       `TYPESAFE_BASE_URL` alone: Phase 6's stage 3 is the one call site that reads it
       (through `jevenv.merge_base_url()`, Phase 1), so the merge calls go to the shim and
       the browsing workers stay on the hosted endpoint. Step 4 changes with it: `jev
       config` still reports the hosted base url on this arm and is **not** evidence of
       anything here, so this arm's two checks are `preflight()` printing `[]`, unchanged,
       and the `--selfcheck` above.
       **Which of the three triggers this arm serves: the two rate ones, and not the
       keyless one.** Browsing stays hosted here, and hosted browsing needs the hosted
       key, so a Mac whose owner has no key at all cannot finish a run by this route
       however cleanly the shim starts — the placeholder would pass `preflight()` and then
       take `401` on every browsing call. On that machine the gate at the end of this
       alternative is what applies, and it applies **before** any launch attempt rather
       than after one: report that `uname -m` is `arm64` and that no key exists, and wait.
       Which build: README.md's Formats table
       gives `openjev/openjev-MLX` at "about 27 GB" and `openjev-MLX-4bit` at "about 15
       GB, for Macs where 27 GB does not fit".
       **What this local route on a Mac cannot do, and it decides where it may be used**:
       both MLX builds are "text only … No screenshot input in this build" (README.md's
       same table), and `shim_mlx.py` asserts it — "MLX stand-in: text-only prompts with
       logprob_token_ids". Phase 6's `jev match` calls are text and are served by it.
       Phase 4's browsing is not: the vLLM recipe above carries
       `--limit-mm-per-prompt '{"image":1}'` because jev-browser sends the page
       screenshot. So on Apple silicon this alternative covers the merge side only; what
       answers a browsing-side ceiling is the entry after this alternative ends, and it is
       not a local model. Visible condition: `uname -m` prints `arm64`.
    3. `export TYPESAFE_BASE_URL=http://127.0.0.1:3000` in the calling shell, leaving
       `JEV_PROVIDER=typesafe`. That host and port are step 2's `--host 127.0.0.1 --port
       3000`, not a placeholder to resolve: SERVE.md adds that "without `--host` / `--port`
       it binds `127.0.0.1:8765`", so an executor who drops the flags exports
       `http://127.0.0.1:8765` instead and nothing else changes.
       `jevenv.worker_env()` already passes both variables through.
       **When the owner has no hosted key at all** — the first of the three triggers above
       — this step has a second line, and without it the whole alternative is unreachable:
       `preflight()` blocks every environment where no `KEY_NAMES` name is set (Phase 1),
       and jev-browser throws before it opens a socket (`provider.js:18`) whichever
       endpoint it was pointed at, so a keyless machine would be stopped on its way to a
       shim that wants no key. Export a non-secret placeholder beside the base url:
       `export TYPESAFE_API_KEY=local-shim-placeholder`. The shim ignores it — `shim.py:20`
       reads `SHIM_TOKEN = os.environ.get("SHIM_TOKEN", "")`, its own comment naming it
       "what the TypeSafe SDK sends as TYPESAFE_API_KEY", and both route guards are
       `if SHIM_TOKEN and …` (`shim.py:288`, `shim.py:330`), which SERVE.md states as
       "**When it is empty or unset there is no check at all.**" Step 2 does not merely
       omit `SHIM_TOKEN` from its command: omission leaves a value exported in the owner's
       shell inherited and in force, the helper would then check every request, and the
       placeholder would come back `401` from the loopback shim itself. Step 2 runs
       `unset SHIM_TOKEN` before either server starts — the one subtraction from SERVE.md's
       commands — so the placeholder is never compared against anything. It is a
       literal written into this plan and is **not** a key: nothing here invents, stores or
       prints a real one, and G3's fence is unweakened because the fence tests that every
       `KEY_NAMES` name carries the same non-empty value, which this satisfies honestly.
       The door it does not open: the placeholder is valid only while `TYPESAFE_BASE_URL`
       points at the loopback shim — sent to the hosted endpoint it comes back `401`, and
       that 401 says the base url was lost, not that a key was wrong. When the owner
       **does** have a key and reached this alternative on a rate ceiling instead, leave
       the key as it is: the same two lines make the shim ignore that value too.
    4. Two checks, both already defined: `python3 -c "import jevenv;
       print(jevenv.preflight())"` must print `[]`, and `jev config` must report that base
       url as the active endpoint. The base url is read off `jev config` and
       **not** off preflight's first-run line, which by Phase 1's contract prints which
       key name and which key source were used and says nothing about an endpoint. No new
       check is added: the first is the command Phase 1's Validation already runs, the
       second is the `jev config` reading named three sentences above.
  If step 2's launch fails — `LOCAL-JEV-PORTBUSY`, `LOCAL-JEV-DEAD` or
  `LOCAL-JEV-TIMEOUT` — or step 4 does not print `[]`, what happens next depends on which
  of the three triggers brought the executor here, and the two answers are not the same.
  **Entered on a rate ceiling or a 429**: the alternative is abandoned and the hosted
  endpoint stands, because a shim that will not start has not removed a rate ceiling.
  Nothing else in this plan changes, because every call here is a typed jev call.
  **Entered because the owner has no hosted key at all**: there is nothing to fall back to,
  and "the hosted endpoint stands" would be an instruction the executor cannot follow.
  That is a gate and it is written as one: report the failing token and the last 40 lines
  of whichever of the three logs this arm wrote — `~/.local/state/exsource/vllm.log` and
  `~/.local/state/exsource/shim.log` on the vLLM route, `~/.local/state/exsource/shim-mlx.log`
  on the MLX one, which writes no vLLM log at all — and wait. It is the single
  place in this plan where a failed alternative has no second alternative, because the
  thing that is missing is the owner's to supply.
- The ceiling binds on the **browsing** side, where no local route reaches **on this
  machine** → re-run the wave serially. The browsing jev is the one call in this plan that
  sends an image, and the shelf's main artefact does take one: row `-hf-001`'s claim says
  those `/v1/systemone` implementations "accept screenshots", which is why the vLLM recipe
  above carries `--limit-mm-per-prompt '{"image":1}'`. That build needs the H100 SERVE.md
  measured on. What no **Apple-silicon** artefact on the shelf takes is an image: both MLX
  builds are "text only" (above), row
  `-hf-004`'s `hf:SargeDev/jev-gate-student-b` is a "Qwen2.5-0.5B LoRA reading yes/no
  logits as P(relevant) for memory gating", and row `-hf-005`'s
  `hf:apus-ailab/APUS-OpenJev-v1` publishes a contract that "validates
  id/group_id/state/instructions/primitive/criteria" with no image field among them (both
  quoted from those rows' own `claim`, read 2026-09-24). Those two are named here as
  **rejected for Phase 4**, not held in reserve: an option that cannot take the input the
  call sends is not a fallback, and naming one as though it were is the half-alternative
  this plan's own rule rejects. What is left is the wave's request rate, and the knob
  already exists in the code this plan edits: `run.py:1354` reads `EXSOURCE_PARALLEL`
  (`DEFAULT_PARALLEL = 4`, `run.py:28`) and `_run_jobs` takes a fully sequential branch at
  1 (`run.py:1205`, `return [_dispatch_one(job) for job in jobs]`, read 2026-09-24).
  Re-run the wave with `EXSOURCE_PARALLEL=1`: it takes the pool from its default of four
  workers to one, so the peak is divided by **four and not by the row count** — the rows
  beyond the fourth were already queued behind the pool, not in flight. That is the whole
  size of this knob, and it is named exactly because a fallback whose effect is overstated
  gets reached for once and then abandoned. It costs no call, no flag and no line of this
  plan. Visible condition:
  `jev-browser` prints HTTP 429 and the run's `api-calls.jsonl` carries `jev-browser` rows
  with a non-zero `exit` — that file records `exit` and not the message (`log_call`'s
  shape, Phase 1), so the code is read off the terminal and the trail off the file. If a
  serial wave still takes 429, that is a hole: report the row, the call count and the
  window, and wait.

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
- Produces `measure.py`:
  - `measure.py --out <file> [--rows <csv>] [--log-dir <dir>]` — `--log-dir` exists
    because `jevenv.log_call`'s first parameter is a **run** directory and at Phase 2 time
    there is no run: `measure.py` is what decides whether the table can support one. It
    defaults to `~/.local/state/exsource/measure/<YYYYMMDD>/`, created if absent, and
    `log_call` appends that directory's own `api-calls.jsonl` exactly as it would a run's.
    G2 asks that every jev-browser invocation be recorded, not that every record live in a
    run; `no_foreign_api` reads a run's log and is unaffected, because a measurement is
    not part of any run's evidence. For each **active** `jev` row (a partner
    has a null `query-url` and is never measured; `--rows` may not name one, and does
    exit 2 `PARTNER-NOT-MEASURABLE` if it does), one jev-browser run
    against `query-url.format(q="jev typed decision model", since=<90 days ago>,
    today=<today>)` with `--no-typing --format markdown --max-chars 8000 --max-steps 8
    --max-seconds 60`, under `jevenv.worker_env()`, logged
    via `jevenv.log_call`. There is no session flag and no window flag to pass: every row
    in this table is measured in the same anonymous headless browser a run uses (G17, G20).
    Writes a JSON array of
    `{"id": <row id>, "template": <the url used>, "verdict": <"serves"|"login-wall"|
    "no-results"|"window-ignored"|"error">,
    "status": <jev-browser status>,
    "candidates": <int>, "measured": <YYYY-MM-DD>}`.
    - `login-wall` when `status` is `stuck` **and** the markdown payload matches
      `(?i)log ?in|sign ?in|ログイン`.
    - `no-results` when the run finished and the markdown payload yielded zero candidate
      links after `canon.key` dedup.
    - `serves` when it yielded at least one **and**, for a row whose `query-url` contains
      both `{since}` and `{today}`, the date window is shown to be honoured.
    - `window-ignored` when it is not. **The test carries no threshold and parses no
      dates.** The same query is run twice against two windows that do not overlap in
      time — `since=<120 days ago> today=<110 days ago>` and `since=<20 days ago>
      today=<10 days ago>` — and the candidate URL sets are compared after `canon.key`.
      A post has one publication date, so if the window is being applied it cannot appear
      in both sets: a non-empty intersection is proof the operator was ignored. The one
      way a page can honestly put an item in both is promoted or pinned content, so the
      pair is run **twice** and the verdict is `window-ignored` only when both pairs
      intersect; a single intersecting pair re-runs. This is what replaces reading
      timestamps off a screen, which was how the question was first answered on
      2026-09-23 — usefully, but not to the standard the rest of this plan holds.
    - `error` on any other `status`.
  - `measure.py --apply <file>` — writes each row's measured verdict into `sources.json`:
    `serves` keeps the row `active`; `login-wall` and `no-results` (after `query-url-alt`
    was tried) set `status: "stub"` with
    `skip-reason: "<verdict>, logged-out browsing only (measured <date>)"`.
    A `window-ignored` row keeps `status: "active"` but has its `query-url` rewritten to
    the same template with `+since:{since}+until:{today}` removed and its `date.note`
    extended with `window not honoured, measured <date>`: the row still serves documents,
    it just cannot be trusted to serve them from inside the window, and the window is then
    applied after the fact by the worker's own `published` date, which is where every
    undated route already lands.
    **No row is exempt.** An earlier draft exempted `community-x`, because it was the
    outcome slot's only named instance and a verdict about x.com was an escalation rather
    than a stub. That row is a `stub` before this script runs (G19), so `--apply` never
    measures it and never reaches a verdict about it: every row it does measure is stubbed,
    kept or rewritten exactly as described above, with no special case.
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

  `<ITEM>` and `<POINTER>` per row:

  | row | `<ITEM>` | `<POINTER>` |
  |---|---|---|
  | `literature` | papers | a project page or repository |
  | `code-github` | repositories | a release, paper or docs site |
  | `hf` | models or datasets | a paper or repository |
  | `community-reddit` | posts and comment threads | a repository, paper or release |
  | `community-x` | posts and threads | a repository, paper or release |
  | `web-general` | pages | the original announcement |
  | `itch-io` | games or tools | a devlog or repository |
  | `chinese-csdn`, `chinese-juejin`, `chinese-segmentfault`, `chinese-zhihu`, `chinese-wechat-mp` | articles | the repository or paper the article is about |

  `web-chase` is the one partner several actives share (`literature`, `code-github`,
  `itch-io` and the other chase parents), so it cannot take "its parent's" noun — there is
  no single parent. Its `<POINTER>` is the union, written once:
  `a repository, paper, release, model, dataset or official docs page`. Every
  single-parent partner (`community-x-chase`, `community-reddit-chase`) takes its own
  parent's noun from the table above, and
  `api-probe`'s is `Read this page and decide whether the site documents a public API.
  Read only: do not log in, do not post, do not submit a form.`
- Starting `query-url` values. These are **starting values this phase measures**, not
  facts: `measure.py` decides each one and `--apply` records the verdict on the row.

  | row | `query-url` |
  |---|---|
  | `literature` | `https://arxiv.org/search/?searchtype=all&query={q}&start=0` |
  | `code-github` | `https://github.com/search?q={q}&type=repositories&s=updated&o=desc` |
  | `hf` | `https://huggingface.co/models?search={q}&sort=modified` |
  | `community-reddit` | `https://www.reddit.com/search/?q={q}&sort=new&t=year` |
  | `community-x` | `https://x.com/search?q={q}&f=live` |
  | `web-general` | `https://html.duckduckgo.com/html/?q={q}` |
  | `itch-io` | `https://itch.io/search?q={q}` |
  | `chinese-csdn` | `https://so.csdn.net/so/search?q={q}&t=blog` |
  | `chinese-juejin` | `https://juejin.cn/search?query={q}` |
  | `chinese-segmentfault` | `https://segmentfault.com/search?q={q}` |
  | `chinese-zhihu` | `https://www.zhihu.com/search?type=content&q={q}` |
  | `chinese-wechat-mp` | `https://weixin.sogou.com/weixin?type=2&query={q}` |

  `community-reddit` is `www`, **not** `old.reddit.com`: `d-ah-20260916-007` measured the
  latter on 2026-09-16 as "old.reddit.com 302 to `/login/?reason=lor2`". The same probe
  called the `www` thread HTML "a 200 that is an 8 KB client-rendered shell with no body" —
  but that was a raw HTTP fetch, and jev-browser drives real Chromium, which renders that
  shell. Which holds for a browser is what this phase settles.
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

**Validation**:
```bash
S=~/.claude/skills/exsource/scripts
OUT=$(mktemp -t exsource-qurl)
python3 -m pytest -q $S/tests/test_sources.py $S/tests/test_measure.py \
  && python3 $S/measure.py --out "$OUT" \
  && python3 $S/measure.py --apply "$OUT" \
  && { echo "verdicts:"; python3 -c "
import json,sys
for r in json.load(open('$OUT')): print(' ', r['id'], r['verdict'], r.get('status'))"; } \
  && python3 - "$OUT" <<'PY' | tee /dev/stderr | grep -qx ROWS-OK && echo PHASE2-PASS
import json, sys, pathlib
rows = json.load(open(sys.argv[1]))
src = json.load(open(pathlib.Path.home()/'.claude/skills/exsource/reference/sources.json'))
TAIL = 'Read only: do not log in, do not post, do not submit a form.'
jev = [r for r in src if r.get('bind') == 'jev']
active = [r for r in jev if r.get('status') == 'active']
partner = [r for r in jev if r.get('status') == 'partner']
need = ('query-url', 'query-url-alt', 'jev-task', 'jev-task-doc', 'candidates',
        'record', 'wave')
missing = [r['id'] for r in active if any(k not in r for k in need)]
# `k in r` and not `r.get(k) is not None`: the partner contract is the keys PRESENT
# carrying null, and a `.get(...) is not None` test passes an absent key, which is the
# one shape Phase 4 step 4 crashes on (`row["record"]`, KeyError).
missing += [r['id'] for r in partner
            if not r.get('jev-task-doc') or 'record' not in r or 'wave' not in r
            or 'query-url' not in r or r['query-url'] is not None
            or 'jev-task' not in r or r['jev-task'] is not None]
tailless = [r['id'] for r in jev
            for k in ('jev-task', 'jev-task-doc')
            if r.get(k) and not str(r[k]).rstrip().endswith(TAIL)]
unmeasured = sorted({r['id'] for r in active} - {x['id'] for x in rows})
overmeasured = sorted({x['id'] for x in rows} & {r['id'] for r in partner})
by_id = {r['id']: r for r in src}
live = [r for r in src if r.get('status') in ('active', 'partner')]
badwave = sorted(r['id'] for r in live if r.get('wave') not in (0, 1))
wave0 = sorted(r['id'] for r in live if r.get('wave') == 0)
x, rd = by_id.get('community-x', {}), by_id.get('community-reddit', {})
sns = []
# Both SNS rows are stubs and both are asserted as such, because a row left `active` by a
# half-applied edit would be dispatched: one to a login wall, the other to a page that
# destroys the execution context (G19).
if x.get('status') != 'stub' or not str(x.get('skip-reason') or '').startswith('owner-supplies-x-leads'):
    sns.append('community-x')
if rd.get('status') != 'stub' or not rd.get('skip-reason'):
    sns.append('community-reddit')
# G17 and G20 took two field names out of the vocabulary, so the assertion is that
# *nothing* carries them. A row that still did would be one an executor half-migrated, and
# it would ask jev-browser for a flag the stock build has not got.
gone = sorted(r['id'] for r in src if 'storage-state' in r or 'headed' in r)
ok = (not missing and not tailless and not unmeasured and not overmeasured
      and not badwave and wave0 == ['shelf', 'web-chatgpt'] and not sns
      and not gone)
print('ROWS-OK' if ok else f'ROWS-FAIL missing={missing} tailless={tailless}'
      f' unmeasured={unmeasured} overmeasured={overmeasured} badwave={badwave}'
      f' wave0={wave0} sns={sns} stale-fields={gone}')
PY
```
Expected: `PHASE2-PASS` is the **last line printed and the block's exit status is the row
check's**. Both halves matter, and the order of the chain is what buys them. `--apply` is
inside the chain rather than left to the alternatives below, because three verdicts are
disposed of by that command and by nothing else — `login-wall` and `no-results` stub their
row, and `window-ignored` rewrites its `query-url` and extends its `date.note` — so a run
that measured and never applied would leave those rows exactly as they were measured
The `verdicts:` block is a **measurement, not a gate**, and it now prints *before* the row
check instead of after it: a printer left at the end would be the block's last command, so
the block would exit 0 on a `ROWS-FAIL` and an executor reading `$?` would call a failed
phase passed. This block carries no `set -e` — adding one would abort on the first
`login-wall`, which is a planned outcome — so the `&&` chain is the whole of its control
flow and the last link in it has to be the gate.

**Escalation**: none from this phase. The escalation an earlier draft carried was about
`community-x` — a `login-wall` on the one row the outcome named would have been a
frame-level fact rather than an implementation choice — and the frame moved: that row is a
`stub` by the owner's own ruling before this phase runs, so there is no verdict about x.com
for this phase to reach. Every other verdict is disposed of by `measure.py --apply` or by
one of the alternatives below, all of which are edits git can undo.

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
- create `~/.claude/skills/exsource/scripts/tests/fixtures/jev-browser-list.json`
  (a recorded jev-browser result for a list page) and
  `tests/fixtures/jev-browser-doc.json` (one for a candidate page)
- create, as run artefacts rather than source: the material tree under
  `~/.local/state/exsource/material/<run-id>/<source-id>/` that every step 4 writes into
  (the 置き場は棚repoの外 the constraint names), and the throwaway shelf run this phase's
  own Validation makes with `run.py new`. Neither is committed and neither is the skill's,
  but a Targets list that omitted them would let an executor think this phase writes only
  under `scripts/`.

**Interfaces**:
- Consumes: `jevenv.worker_env`, `jevenv.material_dir`, `jevenv.log_call` (Phase 1); the
  row fields `query-url`, `query-url-alt`, `jev-task`, `jev-task-doc`, `candidates`,
  `record`, `wave` — all seven of Phase 2's vocabulary, and there is no eighth: a session
  path and a window flag were the two this phase used to read, and G17 and G20 removed
  them; `jevjudge.judge`, `jevjudge.dates`, `jevjudge.matched_tokens`,
  `jevjudge.compose_why`, `jevjudge.grade` and `jevjudge.title_of` — all six of Phase 3's
  Produces, because
  step 5 below calls all six (Phase 3 — the two modules
  ship together and `test_jevworker.py` stubs `jevjudge` so this phase's tests run alone).
- Produces:
  - `jevworker.run(source_id: str, row: dict, queries: list[dict], question: str,
    since: str | None, run_dir: Path, pointers: list[dict] | None = None) -> dict`
    — `pointers` is `run.py`'s own shape, `[{"url", "from-post", "why"}, ...]`
    (built at `run.py:1439-1444`; 1447 is `candidates = normalized` and 1448 only names
    the path), read from the file `--pointers` names.
    — the exsource payload. Required top-level keys `source, docs, tools_count,
    tools_list` (`d-ah-20260916-005`) — **required, not exhaustive**. That decision's own
    words, from `docs/decisions/units/d-ah-20260916-005.md` read 2026-09-24 (an earlier
    draft quoted `docs/STATUS.md`'s one-line summary of it and named the unit as the
    source, which is a paraphrase presented as a quotation): "`reference/output-contract.json`
    now requires `source, docs, tools_count, tools_list` at the top … and `url, grade,
    why, master, terminal-url, needs-chase, published, updated` on each document.
    `question`, `sent`, `rejected` (items need only `url`), **`skip-reason`**, `title`,
    `class`, `fetched`, `lang` and `api` stay in the schema as optional". So `skip-reason`
    is not a key this plan invents at the top level: the contract already carries it as an
    optional one, and this phase is what finally writes it. This phase adds exactly one optional top-level key,
    **`skip-reason`** (a string, absent when nothing was skipped). Nothing downstream indexes
    it — an earlier draft had Phase 8 derive a `mode` row from it, and that row is gone with
    the comparison — so it is a record for a human reading one payload, and it is the only
    top-level key this plan adds. A jev-browser result carries no
    action-surface list. A `StepRecord` (`dist/navigate.d.ts:12-25`, read 2026-09-24) has
    twelve fields — `step`, `t_ms`, `proposed_action`, `executed_action`, `detail`,
    `recovery_reason`, `action_error`, `outcome`, `confidence`, `top_probability`,
    `goal_done`, `stuck` — and the two that name an action are `proposed_action` and
    `executed_action`; none of the twelve is a list of the actions that were *available*.
    That is the gap: the record says what was done, never what could have been. So
    `tools_list` is the **sorted distinct action kinds observed across
    the run's steps**, each taken as the part of the action name before its element suffix
    (`re.split(r'_e\d+$', name)[0]`, so `type_e7` is the kind `type` and `select_e3` the
    kind `select`). The package names exactly three element-suffixed actions, measured
    2026-09-24 at `dist/navigate.js:342`: ``const element = elements.find((e) => chosen ===
    `click_${e.id}` || chosen === `type_${e.id}` || chosen === `select_${e.id}`);`` —
    `click_`, `type_` and `select_`. The strip is by suffix shape, not by an enumerated
    prefix list, so all three reduce correctly and a fourth added later would too. There is
    no `submit` action in this package, and
    `tools_count` is its length. Derived from the trace rather than written here, it stays
    true across a version bump; and because it records what was used rather than what was
    on offer, the record says which actions a row's browsing really took.
  - Each doc carries the contract's keys `url, title, grade, why, master, terminal-url,
    needs-chase, published, updated` plus seven new ones. `title` is step 3's anchor text,
    stripped and cut at 200 characters — **or, when there is no anchor, the first ATX
    heading of the fetched body** (`^#{1,6}\s+(.+)$`, first match, same strip and cut),
    and the canon key when the body has no heading either. The second arm is not a
    fallback for a rare case: step 7 skips steps 1-3 for a partner row and for every
    chase document, so *every* terminal document — the ones `merge`'s stage 2 keeps and
    `adopt` writes to the shelf — arrives with no anchor at all. Reading the body's own
    heading costs nothing: the markdown is already in memory at step 5, and it is code,
    not a jev call. It is *optional* in `output-contract.json` and
    this plan fills it anyway, because three things read it and all three degrade
    silently when it is empty: `merge`'s stage-3 blocking arm over title tokens (with no
    titles only the same-row and within-14-days arms remain, and the same-row arm cannot
    produce the **cross-source** fold done_criteria (1) names, so the whole criterion
    would rest on two documents happening to be dated within a fortnight);
    and `format_doc_section` (`run.py:738`), which heads each `explain.md` section with the
    title and falls back to the bare canon key, so a document with no title reaches the
    owner's report as a canon key and nothing fails:
    - `source`: the row id this doc came from. Phase 6 resolves every `material` path
      against `jevenv.material_dir(run_id, doc["source"])`, so a cluster whose members
      come from two different rows still finds both bodies.
    - `claim`: the claim span `jevjudge.judge` chose, verbatim from the body — the same
      text `why` carries after its 180-character cut, kept unabbreviated because of the
      route it takes into the shelf. `adopt` does **not** read this key: `run.py:2243`
      takes the shelf row's `claim` from the `explain.md` section's own `claim:` line,
      falling back to `why`, `title` and then the canon key. So the key reaches the row
      only because Phase 7 makes `rank` write it into that line. Stated here because the
      fallback is silent: an executor who leaves `rank` alone gets a shelf row claimed by
      the canon key and no error.
    - `master`: `{"shipped": <the shipped-artefact span>}` when there is one, and `{}`
      when there is not — never `{"shipped": null}`, which `output-contract.json` rejects
      because it types `master.shipped` as `string` and does not require it. The span has
      exactly one home, `master.shipped`, where `run.py:2162-2163 try_transplant` reads
      it. There is no top-level `shipped` key.
    - `material`: `{"body": "<rel>.md", "shot": "<rel>.jpg", "video": null|"<rel>.webm",
      "video-url": null|"<url>", "clone": null|"<rel dir>", "visit": "<rel>.visit.json"}`.
      **Every value is relative to `jevenv.material_dir(run_id, source_id)`** and is a
      path, never content (G6). `clone` is non-null only on `code-github`, where the
      repository body comes from `git clone --depth 1 <url> <material>/<slug>/<n>.clone`
      (G1 allows the clone; `jevenv.log_call` records it with binary `git`).
    - `self-primary`: boolean — **hyphenated**, because it is a payload key. The Python
      keyword that carries it is spelled `self_primary`; the two never appear in the same
      namespace.
    - `jev`: `{"calls": int, "est_cost_usd": float, "status": str, "typing": str | null}`,
      summed over every jev-browser and `jev` call the doc cost. `typing` is the trace's
      typing label, which is `null` under `--no-typing`.
    - `extraction_problems`: the list jev-browser returns, `[]` when it returned none.
  - `<slug>` — the per-query directory under a run's material root for one source, and
    a **path component this plan defines here** rather than leaving to the executor:
    ```python
    def slug(text: str, lang: str) -> str:
        base = re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')[:40]
        return f"{base}-{hashlib.sha1((text + '|' + lang).encode()).hexdigest()[:6]}"
    ```
    Readable so a person opening the tree can see which query a directory holds, and
    suffixed with a digest so two queries that differ only in `lang`, in punctuation or
    past the 40th character cannot land in the same directory and overwrite each other's
    `list.jpg`. `<n>` beside it is the candidate's 0-based index in step 3's shortlist.
    Both are used by five paths in this phase and by Phase 4's Validation.
  - `<material>/<slug>/<n>.visit.json` — the jev-browser result for that page, verbatim
    minus its page payload (which is already the `.md`): `status`, `final_url`,
    `elapsed_ms`, `steps`, `usage`, `extraction_problems`, and `console_events` — the
    trace's own name for that list, whose entries carry a type of `console_error` or
    `request_failed`; there are no separate `console_errors` and
    `failed_network_requests` keys to copy. Phase 7's `sources_fetchable` reads it. Because
    the success spelling belongs to the package and not to this plan, every consumer tests
    the **failure** set — `status` in `{"error", "stuck", "timeout"}`, or `final_url`
    absent — and treats anything else as a visit that happened.
  - `jevworker.py --source <id> --question <text> --run <run-id> --run-dir <dir>
    --out <file> (--queries <file> | --pointers <file>) [--since YYYY-MM-DD]` — the CLI.
    `--queries` and `--pointers` are alternatives and exactly one is required: an active
    row is given queries, a partner is given pointer URLs (step 7). Both or neither exits
    2 `QUERIES-OR-POINTERS`. The CLI
    `dispatch.py` shells out to in Phase 7, writing the payload to `--out`.

**How it runs**, per row, for each `{text, lang}` in the wave's queries:
1. Build the start URL: `row["query-url"].format(q=quote_plus(text), since=since or "",
   today=today)`. The query string is composed here, in code, from `queries.json`.
   Nothing is typed (G4).
2. `jev-browser run "<row['jev-task']>" "<start_url>" --no-typing --format markdown
   --max-chars 16000 --max-steps 24 --max-seconds 180 --screenshot
   <material>/<slug>/list.jpg` under `jevenv.worker_env()`, logged via
   `jevenv.log_call(run_dir, 'jev-browser', argv, seconds, exit_code)`. There is no session
   flag and no window flag at this call or at any other: every worker in this plan runs the
   same anonymous headless browser (G17, G20), so nothing has to be kept consistent between
   a row's list page and its documents, and there is no auth state that can expire
   mid-row. An earlier draft carried both flags and the two failure modes that came with
   them — `no-auth-<source_id>` for a state file the owner had not made yet and
   `auth-expired-<source_id>` for one that had died — and neither exists now: the row that
   needed a session is a `stub` whose leads the owner supplies by hand (G19).
   **A login wall is still a thing a page can show**, and it is handled as content rather
   than as auth: the candidate simply yields nothing, step 3 collects no links from it, and
   the row returns `docs: []` for that query. Visible condition: the markdown payload
   matches `(?i)log ?in|sign ?in|ログイン` and the payload carries no candidate links —
   which is exactly the `login-wall` verdict Phase 2 already measures per row, so a row
   that reaches this state in a run is a row whose measurement has gone stale and the
   alternative below says to re-measure it.
3. Collect candidate URLs from the markdown payload by regex, deduplicate with
   `canon.key`, then **shortlist in code before any jev call**: BM25 over the list page's
   own lines, scoring each candidate's anchor text and surrounding line against the
   query's tokens, keeping `row["candidates"]` of them. Each survivor is kept as
   `{"url": <the canon-keyed url>, "anchor": <its anchor text>}`: the anchor is already in
   hand here, it is scored here, and step 5 writes it to the doc's `title` rather than
   re-deriving it from a page it would have to open again. This is the retrieve-then-judge
   shape the vendor's rerank cookbook ships and measures — shelf row
   `r-20260922-exsource-jev-literature-004`, `docs.typesafe.ai/cookbooks/rerank_typesafe`,
   crawler date 2026-09-20: "BM25 shortlist of 30 CLERC passages, one Noul per
   query-candidate pair, sort by noul. Reports top-1 5%→18% and top-10 38%→62% on 40
   queries." Code shortlists; jev judges.
3b. **The alt template, once.** When the dedup of step 3 leaves **zero** candidates and
   `row["query-url-alt"]` is non-null, steps 1 to 3 run again with `query-url-alt` in
   place of `query-url`, once, and the run continues with whatever that second pass
   yields — zero included, in which case the row returns `docs: []` for this query and the
   other rows are unaffected. This is why Phase 4's Consumes declares the field: without
   this step the key would be declared and never read, and `web-general`'s alt — the one
   Phase 2 appends `+site%3A<domain>` to — would exist for `measure.py` alone and never
   for a run. The second pass is a second jev call and is logged by `jevenv.log_call` like
   any other; it is **not** retried a third time, whatever it returns.
4. For each candidate `cand` — step 3's shortlist on an active row, step 7's pointer on
   a partner row, the same `{"url", "anchor"}` shape either way — a **second**
   jev-browser run with `cand["url"]` as
   `start_url` and `row["jev-task-doc"]` as the task, `--no-typing --format markdown
   --max-chars 16000 --screenshot <material>/<slug>/<n>.jpg`, plus `--record
   <material>/<slug>/<n>.webm` when `row["record"]` is true. The markdown payload is
   written to `<material>/<slug>/<n>.md`, the result to `<n>.visit.json`, and the payload's
   `truncated` / `true_length` to `<n>.meta.json`. This is the whole of 取得: the worker is
   disposable, so the material is on disk before it exits.
   `material["video-url"]` is produced **here and only here**, by pure code over the
   markdown payload — the constraint asks for 動画はurlとページ上の文字起こし, and a url
   nothing ever assigns is a `null` the record cannot explain:
   ```python
   VIDEO_URL = (r'https?://(?:www\.)?(?:youtube\.com/watch\?v=[\w-]+|youtu\.be/[\w-]+'
                r'|player\.vimeo\.com/video/\d+|vimeo\.com/\d+'
                r'|video\.twimg\.com/[^\s)"\'<>]+'
                r'|[^\s)"\'<>]+\.(?:mp4|webm|m3u8))')
   m = re.search(VIDEO_URL, body)
   material["video-url"] = m.group(0) if m else None
   ```
   It is a regex and not a jev call for the same reason `jevterms.py`'s four extractors
   are: the url is cut out of text already fetched, so it costs nothing and cannot
   hallucinate a link the page does not carry.
   **The video's second artefact is the page's own transcript, and it needs no extra
   fetch and no extra jev call.** `row["jev-task-doc"]` carries this clause, appended by
   Phase 2 to every row's task string, before G14's read-only tail:
   `If the page carries a video and a control that only reveals text the page has already
   loaded — a transcript or captions panel, a "show more" expander — open it before you
   finish, so its text is in your final answer. Do not open anything that follows,
   subscribes, likes, saves or posts.` The worker's action surface is already click /
   select / scroll / back / done (G4 removed `type`), so opening such a control is one
   `click` and nothing else changes: the text was rendered by the page, the video is never
   played, and G14's tail — `Read only: do not log in, do not post, do not submit a form.`
   — still closes the rest.
   The transcript therefore arrives inside the same `<n>.md` payload as the body, which is
   the file the merge jev reads in Phase 6. There is **no** separate transcript file and no
   `material` key for it: a second path would be a second thing to validate for no gain,
   and the payload is already the unit Phase 6 consumes.
   **Nothing asserts that a transcript exists.** Most video-bearing pages offer none, and a
   run that failed on their absence would fail on correct behaviour. What this phase
   validates is what it always validated: `<n>.md` and the `--screenshot` file exist
   (`(root / d['material']['shot']).is_file()`). The screenshot is page evidence for every
   candidate, video or not; it is **not** a thumbnail and this plan no longer calls it one
   — see the Rejected-alternatives entry 「The screenshot as the video's サムネ」.
5. The body text, still in memory, goes through Phase 3's entry points, in
   this order, and each doc key has exactly one producer:
   ```python
   doc["title"] = jevjudge.title_of(cand.get("anchor"), body,
                                    canon.key(cand["url"]))  # code, no jev call
   j       = jevjudge.judge(body, question, row, run_dir)
   pub, up = jevjudge.dates(body, run_dir)  # published, updated
   hits    = jevjudge.matched_tokens(body, queries)   # the "hits:" list, pure code
   doc["claim"]        = j["claim"]
   doc["why"]          = jevjudge.compose_why(hits, j["claim"])
   doc["master"]       = {"shipped": j["shipped"]} if j["shipped"] else {}
   doc["self-primary"] = j["self_primary"]
   doc["grade"]        = jevjudge.grade(row, j, j["self_primary"])
   doc["published"], doc["updated"] = pub, up
   ```
   The third argument is `canon.key(cand["url"])` and **not** `canon.key(doc["url"])`:
   step 6 is `url`'s only producer and runs after this block, so reading `doc["url"]`
   here is a `KeyError` on the first document. The two strings are the same string —
   step 6 sets `doc["url"]` from `cand["url"]` — so the fallback title is unchanged.
   `master` is `{}` and not `{"shipped": null}` when there is no artefact:
   `output-contract.json` types `master.shipped` as `string` and does not require it, so a
   null would fail the schema on the first payload that found nothing shipped.
   **The judgement reads the body in memory, while the worker is alive.** No human reader
   ever opens a persisted file: Phase 6's merge opens one on an `unclear` pair, and Phase
   7's `main_unread` leakage clause opens one to compare against what main wrote. Both are
   machines checking machines, which is what `残した材料を読むのは統合判定のjevだけ`
   protects — main is the reader it excludes.
6. `doc["url"]` is `cand["url"]`; `terminal-url` is the visit's `final_url` when it
   differs under `canon.key`, else `null`.
7. When `pointers` is given (a partner row), steps 1-3 are skipped — there is no list page
   to fetch and nothing to shortlist — and the worker builds its own candidate from each
   pointer: `cand = {"url": p["url"], "anchor": None}`, for each `p` in the `--pointers`
   file (`run.py`'s `[{"url", "from-post", "why"}, ...]` shape). Steps 4, 5 and 6 then run
   over it unchanged. Binding `cand` here rather than special-casing the partner path is
   what keeps step 5 a single call site: `title_of`'s no-anchor arm is the one that fires
   for a pointer, and a partner document's title comes from the body's first heading or,
   failing that, its canon key — never from `p["why"]`, which is `run.py`'s prose about
   why the pointer was chased and not the document's own name.

**Acceptance**, in two parts, because only one of them is the executor's to control:
- **Shape, decided deterministically.** `test_jevworker.py::test_material_and_shape`
  drives the whole post-fetch path with a canned jev-browser result — the module's
  `_run_browser` call is monkeypatched to return the two recorded results this phase's
  Targets already create, `tests/fixtures/jev-browser-list.json` for the list page and
  `tests/fixtures/jev-browser-doc.json` for the candidate, each carrying its markdown
  payload and `status: "ok"`, with the screenshot written by the stub — and asserts
  exactly what the live check below asserts: every `material` value resolves under the run
  and source's own material root, carries its declared suffix, and exists; `self-primary`
  is a bool; `title` is a non-empty string. No network, no jev key, same assertions.
- **Movement, decided live.** `api-calls.jsonl` carries a `jev-browser` line with
  `"exit": 0`, and the list page's own
  `material/<run-id>/<source>/<slug>/list.jpg` exists — the two a run produces whatever
  the search returns. When the query yields candidates the same run also leaves an `.md`,
  a `.jpg` and a `.visit.json` per survivor, and the Validation asserts all of it. A query
  that yields none leaves the first two and no candidate files: that is the `LIVE-EMPTY`
  branch below, not a failure of this phase's code, and the two clauses are written apart
  so the branch does not contradict the Acceptance it runs under. The live arm proves the
  worker moves; the fixture arm proves it produces the right thing, and the fixture arm is
  the one that may never be skipped.

**Validation**:
```bash
set -e
S=~/.claude/skills/exsource/scripts
SHELF=~/Projects/exsource-shelf
JW=$(mktemp -t exsource-jw); QF=$(mktemp -t exsource-qf); CHK=$(mktemp -t exsource-chk)
python3 -m pytest -q $S/tests/test_jevworker.py
SMOKE=$(python3 $S/run.py new --shelf $SHELF --question "typed decision model" \
  --target smoke-jev-$(date +%H%M%S) --genre agent-harness --classes literature)
# the checker goes to a file rather than a heredoc, because the SMOKE-EMPTY branch below
# runs it a second time on a second query and a heredoc would have to be pasted twice
cat > "$CHK" <<'PY'
import json, os, pathlib, sys
p = json.load(open(sys.argv[1]))
root = pathlib.Path(os.path.expanduser('~/.local/state/exsource/material')) / sys.argv[2] / 'literature'
docs = p.get('docs') or []
# existence is not enough on its own: a material value that climbed out of the tree, or a
# body written as .txt, would satisfy an is_file() check and break both the merge jev that
# reads the tree and the 置き場は棚repoの外 the constraint sets. So every material value is
# also required to stay under `root` after resolution and to carry its declared suffix.
# `os.path.commonpath` and not `startswith`: a sibling directory whose name merely begins
# with the root's would pass a string test.
SUFFIX = {'body': '.md', 'shot': '.jpg', 'visit': '.visit.json', 'video': '.webm'}
def under_root(rel):
    q = (root / rel).resolve()
    return os.path.commonpath([str(q), str(root.resolve())]) == str(root.resolve())
mat_ok = all(
    under_root(v) and str(v).endswith(SUFFIX[k])
    for d in docs for k, v in (d.get('material') or {}).items()
    if k in SUFFIX and v)
# the movement arm of the Acceptance, asserted and not assumed: the log must carry a
# jev-browser call that exited 0. Without it this block could print PHASE4-PASS over
# material an earlier run left behind, never having looked at whether this run moved.
acl = pathlib.Path(sys.argv[3]) / 'api-calls.jsonl'
lines = [json.loads(l) for l in (acl.read_text().splitlines() if acl.exists() else [])
         if l.strip()]
moved = any(r.get('binary') == 'jev-browser' and r.get('exit') == 0 for r in lines)
# the list page's screenshot is the OTHER half of the movement Acceptance, and it is
# asserted by glob rather than by spelling the slug: the directory name is `slug(text,
# lang)` and the check has no business re-deriving it. `always` is what a run produces
# whatever the search returned; `found` is what it produces only when there were
# candidates. They are separated because the LIVE-EMPTY branch below is an accepted
# outcome of this phase and a single `ok` made it indistinguishable from a broken worker.
listshot = any(root.glob('*/list.jpg'))
always = mat_ok and moved and listshot
found = bool(docs) and all(
    (root / d['material']['body']).is_file()
    and (root / d['material']['shot']).is_file()
    and (root / d['material']['visit']).is_file()
    and isinstance(d.get('self-primary'), bool)
    # title is tested here because nothing downstream fails on an empty one: explain.md
    # would head the section with a bare canon key and the owner's report would carry it,
    # silently, as the name of the document.
    and isinstance(d.get('title'), str) and d['title'].strip()
    for d in docs)
print('SMOKE-OK' if always and found else
      'SMOKE-EMPTY' if always and not docs else
      'SMOKE-FAIL moved=%s listshot=%s docs=%d material=%s'
      % (moved, listshot, len(docs), mat_ok))
PY
echo '{"queries":[{"text":"jev typed decision model","lang":"en"}]}' > "$QF"
python3 $S/jevworker.py --source literature --question "typed decision model" \
  --queries "$QF" --run "$SMOKE" --run-dir "$SHELF/runs/$SMOKE" --out "$JW"
SMOKEOUT=$(python3 "$CHK" "$JW" "$SMOKE" "$SHELF/runs/$SMOKE")
echo "$SMOKEOUT"
case "$SMOKEOUT" in
  SMOKE-OK)    echo PHASE4-PASS ;;
  SMOKE-EMPTY) echo PHASE4-EMPTY-RETRY ;;
  *)           echo PHASE4-FAIL; exit 1 ;;
esac
```
Expected: the last line of output is `PHASE4-PASS`, or `PHASE4-EMPTY-RETRY`, which is
**not** a pass token and must not be read as one: it sends the executor to the
`SMOKE-EMPTY` branch below, which re-runs this block once with a second named query and
passes the phase on its fixture arm only if that second run comes back empty too. One
empty search decides nothing. `set -e` plus the explicit `$SMOKE`
capture mean no earlier failure can leave a stale file behind for the check to read.
This is the one Validation in the plan that captures its token into a variable and
branches with `case`, instead of the `| tee /dev/stderr | grep -qx TOKEN && echo TOKEN2`
form every other phase uses, and the reason is that this phase has **two** accepted
outcomes: `grep -qx SMOKE-OK` fails on `SMOKE-EMPTY`, and the failing `&&` list would then
end the script under `set -e` on an outcome the branch below explicitly accepts. The
`echo "$SMOKEOUT"` does the job `tee /dev/stderr` does elsewhere, and for the same reason:
the one line that says whether this was `SMOKE-EMPTY`, or which of `moved` / `listshot` /
`material` failed, reaches the executor either way. This
smoke calls `jevworker.py` directly, so it produces material and a payload but no
`new.json` and no adopted row; Phase 7 builds its own wired run rather than reusing it.

**Escalation**: none. A jev-browser run that returns `status: "error"` is a hole recorded
on the doc, not a reason to stop.

**When it does not work**:
- `PHASE4-EMPTY-RETRY` — `always` held, so the worker moved and wrote its `list.jpg`, and
  the list page returned nothing for that query today. **Do not re-run the Validation
  block**: its own query line would write the first phrasing back into `$QF` and the
  second attempt would be the first one again. Run the attempt below instead, in the same
  shell, reusing `$CHK` and the `literature` row but taking a **new run id**. The new run
  is not tidiness: `$CHK`'s `moved` arm reads the run's cumulative `api-calls.jsonl` and
  its `listshot` arm globs that run's material tree, and both are already satisfied by the
  first attempt — run the second one into `$SMOKE` and a second attempt that never opened
  a browser would still print `SMOKE-EMPTY` and be counted as the confirmation this branch
  turns on. The `case` then decides over **both** results, so entering this branch without
  a first `SMOKE-EMPTY` is itself a failure rather than something the executor is trusted
  to have checked:
  ```bash
  SMOKE2=$(python3 $S/run.py new --shelf $SHELF --question "typed decision model" \
    --target smoke-jev-$(date +%H%M%S)-b --genre agent-harness --classes literature)
  echo '{"queries":[{"text":"browser agent benchmark","lang":"en"}]}' > "$QF"
  python3 $S/jevworker.py --source literature --question "typed decision model" \
    --queries "$QF" --run "$SMOKE2" --run-dir "$SHELF/runs/$SMOKE2" --out "$JW"
  SECOND=$(python3 "$CHK" "$JW" "$SMOKE2" "$SHELF/runs/$SMOKE2")
  echo "$SECOND"
  case "$SMOKEOUT|$SECOND" in
    "SMOKE-EMPTY|SMOKE-OK")
      echo PHASE4-PASS ;;
    "SMOKE-EMPTY|SMOKE-EMPTY")
      echo "LIVE-EMPTY $(date +%F) $SMOKE jev typed decision model | $SMOKE2 browser agent benchmark" \
        >> "$SHELF/runs/$SMOKE/notes.md"
      echo PHASE4-PASS-FIXTURE-ARM ;;
    *)
      echo "PHASE4-FAIL first=$SMOKEOUT second=$SECOND"; exit 1 ;;
  esac
  ```
  The two patterns are quoted, so the `|` in them is a literal separator and not `case`
  alternation. The note names both run ids as well as both queries, because the second
  attempt now lives in its own run and "which two attempts" is no longer answerable from
  one directory.
  `PHASE4-PASS-FIXTURE-ARM` means both phrasings came back empty and the phase is passed
  on its fixture arm: the shape assertions are already decided by `test_jevworker.py`
  without a network, and an acceptance that depends on what a search page returns on the
  day is not machine-decidable in the sense this plan's own validation rule requires. The
  `notes.md` append is inside that arm and not a separate instruction, because it is only
  true there — it names both queries, and it is the only record of which two attempts were
  empty. A named file in the smoke's own run directory, created by the append when absent,
  so "the run's notes" is a path and not a place the executor has to choose. Then continue
  to Phase 5. Do not escalate, and do not loosen the fixture arm: the two arms exist so
  that exactly this day-dependent result cannot block the plan. Visible condition: the
  block above printed `PHASE4-PASS-FIXTURE-ARM`. A `SMOKE-FAIL` is a different thing and is not this branch:
  it names which of `moved`, `listshot` and `material` failed, and every one of those is
  the worker's own defect.

- A visit returns `status: "stuck"` or `"timeout"` → record `hole: jev-browser <status> on
  <url>` for that candidate, keep the `.visit.json` (Phase 7 reads it), and continue to the
  next candidate. Visible condition: the result JSON's `status` field.
- `truncated: true` with `true_length` above the cap → re-run that one candidate once at
  `--max-chars 60000`, **and send that body to `judge` and `dates` in windows**. Raising
  the fetch cap is safe; raising what reaches a jev call is not, because G11's 32k state
  cap is held by the 16,000-character body cap and by nothing else. So the rule is stated
  here rather than left implied: `jevjudge.judge` and `jevjudge.dates` take a body over
  16,000 characters as consecutive windows of at most 16,000 characters cut on sentence
  boundaries, first window first, and stop at the first window that returns a claim; the
  `published` date is the earliest any window returns. This is G12's three-sentence CJK
  window at a different size and the same mechanism, so a CJK body over the cap is already
  covered by the tighter rule and is not windowed twice. Do not raise the cap for every
  candidate: the README notes markdown "carries navigation chrome". Visible condition: the
  payload's own `truncated` flag.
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
- create `~/.claude/skills/exsource/scripts/tests/fixtures/merge-cluster.json` — `{"docs":
  [eight docs across four clusters], "expect": {"pointer": <the X post's url>, "primary":
  <the paper's url it points at>, "same-claim": [<two urls whose wording differs and whose
  claim does not>], "unmerged": <the url that merges with nothing>,
  "cjk": [<two urls on a `chinese-` row whose claims are the same fact in Chinese>]}}`.
  The fourth cluster is the `cjk` pair and it exists so G12's skip is decided by a test
  rather than asserted in prose: its two documents stay separate, the survivor carries
  `merge-skipped: "cjk"`, and **no jev call is made for that cluster at all**, which is
  what the skip means. It needs no stub, because the condition that selects it is code —
  the row id or the codepoint share — and not a model answer. The `expect` block
  exists so the validation asserts this phase's Acceptance by name rather than by counting
  survivors; every doc in it carries a `source` and a `material.body` path
- create `~/.claude/skills/exsource/scripts/tests/fixtures/merge-bodies/` — one `.md` per
  `material.body` the fixture names, basename-matched to the path in the doc. Without them
  the fixture's `material.body` paths point at nothing, and stage 3's second call would
  take its `read-body: false` arm on every pair, leaving the body-reading branch — the
  whole reason Phase 4 persists anything — untested by the phase that owns it. The
  Validation plants them under `jevenv.material_dir('r-fixture-jev', <source>)` before it
  calls `cluster`

**Interfaces**:
- Consumes: the wave's payloads from Phase 4 (each doc's `source`, `url`, `terminal-url`,
  `claim`, `material.body`, `self-primary`, `grade`, `published`, `title` — the blocking
  key that decides which pairs are compared at all — and `why`, which is carried onto the
  survivor's `merge-evidence` row for a folded key — `claim` is its own doc
  key, not something parsed back out of `why`), and `jevenv.material_dir` /
  `jevenv.worker_env` / `jevenv.log_call` / **`jevenv.merge_base_url`** (Phase 1) — the
  last of those because this phase is the plan's only caller of it, and a Consumes that
  omitted it would leave its executor choosing an endpoint from nothing. A body path is resolved as
  `jevenv.material_dir(run_id, doc["source"]) / doc["material"]["body"]`, which is why
  `source` is on the doc: a cluster routinely spans two rows.
- Produces:
  - `merge.cluster(docs: list[dict], run_id: str, run_dir: Path) -> tuple[list[dict], dict]`
    — the clustered docs and a stats dict, in that order. `run_id` resolves the material root (`jevenv.material_dir`); `run_dir`
    is the shelf's `runs/<run-id>/` and is a **separate** argument because the two are
    different trees and neither is derivable from the other. Stage 3's `jev match` calls
    run under `jevenv.worker_env(base_url=jevenv.merge_base_url())` — the one call site in
    the plan that passes that argument, and it passes `None` on every machine where the
    variable is unset, which is every machine but the Apple-silicon local route — and are
    recorded with
    `jevenv.log_call(run_dir, 'jev', argv, seconds, exit_code)`, the same as every other
    jev call in the plan: unfenced they would carry the ambient API keys past G3, and
    unlogged they would be missing from the evidence done_criteria (3) is read off, which
    is the file Phase 8's check (3) decides on.
    Each survivor gains `merged-from: [<canon key>, ...]` (empty list when it merged with
    nothing) and `merge-evidence: [{"key": "<canon key>", "stage": 1|2|3,
    "independent": bool, "score": "same"|"unclear",
    "confidence": float, "read-body": bool, "why": "<the folded doc's own why>"}]`, where
    `read-body` says whether the pair needed the second, body-reading call and `why` is the
    folded document's trail — `merged-from` holds canon keys only, so the prose lives
    here.
    `stage` is which of the three stages below folded the pair, and `independent` is the
    field done_criteria (1) is decided on. Both are written **here** and not derived later,
    because this is the only place both bodies are in hand: a reader downstream would have
    to open two material files to recompute what this function already knows.
    `independent` is computed in code, never by jev, and only on a `stage: 3` row — stages
    1 and 2 fold on a url relation, so they are `independent: false` by construction. It is
    `true` when **all three** hold between the two documents: neither body contains the
    other's `canon.key` or its bare url, `canon.project_key` differs or is `None` on both,
    and the two `source-urls` sets are disjoint under `canon.key`. That is 「互いにリンクも
    出典も無い」 stated as three tests over text this function has already loaded. A pair
    that fails any of them is folded exactly as before and simply carries
    `independent: false`. No doc is deleted: a merged doc is marked
    `merged-into: "<canon key>"` and dropped from the ranked list, so the record still
    shows what was folded.
    A survivor also carries `merge-skipped: "cjk"` when G12 skipped the body call for its
    cluster, and carries no such key otherwise. It sits on the survivor because G12 decides
    per cluster and the survivor is the cluster's one durable document — `merge.report` is
    handed documents and nothing else, so without this field it would have to re-decide
    G12 to emit the `skipped` key its own shape declares, which is the second clustering
    that interface forbids.
    The second element is `stats`: `{}` on an ordinary run, and
    `{"capped": {"kept": <int>, "dropped": <int>}}` when the 400-pair cap fired, counting
    stage-3 pairs and not documents. It is a second return value rather than a key on a
    document because the cap is a property of the wave and of no single doc, and because
    Phase 7 has no other carrier for it: a `cluster` that returned documents alone would
    leave that branch recording a fact into a file it had no way to reach.
  - `merge.report(clustered: list[dict]) -> list[dict]` — the human-readable side, derived
    from `merge.cluster`'s documents and never a second clustering: one entry per cluster,
    `{"survivor": "<canon key>", "members": ["<canon key>", ...], "evidence": [<the
    survivor's merge-evidence rows>], "won-by": "url"|"pointer"|"claim"}`, where `won-by`
    names which of the three stages below folded the cluster — plus one optional key,
    `"skipped": "cjk"`, copied onto the entry from the survivor's own `merge-skipped`
    field and present exactly when that field is. It is declared here and not only in the
    `merge.json` shape below because that file's `clusters` value **is** this list: a key
    the shape describes and the producer never emits is a key nothing writes.
  - `merge.py --run <run-id> --wave <nn> --shelf <shelf> [--apply]` — prints
    `merge.report`'s entries; `--apply` rewrites the wave's payloads in place.
  - `<shelf>/runs/<run-id>/waves/<nn>/merge.json` — **both shapes in one file**, because
    two consumers read it and they read different things:
    `{"clusters": <merge.report's list>, "docs": <merge.cluster's documents>}`, plus
    two keys written **only** by the two "When it does not work" branches that produce
    them and absent otherwise, declared here because a branch that records a fact into a
    file whose shape does not hold it has recorded nothing:
    `"capped": {"kept": <int>, "dropped": <int>}` at the top level, copied straight from
    `merge.cluster`'s `stats["capped"]`; and `"skipped"` on the **cluster** entry inside
    `clusters`, as `"skipped": "cjk"`, which `merge.report` put there because CJK skipping
    is decided per cluster (G12) and a file-level key could not say which one was skipped. Both are read by
    nobody in this plan and exist for the person reading the run afterwards; Phase 7's
    writer preserves whatever keys the file carries rather than rebuilding it from the
    two it names, so neither can be dropped on the wired path.
    `merge.py` and any human read `clusters`; `docs` is what `--apply` writes back into
    the wave's payloads, and it is the only place the `merged-from` / `merged-into` fields
    exist before Phase 7's widened whitelist carries them into `new.json`. **Phase 8's
    check (1) reads `new.json`, not this file**, and so does its pick-reach test: `docs` is
    here for `--apply`, and a reader that took it as the merge record would be reading a
    per-wave staging file instead of the one the wave boundary preserved.
    Phase 8's check (1) does **not** read this file: it reads
    the wave's `new.json`, because `key` is assigned in `cmd_wave`'s keying loop
    (`run.py:1607`, `key, seen = doc_key_seen(doc, index)` — 1608 is the
    `if not key or key in seen_keys` guard, not the assignment) which runs *after* the
    1556 merge call, so the documents in
    `merge.json` carry no `key` and an index over them would be empty. Both files hold the
    same documents; only one of them holds them keyed. An executor writing only one of the two keys breaks the
    other consumer silently, so both are named here and Phase 7 writes the pair.

**How it merges**, in three stages, cheapest first:
1. **URL identity, in code.** `canon.key` on `url`, then on `terminal-url`. Where two docs
   share either key they are the same document and the merge is free. This is the layer
   exsource already has (`run.py:408 fingerprint_urls`, `:437 url_dup_of_known`) and it is
   kept unchanged — the owner's 「もちろんurlは前提だが」.
2. **Primary-source folding, in code.** Where doc A's `terminal-url` canon-keys to doc B's
   `url`, A is a pointer to B: B survives and A folds into it. **A's canon key** — not its
   `why` — is what goes on B's `merged-from`, because `merged-from` is a list of canon keys
   everywhere else in this plan and Phase 8's done-criteria (1) assertion looks each entry
   up as one. A's `why` is carried on B's `merge-evidence` row for that key, in the `why`
   field of `{"key", "score", "confidence", "read-body", "why"}`, which is where the trail
   belongs and where nothing indexes it. This is the 「そのさきを把握してそこからurl除去」
   case, and it costs nothing because Phase 4 already resolved every `final_url`.
3. **Claim identity, by jev.** Only for the pairs the first two stages left apart. Code
   blocks the candidate pairs first — same row, or overlapping title tokens, or published
   within 14 days of each other — so the number of jev calls is bounded by the block, not
   by `n²`. Each surviving pair goes to one `jev match` call over the two claim spans.
   `jev match` returns one of its own three decisions — `same`, `unclear`, `different` —
   and this plan does not rename them: `same` merges, `different` does not, and `unclear`
   is the one that costs a second call. On `unclear`, or on `same` under confidence 0.6,
   the pair is re-asked with the first 2000 characters of each `material.body` appended to
   the state. **A body path that does not resolve to a file is not an error**: the doc's
   `material.body` is resolved against `jevenv.material_dir(run_id, doc["source"])` and, if
   either side is missing, the second call is made with the two claim spans alone and the
   pair's `merge-evidence` row records `read-body: false`. A run whose material root was
   cleaned, and the fixture run in this phase's own Validation, both take that path; a
   `cluster` that raised on a missing file would make the merge depend on disk state
   nothing downstream guarantees. That second call is the only **judgement** that reads a persisted body, and
   it is what makes Phase 4's persistence worth its disk. One other reader exists and is
   not a judgement: Phase 7's `main_unread` leakage clause diffs the bodies against what
   main wrote. 「残した材料を読むのは統合判定のjevだけ」 excludes main, not the gate.

   This shape is the vendor's, not ours: shelf row
   `r-20260922-exsource-jev-literature-002`,
   `docs.typesafe.ai/cookbooks/entity_alignment`, crawler date 2026-09-20. Its claim, quoted
   as the row carries it: "Shipped cookbook for typed duplicate detection without requiring
   a shared URL: one Score (different / related / same) plus field Nouls per candidate pair,
   ThreadPoolExecutor over 450 Magellan beer pairs, nearest-level routing with no fitted
   threshold." An earlier draft quoted that row as also saying **blocking is done in code
   before the model is called**. It does not say that, and the distinction matters because
   this is the sentence the whole stage-1/stage-2 design leans on. What the source supplies
   is: one Score per candidate pair, three levels, nearest-level routing, no fitted
   threshold, and a candidate set of 450 pairs that reached the model already narrowed.
   **Blocking in code before the call is this plan's own choice**, not the cookbook's
   instruction — a defensible one, and stated here as a choice. Two texts that cite no
   source and use unlike wording are exactly the case it is written for, which is the
   owner's 「ソース言及なしだったり変な表現しているけど実際は同じことを言っている」.
4. **Survivor selection, in code.** Within a cluster the survivor is, in order: the
   `self-primary` doc; else the doc whose `url` another member points at; else the best
   grade; else the earliest `published`; else the lexically smallest canon key — a total
   order, so the result does not depend on input order and `test_merge.py` can assert it.

**What main receives**: one ranked list of survivors, each with `why` at or under 200
characters and a `merged-from` count. Main reads no body, no screenshot and no video (G6).
The persisted material is opened by two machines and no person: stage 3 above, and Phase
7's `main_unread` leakage clause.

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

**Validation**:
```bash
set -e
S=~/.claude/skills/exsource/scripts
python3 -m pytest -q $S/tests/test_merge.py
python3 - <<'PY' | tee /dev/stderr | grep -qx MERGE-OK && echo PHASE6-PASS
import json, sys, pathlib, tempfile
sys.path.insert(0, str(pathlib.Path.home() / '.claude/skills/exsource/scripts'))
import merge
docs = json.load(open(pathlib.Path.home()
    / '.claude/skills/exsource/scripts/tests/fixtures/merge-cluster.json'))['docs']
import canon
# a throwaway run dir: cluster logs its jev calls to <run_dir>/api-calls.jsonl and the
# fixture run must not write into the shelf
rdir = pathlib.Path(tempfile.mkdtemp())
# the fixture's bodies are planted under the run's real material root first, so the
# stage-3 second call reads a file instead of taking the read-body: false path. Planting
# them is what makes `unclear` a covered branch here rather than an untested one, and the
# run id is a fixture id, so nothing of a real run is touched.
import jevenv, shutil
FIXB = (pathlib.Path.home()
        / '.claude/skills/exsource/scripts/tests/fixtures/merge-bodies')
for d in docs:
    rel = (d.get('material') or {}).get('body')
    if not rel:
        continue
    dst = jevenv.material_dir('r-fixture-jev', d['source']) / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(FIXB / pathlib.Path(rel).name, dst)
out, _stats = merge.cluster(docs, 'r-fixture-jev', rdir)
by_url = {d['url']: d for d in out}
live = [d for d in out if not d.get('merged-into')]
# a FRESH load for the reversed run. `merge.cluster` returns the same objects it was
# handed, mutated in place (Phase 7 depends on exactly that), so re-clustering `docs`
# would re-cluster documents that already carry `merged-into` and `merge-evidence` from
# the call above, and the comparison would prove nothing about input order.
rev_in = json.load(open(pathlib.Path.home()
    / '.claude/skills/exsource/scripts/tests/fixtures/merge-cluster.json'))['docs']
rev, _ = merge.cluster(list(reversed(rev_in)), 'r-fixture-jev', rdir)
stable = sorted(d['url'] for d in live) == sorted(
    d['url'] for d in rev if not d.get('merged-into'))
# the fixture names the three things Acceptance claims, so each is asserted by name
e = json.load(open(pathlib.Path.home()
    / '.claude/skills/exsource/scripts/tests/fixtures/merge-cluster.json'))['expect']
worded_a, worded_b = e['same-claim']
cjk_a, cjk_b = e['cjk']
rep_entries = merge.report(out)
cjk_surv = [d for d in (by_url[cjk_a], by_url[cjk_b]) if not d.get('merged-into')]
checks = {
    'count': len(live) == 5,
    'stable': stable,
    # G12's skip, decided here and not in prose. Three things at once, because any one of
    # them alone passes on a broken implementation: the pair must NOT fold, the survivor
    # must carry the marker, and `merge.report` must have copied it onto its entry -- the
    # carrier added in round 37 is worthless if nothing reads it back out.
    'cjk-skipped': (len(cjk_surv) == 2
                    and all(d.get('merge-skipped') == 'cjk' for d in cjk_surv)
                    and all(any(x.get('survivor') == canon.key(d['url'])
                                and x.get('skipped') == 'cjk' for x in rep_entries)
                            for d in cjk_surv)),
    'pointer-folds': by_url[e['pointer']].get('merged-into') == canon.key(e['primary']),
    'same-claim': (by_url[worded_b].get('merged-into') == canon.key(worded_a)
                   or by_url[worded_a].get('merged-into') == canon.key(worded_b)),
    # the fold is half of it. Acceptance also requires the survivor to record WHY, as a
    # merge-evidence row scored `same` for the folded key -- a cluster that folded the
    # pair and wrote `unclear`, or wrote no row at all, would pass 'same-claim' and ship
    # a merge no later reader could check. This is done_criteria (1)'s evidence, not its
    # bookkeeping.
    'same-evidence': any(
        ev.get('score') == 'same'
        and ev.get('key') in (canon.key(worded_a), canon.key(worded_b))
        for d in live
        for ev in (d.get('merge-evidence') or [])),
    'unmerged': (not by_url[e['unmerged']].get('merged-into')
                 and by_url[e['unmerged']].get('merged-from') == []),
    # the run_dir argument is only worth having if the calls actually land in it: the
    # fixture's same-claim pair is a stage-3 jev match by construction, so at least one
    # jev line must be in the throwaway log. Without this a cluster that ignored the
    # argument and called jev outside worker_env prints MERGE-OK and takes the G3 hole
    # the argument was added to close.
    'logged': any(json.loads(l).get('binary') == 'jev'
                  for l in (rdir / 'api-calls.jsonl').read_text().splitlines()
                  if l.strip()) if (rdir / 'api-calls.jsonl').is_file() else False,
}
# Two groups, because they are decided by different things. The code checks must hold on
# every run: stages 1 and 2 make no jev call at all, so `pointer-folds`, `unmerged` and
# `logged` are this phase's implementation and nothing else. The other four all turn on a
# live `jev match` answer over the fixture's two differently-worded claims, and a model
# that answers `unclear` there fails a correct implementation. `stable` is among them and
# not among the code checks: the two runs it compares each make their OWN stage-3 call on
# the same pair, so a model that answers `same` one way and `unclear` the other fails an
# implementation that is perfectly order-stable. Order stability is enforced where it can
# be decided — `test_merge.py` above asserts it under each of the three stubbed decisions,
# which is also where `count`, `same-claim` and `same-evidence` are decided, and that arm
# may never be skipped. These four are reported here, not enforced.
# `cjk-skipped` belongs with the CODE group and not with these: G12's skip is selected by
# the row id or the codepoint share, so it is decided without asking the model anything,
# and the whole point of the marker is that a cluster reaches this list having made no jev
# call at all. A check computed and then left out of both tuples enforces nothing, which
# is what an earlier draft did to it.
CODE = ('pointer-folds', 'unmerged', 'logged', 'cjk-skipped')
JUDGED = ('count', 'same-claim', 'same-evidence', 'stable')
bad_code = [k for k in CODE if not checks[k]]
bad_judged = [k for k in JUDGED if not checks[k]]
if bad_code:
    print('MERGE-FAIL ' + ','.join(bad_code))
elif bad_judged:
    # not a failure of this phase: the live model did not call the fixture pair the same.
    # Phase 8 measures the merge on a real run; this line says the judgement went the
    # other way on one pair, and the stubbed test has already proved the wiring.
    print('MERGE-OK')
    print('MERGE-LIVE-UNCERTAIN ' + ','.join(bad_judged), file=sys.stderr)
else:
    print('MERGE-OK')
PY
```
Expected: the last line of output is `PHASE6-PASS`. The second `cluster` call over the
reversed input is what makes the survivor rule's totality checkable rather than asserted.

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
  declares. 400 pairs is about $0.02 at the row's own
  body sizes, so the cap is about latency, not cost. **Not** "tighten the block to
  same-row pairs only", which an earlier draft said: a same-row-only block removes every
  cross-source comparison, and done_criteria (1) is exactly a fold between two documents
  that share neither a link nor a source row — the fallback would have made the run
  incapable of demonstrating the criterion it exists to demonstrate, and Phase 8's
  check (1) would fail on a correctly wired implementation. Visible
  condition: `merge.py` prints the pair count before calling jev.
- A cluster's claims are all CJK (G12) → stage 3 is skipped for that cluster and the docs
  stay separate; that cluster's entry in `merge.json`'s `clusters` carries
  `"skipped": "cjk"`, the shape Produces declares — on the cluster and not on the file,
  because another cluster in the same wave may be judged normally. Visible condition: the row id
  starts `chinese-` or `japanese-`, or the claim is over 30% CJK codepoints.
- The concrete-claim regex misses a claim that names an artefact rather than a number
  (`出荷物名` — a release name, a model id, a repository) → the regex carries an
  artefact-name alternative beside its numeric one
  (`[A-Za-z][\w.-]*\s*v?\d+(\.\d+)*` and `gh:[\w.-]+/[\w.-]+`), so a claim whose only
  concrete content is a shipped name still counts as concrete. Visible condition:
  `claim_substantive` (Phase 3) passes but the claim carries no digit.
- `material.body` is missing for one member of a pair (its worker died) → stage 3 runs on
  the claims alone and records `evidence: claims-only`. Visible condition: the path does
  not exist.

---

### Phase 7: wiring — the jev runtime, the gate checks, and the skill's own words

Nothing before this phase is reachable from `/exsource`. This phase connects them and
makes the constraints mechanical.

**Targets**:
- modify `~/.claude/skills/exsource/scripts/dispatch.py` (the bind→runtime chain at
  713-756; `BIND_TOOLS` at 83-88)
- modify `~/.claude/skills/exsource/scripts/run.py`:
  - replace the wave-0 `wanted` line at 1272-1273 with the `wave`-field read G16 spells
    out **including its `or {"shelf"}` arm**, so wave 00 reaches `web-chatgpt` and the
    legacy table, which carries no `wave` field, is unaffected;
  - make `if wave_n == 0: continue` the first statement of `chase_prep`'s loop at 1397,
    so wave 0 generates leads without firing a chase worker per pointer (G16);
  - **fold the owner's x leads into `community-x-chase`'s pointer file**, which is the one
    place `x-leads.json` enters a run (G17). `chase_prep` writes each chasing row's
    `<disp_dir>/<sid>.pointers.json` from the wave's `needs-chase` documents; for the row id
    `community-x-chase`, and on wave 1 only, it appends one entry per line of
    `<run_dir>/x-leads.json`:
    ```python
    if row["id"] == "community-x-chase" and wave_n == 1:
        for lead in load_json_optional(rd / "x-leads.json", []):
            pointers.append({"url": lead["url"],
                             "from-post": "owner",
                             "why": "owner-supplied x lead (G17)"})
    ```
    `from-post: "owner"` and not a post url, because the owner is where this pointer came
    from and a fabricated source url would be a claim about a page nothing opened. The
    partner then runs exactly as it always does — Phase 4 step 7 builds
    `cand = {"url": p["url"], "anchor": None}` from each pointer and steps 4, 5 and 6 judge
    the terminal artefact — so **no new code path reads these urls**: they join the pointer
    stream that already exists. The row is `community-x-chase` and not a new row because its
    registry route is already "Consumes destination URLs from community-x needs-chase
    pointers; do not search X again": a chase that never searches x is exactly what an
    owner-supplied lead needs. `load_json_optional` with `[]` is the default, so a run with
    no `x-leads.json` appends nothing and the partner behaves as it does today.
    A lead whose url is itself the primary artefact (the owner pasted a repository rather
    than a post) needs no special case: Phase 4's `self-primary` path (Phase 5) marks it
    `needs-chase: False` with `terminal-url` equal to its own url, and it is judged in place;
  - call `merge.cluster` **after the chase replacement loop ends**, on the statement
    following `candidates = replaced` at `run.py:1556` (verified 2026-09-24), and **not**
    after `_run_chase_jobs` — that call is at 1485, 1484 is `chase_job_preps.append(prep)`,
    and the loop that swaps each pointer for its terminal document runs 1488-1556. Merging
    before it would cluster unchased pointers and the clustering would then be overwritten
    by the replacement, so the one thing Phase 6 exists to fold would be folded on the
    wrong documents. The call is written out rather than left to the executor, because
    `merge.cluster` takes a bare doc list while `candidates` is a list of `(sid, doc)`
    pairs (`rd` is `cmd_wave`'s own run dir, bound at `run.py:1252`, and is the third
    argument because stage 3's `jev match` calls are logged to `<rd>/api-calls.jsonl`) and after the chase the tuple's `sid` is the **pointer's** row, not the terminal
    document's — guessing the pairing back would decide every `source` in `new.json`:
    ```python
    _merged, _stats = merge.cluster([d for _, d in candidates], run_id, rd)
    _by_id = {id(d): sid for sid, d in candidates}
    candidates = [(_by_id[id(d)], d) for d in _merged]
    ```
    `merge.cluster` returns **every** document it was handed in the first element of its
    pair — survivors and folded alike, the same objects, mutated in place — so identity is
    the pairing and no `source` is invented. `_stats` is the second element and is used
    seven lines below, where `merge.json` is written. It drops nothing, and three other places in this plan depend on that: Phase 6
    says in so many words "No doc is deleted", its own `MERGE-OK` validation looks the
    folded documents up by url, `runhelp.py write-order` omits a document **because** it
    carries `merged-into` (which requires the document to be in `new.json` to be omitted
    from the order), and Phase 8's pick-reach test (d) looks each `merged-from` key up as a
    url a run reached. A `cluster` that returned survivors only would leave every one of
    those reading an empty set, and a pick the run had in fact folded would be reported as
    a miss. What "dropped from the ranked list" means is exactly and only
    `write-order`'s omission; nothing is dropped from the record.
    It must run **before** the keying loop, which opens at `run.py:1606`
    (`for sid, doc in candidates:`; 1607 computes the key, 1608 is the `if not key`
    guard, read 2026-09-24), so the merge keys reach `new.json`
    through the whitelist widened below. Write the report to `waves/NN/merge.json` in the
    shape Phase 6 declares — `{"clusters": [...], "docs": [...]}`, **plus whatever
    optional keys that wave produced**: `capped` at the top level is `_stats["capped"]`
    from the `merge.cluster` call above, written when that dict is non-empty and the key
    omitted when it is empty; a cluster's `skipped` is already on its `merge.report` entry
    and reaches the file by being written out with it. So a capped or CJK-skipped wave
    says so on the wired path —
    the same file `merge.py --apply` writes, because Phase 8 reads that file and the wired
    path is the only one a real run takes;
  - change `format_doc_section`'s claim line at `run.py:743`, which today reads
    `claim = (doc.get("why") or title or "").strip() or title` — the `claim:` line of every
    `explain.md` section is filled from **`why`**. It becomes the doc's own `claim` with
    the old expression as the fallback: `claim = (doc.get("claim") or doc.get("why") or
    title or "").strip() or title`. This is a `run.py` edit and not the `SKILL.md`
    sentence below, and leaving it out breaks the wired run in a way no other target
    catches: `cmd_adopt` takes the shelf row's `claim` from that very line
    (`run.py:2243`, `sec["claim"]`), so the row would carry the composed `why` while the
    wave doc carries the claim span, and `main_unread`'s clause 2 — BLOCK when an adopted
    row's `claim` is not byte-identical to its doc's `claim` — would BLOCK this phase's
    own Acceptance run. The SKILL.md edit says what `rank` does; this line is what makes
    it true.
  - make `cmd_rank` skip the documents `merge` folded, at `run.py:1734-1740`. Today it
    reads every doc in `new.json`, requires `set(order) == set(keys)` and dies
    `ORDER-KEYS` otherwise. `runhelp.py write-order` omits a `merged-into` document **by
    design** (its Produces below), and `merge.cluster` keeps that document in `new.json`
    **by design**, so on any wave that folded anything the two designs collide and `rank`
    exits 2 before this phase's Acceptance can run — and Phase 8 runs the same `rank` on
    both sides. The edit is one split, after `docs` is loaded:
    ```python
    live = [d for d in docs if not d.get("merged-into")]
    ```
    `live` is what the `keys` comparison, the rank assignment and `ranked_docs` read;
    `new_obj["docs"] = docs` still writes the full list back. The equality
    test is **kept** rather than loosened to a subset: a truncated or stale order file is
    exactly what `ORDER-KEYS` is for, and `set(order) != set(live keys)` still catches it.
    Without the split the entry loop also raises `KeyError: 'rank'` on the first folded
    document it reaches (`run.py:1761`, `"rank": doc["rank"]`), and `ranked_docs` would
    sort folded documents to the front with rank 0 and write them into `explain.md` and
    the study guide — the ranked list Phase 6 exists to keep them out of.
    The **`ranking.json` entry loop is the exception and still walks every doc**, because
    `gate.py`'s existing `check_ranking_consistent` (`gate.py:552-578`) BLOCKs unless
    `ranking.entries`' key set equals the key set of every doc in every wave's `new.json`
    — the folded ones included. A `rank` that gave them no entry would exit 0 and then
    fail `gate.py all`, which both Phase 7's Acceptance and Phase 8's `run_side_b` require.
    So a folded document gets an entry like any other, with `"rank": doc.get("rank")`
    (it has none yet) and **`"status": "merged"`** in place of `"live"`. That status is
    what keeps it out of the two places a `live` entry would carry it:
      - `rebuild_ranking` (`run.py:1011-1012`) partitions on `"rejected"`; the partition
        becomes `{"rejected", "merged"}`, so a folded entry sorts to the tail with the
        rejected ones instead of being interleaved with the survivors main reads about.
      - `cmd_adopt` (`run.py:2235`) skips an entry whose status is `rejected` or
        `adopted`; `merged` joins that tuple. Without it a folded document with grade A or
        B is **adopted to the shelf**, which is the merge undone at the last step: two
        rows for one document, and a shelf that does not show the fold the run's own
        `new.json` records.
    `merged` is a new status word and not a reuse of `rejected`, which `run.py:1875` and
    `run.py:1916` write when a document was judged and turned down. A folded document was
    neither judged nor turned down, and a record that said so would be false.
    **Where this is checked.** Nothing in the wired run below can be relied on to fold a
    document — whether a two-wave smoke happens to produce a merge pair is the run's
    business, not the plan's — and `gate.py`'s `check_ranking_consistent` compares key
    sets and never reads `status`, so `gate.py all` prints PASS whether the entry says
    `merged` or `live`. The three consequences are therefore asserted in
    `test_wiring.py`, over a synthetic three-doc wave written into a `tmp_path` run dir:
      1. `cmd_rank` over a `new.json` whose second doc carries `merged-into` exits 0 and
         writes a `ranking.json` whose `entries` key set equals **all three** docs' keys,
         whose three entries **all** carry integer ranks, and whose folded entry carries
         `"status": "merged"` together with a rank strictly greater than either live
         entry's. The `"rank": doc.get("rank")` specified above is the entry's birth
         value and **not** what lands on disk: `cmd_rank` passes the whole entry list
         through `rebuild_ranking` before it writes (`run.py:1777`,
         `entries = rebuild_ranking(entries, order_index)`), and that function closes with
         `for i, e in enumerate(combined, 1): e["rank"] = i` over `live + rejected`
         (`run.py:1025-1027` — 1025 builds `combined`, 1026 is the loop header and 1027
         is the assignment), renumbering every entry including the tail. The folded
         entry's `None` therefore survives only as far as that call, and an assertion of
         `"rank": None` on disk would fail against a correct implementation rather than
         catch a wrong one. `doc.get("rank")` is still the right birth value — it is there
         so the entry loop does not raise `KeyError: 'rank'` on a document the `live`
         split skipped — but nothing downstream reads it, so the test asserts the rank
         `rebuild_ranking` produced and not the one the entry was born with.
      2. `rebuild_ranking` over those entries puts the `merged` one behind every `live`
         one — the same tail the `rejected` ones land in, which is exactly what the
         widened partition buys and what assertion 1's rank comparison reads.
      3. `cmd_adopt` over that ranking, with the folded doc graded `A`, writes **no** row
         whose `source-urls` contain its url, and one row for each live A/B doc.
    A `rank` left writing `live` fails 1 and 3; a `rebuild_ranking` partition left at
    `{"rejected"}` fails 2. That is the whole of the merged-status contract, and it is
    where a fifth gate check would otherwise have to go.
  - widen the `new.json` item whitelist at `run.py:1615-1631` — the `item: dict[str, Any]
    = {` literal at 1615 through its closing brace at 1631, read 2026-09-24 — which today copies a fixed
    set of keys off the payload doc and drops everything else. `source` is already there;
    `claim`, `material`, `self-primary`, `jev` and `extraction_problems` must be added, or
    every key Phase 4 produced is discarded at the wave boundary and `main_unread`,
    `sources_fetchable` and `rank`'s `claim:` line all read nothing. **Phase 6's three
    merge keys go in the same widening** — `merged-from`, `merged-into` and
    `merge-evidence` — because `merge.cluster` runs at 1556, upstream of this copy, and a
    key this list omits is dropped: without them `new.json` carries no merge record at all,
    Phase 8's check (1) and its pick-reach test (d) both read an empty field, and every doc
    `merge` folded reappears in the ranked list as a survivor. Eight keys are added, not five.
- modify `~/.claude/skills/exsource/scripts/gate.py` (four checks, each registered in
  **both** `CHECK_NAMES` at line 40 and `CHECKS` at line 827 — `gate.py all` iterates the
  tuple and `gate.py check` reads the dict; a check in only one of them is silently never
  run by `all`)
- create `~/.claude/skills/exsource/scripts/jevterms.py` and
  `~/.claude/skills/exsource/scripts/tests/test_jevterms.py` (the wave 0 → wave 1 lift)
- modify `~/.claude/skills/exsource/SKILL.md`
- create `~/.claude/skills/exsource/scripts/runhelp.py`
- create `~/.claude/skills/exsource/scripts/tests/test_wiring.py`
- modify the `SOURCES_PATH` constant in all **four** scripts that define one:
  `run.py:20`, `dispatch.py:21`, `gate.py:17`, `brief.py:15` (verified 2026-09-22).
  `run.py` shells `brief.py` for every wave, so missing it would render a run's briefs from
  a table that run was not dispatched against; missing `gate.py` would gate it against the
  wrong table. Both matter to any run made with `EXSOURCE_SOURCES` set — the revert path,
  and a test fixture's table. `test_wiring.py` asserts all four read the override.
- create, in the **real** shelf `~/Projects/exsource-shelf`: the wired smoke's own
  `runs/<smoke id>/` tree, the `rows/<id>.json` its `adopt --wave 01` writes there, and the
  `index.md` lines those rows add. An earlier draft of this line claimed the smoke runs
  against a `mktemp -d` shelf; it does not, and the Validation below has always used
  `SHELF=~/Projects/exsource-shelf`. That is deliberate and is left as it is: the four new
  gate checks read `rows_for_run` and `index.md`, and a scaffolded temp shelf would prove
  they pass over an empty directory rather than over the shelf they will actually gate.
  G7's staging rule governs it exactly as it governs Phase 8 — `git add runs/<run-id>`,
  then in adopt `index.md` plus each touched `rows/<id>.json`.
- create, as a second and genuinely throwaway shelf: the `mktemp -d` tree the
  planted-negative block builds (`$TMP`), which holds a copy of the smoke's run and the
  deliberately broken rows each of the four checks must BLOCK on. That one never receives
  an `adopt`.

**Interfaces**:
- Consumes: `jevworker.py`'s CLI (Phase 4); **both** of Phase 6's entry points —
  `merge.cluster` for the documents and `merge.report` for the human-readable clusters,
  because `waves/NN/merge.json` is the pair `{"clusters": <merge.report's list>, "docs":
  <merge.cluster's documents>}` and a Phase 7 that called only `cluster` would write a
  file whose `clusters` key is empty and no human reader of a wave can see what folded; `jevenv`
  (Phase 1); `gate.check_claim_substantive` (Phase 3), which is not this phase's to write
  but is in the same `CHECK_NAMES` / `CHECKS` registry this phase adds four checks to and
  runs under the `gate.py all` its Acceptance requires — a Phase 7 that rebuilt either
  container instead of appending would silently drop it; the row fields `bind: "jev"`,
  and **`wave: int`** (Phase 2 — the `cmd_wave`
  row filter below is `{r["id"] for r in sources if r.get("wave") == 0}`, so `wave` is as
  load-bearing here as `bind`); and the six document keys Phase 4 puts on a doc —
  `claim`, `material`, `self-primary`, `jev`, `extraction_problems` and `source` — which
  are what the widened `new.json` whitelist below carries across the wave boundary and
  what `main_unread`, `sources_fetchable` and `rank`'s `claim:` line then read. Six more
  document keys reach this phase's two helpers and are consumed just as really:
  `jevterms.py` reads `title`, `url` and `why` off wave 00's documents (its `--wave0`
  contract), and `runhelp.py write-order` reads `grade`, `published` and `merged-into` to
  decide the order and to omit a folded document from it. A **seventh** Phase 4 document
  key, `master`, is consumed on a path this phase does not touch and is named here so the
  omission is not read as an oversight: it is already in `run.py`'s `new.json` item
  constructor (`"master": doc.get("master"),` at `run.py:1624`, read 2026-09-24), so it
  is deliberately **not** in the widening list above, and `adopt` then carries it to the
  shelf row. No check in this plan reads it off the row — Phase 8 reads `master.shipped` off
  the **document**, in its pick-reach test (e) — and it is named here only so that its
  absence from the widening list is not read as an oversight. A widening that added it again
  would be harmless.
- Produces:
  - `dispatch.py` keeps its existing `chatgpt` bind branch **unchanged and reachable**
    (G15): `web-chatgpt` is wave 0's lead generator and is still dispatched. Only the
    `web`, `x`, `shell` and `mixed` branches stop being reached, because no row binds to
    them any more. Nothing is deleted (G15's reasoning about the shelf's historical rows).
  - `jevterms.py --wave0 <waves/00 dir> --question <text> --base <the wave-01 base query
    file `runhelp.py write-queries --wave 01` just wrote> --out <file>` — the lift, and the one place G13's boundary is enforced in code.
    **The input is named, not "the returned text".** `jevterms.py` reads exactly two
    things under `--wave0`, and nothing else in that directory:
      1. `<wave0>/new.json` → for each document, the three string fields `title`, `url`
         and `why`, concatenated with newlines. `why` is wave 00's own prose and is read
         **only here**, as a character source; G13 bars it from becoming a record value,
         not from being cut up.
      2. `<wave0>/dispatch/web-chatgpt.json` → `payload.docs[*].title`, `.url`, `.why`,
         the same three fields, for the documents that did not survive into `new.json`.
    A missing or unreadable file is skipped silently and the other still counts; both
    missing means zero terms, which is G16's `wave0-absent` mode, not an error.
    Candidate terms are cut out of that text **by regex, never generated**:
    four extractors, each a literal pattern, applied to that text with `re.findall` and
    deduplicated case-insensitively:
    ```python
    VERSION = r'[A-Za-z][\w.-]*\s*v?\d+(?:\.\d+)+'
    REPO    = r'(?:gh:|github\.com/)([\w.-]+/[\w.-]+)'
    QUOTED  = r'[“"\u300c]([^”"\u300d\n]{2,40})[”"\u300d]'
    CAPRUN  = r'\b(?:[A-Z][\w.-]+)(?:[ -](?:[A-Z][\w.-]+)){1,3}\b'
    ```
    A term shorter than 3 characters, longer than 60, or already a token of `--question`
    (casefolded) is dropped before jev sees it. jev is then
    asked one typed question per candidate — is this term an entity of the question,
    Choice `yes|no|unclear` — and only `yes` at or above the cookbook's 0.8 confidence
    gate survives. Code assembles the output: for each surviving term `t` and each item
    in `--base`'s `shared`, one new item `{"text": f"{item['text']} {t}", "lang":
    item["lang"]}`. **The output's `shared` is `--base`'s items first, unchanged, then the
    new ones**, capped at three times the base length. Additive by construction (G16):
    wave 1 can only gain queries, never lose one, so a wrong term cannot cost recall. No
    string jev produced reaches the file: a term is a page span and the sentence around it
    is discarded.
    The written file must satisfy `cmd_queries` exactly (`run.py:1126-1142`, read
    2026-09-23), and its three rejections are why this is spelled out rather than left to
    the executor:
    ```json
    {"wave": 1, "shared": [{"text": "...", "lang": "en"}], "per-class": {}, "focus": ""}
    ```
    `wave` must equal the `--wave` argument or `queries` dies `QUERIES-WAVE`; `shared`,
    `per-class` and `focus` must all three be present or it dies `QUERIES-SHAPE`; and
    `site`, `probe-sites` and `since` must all be **absent** — `run.py` fills them itself
    from the previous wave's `next.json` and from `question.json`, and their presence dies
    `SITE-FROM-NEXT` / `SINCE-FROM-QUESTION`. `--base` is **not** wave 00's
    `queries.json`: that file does carry all three (`run.py:1106-1116`) and is never passed
    here — jevterms reaches wave 00 only through `--wave0`, and only for its documents.
    `--base` is the wave-01 file `runhelp.py write-queries --wave 01` wrote, whose shape
    (Phase 7, `runhelp.py`) already omits `site`, `probe-sites` and `since` by
    construction. The lift copies its `shared` through unchanged, copies `per-class`, and
    carries `focus` unchanged, so the three rejections above cannot fire on a file this
    pipeline produced, and the executor has one file to pass, not two.
  - `run.py`: wave order. Exactly **two lines** change, and both are about wave 0.
    First, the row filter. `cmd_wave` today reads (`run.py:1272-1273`, verified
    2026-09-24):
    ```python
    if wave_n == 0:
        wanted = {"shelf"}
    ```
    which would skip `web-chatgpt` with `skip-reason: wave-0-shelf-only` and leave G16
    without its lead generator. It becomes:
    ```python
    if wave_n == 0:
        wanted = {r["id"] for r in sources if r.get("wave") == 0} or {"shelf"}
    ```
    The `or {"shelf"}` is what keeps a pre-plan table runnable: `sources.legacy.json`
    carries no `wave` field on any row, the set comes out empty, and a run made against it
    does wave 0 exactly as it does today — unchanged by construction rather than by a flag.
    Second, the wave-0 chase suppression. `chase_prep`'s loop head is `for row in
    to_dispatch:` (`run.py:1397`, verified 2026-09-24), and the row is skipped only for a
    missing `chase` or an `effective_bind` of `local`. Today wave 0 carries only `shelf`,
    which is `bind: local`, so nothing chases; `web-chatgpt` is `bind: chatgpt` with
    `chase: web-chase` and `pointer-only: true`, so it would. Its first statement becomes:
    ```python
    for row in to_dispatch:
        if wave_n == 0:
            continue
        sid = row["id"]
    ```
    G16 says why, and says it without the pre-chase snapshot this sentence used to claim:
    `cmd_wave` writes `new.json` at `run.py:1673`, **after** the chase merge at 1485-1556,
    so there is no earlier copy of it to read and the executor must not go looking for one
    — no snapshot of `candidates` inside `cmd_wave`, which the paragraph below forbids
    along with every other change to this function. The `continue` is what keeps the chase
    out of the file `jevterms.py` reads, and those chased documents would land in a
    `new.json` G13 never adopts.
    Nothing else in `cmd_wave` is touched. In particular the `wave: 1` rows keep being
    selected by `wanted_active_ids(question)` and the four partners keep being `continue`d
    before `to_dispatch` (`run.py:1283-1284`) and chased inside the same call from
    `chase_prep` / `_run_chase_jobs` (`run.py:1467-1490`); there is no third `run.py wave`
    and no wave-2 dispatch to write.
    The rest of the order is the existing commands: `new` writes wave 00's `queries.json`
    (`run.py:1106-1116`); when wave 00 has its `new.json`, `next_wave_to_run`
    (`run.py:1045-1052`) advances; `jevterms.py` runs on wave 00's directory; and its
    output is handed to `run.py queries --wave 1`, which already refuses a wave below 1
    (`run.py:1126-1127`) and already writes each row's `<disp_dir>/<sid>.queries.json`
    (`run.py:1314-1316`).
    `test_wiring.py` asserts the substituted line both ways: with a table whose rows carry
    `wave: 0`, `cmd_wave`'s wave-0 `wanted` is `{"shelf", "web-chatgpt"}`; with
    `sources.legacy.json` it is `{"shelf"}`.
  - `dispatch.py`: **three edits, not one.** The argv branch is the visible one; the
    other two are in the six lines after it, and without them a `jev` worker launches with
    an environment this plan's whole constraint argument says it must not have.
      1. `BIND_TOOLS["jev"] = "jev_browser"`, and a new branch in the bind→runtime chain
         (713-756) that, for `bind == "jev"`, shells `jevworker.py` instead of building a
         `grok_argv`.
      2. **The environment at `dispatch.py:766`.** Today that line is an unconditional
         `env = worker_env()` — `dispatch.py`'s own, not `jevenv`'s — and
         `dispatch.worker_env` (`dispatch.py:193-204`) ends with: when neither `GH_TOKEN`
         nor `GITHUB_TOKEN` is set, call `gh_token()`, which runs
         `subprocess.run([gh, "auth", "token"])` (`dispatch.py:174-190`) and puts the
         result in the worker's `GH_TOKEN`. That is **the gh CLI, which the constraint
         names among the things this run may not use**, executed before every worker
         launch, and it is invisible to `no_foreign_api` because nothing writes it to
         `api-calls.jsonl`. It also hands the worker a credential G3's fence exists to
         strip. The line becomes:
         ```python
         env = (jevenv.worker_env()
                if bind == "jev" else worker_env())
         ```
         so for a `jev` row `gh auth token` is never reached — the call is not logged
         better, it does not happen.
      3. **The HOME at `dispatch.py:767-768`.** `env["HOME"] = isolated_home(...)` points
         the worker at a temp directory holding one `.grok` symlink and nothing else
         (`dispatch.py:165-171`). A grok worker wants that; a jev worker cannot survive it,
         because Playwright's browser cache and `jevctl`'s configuration both live in the
         real home, and a worker pointed at an empty temp home re-downloads a browser it was
         told not to download (`JEV_BROWSER_SKIP_BROWSER_DOWNLOAD` in `PIN_ENV`) and then
         fails at launch. Both lines are therefore skipped for `bind == "jev"`, which keeps
         the real `HOME`.
    `test_wiring.py` asserts all three: with a `bind: jev` row it monkeypatches
    `dispatch.gh_token` to raise and requires the dispatch to succeed anyway, requires the
    built env to carry **no `GH_TOKEN` and no `GITHUB_TOKEN` and none of
    `jevenv.STRIP_KEYS`**, and requires `env["HOME"]` to equal the real home. It is
    `STRIP_KEYS`, **not** `KEY_NAMES`: `worker_env()` resolves the jev key and exports it
    under *every* name in `KEY_NAMES` (Phase 1's contract), so a test demanding the env
    carry none of `KEY_NAMES` would reject the only environment a jev worker can run in.
    The same test therefore asserts the other direction too — the jev key **is** present
    under every `KEY_NAMES` entry — so neither half can be satisfied by handing the worker
    an empty environment. The first of those is the one that matters: a
    test that only inspected the env would pass against an implementation that still ran
    `gh auth token` and then discarded its output. The argv is written out here, in the two forms it takes:
    ```
    # an active row
    python3 <skill>/scripts/jevworker.py
      --source   <row id>
      --question <question.json's "question">
      --queries  <dispatch dir>/<row id>.queries.json     # already written by run.py
      --run      <run id>
      --run-dir  <shelf>/runs/<run id>
      --out      <a mktemp file dispatch then reads as the payload>
      [--since   <question.json's "since">]

    # a partner row, on a chase job
    python3 <skill>/scripts/jevworker.py
      --source <partner row id> --question ... --run ... --run-dir ... --out ...
      --pointers <dispatch dir>/<file stem>.pointers.json    # already written by run.py
    ```
    **`--queries` and `--pointers` are alternatives, and exactly one is required.** A
    partner is never in `to_dispatch`, so `run.py` writes no `<partner>.queries.json` and
    there is no file to pass; a partner is given pointer URLs instead, which is what
    Phase 4 step 7 consumes. Like `--queries`, that file already exists and needs no new
    code: `run.py:1449`, `write_json(ppath, pointers)`, writes `<dispatch dir>/<file stem>.pointers.json` before the
    chase job is built, and the `file_stem` is the one the job's own `brief`, `out` and
    `cwd` paths are named from (`run.py:1472-1482`). `dispatch.py` derives the pointers
    path from that stem; it never receives a URL list, because the chase job carries none.
    `jevworker.py` exits 2 `QUERIES-OR-POINTERS` when both flags are given or neither is.
    `--queries` needs no new code and no import. `run.py:1314-1316` already writes
    `<dispatch dir>/<source id>.queries.json` as `{"queries": [{"text", "lang"}, ...]}` —
    the output of `source_queries(plan, sid)` after `apply_site_prefix` — and that file is
    exactly the shape `jevworker.run` iterates. The jev branch passes **that existing
    path** as `--queries`. `dispatch.py` must not import `source_queries` from `run.py`:
    `run.py:52` imports `dispatch` at module load, so the reverse import is circular and
    would break every `run.py` command. It must not pair strings with a language either —
    `run.py:1106-1116` already writes `shared` as `{text, lang}` objects. `--pointers`
    is written only for a `partner` row, and `run.py` has already written it:
    `run.py:1449` (`write_json(ppath, pointers)`; 1448 only builds the path) dumps the resolved pointers to
    `<dispatch dir>/<file stem>.pointers.json` before `_run_chase_jobs` is called
    (`run.py:1472-1484`), and the chase job itself carries no URL list. That file is how a
    partner reaches Phase 4 step 7 with URLs instead of a query. The branch reads `effective_bind()`
    (446-450) like every other, so a row pinned to grok by `--bind` still reaches grok.
  - `runhelp.py write-order --shelf <shelf> --run <id> --wave <nn> --out <file>` — the
    order file `run.py rank --order` requires, which is a JSON array of document keys
    (`SKILL.md` step 3). It is written in code, not chosen by main, so every run this plan
    makes is ranked by the same rule: grade `A` then `B` then `C`, then `published`
    descending with undated last, then the canon key. A total order, so two runs differ in
    what they found and never in how they were sorted. **A document carrying `merged-into`
    is omitted from the order file**, which is the one place the merge takes effect on what
    main receives: Phase 6 says a folded doc is kept in the record and dropped from the
    ranked list, and the widened whitelist now lands `merged-into` on `new.json` precisely
    so this function can see it. Without the omission every folded document reaches main as
    a survivor and Phase 6 changes nothing an executor can observe.
  - `runhelp.py write-queries --shelf <shelf> --run <id> --wave <nn> --out <file>` — a
    wave's query file in the shape `run.py queries` validates: `{"wave": <nn>, "shared":
    [{"text": <query string>, "lang": <the run's language>}, ...], "per-class": {},
    "focus": ""}`, with no `site` and no `since` key (`run.py:1135-1142` rejects both).
    `shared` holds **objects, not strings**, and `focus` is `""` — both copied from what
    `run.py new` itself writes for wave 00 (`run.py:1106-1116`), because
    `run.py:622-637 source_queries` keeps only items that are dicts with a `text` key and
    silently drops everything else. A list of bare strings would dispatch every row with
    an empty query list and no error.
  - `SOURCES_PATH` in each of the four scripts becomes
    `Path(os.environ.get("EXSOURCE_SOURCES") or ROOT / "reference" / "sources.json")`.
    Unset, the behaviour is today's exactly. Set, it selects an alternate table — which is
    how a run can be made against `reference/sources.legacy.json` without reverting this
    plan's edits, and how a test points the four scripts at a fixture table.
    `test_wiring.py` asserts both branches.
  - `gate.py`:
    - `no_foreign_api` — BLOCK when `<run>/api-calls.jsonl` names a binary outside
      `{jev-browser, jev, jevctl, git}`, or is missing for a run with any `bind: jev` row.
      This is G1 made mechanical, and its limit is stated rather than glossed: the check
      reads a log, so it can only see calls something wrote to the log. It establishes
      done_criteria (3) **together with** two things that close the gap at the source
      rather than after it — `jevenv.worker_env()`, which strips the keys so a foreign call
      has nothing to authenticate with (G3), and the `dispatch.py` edits above, which
      remove the one call this plan found that was both forbidden and unlogged
      (`gh auth token`, `dispatch.py:174-190`, reached from the `worker_env()` at 766 on
      every worker launch). `test_wiring.py` asserts that call is not made for a `bind:
      jev` row by making `gh_token` raise. A check that read only the log would have
      reported zero foreign calls on a run that made one before every worker, which is
      exactly what this run would have done.
    - `wave0_unadopted` — G13 made mechanical. BLOCK when any row `rows_for_run`
      (`gate.py:117-126`) returns for this run carries `wave == 0`. `cmd_adopt` writes an
      integer `wave` onto every row it adopts, and a census of the live shelf on
      2026-09-24 found 734 rows at wave 1, 201 at 2, 102 at 3, 35 at 4, 13 at 5, 9 at 6,
      304 at `null` (rows adopted before the field existed) and **none at 0** — so the
      check starts from a shelf it already passes, and any 0 it ever sees is this plan's
      own regression. It is needed because `needs-chase` does not close the hole:
      `cmd_adopt` filters on `grade in AB` and never reads that key (verified 2026-09-24),
      so a grade-B wave-00 document is adoptable and only *not calling adopt on wave 00*
      keeps it out. `null` is not 0 and never BLOCKs, so every legacy row and every
      historical run in the shelf pass untouched.
    - `main_unread` — three clauses, each reading a file that actually exists. There is
      no transcript of main's own reads anywhere in this skill, so the check is
      structural: it asks whether the artefacts main wrote could have been written without
      opening a body.
      1. **Shape**: two arms, scoped differently on purpose. BLOCK when **any** doc in
         `waves/*/new.json` carries a `body` or `text` key holding content rather than a
         path — every doc, whatever produced it, because a body sitting on a wave doc is a
         read however it arrived. The second arm, `why` longer than 200 characters, fires
         only on docs carrying a `jev` key, by the same `SKIP non-jev` rule stated under
         `sources_fetchable` below: the 200-character ceiling is Phase 3's `compose_why`
         and no legacy worker was ever held to it. Measured on the live shelf 2026-09-24,
         `web-chatgpt` documents carry `why` of 336 to 1030 characters and wave 00's own
         documents in `r-20260909-agent-memory-staleness` reach 506, so an unscoped arm
         would BLOCK every wave 00 G16 dispatches and every historical run in the shelf —
         a run would fail on material main never touched.
         `why` lives on the wave's `new.json` docs, not on the adopted shelf row, which
         carries `claim` — the check reads each at the file that holds it.
      2. **Provenance**: BLOCK when an adopted row's `claim` is not byte-identical to the
         `claim` on its `new.json` doc. Main cannot improve a claim without reading the
         page, so a claim that changed between the wave and the shelf is a read.
      3. **Leakage**: BLOCK when `waves/*/explain.md` or `waves/*/study.*.md` contains
         the material root path, or when **prose main wrote** contains a run of 200 or
         more characters that appears verbatim in any `<material>/**/*.md` of that run.
         "Prose main wrote" excludes exactly one thing: `explain.md`'s `claim:` lines,
         which `rank` fills from the doc's own `claim` span — an unabbreviated span **is**
         a verbatim run of the body, so scanning them would BLOCK every run that followed
         the skill. `study.*.md` is scanned **in full**: `write_study` (`run.py:875`)
         leaves `{{shipped}}`, `{{numbers}}` and `{{proposal}}` for main to fill and never
         copies a claim span, so every character in it is main's own.
      Clause 3 is the one that catches a real read, and it is checkable because Phase 4
      persisted the bodies to compare against.
    - `sources_fetchable` — replaces `http_status()` at line 262, which does a `HEAD` then
      a `GET` through `urllib.request` on every adopted URL and is forbidden outright by
      G1. The replacement reads the wave record, not the shelf row: `cmd_adopt`
      (`run.py:2299-2321`) copies `claim` and `master` onto the row and **not**
      `material` or `jev`, so the visit path exists only on the wave doc. The join is
      stated here because the row carries no document key either — its `id` is
      `next_row_id`'s `<run>-<class>-<nnn>`, which matches nothing in `new.json`. For each
      row `rows_for_run` returns (`gate.py:117-126`), the check takes the row's
      `source-urls`, canon-keys each with `canon.key`, and selects the wave docs whose own
      `canon.key(url)` is in that set; those are the adopted docs, and their
      `material.visit` is what it opens. A doc the join does not select is not adopted and
      is not read — which is why an un-adopted grade C failure never BLOCKs. It BLOCKs
      when a selected visit **failed** — `status` in `{"error", "stuck", "timeout"}`, or
      `final_url` absent. It tests the failure set rather than asserting a success
      spelling, because the success word is jev-browser's to choose. Liveness is
      established by the browser that actually read the page, not by a second fetch.
      A doc carrying no `jev` key was not produced by a jev worker — every pre-plan row, and
      every document of every historical run in the shelf — and for those the check reports
      `SKIP non-jev` and does not fetch. The same rule governs `main_unread`'s clause 1
      `why` arm and its clauses 2 and 3. Without it no historical run could ever `GATE PASS`
      again, and these checks are registered globally: `gate.py all` runs them on whatever
      run it is given. The criterion is which worker produced the doc, not when it was
      adopted.
  - `SKILL.md`: step 3 (line 110) currently reads "`rank` fills `new.json` ranks, updates
    `ranking.json`, and writes `explain.md` from `templates/explain.md`; fill each
    `claim:` line and the commentary." Writing a claim is exactly what main can only do by
    reading the page, so that clause is replaced: `rank` fills each `claim:` line from the
    doc's own `claim` (Phase 3's span), and main writes only the commentary and the
    study guide's placeholders from the ranked survivors, **never opening a material
    path**. The source-table section documents `bind: jev` with **all seven** row fields Phase 2
    adds, named: `query-url`, `query-url-alt`, `jev-task`, `jev-task-doc`, `candidates`,
    `record` and `wave` — every one of them required on an `active` row. Seven and not six:
    an earlier draft of this line counted the fields before `query-url-alt` was added, and
    a skill section documenting six of seven leaves the newest one undocumented in the file
    a future executor reads instead of this plan. It is also not nine: a draft between the
    two added `storage-state` and `headed` for `community-x`, and G17 and G20 took both
    names out of the vocabulary before this phase ever wrote them down.
    Without this edit the skill's own instructions still ask main to do what G6 forbids,
    and `main_unread` would BLOCK a run that followed them.
    Two further SKILL.md clauses are wave-0 claims the Phase 7 `run.py` change falsifies,
    and both mislead an executor who reads the skill rather than this plan:
      - step 2 (line 109 — **not** 110, which is step 3, the `claim:`-line edit above;
        line 110 also contains the phrase "wave 00 is the shelf-only wave", so an executor
        sent to the wrong line edits the rank paragraph) reads "Wave 00 dispatches shelf
        only; wave 01 dispatches every
        active source…". It becomes "Wave 00 dispatches the `wave: 0` rows — `shelf` and
        `web-chatgpt` — and never chases; wave 01 dispatches every active source…".
      - step 5 (line 112) reads "After Q&A, if the wave had new documents, `run.py adopt
        --wave NN`." It becomes "After Q&A, if the wave had new documents, `run.py adopt
        --wave NN` — **never on wave 00**, whose documents are leads, not findings
        (G13); `gate.py`'s `wave0_unadopted` BLOCKs a run that adopts one anyway."
    Without the second edit an executor following the skill calls `adopt --wave 00`, which
    G13 names as the whole fence, and the gate check then BLOCKs a run that was correct
    everywhere else.

**Acceptance**: one wired run — `new` through `adopt` on a single class — completes, and
`gate.py all` on it prints a PASS line for each of the four new checks by name. In a
throwaway copy of that run, a planted fault makes each of the four BLOCK in turn.

This phase builds its own run rather than reusing Phase 4's smoke: that smoke calls
`jevworker.py` directly and writes its payload to a temp file, so it has no `new.json`, no
adopted row and nothing for a gate check to read. Phase 7 is the first phase at which a
real run is possible, because it is the phase that wires the worker into `dispatch.py`.

**Validation**:
```bash
set -e
S=~/.claude/skills/exsource/scripts
SHELF=~/Projects/exsource-shelf
python3 -m pytest -q $S/tests/test_wiring.py $S/tests/test_jevterms.py
python3 -c "
import sys; sys.path.insert(0, '$S')
import gate
need = ('no_foreign_api', 'main_unread', 'sources_fetchable', 'wave0_unadopted')
print('REG-OK' if all(n in gate.CHECK_NAMES and n in gate.CHECKS for n in need)
      else 'REG-FAIL')" | tee /dev/stderr | grep -qx REG-OK
! grep -q 'def http_status' $S/gate.py
# one wired run, one class, both waves, adopted -- the first run this plan can produce
SMOKE=$(python3 $S/run.py new --shelf $SHELF --question "typed decision model" \
  --target wiring-smoke-$(date +%H%M%S) --genre agent-harness --classes literature)
ORD=$(mktemp -t exsource-order); QF=$(mktemp -t exsource-queries)
python3 $S/run.py wave --shelf $SHELF --run "$SMOKE" >/dev/null
python3 $S/runhelp.py write-order --shelf $SHELF --run "$SMOKE" --wave 00 --out "$ORD"
python3 $S/run.py rank --shelf $SHELF --run "$SMOKE" --wave 00 --order "$ORD" >/dev/null
python3 $S/run.py qa --shelf $SHELF --run "$SMOKE" --wave 00 --continue >/dev/null
# G16: wave 00 must have reached web-chatgpt, not skipped it as wave-0-shelf-only.
W0=$SHELF/runs/$SMOKE/waves/00
python3 -c "
import json, pathlib, sys
d = pathlib.Path('$W0')
disp = {p.stem for p in (d / 'dispatch').glob('*.json')}
skips = {s.get('source'): s.get('reason')
         for s in (json.loads((d / 'new.json').read_text()).get('skips') or [])}
# the dispatch must have SUCCEEDED, not merely have written a record. chase_prep skips a
# row whose rec is not ok -- the test is run.py:1404-1405 and the skip itself is the
# continue on run.py:1406 -- before it writes any web-chase.* file, while
# a hole still writes dispatch/web-chatgpt.json -- so on G16's alive-false path the two
# arms below would both pass with the 'if wave_n == 0: continue' absent. A wave-00 hole
# also leaves jevterms with no material, so it is a smoke failure in its own right.
rec = json.loads((d / 'dispatch' / 'web-chatgpt.json').read_text()) \
      if (d / 'dispatch' / 'web-chatgpt.json').is_file() else {}
# the second run.py line, asserted on its own: chase_prep's 'if wave_n == 0: continue'.
# A shared web-chase writes web-chase.<source-id>.pointers.json / .brief.md / .json into
# the wave's dispatch dir (SKILL.md line 109), and web-chatgpt is pointer-only, so with a
# successful dispatch and without that continue this glob is never empty. Dispatch alone
# would print WAVE0-OK with the chase still firing, which is what this arm exists to stop.
chased = sorted(q.name for q in (d / 'dispatch').glob('web-chase.*'))
print('WAVE0-OK' if ('web-chatgpt' in disp
                     and rec.get('ok') is True
                     and skips.get('web-chatgpt') != 'wave-0-shelf-only'
                     and not chased)
      else 'WAVE0-FAIL disp=%s ok=%s skip=%s chased=%s'
           % (sorted(disp), rec.get('ok'), skips.get('web-chatgpt'), chased))
" | tee /dev/stderr | grep -qx WAVE0-OK
# G16: wave 01's queries come from the lift, and the lift is additive. Both are asserted:
# jevterms' output must contain write-queries' items as a prefix, and may add to them.
BASEQ=$(mktemp -t exsource-baseq)
python3 $S/runhelp.py write-queries --shelf $SHELF --run "$SMOKE" --wave 01 --out "$BASEQ"
python3 $S/jevterms.py --wave0 "$W0" --question "typed decision model" \
  --base "$BASEQ" --out "$QF"
python3 -c "
import json
b = json.load(open('$BASEQ'))['shared']; c = json.load(open('$QF'))['shared']
print('LIFT-OK' if c[:len(b)] == b and len(c) <= 3 * len(b) else 'LIFT-FAIL')
" | tee /dev/stderr | grep -qx LIFT-OK
python3 $S/run.py queries --shelf $SHELF --run "$SMOKE" --wave 01 --file "$QF" >/dev/null
python3 $S/run.py wave --shelf $SHELF --run "$SMOKE" >/dev/null
python3 $S/runhelp.py write-order --shelf $SHELF --run "$SMOKE" --wave 01 --out "$ORD"
python3 $S/run.py rank --shelf $SHELF --run "$SMOKE" --wave 01 --order "$ORD" >/dev/null
python3 $S/run.py qa --shelf $SHELF --run "$SMOKE" --wave 01 --stop --by planner \
  --reason "wiring smoke: one class, checks only" >/dev/null
python3 $S/run.py adopt --shelf $SHELF --run "$SMOKE" --wave 01 >/dev/null
# each of the four must PASS by name; a bare 'GATE PASS' would also print with them absent
G7OUT=$(mktemp -t exsource-gate)
# the status is kept, not discarded. `|| true` alone let `gate.py all` BLOCK on some OTHER
# check and still reach PHASE7-PASS, as long as these four printed PASS — the phase would
# then have shipped a run the gate rejects. `if`, because an `if` condition is exempt from
# `set -e` and the output is still needed for the per-name greps below.
if python3 $S/gate.py all --shelf $SHELF --run "$SMOKE" > "$G7OUT"
then GRC=0; else GRC=$?; fi
[ "$GRC" = 0 ]
for C in no_foreign_api main_unread sources_fetchable wave0_unadopted; do
  grep -qE "^PASS .*$C" "$G7OUT"
done
# a PASS on a run with nothing to check is not evidence, so each of the four gets a
# planted negative below: an always-PASS stub of any of them fails the phase
# the planted-curl negative, in a throwaway shelf: `gate.py check` takes --shelf/--run,
# and has no --run-dir (verified gate.py:858-862)
TMP=$(mktemp -d -t exsource-p7)
mkdir -p "$TMP/runs" "$TMP/rows"
cp -R "$SHELF/runs/$SMOKE" "$TMP/runs/$SMOKE"
# gate.py:117-126 rows_for_run walks <shelf>/rows and filters on row["run"], so the
# adopted rows come too or sources_fetchable sees an empty set and cannot BLOCK.
# adopt writes nothing when every hit was grade C or already on the shelf, and a bare
# glob would die under set -e with no explanation, so say so:
# `find`, not a glob: under zsh an unmatched `*` is a NOMATCH error raised by the shell
# before `ls` runs, which `2>/dev/null` cannot suppress and `set -e` turns into a silent
# abort -- killing the very guard this line exists to print.
ADOPTED=$(find "$SHELF/rows" -maxdepth 1 -name "$SMOKE-*.json" | wc -l | tr -d ' ')
[ "$ADOPTED" -gt 0 ] || { echo "PHASE7-FAIL: $SMOKE adopted no row; the negatives below" \
  "have nothing to check. Re-run the smoke on a question with an A or B hit."; exit 1; }
find "$SHELF/rows" -maxdepth 1 -name "$SMOKE-*.json" -exec cp {} "$TMP/rows/" \;
echo '{"binary":"curl","argv":["curl","https://example.com"]}' >> "$TMP/runs/$SMOKE/api-calls.jsonl"
python3 $S/gate.py check no_foreign_api --shelf "$TMP" --run "$SMOKE" | grep -q '^BLOCK'
# main_unread clause 1, both arms of its scoping, in order. First the PASS arm: a
# non-jev doc over the ceiling must NOT block, or wave 00 and every historical run die.
# Both arms are planted on wave 01, whose docs the BLOCK arm below already proves exist.
# Wave 00 is NOT used for this: `cmd_wave` filters `new_docs` through `url_dup_of_known`
# (`run.py:1655`), so a shelf that already holds web-chatgpt's hits leaves wave 00's docs
# empty on a dispatch the smoke correctly accepted -- an assert there would fail the phase
# for a healthy run. Stripping `jev` from a wave-01 doc gives the same non-jev doc
# deterministically.
python3 - "$TMP/runs/$SMOKE" <<'NEG1A'
import json, pathlib, sys
nj = pathlib.Path(sys.argv[1]) / 'waves' / '01' / 'new.json'
d = json.loads(nj.read_text())
assert d['docs'], 'wave 01 adopted nothing; the wiring smoke found no document'
doc = d['docs'][0]
doc['jev-was'] = doc.pop('jev', None)   # NEG1 puts it back on this same doc
doc['why'] = 'y' * 240
nj.write_text(json.dumps(d))
NEG1A
python3 $S/gate.py check main_unread --shelf "$TMP" --run "$SMOKE" | grep -q '^PASS'
# then the BLOCK arm: the same over-length why on a jev doc. Wave 01 by name -- that is
# the jev-worked wave; the assert names the failure rather than letting an IndexError
# die inside set -e with no explanation.
python3 - "$TMP/runs/$SMOKE" <<'NEG1'
import json, pathlib, sys
nj = pathlib.Path(sys.argv[1]) / 'waves' / '01' / 'new.json'
d = json.loads(nj.read_text())
doc = d['docs'][0]
was = doc.pop('jev-was', None)
assert was is not None, ('wave 01 produced no jev doc; clause 1 why-arm is scoped to '
                         'those, so there is nothing here that can BLOCK')
doc['jev'] = was            # the same doc NEG1A just proved does not block without it
doc['why'] = 'x' * 240
nj.write_text(json.dumps(d))
NEG1
python3 $S/gate.py check main_unread --shelf "$TMP" --run "$SMOKE" | grep -q '^BLOCK'
# sources_fetchable: mark one persisted visit failed, in a copy of the material root
python3 - "$TMP" "$SMOKE" <<'NEG2'
import json, os, pathlib, shutil, sys
tmp, run_id = pathlib.Path(sys.argv[1]), sys.argv[2]
src = pathlib.Path(os.path.expanduser('~/.local/state/exsource/material')) / run_id
dst = tmp / 'material' / run_id
shutil.copytree(src, dst)
# a worker writes one visit per shortlist slot (candidates defaults to 30) and
# sources_fetchable opens only the visits ADOPTED docs name, so plant on one of those.
# adopt takes A/B only (run.py:2239) and leaves a seen-in-shelf hit on its prior run id
sys.path.insert(0, os.path.expanduser('~/.claude/skills/exsource/scripts'))
import canon
rows = [json.loads(f.read_text()) for f in (tmp / 'rows').glob('*.json')]
# the same join sources_fetchable uses: row source-urls -> canon key -> wave doc url
adopted = {canon.key(u) for r in rows if r.get('run') == run_id
           for u in (r.get('source-urls') or [])}
wave = json.loads((tmp / 'runs' / run_id / 'waves' / '01' / 'new.json').read_text())
target = next(d for d in wave['docs']
              if canon.key(d['url']) in adopted and (d.get('material') or {}).get('visit'))
v = dst / target['source'] / target['material']['visit']
assert v.is_file(), f'adopted doc names a visit that is not on disk: {v}'
d = json.loads(v.read_text()); d['status'] = 'timeout'; v.write_text(json.dumps(d))
NEG2
EXSOURCE_MATERIAL_ROOT="$TMP/material" \
  python3 $S/gate.py check sources_fetchable --shelf "$TMP" --run "$SMOKE" | grep -q '^BLOCK'
# wave0_unadopted: set one adopted row's wave to 0 in the throwaway shelf. The live
# shelf has no row at wave 0 (census 2026-09-24), so this is the only way to make the
# check fire, and it fires on the copy, never on $SHELF.
python3 - "$TMP/rows" "$SMOKE" <<'NEG3'
import json, pathlib, sys
rows = sorted(pathlib.Path(sys.argv[1]).glob(sys.argv[2] + '-*.json'))
assert rows, 'no adopted row copied into the throwaway shelf'
d = json.loads(rows[0].read_text()); d['wave'] = 0
rows[0].write_text(json.dumps(d))
NEG3
python3 $S/gate.py check wave0_unadopted --shelf "$TMP" --run "$SMOKE" | grep -q '^BLOCK'
# and the unplanted run must still PASS it, or the check BLOCKs everything
python3 $S/gate.py check wave0_unadopted --shelf $SHELF --run "$SMOKE" | grep -q '^PASS'
# SKILL.md line 17 already contains the words "talk material", so grep for the new sentence
grep -q 'never opening a material path' $HOME/.claude/skills/exsource/SKILL.md
! grep -q 'fill each `claim:` line' $HOME/.claude/skills/exsource/SKILL.md
# the two wave-0 SKILL.md clauses, by their new text and the absence of their old
grep -q 'never on wave 00' $HOME/.claude/skills/exsource/SKILL.md
! grep -q 'Wave 00 dispatches shelf only' $HOME/.claude/skills/exsource/SKILL.md
echo PHASE7-PASS
```
Expected: the last line of output is `PHASE7-PASS`. The planted-`curl` step is what
distinguishes a check that passes from a check that cannot fail; the copy is made under
`mktemp -d` so the shelf's own run file is never edited.

**Escalation**: replacing `http_status` removes the liveness check
`d-ah-20260909-002` added. If `sources_fetchable` cannot be made to cover the same ground
— specifically if the `SKIP non-jev` share of a run's adopted docs is large enough that
the check decides nothing — that is a hole: report the skipped count and the two options
(migrate those docs' liveness to a one-off browsed sweep, or accept the check as
jev-only) and wait. Do not restore the HTTP fetch: it is the one thing said #11
forbids by name.

**When it does not work**:
- `PHASE7-FAIL: <id> adopted no row` → the smoke ran and `adopt` wrote nothing, which has
  exactly two causes and a different move for each. Both are read off the run's
  `waves/01/new.json`, so the executor does not have to guess which one happened:
  - every doc carries `seen-in-shelf: true` — the shelf already holds these hits, which is
    what an earlier smoke on the same question leaves behind. Re-run the whole block with
    `--question "browser agent benchmark 2026"`, which is not the question any shelf run
    has used, and keep the rest of the line unchanged.
  - every doc's `grade` is `C` — nothing reached the B that adoption requires. Re-run with
    `--classes literature,code-github` instead of `literature`: a repo hit is graded off a
    clone rather than a search fragment and reaches B where a fragment cannot.
  Neither is an escalation and neither weakens a check: the four planted negatives below
  need one real adopted row to have something to plant against, and this entry says which
  of the two re-runs produces one. If both have been tried and the count is still zero,
  that is a hole: report the two `new.json` summaries and wait.
- `gate.py all` BLOCKs `wave_records`, `ranking_consistent` or `stop_recorded` on the
  smoke run → those are the sweep's own bookkeeping, not this plan's: rank the wave,
  `qa --wave <nn> --continue`, then `qa --wave <nn> --stop --by planner`. Measured on
  `r-20260922-exsource-jev`, which went from three BLOCKs to `GATE PASS decisions=1` by
  exactly this route. Visible condition: the BLOCK names one of those three checks.
- The `bind: jev` rows must ship before `jevworker.py` is ready → set **every** active
  `bind: jev` row's `status` to `"stub"` with a `skip-reason` of
  `jevworker-not-ready (<today>)`. Every one of them and not a chosen one: the condition
  is that `jevworker.py` does not import, and under it no jev row can run, so the command
  selects them by their fields rather than by an id the executor would have to be told.
  **The `partner` jev rows are left exactly as they are**, and that is the measured answer
  rather than an omission. They are reached by a different path — `chase_prep` walks
  `to_dispatch` and reads the **naming** row's `chase` (`run.py:1397-1402`, read
  2026-09-24) and never looks the partner up by status — so setting a partner to `stub`
  would not stop one chase, and `web-chatgpt` (bind `chatgpt`, wave 0, unstubbed because
  it is not a jev row) would still fire `web-chase`. Detaching that link is not the remedy
  either: `test_sources.py:63-64` asserts every `active` row carries a truthy `chase`, so
  clearing it would break a test this branch has no business touching. Nothing needs
  doing, because a chase that cannot run is already recorded rather than fatal:
  `run_dispatch` calls `subprocess.run(cmd, check=False, …)` and, when the dispatch wrote
  no output, returns `{"ok": False, "hole": "dispatch wrote no output for <id>", …}`
  (`run.py:603-618`, read 2026-09-24). The wave finishes, the pointer documents stay
  `needs-chase` at the capped grade `cap_unchased_grade` gives them, and the run says so
  in its own record. Stubbing the actives is still worth doing: it turns a row that would
  have produced a hole into a row the run skipped **on purpose**, which is a different
  thing to read afterwards.
  It is a command and not a hand edit because the date is a JSON **value**: an earlier
  draft wrote `$(date +%F)` inside it, which no shell expands on its way into a JSON file
  and would have stored those nine characters literally.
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
  # The jev PARTNERS are deliberately left alone. Stubbing them would do nothing --
  # chase_prep walks `to_dispatch` and reads the naming row's `chase` (run.py:1397-1402),
  # never the partner's status -- and detaching the naming row's `chase` would break an
  # existing invariant (test_sources.py:63-64 asserts every `active` row has a truthy
  # `chase`). Nothing needs doing: see the paragraph below.
  p.write_text(json.dumps(src, ensure_ascii=False, indent=2) + '\n')
  print('STUBBED', ' '.join(r['id'] for r in hit))
  STUB
  ```
  leaving each row's `bind: jev` as it is. `run.py` already skips a stub — that is exactly what Phase 2 does
  to `community-reddit` — so the wave runs without the row and `no_foreign_api` tolerates
  a run with fewer jev rows. Visible condition: `python3 -c "import jevworker"` raises, or
  `pytest $S/tests/test_jevworker.py` fails. **Do not set the row's `bind` back to `web`**:
  `effective_bind()` would send it to grok, and out_of_scope bars 「codexとgrokを検索役に
  戻すこと」 — the slot bars the move itself, not only the end state, so a temporary
  revert is the forbidden thing done briefly. G15 remains: no active or partner row is
  left on a grok bind at the end of the plan, and a stub is not on one.
- `main_unread` clause 3 finds no persisted body to compare against (a legacy run, or a
  run whose material root was cleaned) → the clause reports `SKIP no-material` and clauses
  1 and 2 still run. Visible condition: `jevenv.material_dir(run_id, …)` holds no `.md`.
- Staging: this phase touches `~/.claude/skills/exsource`, which is **not** the shelf. The
  shelf's pathspec rules (G7) apply only to `~/Projects/exsource-shelf`: stage
  `runs/<run-id>` there, and in adopt `index.md` plus each touched `rows/<id>.json`, never
  `git add -A`, `git add rows`, `git clean`, `git stash`, or `git checkout` of a path this
  session did not write.

---

### Phase 8: the proving run — the owner's picks against what the run reached

The done criteria are not "it runs". Three of the four are read off one run's own logs;
the fourth is read against a list the owner writes **before** the run, by hand, from their
own search. This phase produces that evidence and is the phase that can fail the whole plan.

Nothing here compares this run against another run. An earlier draft of this phase did —
nine metrics, a same-week baseline against `reference/sources.legacy.json`, and three of
them gated against the adopted rows of `r-20260917-attack-guards` — and the owner replaced
that frame on 2026-09-24 (「変えよう.私が実際にざっと検索してみる」). Rejected alternatives
carries what it was and the measurement that killed it. What remains is one run.

**Targets**:
- create `~/.claude/skills/exsource/scripts/verdict.py`
- create `~/.claude/skills/exsource/scripts/tests/test_verdict.py`
- create `~/.claude/skills/exsource/scripts/tests/fixtures/picks/` — three files:
  `ok.json` (one pick per bucket, so a stub that always passes and one that always fails
  both die), `bad-row.json` (a `row` naming an id absent from the table), and
  `bad-shape.json` (a pick missing `why`)
- create `<repo>/_dev/plan/exsource-jev.verdict.md` — the report, committed beside this plan
- create, in the real shelf `~/Projects/exsource-shelf`, **one** run: `runs/<run-id>/`, a
  full two-wave tree, the `rows/<id>.json` its `adopt` writes, and the `index.md` lines
  those rows add. This phase is the one that writes to the owner's real shelf, and G7
  governs how: `git add runs/<run-id>`, then in adopt `index.md` plus each touched
  `rows/<id>.json`, never `git add -A`.
- written into `runs/<run-id>/` **by the owner, not by this phase**, after `run.py new` has
  created the directory and before the first wave: `owner-picks.json` and `x-leads.json`
- written into `runs/<run-id>/` by `verdict.py`: `verdict.json` and `table-gaps.json`

**Interfaces**:
- Consumes:
  - From the shelf: **nothing pre-existing**. No historical run is read, no baseline table
    is dispatched, and `reference/sources.legacy.json` — which Phase 2 still copies, for its
    own reasons — is not opened here. The one run this phase makes is the whole of its
    evidence.
  - From the owner, at the moment this phase starts: the **question string** and the
    **`--since` date** they searched under, as the shell variables `Q` and `SINCE` the
    Validation requires. They are the owner's because the picks are: a list assembled under
    one question cannot be scored against a run made under another.
  - From the owner, as files: `owner-picks.json` and `x-leads.json`, shapes below.
    `x-leads.json` is read here only to compute the `handed` bucket; the run itself consumes
    it through Phase 7's `chase_prep` addition, which turns each line into a
    `community-x-chase` pointer.
  - Phase 1: `jevenv.log_call`'s `<run-id>/api-calls.jsonl`, read for its `binary` field
    only, and `jevenv.material_dir` — not to read material, but because check (2) asks the
    gate whether main read any, and the gate resolves the path through that function.
  - Phase 2: `reference/sources.json`, read for the set of row ids and each row's `status`.
    That is the only thing this phase asks of the table: whether an id the owner wrote
    exists, and whether it is a row a run can reach.
  - Phase 4: on every document, `url`, `terminal-url`, `source` and `master.shipped`.
  - Phase 6: on every survivor, `merged-from` and `merge-evidence`, the latter for its
    `stage`, `independent` and `score` fields — check (1) is one lookup over them.
  - Phase 7: the `EXSOURCE_SOURCES` override in all four scripts, `runhelp.py write-order`
    and `write-queries`, `jevterms.py`, and two of its four gate checks by name —
    `no_foreign_api` and `main_unread`. `verdict.py` does not reimplement either; it runs
    `gate.py check <name>` and reads the first token of the line.
  - `canon.key` and `canon.project_key` (existing, unmodified), which are the whole of
    what 「同等」 means below.
- Produces:
  - `<run-id>/verdict.json` — the four verdicts and the run's overall pass, shape below.
  - `<run-id>/table-gaps.json` — the 指摘: the owner's picks that no row in the table was
    expected to reach, each carrying the owner's own three fields and nothing added.
  - `exsource-jev.verdict.md` — the same content as a table, for the owner to read.

**The two files the owner writes.** Both live in the run directory, both are plain JSON
arrays, and both are written by hand. Neither is generated, validated into existence, or
filled in by an executor: a list an executor helped assemble is not the independent
judgement done_criteria (4) asks for.

`owner-picks.json` — one object per page the owner judged excellent, **four** string
fields, none empty:
```json
[
  {"url": "https://arxiv.org/abs/2509.01234",
   "site": "arXiv",
   "why": "the only paper that measures the guard under a real adversary",
   "row": "literature"},
  {"url": "https://someone.example/blog/agent-guards",
   "site": "someone.example",
   "why": "names the three failure modes the papers miss",
   "row": "none"}
]
```
`url`, `site` and `why` are the three the frame names. `row` is the fourth and it is the
owner's answer to 「この件はどのソース行が拾うべきだったか」: either an `id` present in
`reference/sources.json`, or the literal `"none"`. **The machine never decides coverage.**
It does not test the url's domain against a row's `route`, and it could not: of the 24 rows,
11 name a domain in `route` and 13 do not, `web-general` and `web-chatgpt` among them, so a
domain test would answer "covered" for everything or for almost nothing depending on which
way it broke. `row` is the line, the owner draws it, and `verdict.py` counts.

A `row` value that is neither `"none"` nor an id in the table is an **error**, not a
silent `"none"`: `verdict.py` exits 2 with `BAD-ROW-ID <value>` and writes nothing. A typo
that fell through to `"none"` would quietly move a pick out of the denominator and make the
criterion easier than the owner wrote it.

`x-leads.json` — the urls the owner found on x by hand (G17), urls only:
```json
[{"url": "https://x.com/someone/status/1234567890"}]
```
No `site` and no `why`, because these are leads for the run to follow and not pages being
judged. An empty array is valid and is what a run makes when the owner searched x and found
nothing worth handing over.

**The three buckets, in this order.** Order is load-bearing: a pick can satisfy two of
these and the first one that matches is the one it lands in.

1. **`handed`** — the pick is something the owner gave the run. It matches when
   `canon.key(pick["url"])` equals the canon key of any `x-leads.json` url, or when both
   `canon.project_key`s are non-`None` and equal. A handed pick is **excluded from the
   denominator and excluded from `table-gaps.json`**, per done_criteria: 「渡したものに到達
   したのは当然なので数に入れない」. Counting it either way would score the run on the
   owner's own work.
2. **`gap`** — `row == "none"`. Copied into `table-gaps.json` with its `url`, `site` and
   `why` **byte-identical** to what the owner wrote, and nothing else: no grade, no
   suggested row, no note. This is the 指摘, and `main` produces it by moving three strings
   from one file to another without opening the page (G6, and the frame's 「mainはページを
   開かず文字を移すだけ」).
3. **`graded`** — everything else. This is the denominator.

**What 「到達した」 means, exactly.** A `graded` pick is reached when **any** document in
**any** `waves/NN/new.json` of the run satisfies at least one of these five:

| | test | which half of 「同等」 |
|---|---|---|
| a | `canon.key(doc["url"]) == canon.key(pick["url"])` | 同じページ |
| b | `doc["terminal-url"]` is non-null and its `canon.key` equals the pick's | 同じページ, reached through a pointer |
| c | both `canon.project_key`s are non-`None` and equal | 同じ一次ソース |
| d | `canon.key(pick["url"])` is in `doc["merged-from"]` | Phase 6 folded that exact url into this document |
| e | `doc["master"]["shipped"]` is a url whose `canon.key` or `canon.project_key` equals the pick's | the document named the pick's artefact as the thing it ships |

**Documents, and not adopted rows.** This is the one place the earlier frame went wrong and
it is written out so no executor repeats it: `gate.rows_for_run` (`gate.py:115-126`) returns
only rows carrying `row["run"] == <this run>`, and a document the run found that
`seen-in-shelf` folded into an older row appends to that row and creates none
(`run.py:2244-2264`). A run scored on its rows is therefore penalised for agreeing with the
shelf. `new.json` holds every document the wave produced, adopted or not, so the reach of a
run is read there and nowhere else.

Picks are deduplicated by `canon.key` before any of this: two picks that name the same page
are one item in the denominator.

**The four checks**, each one line of `verdict.json`:

1. **`one_merge_independent`** — at least one survivor in the run carries a
   `merge-evidence` row with `stage: 3`, `score: "same"` and `independent: true`. That is
   done_criteria (1) 「互いにリンクも出典も無い2件が1件に統合されている」 with the three
   independence tests already applied by the function that had both bodies (Phase 6). A
   `stage: 1` or `stage: 2` fold does **not** satisfy it: those fold on a url relation,
   which is the case the criterion exists to exclude.
2. **`two_main_unread`** — `gate.py check main_unread` prints `PASS`.
3. **`three_no_foreign_api`** — `gate.py check no_foreign_api` prints `PASS`, and
   `verdict.json` records the distinct `binary` values found in `api-calls.jsonl` so the
   report can show them. Expected: a subset of `{jev-browser, jev, jevctl, git}`.
4. **`four_picks`** — every `graded` pick is reached. **One miss fails.**

**`verdict.py`'s CLI**:
```
verdict.py --shelf <dir> --run <run-id> [--out <file>]
```
It writes `<shelf>/runs/<run-id>/verdict.json` and `<shelf>/runs/<run-id>/table-gaps.json`,
prints one line per check, and exits **0** when all four pass, **1** when any fails, and
**2** on malformed input. `--out` duplicates `verdict.json` elsewhere for a test; the run
directory copy is always written.

`verdict.json`:
```json
{"run": "<run-id>",
 "one_merge_independent": {"pass": true, "survivor": "<canon key>", "folded": "<canon key>"},
 "two_main_unread":       {"pass": true, "gate": "PASS"},
 "three_no_foreign_api":  {"pass": true, "gate": "PASS", "binaries": ["git", "jev", "jev-browser"]},
 "four_picks":            {"active": true, "graded": 9, "reached": 9, "missed": [],
                           "handed": 2, "gaps": 3, "pass": true},
 "pass": true}
```
`missed` entries carry `url`, `row` and `site` — enough for the owner to see which row was
expected to reach what, and no `why`, because a miss list is not the 指摘.

**When `owner-picks.json` is absent**, `verdict.py` prints `NO-PICKS <run-id>`, writes
nothing, and exits **0**. That is the frame's 「この照合は一覧が置かれたrunだけで動き、
置かれていないrunは今までどおり終わる」, and it is why an ordinary run is unaffected by this
phase existing. This phase's own Validation requires the file, because the proving run is
the run that has one.

**The run shape**: `run.py` has no one-shot sweep command, so the sweep is its subcommands
in order, exactly as an ordinary run issues them, with `EXSOURCE_SOURCES` pointing at the
edited table (Phase 7). Three details of that CLI are written out because getting any of
them wrong makes the block below silently wrong rather than failing:

- **The run id is not chosen, it is derived.** `run.py new` takes no `--run`:
  `run_id = f"r-{dt.date.today().strftime('%Y%m%d')}-{slug}"` with `slug = args.target`
  (`run.py:1075-1076`, read 2026-09-25). So `--target jev-proving` fixes the id, and the
  date is **local**, not UTC — a block computing it with `date -u` would look in the wrong
  directory for one hour a day. `--question`, `--target` and `--genre` are all required.
- **`--classes` is omitted on purpose.** `classes = csv_list(args.classes) if args.classes
  else active_ids()` (`run.py:1085`), so leaving the flag off selects every `active` row in
  whatever table `EXSOURCE_SOURCES` names. A written-out list would go stale the moment
  Phase 2's `measure.py --apply` stubs a row on measurement.
- **`run.py wave` takes no `--wave`.** Its arguments are `--shelf --run [--force]`; it
  advances to the next wave itself. `adopt` is the one that takes `--wave`, and it is called
  on **wave 01 only** — G13: 「wave 00 is never adopted」, and Phase 7's `wave0_unadopted`
  check BLOCKs a run that adopted one.

**Validation**:
```bash
S=~/.claude/skills/exsource/scripts
SHELF=~/Projects/exsource-shelf
TARGET=jev-proving
RUN="r-$(date +%Y%m%d)-$TARGET"        # run.py:1076, local date, from --target
# Q, GENRE and SINCE are the owner's, handed over when this phase starts. All three must be
# present: a run made under a question the picks were not assembled under proves nothing,
# and `new` requires the other two.
[ -n "$Q" ] && [ -n "$GENRE" ] && [ -n "$SINCE" ] \
  || { echo "VERDICT-FAIL: Q, GENRE and SINCE are required"; exit 1; }
export EXSOURCE_SOURCES=~/.claude/skills/exsource/reference/sources.json
python3 -m pytest -q $S/tests/test_verdict.py \
  && python3 $S/run.py new --shelf "$SHELF" --question "$Q" --target "$TARGET" \
       --genre "$GENRE" --since "$SINCE" \
  && [ -d "$SHELF/runs/$RUN" ] \
  && echo "PLACE owner-picks.json and x-leads.json in $SHELF/runs/$RUN, then re-run from here" \
  && [ -f "$SHELF/runs/$RUN/owner-picks.json" ] \
  && [ -f "$SHELF/runs/$RUN/x-leads.json" ] \
  && python3 $S/verdict.py --shelf "$SHELF" --run "$RUN" --precheck \
  && python3 $S/run.py wave --shelf "$SHELF" --run "$RUN" \
  && python3 $S/run.py wave --shelf "$SHELF" --run "$RUN" \
  && python3 $S/run.py adopt --shelf "$SHELF" --run "$RUN" --wave 01 \
  && python3 $S/gate.py all --shelf "$SHELF" --run "$RUN" \
  && python3 $S/verdict.py --shelf "$SHELF" --run "$RUN" \
  && python3 - "$SHELF/runs/$RUN" <<'PY'
import json, sys, pathlib
d = pathlib.Path(sys.argv[1])
v = json.loads((d / 'verdict.json').read_text())
picks = json.loads((d / 'owner-picks.json').read_text())
gaps = json.loads((d / 'table-gaps.json').read_text())
# the gap file is a copy, not a rewrite: exactly three keys, and the values are the owner's
# own strings. A gap entry that gained a field, or lost a character, means main wrote
# instead of moved -- which is the one thing the frame says this file must not be. Handed
# picks are excluded from gaps, so the expected set is built from `row == none` minus
# whatever verdict.json counted as handed.
by_url = {p['url']: p for p in picks if p['row'] == 'none'}
copied = (all(sorted(g) == ['site', 'url', 'why'] for g in gaps)
          and all(g['url'] in by_url
                  and g['site'] == by_url[g['url']]['site']
                  and g['why'] == by_url[g['url']]['why'] for g in gaps)
          and len(gaps) == v['four_picks']['gaps'])
four = v['four_picks']
ok = (v['pass'] is True
      and all(v[k]['pass'] is True for k in
              ('one_merge_independent', 'two_main_unread', 'three_no_foreign_api'))
      and four['active'] is True and four['missed'] == []
      and four['reached'] == four['graded'] and four['graded'] > 0
      and copied)
print('VERDICT-OK' if ok else 'VERDICT-FAIL'
      + ' pass=%s' % v['pass']
      + ' missed=%s' % [m['url'] for m in four['missed']]
      + ' graded=%s reached=%s' % (four['graded'], four['reached'])
      + ' gaps-copied=%s' % copied)
sys.exit(0 if ok else 1)
PY
```
Expected: `VERDICT-OK` is the **last line printed and the block's exit status is that
python block's**. `four['graded'] > 0` is in the conjunction on purpose: an
`owner-picks.json` in which every pick were `"none"` or `handed` would give an empty
denominator, and an empty denominator passes vacuously. A proving run has at least one pick
the table was expected to reach, or it proves nothing.

`run.py wave` appears **twice** and that is the whole of the sweep: the first call runs
wave 00 (`web-chatgpt` and `shelf`, G16), the second runs wave 01 with the terms wave 00
lifted, and its partner rows are chased inside the same call (`cmd_wave` `continue`s a
partner before `to_dispatch` and then chases it, `run.py:1283-1284`, `1467-1490`), so there
is no third.

The `PLACE …` echo is not decoration and not a placeholder: `run.py new` creates the run
directory, the owner's two files go into it, and the two `[ -f ]` tests are what stop the
sweep until they are there. `verdict.py --precheck` then runs **before** the first wave, so
a pick naming a stubbed row costs nothing to discover (Escalation 2). An executor that
reaches this phase with the files already placed passes all three on the first attempt and
the echo is a no-op line.

**Then main writes `exsource-jev.verdict.md`** from `verdict.json` and `table-gaps.json`
alone — the four verdict lines, the pick counts, the `missed` list when there is one, and
the gap entries as the owner wrote them. Main opens no material file, no screenshot and no
page (G6). The report names no document body and quotes no page text: everything in it came
out of one of those two JSON files.

**Escalation**: two, and both are the owner's, because both are about the done criteria
rather than about the plan.

1. **A `graded` pick is unreached.** This is done_criteria (4) failing, and the frame says
   one miss is a failure. Report the `missed` list — url, `row` and `site` per entry — and
   wait. The executor does **not** edit `reference/sources.json` to reach the missed page,
   does not widen a `query-url`, and does not suggest the owner move the pick to `"none"`.
   Each of those turns the test into something the plan graded itself on.
2. **A pick names a `row` that is a `stub`.** Both SNS rows are stubs (G19) and
   `community-x` is the likely case: a post the owner found on x that they did **not** put
   in `x-leads.json` lands in `graded` with `row: "community-x"`, and no run can reach it,
   so the criterion would fail on a row the owner themselves retired from dispatch. Detect
   it before the sweep, not after: `verdict.py --shelf … --run … --precheck` reads
   `owner-picks.json` against the table and exits 3 with `STUB-ROW <id> <url>` for each such
   pick. Report and wait. The owner either moves that url into `x-leads.json`, changes its
   `row` to `"none"` so it becomes a 指摘, or reopens the row — three different answers, and
   none of them is an executor's to pick.

**When it does not work**:
- `owner-picks.json` is absent when the sweep reaches the `[ -f ]` test → the phase stops
  there with nothing spent: `run.py new` has written only a run directory and a
  `question.json`. This is the owner placing a file, not a hole in the plan. Visible
  condition: the path does not exist.
- A pick's page has gone (moved, deleted, paywalled) between the owner's search and the run
  → it stays in the denominator and the run misses it. Nothing in this plan opens the url to
  find out, and nothing may: a direct GET is barred by G1 and reading the page is barred for
  main by G6. The miss is reported as a miss, and which kind of miss it was is the owner's
  to judge on escalation 1. Stated rather than papered over, because an executor who
  "verified the url was dead" would have broken a Global Constraint to do it.
- `table-gaps.json` is `[]` because every pick named a row → not a failure, and not
  evidence the table is complete either. The report says `gaps: 0` and nothing more.
- Two picks canon-key to the same page → the denominator counts one. Visible condition:
  `four_picks.graded` is lower than the number of `graded` entries in the file;
  `verdict.py` prints `DEDUP <n>` when it happens so the count is not a surprise.
- A wave produced no documents and `waves/NN/new.json` does not exist → that wave
  contributes nothing and the check runs over the waves that do exist. A run where **no**
  wave wrote a `new.json` fails check 4 with every `graded` pick missed, which is the
  correct answer for a run that found nothing.
- No survivor carries a `stage: 3, independent: true` merge row → check (1) fails. There is
  no alternative inside this plan and deliberately so: accepting a `stage: 1` or `stage: 2`
  fold instead would satisfy the criterion with exactly the case it excludes. Report it and
  let the owner decide whether to re-run under a question whose documents overlap more.
- `gate.py check no_foreign_api` prints `BLOCK` naming a binary → check (3) fails and the
  binary is in `verdict.json`. Do not filter `api-calls.jsonl` to make it pass; the log is
  the evidence.

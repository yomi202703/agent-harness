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
  things that are real, each checkable:
    1. The G14 tail on **every** `jev-task` and `jev-task-doc` string —
       `Read only: do not log in, do not post, do not submit a form.` — which Phase 2's
       Validation asserts mechanically on every jev row (`tailless` must be empty), so no
       row can ship a task without it.
    2. `--no-typing` (G4) on every run, recorded in `api-calls.jsonl`'s `argv` and so
       auditable after the fact. Nothing can be entered into a field, so a form this plan
       could submit would carry only what the page already held — there is no path by
       which a credential or a post body reaches one.
    3. G18's clone, which this plan already builds and patches, drops `"submit"` from the
       `typeAttr` list at `dist/navigate.js:159` as one more line of the same diff, so an
       `<input type="submit">` is not offered as an element at all.
  **These three are preventive and they come first on purpose.** The `executed_action`
  inspection described below is **detection, not prevention**: it reads a step record after
  the step ran, so a click it objects to has already happened and whatever that click
  changed is already changed. It is there to make such a click visible in the record and
  to fail the run that made one — never to stop it. Anything this plan actually prevents,
  it prevents by 1, 2 and 3 above, before the model is offered the element.
  **The residual is stated rather than hidden**: edit 3 does not fence a `<button>` inside
  a form, because `<button>` is clickable by tag and a blanket rule against it would take
  away the「次へ」and「もっと見る」buttons the whole browsing design depends on. A
  form-membership test was considered and rejected for the same reason. The honest
  boundary is therefore 1 and 2 with 3 narrowing it, not a package that cannot submit.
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
  `{"shelf", "web-chatgpt"}` against the Phase 2 table; against the legacy table, where no
  row carries a `wave` field, the comprehension is **empty** and the `or` arm restores
  today's `{"shelf"}` — so the baseline's behaviour is unchanged by construction, not by a
  flag. The literal with `or` is the form Phase 7 installs and the form `test_wiring.py`
  asserts; the comprehension alone would leave the baseline's wave 0 dispatching nothing
  at all, `shelf` included.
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
  `<shelf>/runs/<run-id>/x-leads.json`. Phase 4 states its shape and the single point at
  which it enters. Those urls are leads, not documents: no worker opens an x page, and the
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

### Phase 1: the jev runtime and its fence

**Targets**:
- create `~/.claude/skills/exsource/scripts/jevenv.py`
- create `~/.claude/skills/exsource/scripts/tests/test_jevenv.py`
- modify `~/.claude/skills/exsource/SKILL.md` (Invariants: the jev bind's env rules)
- create, outside the skill and outside the shelf: `~/.local/src/jev-browser` — G18's
  `git clone` of `github.com/jkudish/jev-browser` at tag `v0.4.1`, plus the local branch
  carrying its patch and the build output under it
- modify the global npm prefix `~/.local/lib/node_modules/@jkudish/jev-browser`, which is
  where installing that clone lands (verified 2026-09-24: `npm root -g` is
  `~/.local/lib/node_modules` on this machine, and the stock 0.4.1 is installed there now).
  This is the one target outside a repository, and G18 is why it is acceptable: the diff
  lives in the tracked clone and the install is reproducible from it.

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
    a flag. `JEV_BROWSER_HEADED` is in there for the opposite reason — not to keep it off
    the worker but to keep it **off by default**: `dist/navigate.js:260` treats the value
    `"1"` as headed, so a variable left set in the owner's shell would open a window for
    every worker of every row. Stripping it here makes `worker_env(headed=True)` the only
    way it is ever set (G20).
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
  - `jevenv.worker_env(headed: bool = False, base_url: str | None = None) -> dict[str, str]`
    — `os.environ` copied, every name in `STRIP_KEYS` removed, every pair in `PIN_ENV`
    set, then `TYPESAFE_BASE_URL` set to `base_url` when that argument is not `None`, and
    then, **only when `headed` is true**, `JEV_BROWSER_HEADED` set to `"1"`.
    `base_url` exists for one case and is `None` everywhere else: Phase 1's
    Apple-silicon local route serves the **merge** side only, because the MLX builds are
    text-only and Phase 4's browsing call sends a screenshot, and a single exported
    `TYPESAFE_BASE_URL` would send both sides to the same endpoint. With it, the browsing
    workers keep the hosted endpoint and the merge calls alone are pointed at the shim. The default is false and the
    strip runs first, so the returned environment is headless unless this call asked
    otherwise (G20). Every call site passes `headed=bool(row.get("headed"))`; a caller with
    no row — `preflight`, the `--help` probe — takes the default.
  - `jevenv.log_call(run_dir: Path, binary: str, argv: list[str], seconds: float,
    exit_code: int, headed: bool = False) -> None` — appends one JSON object per line to
    `<run_dir>/api-calls.jsonl`: `{"ts": <iso8601>, "binary": <basename of argv[0]>,
    "argv": <argv, tildified>, "seconds": <float>, "exit": <int>,
    "headed": <bool>}`. Under an exclusive
    `fcntl.flock`, because the worker pool is concurrent.
    `headed` is here because this line is the **only** place a run keeps the fact: the
    environment is built per call and thrown away, the payload's top-level keys are fixed,
    and Phase 8's `mode` row has to be able to say afterwards which context `community-x`
    ran in. Every worker passes `headed=bool(row.get("headed"))` — the same expression it
    passes to `worker_env`, written once per call site so the two cannot disagree — and a
    caller with no row takes the default, which is what every non-jev binary (`git`) logs.
  - `jevenv.merge_base_url() -> str | None` — `os.environ.get("EXSOURCE_JEV_MERGE_BASE_URL")
    or `None` when it is unset or empty. It is read in the **calling** process, and the
    only caller is Phase 6's stage 3. `worker_env` copies the variable into a child like
    any other, where nothing reads it; what reaches a worker as an endpoint is
    `TYPESAFE_BASE_URL` and nothing else.
  - `jevenv.jev_browser_accepts_storage_state() -> bool` — runs `jev-browser run --help`
    under `worker_env()` and returns whether `--storage-state` appears in its output. It
    is how the phase proves `PATH` points at the patched clone and not at a stock install;
    `preflight()` calls it and adds the blocking reason
    `jev-browser on PATH has no --storage-state (G18: install from ~/.local/src/jev-browser)`
    when it is false.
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
- Install, once, pinned. `jevctl` comes from npm; `jev-browser` **does not**, because G18
  needs a flag stock 0.4.1 has not got. Both steps belong to this phase:
  ```bash
  npm i -g jevctl@0.2.3
  git clone --depth 1 --branch v0.4.1 https://github.com/jkudish/jev-browser \
    ~/.local/src/jev-browser        # MIT, and `git clone` is the one fetch G1 permits
  cd ~/.local/src/jev-browser && git switch -c storage-state
  # FOUR edits, then one commit, then build and link. Four and not three: G14's third
  # preventive rests on the fourth, and a draft that listed three left the fence that
  # plan text promises unbuilt:
  #   src/cli.ts (1) — a `case "--storage-state": args.storageState = argv[++i]; break;`
  #                    beside the existing `--record` case. `dist/cli.js:72` then
  #                    rest-destructures it into `navigateArgs` and line 77-78 spreads
  #                    that into `navigate`, so the value reaches navigate with no
  #                    further plumbing.
  #   src/cli.ts (2) — one line inside the `HELP` template literal (`dist/cli.js:47-65`),
  #                    beside `--record`:
  #                      `  --storage-state <path>               Playwright storageState JSON`
  #                    HELP is a **static string**: `runCli` prints it verbatim at
  #                    `dist/cli.js:69` and it lists flags independently of the argument
  #                    switch (measured 2026-09-24). Without this edit the parser would
  #                    accept `--storage-state` while `jev-browser run --help` never
  #                    mentioned it, and `jevenv.jev_browser_accepts_storage_state()`
  #                    below — which reads exactly that output — would stay false and
  #                    fail the FENCE after a faithful patch.
  #   src/navigate.ts (1) — `NavigateOptions` gains `storageState?: string`, and the
  #                    `browser.newContext({...})` call at `dist/navigate.js:260-263`
  #                    gains `...(options.storageState ? {storageState: options.storageState} : {})`
  #   src/navigate.ts (2) — `"submit"` is removed from the `type`-attribute list that
  #                    marks an element clickable (`dist/navigate.js:159`, the list
  #                    `["submit", "button", "checkbox", "radio"]`), so an
  #                    `<input type="submit">` is never offered to the model. This is
  #                    G14's third preventive, named there and built here; `<button>`
  #                    stays clickable by tag (line 157) on purpose, and that residual is
  #                    stated in G14 rather than papered over.
  npm ci && npm run build && npm i -g .
  # the fourth edit is verified, not assumed: the built output must no longer offer it.
  # The bracket anchors matter -- `dist/navigate.js:161` holds a DIFFERENT list that also
  # begins `["submit", "button", "checkbox", "radio", "file", ...]` (the input types never
  # offered for typing), and an unanchored grep would match it on every build and fail a
  # correct patch.
  if grep -q '\["submit", "button", "checkbox", "radio"\]' dist/navigate.js; then
    echo "G18-FAIL: submit still in the clickable type list at navigate.js:159"; exit 1
  fi
  grep -q '\["button", "checkbox", "radio"\]' dist/navigate.js
  ```
  `npm i -g .` from the clone is what puts `jev-browser` on `PATH`; no `npm i -g
  @jkudish/jev-browser` is ever run, so `PATH` cannot end up on the unpatched copy.

**Acceptance**: `jevenv.preflight()` returns `[]` on this machine, and `worker_env()`
contains `JEV_PROVIDER=typesafe` and none of `STRIP_KEYS` even when those keys are set in
the calling shell — including `JEV_BROWSER_HEADED`, which must be absent from the default
environment and present as `"1"` in `worker_env(headed=True)` (G20). `worker_env`'s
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
# G18: PATH must be the patched clone, not a stock 0.4.1
flag = jevenv.jev_browser_accepts_storage_state()
# G20: headed is off by default even though JEV_BROWSER_HEADED=1 is set in this very
# shell (that is what STRIP_KEYS is for), and on when, and only when, the call asks.
# Both arms, because a worker_env that ignored the argument would pass a default-only test.
headed_off = 'JEV_BROWSER_HEADED' not in e
headed_on = jevenv.worker_env(headed=True).get('JEV_BROWSER_HEADED') == '1'
# the endpoint split, both arms. A worker_env that accepted base_url and dropped it, or a
# merge_base_url that always returned None, would leave Phase 1's Apple-silicon route
# quietly sending every merge call to the hosted endpoint while this fence still printed
# PHASE1-PASS -- the same shape of miss the headed pair above exists to close.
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
jevenv.log_call(rd, 'jev-browser', ['jev-browser', 'run'], 0.1, 0, headed=True)
jevenv.log_call(rd, 'jev-browser', ['jev-browser', 'run'], 0.1, 0)
logged = [x.get('headed') for x in
          (json.loads(l) for l in (rd / 'api-calls.jsonl').read_text().splitlines())] \
         == [True, False]
ok = (bad == []) and e.get('JEV_PROVIDER') == 'typesafe' and pre == [] and keyed and flag \
     and headed_off and headed_on and logged and endpoint
print('FENCE-OK' if ok else 'FENCE-FAIL leaked=' + ','.join(bad)
      + ' keynames=' + ('ok' if keyed else 'MISSING') + '/env'
      + ' storage_state=' + ('ok' if flag else 'ABSENT')
      + ' headed=' + ('ok' if headed_off and headed_on else
                      'off:%s on:%s' % (headed_off, headed_on))
      + ' logged=' + ('ok' if logged else 'FLAG-NOT-IN-LOG')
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
  `PATH`. **Two commands, and the second one is the clone**:
  `npm i --prefix ~/.claude/skills/exsource/vendor jevctl@0.2.3`, then, from
  `~/.local/src/jev-browser` with `npm ci && npm run build` already done,
  `npm i --prefix ~/.claude/skills/exsource/vendor .` — the dot, the patched working copy.
  `@jkudish/jev-browser` from the registry is not installed on this route either: stock
  0.4.1 has no `--storage-state` (G18), so `jevenv.jev_browser_accepts_storage_state()`
  stays false and this phase can then never print `FENCE-OK` however correct the rest of
  it is. EACCES changes where the two binaries land, never which jev-browser they are.
- `ls ~/Library/Caches/ms-playwright | grep -c chromium` prints `0` → drop
  `JEV_BROWSER_SKIP_BROWSER_DOWNLOAD` from `PIN_ENV` for the install only, then restore it.
- `community-x`'s headed run cannot open a window and Chromium exits at launch (G20) —
  a remote session, or a box with no window server, is what produces it. Visible
  condition: `measure.py`'s `community-x` row returns **`verdict: "no-display"`**, which
  that script writes only when the headed launch itself raised, before any navigation.
  It is **not** `echo $DISPLAY` being empty. This is a Mac: Playwright's headed Chromium
  opens a Cocoa window with `DISPLAY` unset, so an executor who gated on that variable
  would stub `community-x` on every local run — the exact row G20 was accepted to keep.
  `measure.py --apply` turns that one verdict into G18's `stub` for this run only, with
  `skip-reason: "no-display-for-headed (measured <date>)"`, prints `NO-DISPLAY
  community-x` on stderr and exits **0**; the run continues on the other rows. This is
  not an escalation, because the owner's decision was about a window they can see and
  there is none to show. It is recorded: Phase 8's `mode` row carries **`x-absent`** and
  no context token at all, because the row did not run — `x-headless` there would claim a
  headless X run that never happened.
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
  reference/sources.legacy.json`, once, as the phase's first action). Phase 8's baseline
  run is dispatched against it; without it the comparison has no pre-plan table to run,
  because `SOURCES_PATH` is a module constant in both `run.py:20` and `dispatch.py:21`
  and the edited table would otherwise be the only one that exists.
- Produces, on every row whose bind becomes `jev`, **nine** fields — `query-url`,
  `query-url-alt`, `jev-task`, `jev-task-doc`, `candidates`, `record`, `wave`,
  `storage-state` and `headed`. Nine is the **vocabulary**; which of them a given row
  carries is decided by its status, and the three shapes are written out here because a
  block that gave only the count left the per-row shape to be inferred:
  | row | keys present | notes |
  |---|---|---|
  | `active` (any but `community-x`) | the first **seven**: `query-url`, `query-url-alt`, `jev-task`, `jev-task-doc`, `candidates`, `record`, `wave` | `query-url-alt` may be `null`; the key is still written |
  | `active` `community-x` | those seven **plus** `storage-state` and `headed` | the only row carrying either (G17, G20) |
  | `partner` | `jev-task-doc`, `wave` and **`record`**, with `query-url` and `jev-task` present and **`null`** | a partner is never given a query, so it is never measured; `record` is present because Phase 4 step 4 reads `row["record"]` on every chase, a partner's included |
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
  - `headed`: boolean. `true` only on `community-x` (G20). It is a row field rather than a
    hardcoded source id for the same reason every other switch here is: `measure.py` and
    the Phase 4 worker both read it the same way, and a second row that later needs a
    session is one field of work. Every other row is `false`, and `false` is what a legacy
    row's missing key reads as.
  - `wave`: integer, `0` or `1`, per G16 — the wave whose `run.py wave` call reaches the
    row. Every `active` and `partner` row carries one. Wave 0 is `web-chatgpt` and `shelf`
    and nothing else. Every other `active` row is wave 1, and so are the four `partner`
    rows: `cmd_wave` `continue`s a partner before `to_dispatch` and then chases it in the
    same call (`run.py:1283-1284`, `1467-1490`), so a partner is reached **during** wave 1
    and there is no wave 2. `run.py` reads this field in exactly one place — the wave-0
    `wanted` line G16 names; wave 1 keeps using `wanted_active_ids(question)`, so the
    field never becomes a second, competing class filter.
  - `storage-state`: a `~/...` path to a Playwright storage state file, or `null`
    (G17). Non-null on `community-x` only. The file is never created by this plan and
    never read by `main`; the worker passes the path to jev-browser and nothing else.
    **When the path is set and the file is absent**, nothing stops: `measure.py` and every
    worker check `Path(...).expanduser().is_file()` first, omit the flag when it is false,
    and record the row's verdict as `no-auth` rather than passing a path Playwright would
    throw on. `no-auth` is distinct from `login-wall`: the wall is what x.com showed an
    anonymous session, `no-auth` is that the owner has not yet produced the file, and only
    the second has a one-line remedy — the `npx playwright open --save-storage` command
    G17 spells out, which the owner runs once, outside any run. The executor reports
    `no-auth` and continues with the other rows; it escalates only if the owner's answer
    is that `community-x` must be covered in that run.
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
    --max-seconds 60`, under `jevenv.worker_env(headed=bool(row.get("headed")))`, logged
    via `jevenv.log_call`. The `headed` pass-through is not decoration: `community-x` is the
    one row that carries it, and measuring its session headless would measure a
    configuration the run never uses and answer the wrong question (G20). When the row's
    `storage-state` is non-null **and the expanded path `is_file()`**, `--storage-state <expanded path>` is
    appended here too — without it `community-x` would measure `login-wall` on every run
    and the phase would escalate on a wall G17 has already answered. When the field is set
    and the file is absent, the flag is omitted and the row's verdict is **`no-auth`**,
    assigned here and not derived from the payload: without that assignment the run either
    dies in Playwright on a missing `storageState` path or measures `login-wall`, and
    `--apply` then escalates on a condition whose whole remedy is one command the owner
    runs once. This is the same `is_file()` rule the `storage-state` field bullet above
    and Phase 4 step 2 state, in the third and last place that passes the flag. Logging follows Phase 4: the value is written as the
    literal `<storage-state>`. Writes a JSON array of
    `{"id": <row id>, "template": <the url used>, "verdict": <"serves"|"login-wall"|
    "no-results"|"window-ignored"|"no-auth"|"no-display"|"error">,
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
    - `no-display` when the row is `headed` (G20) and the **launch itself** raised: the
      Chromium process exited at start-up and no page was ever requested. It is decided
      by where the exception came from, never by an environment variable — `DISPLAY` is
      unset on this Mac and headed Chromium runs fine — and a launch that raises on a row
      that is not `headed` stays `error`, because for that row nothing about the window
      was ever in question.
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
    **One row is exempt.** `--apply` does not stub `community-x` on a verdict **about
    x.com**: it is the outcome slot's only named instance, so such a verdict is the
    Escalation below, not a stub this script writes. On a `community-x` verdict other
    than `serves`, `--apply` leaves the row untouched, prints
    `ESCALATE community-x <verdict>` on stderr and exits 3 — **except `no-auth` and
    `no-display`**, and neither of those is a verdict about x.com at all.
    `no-auth` is about a file the owner has not made yet. On it `--apply` leaves the row
    untouched, prints `NO-AUTH community-x <the ~/... path>` on stderr and exits **0**, so
    the phase completes and the executor reports one unmeasured row instead of stopping.
    Escalating there would contradict the `storage-state` bullet above, which says to
    report and continue, and would stop the run on the one condition with a one-line
    remedy.
    `no-display` is about this machine's ability to show a window, and it is the one
    verdict that **does** stub `community-x`: `--apply` writes `status: "stub"` with
    `skip-reason: "no-display-for-headed (measured <date>)"`, prints `NO-DISPLAY
    community-x` on stderr and exits **0**. This is Phase 1's alternative given its home
    in the script that would otherwise have exited 3 on it: the owner's decision (G20) was
    about a window they can see, so a machine with no window to show is outside what that
    decision covers, and stopping the whole run on it would trade the other rows for a
    row that cannot run either way. Phase 8's `mode` row then reads **`x-absent`** with no
    context token: the row did not run, so it ran in no context, and `x-headless` there is
    the one value the `REPORT-OK` check rejects outright. Every
    other row is stubbed as described.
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
- `community-x` stays `active`, bind `jev`, `wave: 1`, with
  `query-url: "https://x.com/search?q={q}+since:{since}+until:{today}&f=live"` and
  `storage-state: "~/.local/state/exsource/auth/community-x.json"` (G17, G19). Its `date`
  operator is rewritten from the grok `x_semantic_search(..., from_date=, to_date=)` form
  to `since:{since} until:{today}`, `result-field` unchanged, with a `note` recording that
  the grok route was an X API and died with G1 rather than with the access question.
- `community-reddit` becomes `status: "stub"`,
  `skip-reason: "network-blocked-and-no-date-operator (measured 2026-09-23)"`, per G19.
  `community-reddit-chase` **stays `partner`**, `wave: 1`: it is chased inside wave 1
  like every other partner, it consumes pointers from wherever they come from, and wave 0
  still produces reddit pointers.
- `code-github`'s `route` changes from the `gh` CLI to browsing plus `git clone <url>` for
  the repository body, which G1 allows.

**Acceptance**: `sources.json` validates; every **active** `jev` row carries all seven
required new fields — the first seven of the nine the Interfaces block lists, `query-url`
through `wave`, `query-url-alt` among them — and has a `measure.py` verdict; every **partner** `jev` row carries a
`jev-task-doc` with the G14 ending and null `query-url` / `jev-task`, and is not measured,
because a partner is never given a query. Every `active` and `partner` row carries a
`wave`; wave 0 is exactly `{web-chatgpt, shelf}`; `community-reddit` is a `stub` with a
skip-reason; `community-x` carries both a `since:`/`until:` `query-url` and a
`storage-state` path, and is the only row that carries one. `community-x` is `active`,
with the single exception that `--apply` may have stubbed it on a `no-display` verdict
(G20's headed alternative); all nine of its row fields — the seven required ones plus
`storage-state` and `headed` — are required either way.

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
# The row's *shape* is asserted whatever its status: a stubbed row must still be the row
# this plan ships, not a half-written one.
xbad = ('since:' not in str(x.get('query-url'))
        or 'until:' not in str(x.get('query-url'))
        or not x.get('storage-state') or x.get('headed') is not True)
# Its *status* has exactly one permitted value besides `active`. `--apply` stubs this row
# on one verdict only — `no-display`, G20's headed alternative — and exits 0 so the run
# continues on the other rows (its contract above; Phase 8's `mode` row then reads
# `x-absent`). A validation that demanded `active` would make that alternative unable to
# complete the phase it is an alternative for. Every other `community-x` verdict either
# leaves the row `active` or exits 3 into the Escalation, and neither reaches here.
xnd = (x.get('status') == 'stub'
       and str(x.get('skip-reason') or '').startswith('no-display-for-headed'))
# `need` is checked over `active` rows only, so a stubbed community-x would otherwise skip
# it entirely and a row missing jev-task, jev-task-doc, candidates or record could pass
# under the no-display arm. The stub is allowed to not run; it is not allowed to be
# half-written, because Phase 8's mode row reads x-absent off a row this phase accepted.
if xnd and any(k not in x for k in need):
    sns.append('community-x')
if xbad or (x.get('status') != 'active' and not xnd):
    sns.append('community-x')
if rd.get('status') != 'stub' or not rd.get('skip-reason'):
    sns.append('community-reddit')
stateful = sorted(r['id'] for r in src if r.get('storage-state'))
# G20 is one row's switch and every worker_env call site reads it off the row, so a
# community-x row whose `headed` key is absent runs headless and Phase 2 measures a
# configuration this plan never ships. The sns clause above asserts the row carries it;
# this asserts no other row does, which is the arm that would otherwise open a window
# per worker on every source.
headedrows = sorted(r['id'] for r in src if r.get('headed'))
ok = (not missing and not tailless and not unmeasured and not overmeasured
      and not badwave and wave0 == ['shelf', 'web-chatgpt'] and not sns
      and stateful == ['community-x'] and headedrows == ['community-x'])
print('ROWS-OK' if ok else f'ROWS-FAIL missing={missing} tailless={tailless}'
      f' unmeasured={unmeasured} overmeasured={overmeasured} badwave={badwave}'
      f' wave0={wave0} sns={sns} stateful={stateful} headed={headedrows}')
PY
```
Expected: `PHASE2-PASS` is the **last line printed and the block's exit status is the row
check's**. Both halves matter, and the order of the chain is what buys them. `--apply` is
inside the chain rather than left to the alternatives below, because three verdicts are
disposed of by that command and by nothing else — `login-wall` and `no-results` stub their
row, and `window-ignored` rewrites its `query-url` and extends its `date.note` — so a run
that measured and never applied would leave those rows exactly as they were measured
wrong. `--apply` exits 3 on a `community-x` verdict about x.com, which breaks the chain
before `PHASE2-PASS` and is the Escalation below arriving as an exit code.
The `verdicts:` block is a **measurement, not a gate**, and it now prints *before* the row
check instead of after it: a printer left at the end would be the block's last command, so
the block would exit 0 on a `ROWS-FAIL` and an executor reading `$?` would call a failed
phase passed. This block carries no `set -e` — adding one would abort on the first
`login-wall`, which is a planned outcome — so the `&&` chain is the whole of its control
flow and the last link in it has to be the gate.

**Escalation**: one, and only if it fires. The outcome slot's single named instance is
`community-x` — `例: community-x の1ソース分をjevワーカー1本が閲覧・判断し`. If
`measure.py` returns `login-wall` for `community-x` **while running headed with a present
storage-state file**, the outcome's own example cannot be delivered as written, and that is
a frame-level fact, not an implementation choice. The three qualifiers are what make it
that: `no-auth` means the file is not there yet and is not this escalation (it exits 0),
and a `login-wall` measured headless would only mean the run was configured wrong, since
headed is the configuration G20 chose and the one the evidence says works. A headed
`login-wall` with the session present is the case where the session itself was refused, and
there is no further rung below it. Report the measured verdict and the alternative below,
and wait. Do not silently stub the row the outcome names.

**When it does not work**:
- `verdict: "login-wall"` on any row other than `community-x` → `measure.py --apply` stubs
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
- `verdict: "no-display"` on `community-x` → `measure.py --apply` stubs that row for this
  run with `skip-reason: "no-display-for-headed (measured <date>)"` and exits 0 (its
  contract above; Phase 1's headed alternative is the same case seen from the other end).
  The run continues on the other rows and Phase 8's `mode` row reads `x-absent`. Do not
  re-measure the row headless to get a verdict out of it: that would record a
  configuration G20 says this plan does not ship, and the comparison would then claim an
  X context the run never had.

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
  `jev-browser v0.4.1 shipped 2026-08-12 with a --storage-state flag`, and
  `runs/r-fixture-jev-ok/` — is the mirror the validation needs: one run the check must
  BLOCK and one it must PASS, so neither an always-PASS nor an always-BLOCK stub survives.
  That claim carries a version, a date and an artefact name, one per alternative of the
  Phase 6 regex metric 5 reuses. It is never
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
  this plan does not already give. `headed` is **not** read here: it arrives as the
  `headed=` parameter, which Phase 4's call sites fill from `bool(row.get("headed"))`.
  At validation time the body is
  `tests/fixtures/claim-body.md`, the row is one of Phase 2's and the run dir is a
  `tempfile.mkdtemp()`, so this phase builds and
  validates with nothing from Phase 4. At run time Phase 4 passes all three in memory.
  The two entry points that call jev take the run dir and the headed flag for one reason:
  they are the **most numerous** jev calls in the plan — one `judge` and one `dates` per
  candidate document, against one `jev-browser run` per page — and a call made outside
  `worker_env` carries the ambient API keys past G3's fence, while a call missing from
  `api-calls.jsonl` is invisible to done_criteria (3) and undercounts Phase 8's metric 7
  by the same bulk. `matched_tokens`, `compose_why` and `grade` make no jev call and take
  neither.
- Produces:
  - `jevjudge.judge(body: str, question: str, row: dict, run_dir: Path,
    headed: bool = False) -> dict` — **one** jev request
    per document carrying every named question at once, which is the vendor's fan-out
    pattern: shelf row `r-20260922-exsource-jev-literature-001`,
    `docs.typesafe.ai/patterns/fan-out` — "many named questions in one request are
    evaluated in parallel against one state; code filters unused speculative heads". Code
    splits the body into sentences first and passes the numbered list as the state, so
    every answer is an index into real page text (G13). The request runs under
    `jevenv.worker_env(headed=headed)` and is recorded with
    `jevenv.log_call(run_dir, 'jev', argv, seconds, exit_code, headed=headed)`, one line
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
  - `jevjudge.dates(body: str, run_dir: Path, headed: bool = False)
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
  `record`, `wave`, `storage-state`, `headed` (Phase 2 — `headed` is read at every step
  that starts a browser or a jev call, as `hd = bool(row.get("headed"))` in step 5, and
  the run is headless without it, which is not the configuration G20 ships); `jevjudge.judge`, `jevjudge.dates`, `jevjudge.matched_tokens`,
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
    **`skip-reason`** (a string, absent when nothing was skipped), written by steps 2 and
    2b as `no-auth-<source_id>` / `auth-expired-<source_id>`; Phase 8's `mode` row reads it
    as `payload["skip-reason"]` and it is the only top-level key this plan adds. A jev-browser result carries no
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
    `format_doc_section` (`run.py:738`), which heads each `explain.md` section with the
    title and falls back to the bare canon key; and Phase 8's metric 6, which counts
    titles in main's read load — the grok baseline's documents carry titles, so a jev side
    with none would win a **gated** metric on a field it had simply left empty:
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
   <material>/<slug>/list.jpg` under `jevenv.worker_env(headed=bool(row.get("headed")))`,
   logged via `jevenv.log_call(run_dir, 'jev-browser', argv, seconds, exit_code,
   headed=bool(row.get("headed")))`. The flag is written out at the call site rather than
   left to Phase 1's "every worker passes it": `api-calls.jsonl` is the only place a run
   keeps that fact, Phase 8's `mode` row is derived from it, and a call logged with the
   default would report a headed `community-x` run as `x-headless` — the one reading G20
   exists to make visible. The same value is passed to every candidate-page call in
   step 4, for the same reason the storage-state path is: a row that needs a headed context
   for its list page needs one for its documents (G20), and switching halfway would be the
   fresh-headless replay the evidence says x.com challenges.
   When `row.get("storage-state")` is non-null **and the expanded path `is_file()`**,
   `--storage-state <expanded path>` is appended — to this call and to every candidate-page
   call in step 4, so a session is not dropped halfway through a row. The `is_file()` test
   is the same one Phase 2 makes and is made for the same reason: Playwright throws on a
   `storageState` path that does not exist, so passing a missing file turns a one-line
   owner task into a dead worker. When the field is set and the file is absent the worker
   omits the flag, writes `skip-reason: "no-auth-<source_id>"` in its payload, returns
   `docs: []`, and the run continues — the same shape as the `auth-expired` end of life in
   2b, and distinguished from it by name so the record says which of the two happened. The
   path is expanded from its `~/...` form at call time and never logged: `jevenv.log_call`
   records the flag with its value replaced by the literal `<storage-state>`. Nothing else about the run changes; the worker still types nothing
   and still operates no login control (G17). `row.get(...)` and not `row["..."]` at both
   places that read this field: Phase 2 writes `storage-state` on `community-x` alone, so
   on every other row the key is **absent**, not null, and a subscript would raise before
   the first page loads. `headed` is read the same way and for the same reason.
2b. **Auth check, before anything is judged.** If `row.get("storage-state")` is set and the
   result's `final_url` matches
   `re.search(r'/i/flow/login|/i/jf/onboarding|[?&]mode=login|/login/\?reason=', url)`,
   the row stops here: it writes no docs, records
   `skip-reason: "auth-expired-<source_id>"` in its payload, and returns normally with
   `docs: []`. The run continues (G17); this is an expected end of life for a session,
   not an error, and it never escalates. The same test runs on a candidate page, where it
   ends that page only.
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
   hd      = bool(row.get("headed"))
   doc["title"] = jevjudge.title_of(cand.get("anchor"), body,
                                    canon.key(cand["url"]))  # code, no jev call
   j       = jevjudge.judge(body, question, row, run_dir, headed=hd)
   pub, up = jevjudge.dates(body, run_dir, headed=hd)  # published, updated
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
    # would head the section with a canon key and Phase 8's gated metric 6 would be won
    # on a field the jev side left blank, both silently.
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
    unlogged they would be missing from the evidence done_criteria (3) is read off and
    from Phase 8's metric 7.
    Each survivor gains `merged-from: [<canon key>, ...]` (empty list when it merged with
    nothing) and `merge-evidence: [{"key": "<canon key>", "score": "same"|"unclear",
    "confidence": float, "read-body": bool, "why": "<the folded doc's own why>"}]`, where
    `read-body` says whether the pair needed the second, body-reading call and `why` is the
    folded document's trail — `merged-from` holds canon keys only, so the prose lives
    here. No doc is deleted: a merged doc is marked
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
    metric 2 reads `new.json`, not this file** — the same file `MERGEPROOF` reads, and for
    the same reason given below. An earlier draft said metric 2 read `merge.json`'s
    `docs`, which contradicted Phase 8's own Consumes block and left the metric with two
    incompatible sources; `docs` is here for `--apply`, not for a metric.
    Phase 8's done-criteria (1) assertion does **not** read this file: `MERGEPROOF` reads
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
  incapable of demonstrating the criterion it exists to demonstrate, and `MERGEPROOF`
  would then take `PHASE8-ESCALATE` on a correctly wired implementation. Visible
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
    from the order), and Phase 8's `MERGEPROOF` resolves each `merged-from` key to the
    folded document it names. A `cluster` that returned survivors only would leave every
    one of those reading an empty set, and `MERGEPROOF` would take `PHASE8-ESCALATE` on a
    correctly wired fold. What "dropped from the ranked list" means is exactly and only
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
        rows for one document, and Phase 8's metric 2 counting a fold that the shelf does
        not show.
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
    Phase 8's metric 2 reads an empty field, and every doc `merge` folded reappears in the
    ranked list as a survivor. Eight keys are added, not five.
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
  `run.py` shells `brief.py` for every wave, so missing it would render the baseline's
  briefs from the edited jev table; missing `gate.py` would gate the baseline against the
  wrong table. `test_wiring.py` asserts all four read the override.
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
  file whose `clusters` key is empty and Phase 8's metric 2 reads nothing; `jevenv`
  (Phase 1); `gate.check_claim_substantive` (Phase 3), which is not this phase's to write
  but is in the same `CHECK_NAMES` / `CHECKS` registry this phase adds four checks to and
  runs under the `gate.py all` its Acceptance requires — a Phase 7 that rebuilt either
  container instead of appending would silently drop it; the row fields `bind: "jev"`,
  **`wave: int`** and **`headed: bool`** (Phase 2 — `headed` because this phase's own
  `dispatch.py` environment branch reads `bool(row.get("headed"))` to build
  `jevenv.worker_env(headed=…)`, which is the line that decides whether `community-x`
  opens a window — the `cmd_wave`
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
  shelf row Phase 8's metric 9 reads. A widening that added it again would be harmless and
  a plan that never mentioned it would leave metric 9 resting on an unstated assumption.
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
    The `or {"shelf"}` is what keeps Phase 8's baseline honest: `sources.legacy.json`
    carries no `wave` field on any row, the set comes out empty, and the baseline runs
    wave 0 exactly as it does today — unchanged by construction rather than by a flag.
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
         env = (jevenv.worker_env(headed=bool(row.get("headed")))
                if bind == "jev" else worker_env())
         ```
         so for a `jev` row `gh auth token` is never reached — the call is not logged
         better, it does not happen.
      3. **The HOME at `dispatch.py:767-768`.** `env["HOME"] = isolated_home(...)` points
         the worker at a temp directory holding one `.grok` symlink and nothing else
         (`dispatch.py:165-171`). A grok worker wants that; a jev worker cannot survive it,
         because Playwright's browser cache, `jevctl`'s configuration and the
         `~/...`-spelled `storage-state` path all live in the real home, and the row would
         measure `login-wall` on a session file that is sitting right there. Both lines are
         therefore skipped for `bind == "jev"`, which keeps the real `HOME`.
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
    how Phase 8 dispatches its baseline against `reference/sources.legacy.json` without
    reverting this plan's edits. `test_wiring.py` asserts both branches.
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
      keeps it out. `null` is not 0 and never BLOCKs, so every legacy row and the whole
      grok baseline pass untouched.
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
         would BLOCK every wave 00 G16 dispatches and the whole of Phase 8's grok
         baseline — the run would fail on material main never touched.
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
      A doc carrying no `jev` key was not produced by a jev worker — every pre-plan row,
      and every row of Phase 8's grok baseline — and for those the check reports
      `SKIP non-jev` and does not fetch. The same rule governs `main_unread`'s clause 1
      `why` arm and its clauses 2 and 3. Without it the grok baseline could never `GATE PASS`, and Phase 8 requires a
      PASS on both sides: the criterion is which worker produced the doc, not when it was
      adopted.
  - `SKILL.md`: step 3 (line 110) currently reads "`rank` fills `new.json` ranks, updates
    `ranking.json`, and writes `explain.md` from `templates/explain.md`; fill each
    `claim:` line and the commentary." Writing a claim is exactly what main can only do by
    reading the page, so that clause is replaced: `rank` fills each `claim:` line from the
    doc's own `claim` (Phase 3's span), and main writes only the commentary and the
    study guide's placeholders from the ranked survivors, **never opening a material
    path**. The source-table section documents `bind: jev` with **all nine** row fields Phase 2
    adds, named: `query-url`, `query-url-alt`, `jev-task`, `jev-task-doc`, `candidates`,
    `record`, `wave`, `storage-state` and `headed` — the first seven required on an
    `active` row, the last two `community-x`'s alone. Nine and not six: an earlier draft
    of this line counted the fields before `query-url-alt`, `storage-state` and `headed`
    were added, and a skill section documenting six of nine leaves the three newest
    undocumented in the one file a future executor reads instead of this plan.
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
# non-jev doc over the ceiling must NOT block, or wave 00 and Phase 8's baseline die.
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

### Phase 8: the comparison run — proving the information is better

The done criteria are not "it runs". The owner asked for 「情報の質が既存のexsourceを
うわまっていることが明確に確認できる状態」 (said #9). This phase produces that evidence
and is the phase that can fail the whole plan.

**Targets**:
- create `~/.claude/skills/exsource/scripts/compare.py`
- create `~/.claude/skills/exsource/scripts/tests/test_compare.py`
- create `<repo>/_dev/plan/exsource-jev.compare.md` (the report, committed)
- create, in the real shelf `~/Projects/exsource-shelf`, the **two comparison runs** —
  `runs/<baseline id>/` and `runs/<candidate id>/`, both full two-wave trees — the
  `rows/<id>.json` each side's `adopt` writes, and the `index.md` lines those rows add.
  This phase is the one that writes to the owner's real shelf, and G7 governs how:
  `git add runs/<run-id>`, then in adopt `index.md` plus each touched `rows/<id>.json`,
  never `git add -A`.

**Interfaces**:
- Consumes: nothing pre-existing except the shelf and the one historical run
  done_criteria names by id (`r-20260917-attack-guards`, read for its `question.json`
  only, from which the Validation indexes exactly two string keys, `question` and
  `since` — a file missing either fails the `[ -n "$Q" ] && [ -n "$SINCE" ]` line before
  any run is made), **and that run's adopted rows**, which are a different source from its
  run directory: `compare.py` reads them from the shelf's own `rows/` through
  `rows_for_run` (`gate.py:117-126`) and filters them by `class`. The run directory gives
  the question and the window; the shelf gives the rows. The two compared runs are **not** a prerequisite: `run_side_a` and
  `run_side_b` below make both of
  them inside this phase's own Validation, which is what keeps them same-week and
  same-question. What this phase takes from earlier phases is the machinery those two runs
  need: Phase 2's `reference/sources.legacy.json` (the pre-plan copy, the baseline's
  table) and its edited `reference/sources.json`; Phase 7's `EXSOURCE_SOURCES` override in
  all four scripts, `runhelp.py write-order` / `write-queries`, `jevterms.py`, and the four
  new `gate.py` checks; Phase 6's `waves/NN/merge.json` in the shape both of its entry
  points write; and Phase 4's document keys, named rather than gestured at, because each
  metric reads a different one: `material.body` **with `url` and `source` beside it**
  (metric 3 — the row is joined back to its wave document by canon key, which needs the
  doc's `url`, and the stored `material.body` is relative to
  `jevenv.material_dir(run_id, doc["source"])`, so metric 3 consumes that Phase 1 function
  and those two keys as much as it consumes the path itself),
  `claim` (metric 5's regex and metric 6's character count), `why` and `title` (the rest
  of metric 6's count), `published` (metric 4), `jev.est_cost_usd` (metric 7),
  `merged-from` / `merged-into` (metrics 1 and 2) — **these two are Phase 6's, not Phase
  4's**: `merge.cluster` writes them onto the wave's documents and Phase 7's widened
  whitelist is what carries them into `new.json`, which is the file both metrics read —
  and, off the adopted **row** rather than the doc, `class`, `source-urls` and
  `master.shipped` (metric 9). The adopted row's shape is no phase's Produces and is not
  claimed as one: `adopt` builds it in existing code this plan does not modify
  (`run.py:2298-2320`, read 2026-09-24, carrying `"class": doc.get("class")`,
  `"master": doc.get("master")` and `"source-urls": urls` among its keys), which is why
  metric 9 can read all three off a row without any phase declaring them. Two shapes that
  no metric reads but the `mode` row derives itself from are consumed just as really, and
  are named here because a shape read wrongly mislabels the run instead of failing it:
  Phase 1's `api-calls.jsonl` line, for its **`headed` boolean** (the key `jevenv.log_call`
  writes on every jev dispatch), and the wave's dispatch record, for
  **`payload["skip-reason"]`**. That record is not a phase's Produces and is not claimed
  as one: `waves/<nn>/dispatch/<source>.json` is written by existing code this plan does
  not modify, whose outer object is `{"source", "runtime", "argv", "started", "seconds",
  "exit", "ok", "hole", "canary-filled", "canary-degraded", "payload", "envelope"}`
  (`dispatch.py:606-618`, read 2026-09-24) with the worker's own JSON — the shape Phase 4
  declares — nested under `payload`. `run.py:1697-1698` already reads
  `rec["payload"].get("skip-reason")` the same way. So the key Phase 4 adds is read at
  **`payload["skip-reason"]`**, one level down, and a reader that looked at the top level
  of the dispatch JSON would find nothing and mislabel the run.
- Produces:
  - `compare.py --shelf <shelf> --baseline <run-id> --candidate <run-id>
    [--historical <run-id>] --out <file>` — a table and a verdict line, `COMPARE PASS` or
    `COMPARE FAIL <metric>`. The table's columns are fixed, because Phase 8's validation
    reads cells by position: `| # | metric | baseline | jev | <historical run id> |`, one
    row per metric numbered 1 to 9, and the `mode` row below takes the same five cells.
    That row's tokens are **derived from the candidate run's own records**, never passed
    in on the command line and never typed by the executor. Two of those records are
    earlier phases' shapes and are consumed here: Phase 1's `api-calls.jsonl` line, read
    for its `headed` boolean, and Phase 4's dispatch payload, read for
    `payload["skip-reason"]` — the key under `payload`, not at the top level. Both are
    listed in Consumes above for that reason; a `mode` row derived from either shape read
    wrongly mislabels the run rather than failing it.
    - `wave0` / `wave0-absent` — the candidate's final wave-01 query file against the
      baseline's: more `shared` items means the lift landed, an equal count means
      `jevterms.py` produced no terms (G16). The lift is additive and capped, so the
      length is the whole test.
    - `x-absent` — the run holds no `waves/*/dispatch/community-x.json` at all: the row
      was stubbed before the run (Phase 2's `no-display`, or another verdict) or was never
      dispatched.
    - `x-auth-expired` — that file exists and **`payload["skip-reason"]`** starts
      `auth-expired-` (G17's check fired mid-run) or `no-auth-` (there was no session file
      to start with, which is Phase 2's `no-auth` verdict arriving at run time). Both are
      the one thing this token says: the row ran **without a working session**.
      The key is read under `payload`, not at the top level: `dispatch.py` stores a
      worker's whole return value there, which is why Phase 7 reads wave 00's documents as
      `payload.docs[*]` from the same kind of file. A top-level read finds nothing and
      silently labels every skipped run `x-session`.
    - `x-session` — that file exists and `payload` carries neither skip-reason. It is
      about the session, not the yield: a row that ran under its session and returned
      nothing is still `x-session`, and how much it returned is what the nine metrics are
      for.
    - `x-headed` / `x-headless` — at least one line of the candidate's `api-calls.jsonl`
      carries `"headed": true`, or none does. The flag is passed for `community-x` and no
      other row (G20), so a single true line is that row and nothing else. Omitted
      entirely when `x-absent`, per the group rule in Acceptance.
    `--historical` is **required**, and its column is the **gated** one for the three
    metrics done_criteria names. It is the shelf run done_criteria names by id,
    `r-20260917-attack-guards` (owner, 2026-09-24, choosing between the readings below).
    The frame says 「既存exsourceのrun」 — an *existing* run — and the same-week baseline is
    one this phase makes, so gating the baseline would have gated a column the frame does
    not name. Its row set is **restricted to the classes this comparison ran**, read from
    the candidate run's own `question.json['classes']` rather than from the command line so
    that the two cannot drift. Measured 2026-09-24, that run adopted **67 rows across six
    classes** (`code-github` 38, `literature` 11, `hf` 9, `web-general` 5, `itch-io` 3,
    `chinese-juejin` 1) against this comparison's three, and it adopted **no `community-x`
    row at all**; unrestricted, its column would carry 18 rows in classes the jev side
    never visits while handing the jev side every `community-x` row for free, so 採用行数
    would be decided by the class list and not by the route. Restricted it carries
    **49**. That removes the one artefact that can be removed. The fourteen days between
    the two runs stays, and stays on purpose: it is inherent in the frame naming an
    existing run, and the only way to remove it is to stop comparing against one. The
    column is labelled with its own date **and with the restriction**, so nobody reads 49
    as 67.
  Both sides' order files come from Phase 7's `runhelp.py`, unchanged, and so does both
  sides' **base** query file: the comparison adds no ranking or query rule of its own,
  which is what makes the two runs differ only in the route they took. `write-queries`
  derives its text from `question.json`, so the two sides' **base** query files are
  byte-identical. The final wave-01 query files are **not**, and must not be: `run_side_a`'s
  third argument is `lift|nolift`, and on the `lift` side `jevterms.py` appends the wave-00
  terms G16 describes. That difference is part of what is being measured — a route that
  produced identical query files would not have exercised the jev lift at all — and it is
  bounded by the same additive rule: the jev side's `shared` starts with the base's items
  unchanged and may only grow, capped at three times the base length.
  - Nine measured metrics, each computed from the two runs' own records:
    1. **distinct claims** — survivors after merge per 1,000 characters main read:
       `len([d for d in wave-01 new.json docs if not d.get("merged-into")]) /
       (main_chars / 1000)`, where `main_chars` is metric 6's numerator — the total
       `why` + `claim` + `title` characters of the adopted docs — computed once and used
       by both metrics so they cannot disagree. A run with no adopted doc scores 0 rather
       than dividing by zero. Higher is better: it is 「同じ読む量でいくつ別の話が残ったか」
       and it is a ratio, which is why metric 8 counts the rows themselves.
    2. **duplicate rate** — `merged-from` entries / total docs. The jev run should be
       higher (it finds and folds duplicates the baseline never noticed); a baseline whose
       rate is higher means the merge is under-clustering.
    3. **body coverage** — share of adopted docs with a `material.body` that exists.
       Baseline is 0 by construction; the jev run must be at or above 0.9.
       **Measured on the wave document, not on the shelf row**: `cmd_adopt`
       (`run.py:2298-2318`) writes a fixed row dict with no `material` key, so a
       `compare.py` that read the row would score every jev document 0 and fail its own
       0.9 gate on a correct run. Each adopted row is joined back to its wave document the
       way `gate.py`'s `sources_fetchable` already does it — the row's `source-urls`
       canon-keyed, matched against each wave doc's `canon.key(url)` — and the document's
       `material.body` is what is tested for existence on disk.
    4. **date coverage** — share with a parseable `published`. Must not fall below the
       baseline's.
    5. **claim substance** — share whose `claim` is neither the canon key nor under 24
       characters **and** carries at least one concrete token under the Phase 6 regex:
       a date, a unit-number, a version, or an artefact name
       (`[A-Za-z][\w.-]*\s*v?\d+(\.\d+)*`, `gh:[\w.-]+/[\w.-]+`). The artefact
       alternative is what makes a claim whose only concrete content is a shipped name
       (出荷物名) count, which the done criteria require and a numbers-only regex misses.
    6. **main's read load** — total characters of the payload main actually reads
       (`why` + `claim` + titles), per adopted doc. Must be at or below the baseline's:
       this is 「mainの負担を下げる」 made numeric.
    7. **cost** — dollars per adopted doc. **Not from `api-calls.jsonl`**, which carries
       `ts`, `binary`, `argv`, `seconds`, `exit` and `headed` and no price at all
       (Phase 1's `log_call` shape). The candidate's figure is the sum of each wave-01
       doc's `jev.est_cost_usd` — the key Phase 4 already puts on every doc and Phase 3's
       `judge` already returns — divided by the adopted-row count. The **baseline's cell
       is the literal `n/a`**, because a grok run records no per-document price anywhere
       this plan can read, and inventing one would be worse than leaving it empty. That is
       tolerable here and only here: this is the one metric with no threshold. Reported,
       not gated:
       the owner's premise is that jev's price buys more depth (said #10), so a higher
       total with a much higher yield is a pass, and the table has to show both.
    8. **adopted rows** — the plain count of rows `adopt` wrote for the run
       (`rows_for_run`, `gate.py:117-126`). This is done_criteria's 採用行数 and nothing
       else measures it: metric 1 is a ratio and can rise while the count falls. Higher is
       better.
    9. **primary-artefact reach** — share of adopted rows that reached the artefact
       itself rather than writing about it. A row counts when **any** of these holds: its
       canon key starts `gh:`, `hf:`, `doi:` or `arxiv:`; its `class` is `literature`;
       or its `master.shipped` is non-empty. This is done_criteria's
       一次成果物への到達率, and the paper alternatives are in it because this skill's
       一次成果物 has never meant a repository only — `literature` is one of its oldest
       classes and a chased arXiv paper is the primary source for a result, exactly as a
       repo is for a tool. A `gh:`/`hf:`-only rule would score a run that reached the
       paper as a miss and could fail the very slot metric it claims to gate. Higher is
       better.
  - The verdict, and **which column each threshold reads**, because after the owner's
    2026-09-24 choice the two are no longer the same column. Metrics 5, 8 and 9 are the
    three the done criteria name in so many words — claimが具体的事実を含む率, 採用行数,
    一次成果物への到達率 — and each is gated **against the restricted historical column**:
    metric 5 above it, metric 8 above it, metric 9 above it. A PASS that did not gate all
    three would not be the done criteria's PASS, and one that gated them against a run the
    frame does not name would not be either. Metrics 1, 3, 4 and 6 are this plan's own
    additions and stay gated **against the same-week baseline**: metric 3 at or above 0.9,
    metric 4 not below baseline, metric 6 at or below baseline, metric 1 above baseline.
    They stay there because they are about the route and not about the frame's comparison —
    metric 3 is 0 by construction on the baseline and on the historical run alike, and
    metric 6 counts main's reading, which is only meaningful against a run made the same
    week under the same rules. A route that won the frame's three while losing main's read
    budget would not be the outcome slot's win either, which is why these four are gated at
    all. Metrics 2 and 7 are reported without a threshold. `COMPARE FAIL <metric>` names
    **the metric and the column it failed against**, because failing the historical column
    and failing the same-week baseline call for different next moves.

**How the runs are made comparable**: the same question, the same `--classes`, the same
`--since`, dispatched twice — once against `reference/sources.legacy.json` (Phase 2's
pre-plan copy, every row on its old bind), once against the edited `reference/sources.json`
(the jev rows), selected by Phase 7's `EXSOURCE_SOURCES`. The baseline is **not** a historical run: a run from another week saw a different
web. That is why the baseline exists at all, and it is not in tension with gating the
three frame metrics on the historical column — the two columns answer two different
questions, and the table carries both. The baseline isolates the route; the historical
column answers 「既存のrunを上回ったか」, which is the one the frame asked. Both run ids come from `run.py new`'s stdout and are held in shell variables; neither
is chosen by "the newest directory under `runs/`" (another session's run may be live
concurrently).

**The run shape both sides use** — `run.py` has no one-shot sweep command; its subcommands
are `new`, `queries`, `wave`, `rank`, `qa`, `adopt`, `status` (verified 2026-09-22 at
`run.py:2403-2456`). Three details of that CLI shape this phase's script:
- `wave` takes no `--wave`: it derives the number itself from `next_wave_to_run(rd)`
  (`run.py:1255`) and refuses with `QUERIES-MISSING` unless `waves/NN/queries.json` exists.
  `next_wave_to_run` returns 0 while no wave has a `new.json` (`run.py:1045-1052`), so the
  **first** `wave` call runs wave 00 with no precondition beyond the `queries.json` that
  `new` wrote. It is wave 01 that needs the previous wave's `next.json`, which is what
  `qa --wave 00 --continue` writes.
- `queries` refuses a wave below 1 (`run.py:1126-1127`, `QUERIES-WAVE`). Wave 00's
  `queries.json` comes from `new`; only wave 01 needs a `queries --file`, whose JSON is an
  object with `wave`, `shared`, `per-class` and `focus` and **no** `site` or `since`
  (`run.py:1135-1142`).
- `adopt` requires `--wave` and runs per wave, not per run.

Each side runs **exactly two waves**: wave 00, the undispatched wave, then wave 01, the
dispatched wave, closed with `qa --wave 01 --stop --by planner`. Wave 00 is **not the same
set of rows on the two sides**, and calling it "the shelf-only wave" would describe only
the baseline. Phase 7's row filter takes the `wave: 0` rows
(`wanted = {r["id"] for r in sources if r.get("wave") == 0} or {"shelf"}`): on the jev
table that is `shelf` **and** `web-chatgpt` — wave 00's lead generator, G15 — and on
`sources.legacy.json`, which carries no `wave` field on any row, the set comes out empty
and the `or {"shelf"}` arm runs the baseline's wave 0 exactly as it runs today. That
asymmetry is the lift being measured, not a defect: the `mode` row's `wave0` /
`wave0-absent` token is where it is recorded. Two waves, not "until it
converges", because the comparison needs equal effort on both sides, not equal
satisfaction. `runhelp.py write-queries` (Phase 7) generates wave 01's query file from
`question.json` on **both** sides, and on the jev side `jevterms.py` then appends to that
same file. So the baseline's query set is **exactly the candidate's base items, in order**
— the lift is additive by construction (G16), never substitutive — and the candidate's
extra items are part of the jev route being measured, not a different phrasing of the
question. Giving the baseline the lift too would be measuring the lift twice and the route
not at all; withholding it from the candidate would measure a configuration this plan does
not ship. The `mode` row records which of the two the candidate actually ran.
Neither side adopts wave 00 (G13): `adopt` is issued for wave 01 only, and
`gate.py`'s `wave0_unadopted` BLOCKs the run if a wave-0 row reaches the shelf anyway. The study guide `rank` writes at wave 01 is filled by
main from the ranked survivors — that filling is exactly the reading load metric 6 counts —
but its Q1-Q4 are written and **not put to the owner**: `qa --wave 01 --stop --by planner`
closes the wave without an answer, so no owner reply can differ between the two runs and
skew the result. `--stop` requires `--reason` (`run.py:2031`, `REASON-REQUIRED`), and both
sides pass the same one. Staging on both sides follows G7: `git add runs/<run-id>`, then in adopt
`index.md` plus each touched `rows/<id>.json`.

**Acceptance**: `exsource-jev.compare.md` exists beside this plan, holds the nine-row
table with both runs' measured values and the historical run's third column — gated for
metrics 5, 8 and 9 and restricted to this comparison's classes — and
`compare.py` exits 0 with `COMPARE PASS`. The table
carries one further row, `mode`, which is not a metric and is not compared. `compare.py`
writes it as `| mode | run context | n/a | <tokens> | n/a |` — the tokens are the
**candidate's**, space-separated, and the baseline and historical cells are the literal
`n/a`, because the row is a statement about the jev run and a value under another column
would read as a comparison. It records
which degradations the jev side ran under, in three groups, **exactly one token from each
group that applies**:
- `wave0` when `jevterms.py` produced terms, `wave0-absent` when it did not (G16's
  alternative).
- What became of `community-x`: `x-session` when it ran under its session,
  `x-auth-expired` when it ran without a working one (G17's check fired, or there was no
  session file), and **`x-absent` when the row never ran at all** — stubbed by Phase 2's
  `no-display` (G20's headed alternative) or by any other verdict. The third token is why
  this group is not a pair: a run with no X row is a real outcome of this plan and the
  earlier two tokens would both be lies about it.
  Phase 2's **`no-auth` verdict is not `x-absent`**, and the distinction is the whole
  reason the tokens are derived from the run rather than from `sources.json`: `no-auth`
  leaves the row `active` and `--apply` exits 0, so the row **is** dispatched, browses
  logged out, and writes `skip-reason: "no-auth-<source id>"` into its own payload. That
  is a row that ran without a session — `x-auth-expired` — not a row that never ran.
- Which context that row ran in (G20): `x-headed` against `x-headless`. This group is
  **omitted entirely when `x-absent` is present**, because a row that did not run ran in
  no context, and writing `x-headless` there would claim a headless X run that never
  happened — the exact reading the group exists to make visible. A run whose X row served
  headless would mean the evidence G20 rests on no longer describes x.com, and the table
  is where that would first show.
A run that beat the
baseline **with** wave 0 absent and X expired is a stronger result than one that needed
both, and a run that lost with both present is a different diagnosis from one that lost
without them; the row exists so the comparison can tell those apart.

**Validation**:
```bash
set -e
S=~/.claude/skills/exsource/scripts
SHELF=~/Projects/exsource-shelf
# the report is written beside this plan, by absolute path: `--out _dev/plan/...` would
# resolve against whatever directory the executor happens to be in. The path is written
# out rather than derived from `$0`, which an earlier draft used: in an interactive shell
# `$0` is the shell itself (`-zsh`), so `dirname "$0"` is `/usr/bin` or `.` and the guard
# below failed a correct run pasted into a terminal. The guard still decides it.
PLANDIR=$HOME/harness/agent-harness/_dev/plan
[ -f "$PLANDIR/exsource-jev.md" ] || {
  echo "PHASE8-FAIL: no exsource-jev.md under $PLANDIR"; exit 1; }
# done_criteria names r-20260917-attack-guards and 同じ問い, so the question is READ from
# that run rather than retyped: a paraphrase is a different question and the comparison
# stops being the one the frame asked for. --since is taken from the same file for the
# same reason.
HIST=r-20260917-attack-guards
Q=$(python3 -c "import json;print(json.load(open('$SHELF/runs/$HIST/question.json'))['question'])")
SINCE=$(python3 -c "import json;print(json.load(open('$SHELF/runs/$HIST/question.json'))['since'])")
[ -n "$Q" ] && [ -n "$SINCE" ]
python3 -m pytest -q $S/tests/test_compare.py
REF=$HOME/.claude/skills/exsource/reference
run_side_a () {   # $1 = target label, $2 = the sources table, $3 = lift|nolift
  local RID ORD QF BASEQ
  # `$1-$(date +%H%M%S)` and not `$1`: `cmd_new` builds the run id as `r-<today>-<target>`
  # (`run.py:1076`) and dies `RUN-EXISTS` with exit 2 when that directory is already there
  # (`run.py:1079`). A fixed target makes this phase runnable **once per day** — the
  # second attempt, after any failure, dies before it starts. `$$` is NOT enough and an
  # earlier draft used it: a shell's pid is constant for the life of that shell, so an
  # executor who re-runs the block in the same session reuses both ids and hits
  # RUN-EXISTS again — which is the retry this suffix exists to allow. The clock changes
  # between attempts; `$1` keeps the two sides apart from each other. The id is still
  # captured from stdout and never guessed from the newest directory under `runs/`.
  # Everything below runs in a nested subshell with its OWN `set -e`, and that is the
  # only thing standing between a failed step and a run id handed on as if it were good.
  # Measured 2026-09-24 on this machine: bash 5.3 ignores the outer `set -e` for a
  # function called inside `$(...)`, so every command here could fail and the function
  # would still return the status of its trailing `echo`, which is 0. (zsh 5.9 aborts;
  # the fence says bash, and bash is the one that masks it.) `( set -e ... )` restores it
  # for the whole body — measured in the same run — where a guard on the `gate.py` line
  # alone, which is what an earlier draft carried, left the sixteen commands before it
  # unguarded: a `run.py wave` that died would have reached `gate.py` with an empty run.
  # `export` and the temp files die with the subshell, so no `unset` is needed.
  ( set -e
    export EXSOURCE_SOURCES="$2"
    RID=$(python3 $S/run.py new --shelf $SHELF --question "$Q" --target "$1-$(date +%H%M%S)" \
      --genre agent-harness \
      --classes literature,code-github,community-x --since "$SINCE")
    ORD=$(mktemp -t exsource-order); QF=$(mktemp -t exsource-queries)
    # wave 00: the `wave: 0` rows — shelf alone on the legacy table (no `wave` field, so
    # the filter's `or {"shelf"}` arm runs), shelf + web-chatgpt on the jev table.
    # Its queries.json comes from `new`.
    python3 $S/run.py wave --shelf $SHELF --run "$RID" >/dev/null
    # every helper below is redirected: run_side_a's ONLY stdout is the run id on its last
    # line, and an unredirected helper that prints a progress line would be captured into
    # $BASE / $CAND and every path built from them.
    python3 $S/runhelp.py write-order --shelf $SHELF --run "$RID" --wave 00 --out "$ORD" >/dev/null
    python3 $S/run.py rank --shelf $SHELF --run "$RID" --wave 00 --order "$ORD" >/dev/null
    python3 $S/run.py qa --shelf $SHELF --run "$RID" --wave 00 --continue >/dev/null
    # wave 01: the dispatched wave. Both sides start from the same write-queries output;
    # only the jev side runs the G16 lift over it, and the lift can only append.
    BASEQ=$(mktemp -t exsource-baseq)
    python3 $S/runhelp.py write-queries --shelf $SHELF --run "$RID" --wave 01 --out "$BASEQ" >/dev/null
    if [ "$3" = lift ]; then
      python3 $S/jevterms.py --wave0 "$SHELF/runs/$RID/waves/00" --question "$Q" \
        --base "$BASEQ" --out "$QF" >/dev/null
    else
      cp "$BASEQ" "$QF"
    fi
    python3 $S/run.py queries --shelf $SHELF --run "$RID" --wave 01 --file "$QF" >/dev/null
    python3 $S/run.py wave --shelf $SHELF --run "$RID" >/dev/null
    python3 $S/runhelp.py write-order --shelf $SHELF --run "$RID" --wave 01 --out "$ORD" >/dev/null
    python3 $S/run.py rank --shelf $SHELF --run "$RID" --wave 01 --order "$ORD" >/dev/null
    echo "$RID" )
}
BASE=$(run_side_a compare-base "$REF/sources.legacy.json" nolift)
CAND=$(run_side_a compare-jev  "$REF/sources.json"        lift)
# The two run ids and the two study-guide paths, written where the second block reads
# them back. A handoff file and not a shell variable, because the fill below happens
# between two shells; and an explicit file and not a directory listing, because this
# phase never selects a run by "the newest dir under runs/".
HANDOFF=~/.local/state/exsource/compare-ids.json
mkdir -p "$(dirname "$HANDOFF")"
python3 - "$SHELF" "$BASE" "$CAND" "$HANDOFF" <<'IDS'
import json, pathlib, sys
shelf, base, cand, out = sys.argv[1:5]
sys.path.insert(0, str(pathlib.Path.home() / '.claude/skills/exsource/scripts'))
import shelf as shelf_mod
def study(rid):
    q = json.loads((pathlib.Path(shelf) / 'runs' / rid / 'question.json').read_text())
    lang = shelf_mod.detect_lang(q.get('question', ''))
    return str(pathlib.Path(shelf) / 'runs' / rid / 'waves' / '01' / f'study.{lang}.md')
pathlib.Path(out).write_text(json.dumps(
    {'base': base, 'cand': cand,
     'study': {'base': study(base), 'cand': study(cand)}}, indent=1), encoding='utf-8')
print('PHASE8-A-DONE fill these two files, then run the second block:')
print(' ', study(base))
print(' ', study(cand))
IDS
```

**Then main fills the two study guides the block just named**, one per run, and only
then runs the second block. This is a step of the Validation and not a line inside one:
an earlier draft kept both halves in a single fenced block with a comment saying the
script pauses, and a comment pauses nothing — an executor pasting that block ran
`run_side_b` immediately and got `STUDY-FILL-NEEDED` before anyone could write a guide.
The two halves are two blocks so that the stop is where the executor's hands already are.
Both sides are filled the same way: the baseline's guide is written from **its** ranked
survivors, and a baseline left unfilled fails Phase 8 on a missing guide rather than on a
metric. The procedure for the fill itself is the comment above `run_side_b` below.

```bash
set -e
S=~/.claude/skills/exsource/scripts
SHELF=~/Projects/exsource-shelf
PLANDIR=$HOME/harness/agent-harness/_dev/plan
[ -f "$PLANDIR/exsource-jev.md" ] || {
  echo "PHASE8-FAIL: no exsource-jev.md under $PLANDIR"; exit 1; }
HIST=r-20260917-attack-guards
REF=$HOME/.claude/skills/exsource/reference
HANDOFF=~/.local/state/exsource/compare-ids.json
# the ids come back by name from the file the first block wrote, never from a listing
BASE=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['base'])" "$HANDOFF")
CAND=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['cand'])" "$HANDOFF")
[ -n "$BASE" ] && [ -n "$CAND" ]
# `run_side_a` ends at `rank`, and `run_side_b` below starts at `qa`, because between them
# is main's fill of `waves/01/study.<lang>.md` and **there is no command that does it** —
# writing the commentary is the reading-load Phase 8's metric 6 measures, which is why it
# happens inside the measured run rather than after it. An earlier draft carried one
# function with a comment at this point saying the script pauses here. A comment pauses
# nothing, and the body ran inside `$( )` besides, so there was no moment at which main
# could have written into a run whose id the shell had not yet printed. The fill is a step
# of this Validation, standing between the block above and this one, and `run_side_b`
# refuses to start until it is done.
#
# The procedure is not invented at this point: it is SKILL.md step 3 as Phase 7 rewrites
# it — `rank` has already filled every `claim:` line from the doc's own claim, and main
# writes the commentary and the study guide's placeholders **from the ranked survivors
# only, never opening a material path**. Two checks decide it rather than a reader:
# `gate.py`'s Leakage check scans `study.*.md` in full, and `main_unread`'s three clauses
# BLOCK when what main wrote could not have been written without opening a body. Neither
# check is a transcript of main's reads — none exists in this skill — and the plan does not
# claim one. The questions are written, never asked (`--by planner` closes the wave
# without an owner answer).
run_side_b () {   # $1 = run id, $2 = the sources table
  local RD QLANG STUDY
  ( set -e
    export EXSOURCE_SOURCES="$2"
    RD="$SHELF/runs/$1"
    # the same lang `gate.py` will use, derived the same way (`gate.py:666-671`
    # `_run_lang` → `shelf.detect_lang(question.json["question"])`, read 2026-09-24), so
    # the file this guard tests is the file `study_present` looks for. A guard that
    # guessed `ja` would pass an English run whose guide was never written. It is computed
    # **inside** the subshell: outside it, a `question.json` this command cannot read
    # would leave `QLANG` empty and the guard would report the wrong filename as unfilled
    # instead of failing where the fault is.
    QLANG=$(python3 -c "
import json, sys
sys.path.insert(0, '$S')
import shelf as shelf_mod
print(shelf_mod.detect_lang(json.load(open('$RD/question.json')).get('question', '')))")
    STUDY="$RD/waves/01/study.$QLANG.md"
    # `if`, not `[ ... ] || { ...; }` and not `grep ... && { ...; }`: a failing `&&` list
    # is itself a non-zero command and would exit the subshell at the wrong line with the
    # wrong status. An `if` condition is exempt from `set -e` (measured 2026-09-24).
    if [ ! -s "$STUDY" ]; then echo "STUDY-FILL-NEEDED $STUDY" >&2; exit 3; fi
    if grep -q '{{' "$STUDY"; then echo "STUDY-UNFILLED $STUDY" >&2; exit 3; fi
    python3 $S/run.py qa --shelf $SHELF --run "$1" --wave 01 --stop --by planner \
      --reason "comparison run: two waves by design, questions not put to the owner" >/dev/null
    # wave 00 is never adopted, on either side (G13); wave0_unadopted enforces it below
    python3 $S/run.py adopt --shelf $SHELF --run "$1" --wave 01 >/dev/null
    python3 $S/gate.py all --shelf $SHELF --run "$1" | grep -q '^GATE PASS' )
}
# The subshell inside each half is what makes the two assignments below fail on a bad run
# rather than hand on an id; see the comment at the top of `run_side_a` for the
# measurement.
run_side_b "$BASE" "$REF/sources.legacy.json"
run_side_b "$CAND" "$REF/sources.json"
# done_criteria (1), asserted on the REAL run and not only on Phase 6's fixture: some
# cluster in the candidate run folded two documents that share neither a link nor a
# source row.
#
# It reads new.json, NOT merge.json. `key` is assigned inside cmd_wave's keying loop
# (`run.py:1607`; 1608 is the `if not key` guard), which runs after the 1556 merge
# call, so merge.json's docs have no
# `key` at all and an index over it would be {None: ...} and always empty. new.json's
# docs carry `key` AND, through Phase 7's widened whitelist, `merged-from` /
# `merged-into` / `source` / `terminal-url` / `origin-key` -- every field this test
# needs, in one place, after keying.
#
# A folded doc is NOT in new.json's list under its own entry once `merged-into` drops it
# from the order file, but it is still keyed and still written; the lookup below is over
# whatever new.json holds, and a merged-from key with no doc behind it is skipped rather
# than counted, so this can only under-report, never pass falsely.
MP=$(mktemp -t exsource-mergeproof)
# `if`, not `cmd; MPRC=$?`: this fence runs under `set -e` (line 1 of the block), and a
# bare command that exits non-zero aborts the shell *before* the next line assigns
# `MPRC`, so the PHASE8-FAIL handler below — the one that names $MP and tells the
# executor where to look — would never run on the one case it exists for. A command in
# an `if` condition is exempt from `set -e`; measured 2026-09-24, bash exits 7 without
# the `if` and prints `reached MPRC=7` with it.
if (
python3 - "$SHELF/runs/$CAND" <<'MERGEPROOF'
import json, os, pathlib, sys
sys.path.insert(0, os.path.expanduser('~/.claude/skills/exsource/scripts'))
import canon
docs = []
for nj in sorted((pathlib.Path(sys.argv[1]) / 'waves').glob('*/new.json')):
    docs += (json.loads(nj.read_text()).get('docs') or [])
by_key = {d['key']: d for d in docs if d.get('key')}
def linked(a, b):
    ka, kb = a.get('key'), b.get('key')
    ta = canon.key(a['terminal-url']) if a.get('terminal-url') else None
    tb = canon.key(b['terminal-url']) if b.get('terminal-url') else None
    return ta == kb or tb == ka or a.get('origin-key') == kb or b.get('origin-key') == ka
hit = None
for surv in docs:
    for mk in (surv.get('merged-from') or []):
        folded = by_key.get(mk)
        if folded and not linked(surv, folded) \
           and surv.get('source') != folded.get('source'):
            hit = (surv.get('key'), mk); break
    if hit: break
print('MERGE-UNLINKED-OK %s <- %s' % hit if hit else
      'MERGE-UNLINKED-NONE this run folded no pair with no link and no shared source')
MERGEPROOF
) > "$MP" 2>&1; then MPRC=0; else MPRC=$?; fi
cat "$MP"
# a crash is not a retrieval hole. The block prints OK or NONE and exits 0, so any other
# exit is a defect in the block or its inputs, and reporting it as "this run folded no
# qualifying pair" would send the owner to widen a question that was never the problem.
[ "$MPRC" -eq 0 ] || { echo "PHASE8-FAIL: MERGEPROOF exited $MPRC; see $MP" >&2; exit 1; }
# MERGE-UNLINKED-NONE is not a script failure and not a pass. done_criteria (1) is about
# what this run's log shows, so a run whose clusters were all linked or all same-source
# has not met it -- and no amount of re-running the script changes that. It is a hole:
# report it with the table and let the owner choose between a broader question and
# accepting the run without criterion (1). Escalation below names it.
# the report is written FIRST, because the Escalation below says to report the MERGEPROOF
# line *with the table* -- escalating before compare.py ran would leave the owner the one
# line and no table. COMPARE PASS is still required, and still before PHASE8-PASS.
# the status is captured, not piped: `cmd | tee | grep -q` reports grep's status, so a
# compare.py that printed COMPARE PASS and then exited non-zero would pass this line.
# `set -o pipefail` is deliberately NOT the fix — every other check in this block ends in
# `grep -q`, which exits on its first match and can SIGPIPE the writer, so pipefail would
# turn working checks into intermittent failures.
CMP=$(mktemp -t exsource-compare)
# `if`, not `cmd; CRC=$?`: this block runs under `set -e` (line 1), and a non-zero
# `compare.py` would exit the script at the command itself, before `CRC` was ever assigned
# and before the captured output was shown — taking the owner escalation below with it.
# An `if` condition is exempt from `set -e`; measured 2026-09-24, `false; RC=$?` under
# `set -e` never reaches the assignment.
if python3 $S/compare.py --shelf $SHELF --baseline "$BASE" --candidate "$CAND" \
     --historical "$HIST" \
     --out "$PLANDIR/exsource-jev.compare.md" >"$CMP" 2>&1
then CRC=0; else CRC=$?; fi
cat "$CMP" >&2
[ "$CRC" = 0 ] && grep -q '^COMPARE PASS' "$CMP"
grep -q '^MERGE-UNLINKED-OK' "$MP" || {
  echo "PHASE8-ESCALATE: done_criteria (1) not demonstrated by this run." >&2
  echo "  $(cat "$MP")" >&2
  echo "  The table is written: $PLANDIR/exsource-jev.compare.md" >&2
  echo "  The merge machinery is proven by Phase 6's fixture; what is missing is a" >&2
  echo "  qualifying pair in THIS retrieval. Owner's choice: widen the question and" >&2
  echo "  re-run, or accept the comparison without criterion (1)." >&2
  exit 4; }
# the report file itself is the deliverable, not the stdout line: it must exist and carry
# one row per metric. An always-passing compare.py that printed COMPARE PASS and wrote
# nothing would otherwise reach PHASE8-PASS.
test -s "$PLANDIR/exsource-jev.compare.md"
python3 -c "
import re, sys
t = open('$PLANDIR/exsource-jev.compare.md').read()
rows = [l for l in t.splitlines() if re.match(r'^\s*\|\s*[1-9]\s*\|', l)]
# one row for EACH metric 1..9, not nine rows: a report that numbered two rows 3 and
# skipped 7 has nine rows and is missing a metric.
nums = sorted(int(re.match(r'^\s*\|\s*([1-9])\s*\|', l).group(1)) for l in rows)
numbered = nums == list(range(1, 10))
# every metric row must actually carry five cells with a non-empty historical cell: a
# five-column contract that some rows do not follow is not the contract.
cells = lambda l: [c.strip() for c in l.strip().strip('|').split('|')]
# all three measured cells, not just the historical one: a row with a blank baseline or
# candidate cell carries no comparison at all, which is the whole point of the table.
shaped = all(len(cells(l)) == 5 and all(cells(l)[i] != '' for i in (2, 3, 4))
             for l in rows)
# Acceptance names three things about this file, so all three are tested: nine metric
# rows, the gated historical column, and the mode row. A report with nine rows and
# neither of the other two would otherwise print REPORT-OK.
# not `'$HIST' in t`: the run id appears in the prose above the table too, so that test
# passed on a report with no historical column at all. The header's fifth cell must name
# the run, and `shaped` above requires every metric row to fill that column.
hdr = next((l for l in t.splitlines() if re.match(r'^\s*\|\s*#\s*\|', l)), '')
hist = len(cells(hdr)) == 5 and '$HIST' in cells(hdr)[4] if hdr else False
# the mode row is tested for content, not existence: Acceptance reads it as the signal
# for which context the X row ran in (G20), and a row carrying the word mode and nothing
# else carries no signal at all. Exactly one token from each pair, matched as whole
# tokens so wave0 cannot be found inside wave0-absent. No backticks anywhere in this
# block: it is a shell double-quoted string, and a backtick would be run as a command.
mrow = next((l for l in t.splitlines() if re.match(r'^\s*\|\s*mode\s*\|', l)), '')
mcell = [c.strip() for c in mrow.strip().strip('|').split('|')] if mrow else []
# tokens are read from the candidate cell alone, not the whole line: a number left in
# the baseline or historical cell would otherwise be invisible here, and those two cells
# are required to be the literal n/a by the same contract that fixes the columns.
mtok = set(re.findall(r'[A-Za-z0-9-]+', mcell[3])) if len(mcell) == 5 else set()
one = lambda *ns: sum(n in mtok for n in ns) == 1
ctx = ('x-headed', 'x-headless')
mode = (len(mcell) == 5 and mcell[2] == 'n/a' and mcell[4] == 'n/a'
        and one('wave0', 'wave0-absent')
        and one('x-session', 'x-auth-expired', 'x-absent')
        and (not any(n in mtok for n in ctx) if 'x-absent' in mtok else one(*ctx)))
print('REPORT-OK' if numbered and shaped and hist and mode
      else 'REPORT-FAIL rows=%s numbered=%s shaped=%s hist=%s mode=%s'
           % (nums, numbered, shaped, hist, mode))
" | tee /dev/stderr | grep -qx REPORT-OK
# REPORT-OK proves the row is well formed, not that it was derived. A compare.py that
# printed a fixed `wave0 x-session x-headed` would pass it. So the X tokens are
# re-derived here from the run's own artefacts and required to match: they are the group
# two Global Constraints are read through (G17's session, G20's context), and a wrong one
# misreports the run rather than failing it. The wave0 token is re-derived here too, and
# not left to REPORT-OK: that check asks only that exactly one of the pair is present, so
# a compare.py that always wrote wave0 passes it. Nothing else catches that -- none of the
# nine metric rows carries a query-file count, and the two runs' wave-01 query files are
# never put side by side anywhere in the report. The inputs are those two files.
python3 - "$SHELF/runs/$CAND" "$SHELF/runs/$BASE" \
  "$PLANDIR/exsource-jev.compare.md" <<'MODEPROOF' | tee /dev/stderr | grep -qx MODE-DERIVED-OK
import json, pathlib, re, sys
cand, base, rep = (pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]),
                   pathlib.Path(sys.argv[3]))
row = next((l for l in rep.read_text().splitlines()
            if re.match(r'^\s*\|\s*mode\s*\|', l)), '')
cells = [c.strip() for c in row.strip().strip('|').split('|')]
got = set(re.findall(r'[A-Za-z0-9-]+', cells[3] if len(cells) == 5 else ''))
VOCAB = {'wave0', 'wave0-absent', 'x-absent', 'x-auth-expired', 'x-session',
         'x-headed', 'x-headless'}
extra = sorted(got - VOCAB)
if extra:
    # NOT `got &= VOCAB`, which an earlier draft wrote: masking deletes an unknown token
    # instead of failing on it, so a mode cell reading `wave0 x-session x-headed
    # anything-at-all` would pass both this check and REPORT-OK's `one(...)` tests, which
    # only count the tokens they know. The cell is compare.py's one free-text field and
    # the only place a wrong word survives into the report.
    print('MODE-DERIVED-FAIL unknown mode token(s): %s' % ','.join(extra))
    raise SystemExit(0)
nshared = lambda rd: len(json.loads(
    (rd / 'waves' / '01' / 'queries.json').read_text()).get('shared') or [])
nb, nc = nshared(base), nshared(cand)
if nc < nb:
    # G16's lift is additive: the candidate's shared list starts with the base's items
    # unchanged and may only grow. Fewer items is neither wave0 nor wave0-absent -- it is
    # a lift that replaced instead of appending, and calling it wave0-absent would file
    # that away as a quiet no-op.
    print('MODE-DERIVED-FAIL lift not additive: base shared=%d cand shared=%d' % (nb, nc))
    raise SystemExit(0)
want = {'wave0' if nc > nb else 'wave0-absent'}
xs = sorted(cand.glob('waves/*/dispatch/community-x.json'))
if not xs:
    want.add('x-absent')
else:
    sr = str((json.loads(xs[0].read_text()).get('payload') or {}).get('skip-reason') or '')
    want.add('x-auth-expired' if sr.startswith(('auth-expired-', 'no-auth-'))
             else 'x-session')
    acl = cand / 'api-calls.jsonl'
    lines = acl.read_text().splitlines() if acl.exists() else []
    want.add('x-headed' if any(json.loads(l).get('headed')
                               for l in lines if l.strip()) else 'x-headless')
print('MODE-DERIVED-OK' if got == want
      else 'MODE-DERIVED-FAIL want=%s got=%s' % (sorted(want), sorted(got)))
MODEPROOF
echo PHASE8-PASS
```
Expected: the last line of output is `PHASE8-PASS`. Both run ids are captured from
`run.py new`'s stdout in the same shell, so no step selects a run by directory listing.

**Escalation**: two, and both are the owner's because both are about the done criteria
rather than about the code.
- A `COMPARE FAIL` is **not** an executor decision. The done criteria say the jev route
  must be demonstrably better; a failing metric means either the route is not better or
  the metric is wrong, and choosing between those is the owner's. Report the table, name
  the failing metric, and wait. Do not adjust a threshold to make the run pass.
- `PHASE8-ESCALATE` (exit 4) — the validation reached `MERGE-UNLINKED-NONE`: the run's
  clusters were all linked or all same-source, so done_criteria (1) is not demonstrated by
  this run's log. Nothing is broken — Phase 6's fixture proves the machinery and every
  other gate passed — and re-running the same question cannot change it. Report the
  `MERGEPROOF` line with the table and wait; the owner chooses between widening the
  question and re-running, and accepting the comparison without criterion (1). Do not
  weaken the test's link or source conditions to make it fire.

**When it does not work**:
- The baseline run's grok rows return nothing (rate limit, a dead route) → re-run the
  baseline once; if it is still empty, the comparison has no baseline and that is a hole,
  not a pass by default. Visible condition: the baseline's adopted count is zero.
- Metric 6 rises because the jev run simply found more documents → report it per document
  as specified (the metric is per adopted doc, not per run), and if it still rises, the
  `why` composer is over budget: Phase 3 caps `why` at 200 characters, so a rise means the
  cap is not being applied. Visible condition: any adopted `why` over 200 characters.
- The two runs disagree on which documents exist because the web moved between them → run
  them within the same hour and record both start times in the report. Visible condition:
  the two runs' `started` timestamps differ by more than an hour.
- `community-x` turns out to be behind a login wall (the Phase 2 escalation fired) → the
  comparison runs on the remaining classes and the report states, in its own first line,
  that the outcome slot's named instance was not covered. That is a frame-level gap and it
  goes back to the owner with the table, never silently.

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

- **outcome**: exsourceの検索役をソースごとの並列jevワーカーにし、webサイトとsnsの閲覧・ボタン操作・関係があるかの判断をjevが担い、まとめる役はmainのみにする(例: community-x の1ソース分をjevワーカー1本が閲覧・判断し、mainがその結果だけを受け取ってまとめる)
- **constraint**: jevは使い捨てなので、関係ありと判定した件の本文・画像・動画(動画はurlとサムネ)を閲覧中に取得して残す。残した材料を読むのは統合判定のjevだけで、mainは読まない。置き場は棚repoの外の作業用ディレクトリ(例: community-x の1件について本文と画像をそこに残し、new.jsonのその件はそこへのパスだけを持つ)。jevのapi以外のapiは使わない: 鍵や契約の公式エンドポイント(github・x・検索api)、gh CLI、github MCP、fetch MCP、ページやメディアurlへの直GET・curlは全て不可。可なのはplaywrightMCP(jev-browser)経由のブラウザ操作と、repoのgit cloneだけ。
- **out_of_scope**: mainが本文・画像・動画を読むこと。動画を再生して内容を判断させること。ログインや投稿など状態を変えるボタン操作。codexとgrokを検索役に戻すこと(grillのregenエンジンとしてのcodex既定・grok可は別の面で、この仕事の外)。
- **done_criteria**: 1回のrunを最後まで回し、ログで次の4つが確認できること: (1)互いにリンクも出典も無い2件が1件に統合されている (2)mainが本文を一度も読んでいない (3)jevのapi以外のapi呼び出しが0 (4)同じ問いで回した既存exsourceのrunと並べて、採用行数・一次成果物への到達率・claimが具体的事実(数値・日付・出荷物名)を含む率の3つが上回っている(例: 棚の既存run r-20260917-attack-guards と同じ問いをjev構成で回し、両者の採用行を並べて3指標を比べる)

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
  chosen === `select_${e.id}` `` — and no `submit` anywhere in the package. With `--no-typing` (G4) removing `type`, what remains is click,
  select, scroll, back and done, and no keystroke path to a form.
  README line 187 — "Password and file inputs are never offered. … are out of scope **for
  v0.1**" — is scoped to v0.1 and this plan does not rest on it. What the installed build
  does was measured instead, 2026-09-24: v0.4.1 ships `dist/password.js`, a 335-line
  credential fill facility that reads a secret from stdin, from a one-shot mode-0600 file
  in a mode-0700 handoff directory, or from a `JEV_PASSWORD_*` environment variable, binds
  it to one exact origin and redacts it from model-facing output. It is **not wired into
  the shipped CLI**: `grep -rn "password" dist/*.js` outside `password.js` itself returns
  nothing — no module imports it — and `dist/cli.js`'s argument loop has cases for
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
- G17. A worker may **arrive** authenticated; it may never **authenticate**. The frame's
  `out_of_scope` bars 「ログインや投稿など状態を変えるボタン操作」 and this constraint keeps
  it intact rather than amending it: no worker operates a login control, fills a
  credential, or receives one. Concretely, this plan never passes `--password-file`, never
  sets a `JEV_PASSWORD_*` name (G14 strips the whole prefix), and the owner's credentials
  never enter any process this plan starts.
  Where a source needs a session, it is supplied as a Playwright **storage state file**
  the owner produced by hand, once, outside any run:
  `npx playwright open --save-storage=<file> <login url>`. The file lives at
  `~/.local/state/exsource/auth/<source>.json`, mode 0600, outside the shelf repo (G5's
  root, same reasoning), is never copied into material, never written into a record, and
  never printed. A record referring to it stores the `~/...` form, per the shelf's
  leak-check hook.
  The precedent is in this session: the ChatGPT route on port 9335 is used exactly this
  way — an already-signed-in session is *used*, and nothing logs in.
  **Expiry is expected and is not a failure.** A session dies on its own schedule. When a
  worker's `final_url` matches `/i/flow/login|/i/jf/onboarding|mode=login|/login/?reason=`
  or its page content is the login chooser, the row records
  `skip-reason: auth-expired-<source>` and the run **continues**; it does not block and it
  does not escalate. The owner refreshes the state file when convenient.
- G18. jev-browser 0.4.1 cannot reuse a session, measured 2026-09-23 at
  `dist/navigate.js:260-263`: `chromium.launch({headless})` then `browser.newContext({
  viewport, ...recordVideo })` — no `storageState`, no `userDataDir`, no persistent
  context, and `NavigateOptions` (`dist/navigate.d.ts`) has no passthrough. A grep of
  `dist` for `storageState|userDataDir|launchPersistentContext|connectOverCDP` returns
  nothing. Every run is a fresh anonymous browser.
  G17 therefore needs a two-line change, and it is made in a **tracked clone**, not in
  `node_modules`: the package is MIT (`package.json`), the repo is
  `github.com/jkudish/jev-browser`, and the frame permits `git clone` of repos. Phase 1
  clones it at tag `v0.4.1` to `~/.local/src/jev-browser`, commits one patch on a local
  branch — `cli.js` gains `case "--storage-state": args.storageState = argv[++i]` (the
  CLI already spreads `...navigateArgs` into `navigate` at `dist/cli.js:72`, so nothing
  else is needed) and `navigate.js` threads `options.storageState` into `newContext` —
  builds, and installs that copy. The diff is reviewable and survives reinstall; an
  in-place edit of the global install is not acceptable and was refused by this machine's
  own guard when attempted.
  **When it does not work**: if the clone will not build, the alternative is to drive the
  library (`navigate()`) from the plan's own driver with a patched copy of `navigate.js`
  vendored into `~/.claude/skills/exsource/vendor/`, carrying the same two-line diff and
  the same version assertion. If neither is acceptable to the owner, `community-x` becomes
  a `stub` with `skip-reason: needs-session-support` and the run loses X entirely — the
  cost of that is what Phase 8's comparison measures.
- G19. The two SNS rows are separated, because measurement showed they fail differently.
  Both lost their recorded date operator to G1 independently of any access question:
  `community-x`'s is `x_semantic_search(..., from_date={since}, to_date={today})` — the
  grok x_* tools, an X API — and `community-reddit`'s is `&after={since}` on
  `arctic-shift.photon-reddit.com`, a third-party API. Neither survives
  「jevのapi以外のapiは使わない」. The date window has to be rebuilt from each site's own
  web controls, and only one of them has usable ones.
  - **`community-x` stays `active`**, bind `jev`, under G17's session. Its window comes
    from X's own search operators carried in the URL, so no typing is needed and G4 holds:
    `https://x.com/search?q=<terms>+since:{since}+until:{today}&f=live`.
    **Unverified, and verified first**: that `since:`/`until:` still filter inside an
    authenticated session, and that a storage state replayed into a fresh context is
    accepted rather than challenged as a new device. Both are measured before any other X
    work — and the second is measured **headed**, because that is the configuration this
    row runs in (G20). If either fails, X's value is gone and the row falls to the G18
    `stub` alternative; the headed rung sits between the measurement and that stub, not
    after it. Logged out it is measured dead: `x.com/search` redirects to
    `/i/jf/onboarding/web?...&mode=login` and returns the login chooser, 611 chars, no
    posts (2026-09-23).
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
  site's media file. Video is kept as url plus the final-page screenshot.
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

---

- G20. **`community-x` runs headed.** The public evidence on replaying a captured
  Playwright session into a *default headless* Chromium is negative, and the owner has
  accepted the cost of a visible window rather than lose the row
  (owner, 2026-09-24: 「まあxくらいは妥協か.このpc画面で支障出ても仕方ないか.」).
  The evidence: `microsoft/playwright-python#2405`, opened 2024-04-15 and closed — a
  `twitter.com` `auth.json` captured by `npx playwright codegen --save-storage` works with
  `headless=False` and fails with `headless=True`, in the reporter's words "the cookie can
  only use in" a headed context. That is **one user report about twitter.com in 2024**,
  which is why Phase 2 still measures it here rather than treating it as settled; it is
  enough to choose the configuration the report says works, not enough to skip the
  measurement.
  It costs no patch. `dist/navigate.js:260` reads
  `chromium.launch({ headless: process.env.JEV_BROWSER_HEADED !== "1" })` (measured
  2026-09-24), so headed mode is one environment variable on one row's workers.
  Three things this does **not** change, because a visible window is the only difference:
  G4 still passes `--no-typing`, G14's action surface is still click / select / scroll /
  back / done with no `submit` anywhere in the package, and `out_of_scope`'s
  「ログインや投稿など状態を変えるボタン操作」 is untouched — a headed browser is watched,
  not operated. Nothing about headed mode gives a worker a login control it did not have.
  The variable is **never inherited**: `JEV_BROWSER_HEADED` is in `STRIP_KEYS`, so a value
  left in the owner's shell cannot turn every worker headed by accident, and
  `worker_env(headed=True)` sets it after the strip, for the rows that ask for it and no
  others.

### Phase 1: the jev runtime and its fence

**Targets**:
- create `~/.claude/skills/exsource/scripts/jevenv.py`
- create `~/.claude/skills/exsource/scripts/tests/test_jevenv.py`
- modify `~/.claude/skills/exsource/SKILL.md` (Invariants: the jev bind's env rules)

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
  - `jevenv.worker_env(headed: bool = False) -> dict[str, str]` — `os.environ` copied,
    every name in `STRIP_KEYS` removed, every pair in `PIN_ENV` set, and then, **only when
    `headed` is true**, `JEV_BROWSER_HEADED` set to `"1"`. The default is false and the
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
    both on `PATH` **and** a jev key resolves (one of `KEY_NAMES` in the env, or
    `jev config` naming a keychain or file source); otherwise one line per blocking
    reason. Its first run also prints which name and which source the key came from, so
    the name question is answered by measurement at execution time and never assumed.
- Install, once, pinned. `jevctl` comes from npm; `jev-browser` **does not**, because G18
  needs a flag stock 0.4.1 has not got. Both steps belong to this phase:
  ```bash
  npm i -g jevctl@0.2.3
  git clone --depth 1 --branch v0.4.1 https://github.com/jkudish/jev-browser \
    ~/.local/src/jev-browser        # MIT, and `git clone` is the one fetch G1 permits
  cd ~/.local/src/jev-browser && git switch -c storage-state
  # THREE edits, then one commit, then build and link:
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
  #   src/navigate.ts— `NavigateOptions` gains `storageState?: string`, and the
  #                    `browser.newContext({...})` call at `dist/navigate.js:260-263`
  #                    gains `...(options.storageState ? {storageState: options.storageState} : {})`
  npm ci && npm run build && npm i -g .
  ```
  `npm i -g .` from the clone is what puts `jev-browser` on `PATH`; no `npm i -g
  @jkudish/jev-browser` is ever run, so `PATH` cannot end up on the unpatched copy.

**Acceptance**: `jevenv.preflight()` returns `[]` on this machine, and `worker_env()`
contains `JEV_PROVIDER=typesafe` and none of `STRIP_KEYS` even when those keys are set in
the calling shell — including `JEV_BROWSER_HEADED`, which must be absent from the default
environment and present as `"1"` in `worker_env(headed=True)` (G20).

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
vals = {n: e.get(n) for n in jevenv.KEY_NAMES}
keyed = all(vals[n] for n in jevenv.KEY_NAMES) and len(set(vals.values())) == 1
# G18: PATH must be the patched clone, not a stock 0.4.1
flag = jevenv.jev_browser_accepts_storage_state()
# G20: headed is off by default even though JEV_BROWSER_HEADED=1 is set in this very
# shell (that is what STRIP_KEYS is for), and on when, and only when, the call asks.
# Both arms, because a worker_env that ignored the argument would pass a default-only test.
headed_off = 'JEV_BROWSER_HEADED' not in e
headed_on = jevenv.worker_env(headed=True).get('JEV_BROWSER_HEADED') == '1'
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
     and headed_off and headed_on and logged
print('FENCE-OK' if ok else 'FENCE-FAIL leaked=' + ','.join(bad)
      + ' keynames=' + ('ok' if keyed else 'MISSING')
      + ' storage_state=' + ('ok' if flag else 'ABSENT')
      + ' headed=' + ('ok' if headed_off and headed_on else
                      'off:%s on:%s' % (headed_off, headed_on))
      + ' logged=' + ('ok' if logged else 'FLAG-NOT-IN-LOG')
      + ' preflight=' + '; '.join(pre))
" | grep -qx FENCE-OK && echo PHASE1-PASS
```
Expected: the last line of output is `PHASE1-PASS`. Any other outcome, including a
`FENCE-FAIL` line, fails the phase.

**Escalation**: the jev key is the owner's to create
(console.typesafe.ai/settings/keys) and store (`jev auth`, keychain or a 0600 file).
That is the one call to a human in this phase: the executor never writes a key into a
file, a record or the chat. Nothing else here escalates.

**When it does not work**:
- `npm i -g` exits non-zero with `EACCES` → install into the skill instead
  (`npm i --prefix ~/.claude/skills/exsource/vendor jevctl@0.2.3 @jkudish/jev-browser@0.4.1`)
  and have `jevenv.worker_env()` prepend
  `~/.claude/skills/exsource/vendor/node_modules/.bin` to `PATH`.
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
- `jev config` reports no key source and the owner is not present → `preflight()` returns
  its reason, every jev dispatch writes `hole: no TYPESAFE key` and the run stops. A hole
  stays a hole; do not fall back to a **hosted** provider (G3).
- The owner does not want a hosted key at all, or the account's rate ceiling (1200 rpm,
  G11) is reached, or `jev` returns HTTP 429 → run jev **locally**, which is not an api
  under G1. The shelf holds the artefact: `hf:openjev/openjev` (shelf row
  `r-20260922-exsource-jev-hf-001`, grade A, lastModified 2026-09-21) ships bf16 weights
  plus `helper/shim.py` and `serve/SERVE.md` implementing a TypeSafe-shaped
  `POST /v1/systemone` (choice / noul / score), consuming `state.elements`, compacting and
  deduplicating identical DOM rows, and running questions with `SHIM_POOL=16`. Its card
  measures **84.0% on 10k text questions against hosted jev's 85.4%**, web next-action
  **87.4%** on unseen sites, and MiniWoB 39 tying hosted jev; FP8 and MLX builds are
  published beside it. The switch is the endpoint, not the provider enum: `JEV_PROVIDER`
  stays `typesafe` and `TYPESAFE_BASE_URL` is pointed at the local shim, the endpoint
  variable `jev config` reports as the active base URL in Phase 1's preflight output. No
  documentation file is cited for it here: the executor reads the name off `jev config`,
  which is the one source that cannot be stale. Started per that repo's
  `serve/SERVE.md`. Nothing else in this plan changes, because every call here is a typed
  jev call. Two smaller local options sit beside it for the screen question alone:
  `hf:SargeDev/jev-gate-student-b` (row `-hf-004`; a Qwen2.5-0.5B LoRA distilled from
  hosted jev-1.13, reading yes/no relevance) and `hf:apus-ailab/APUS-OpenJev-v1`
  (row `-hf-005`; 4B/9B decision models for browser agents with a published Python
  contract).

---

### Phase 2: the jev rows and the query-url measurement

This phase comes before the worker because the worker reads these fields.

**Targets**:
- modify `~/.claude/skills/exsource/reference/sources.json`
- create `~/.claude/skills/exsource/reference/sources.legacy.json`
- create `~/.claude/skills/exsource/scripts/measure.py`
- create `~/.claude/skills/exsource/scripts/tests/test_measure.py`
- modify `~/.claude/skills/exsource/scripts/tests/test_sources.py`

**Interfaces**:
- Consumes: `jevenv.worker_env`, `jevenv.log_call`, `jevenv.preflight` (Phase 1).
- Produces `reference/sources.legacy.json` — a byte-for-byte copy of `sources.json` taken
  **before** this phase's first edit (`cp reference/sources.json
  reference/sources.legacy.json`, once, as the phase's first action). Phase 8's baseline
  run is dispatched against it; without it the comparison has no pre-plan table to run,
  because `SOURCES_PATH` is a module constant in both `run.py:20` and `dispatch.py:21`
  and the edited table would otherwise be the only one that exists.
- Produces, on every row whose bind becomes `jev`, five new fields plus one optional:
  - `query-url`: a `str.format` template taking `{q}` (the query, `urllib.parse.quote_plus`
    applied by the caller), `{since}` (`YYYY-MM-DD`) and `{today}`.
  - `query-url-alt`: a second template of the same shape, or `null`. Tried once when the
    first returns no candidates.
  - `jev-task`: the task sentence handed to jev-browser for the **list** page. Every one
    ends with `Read only: do not log in, do not post, do not submit a form.` (G14).
  - `jev-task-doc`: the task sentence for a **candidate** page. Same ending.
  - `candidates`: integer, the shortlist size. Default 30.
  - `record`: boolean. `true` only on a row whose items carry video.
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
  - `measure.py --out <file> [--rows <csv>]` — for each **active** `jev` row (a partner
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

**Acceptance**: `sources.json` validates; every **active** `jev` row carries all five
required new fields and has a `measure.py` verdict; every **partner** `jev` row carries a
`jev-task-doc` with the G14 ending and null `query-url` / `jev-task`, and is not measured,
because a partner is never given a query. Every `active` and `partner` row carries a
`wave`; wave 0 is exactly `{web-chatgpt, shelf}`; `community-reddit` is a `stub` with a
skip-reason; `community-x` carries both a `since:`/`until:` `query-url` and a
`storage-state` path, and is the only row that carries one.

**Validation**:
```bash
S=~/.claude/skills/exsource/scripts
OUT=$(mktemp -t exsource-qurl)
python3 -m pytest -q $S/tests/test_sources.py $S/tests/test_measure.py \
  && python3 $S/measure.py --out "$OUT" \
  && python3 - "$OUT" <<'PY' | grep -qx ROWS-OK && echo PHASE2-PASS
import json, sys, pathlib
rows = json.load(open(sys.argv[1]))
src = json.load(open(pathlib.Path.home()/'.claude/skills/exsource/reference/sources.json'))
TAIL = 'Read only: do not log in, do not post, do not submit a form.'
jev = [r for r in src if r.get('bind') == 'jev']
active = [r for r in jev if r.get('status') == 'active']
partner = [r for r in jev if r.get('status') == 'partner']
need = ('query-url', 'jev-task', 'jev-task-doc', 'candidates', 'record', 'wave')
missing = [r['id'] for r in active if any(k not in r for k in need)]
missing += [r['id'] for r in partner if not r.get('jev-task-doc')
            or r.get('query-url') is not None or r.get('jev-task') is not None]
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
if x.get('status') != 'active' or 'since:' not in str(x.get('query-url')) \
        or 'until:' not in str(x.get('query-url')) or not x.get('storage-state') \
        or x.get('headed') is not True:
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
echo "verdicts:"; python3 -c "
import json,sys
for r in json.load(open('$OUT')): print(' ', r['id'], r['verdict'], r.get('status'))"
```
Expected: the last `PHASE2-PASS` line prints. The `verdicts:` block that follows is a
**measurement, not a gate**: a `login-wall` or `no-results` row is a planned outcome that
the alternatives below dispose of, and it never fails the phase.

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
  it with its skip-reason, and its coverage moves to `web-general`, whose `query-url` for
  that wave gets the site's own domain folded in (`{q}+site%3A<domain>`). Logging in is out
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
- Consumes: a body string and a row dict. At validation time the body is
  `tests/fixtures/claim-body.md` and the row is one of Phase 2's, so this phase builds and
  validates with nothing from Phase 4. At run time Phase 4 passes both in memory.
- Produces:
  - `jevjudge.judge(body: str, question: str, row: dict) -> dict` — **one** jev request
    per document carrying every named question at once, which is the vendor's fan-out
    pattern: shelf row `r-20260922-exsource-jev-literature-001`,
    `docs.typesafe.ai/patterns/fan-out` — "many named questions in one request are
    evaluated in parallel against one state; code filters unused speculative heads". Code
    splits the body into sentences first and passes the numbered list as the state, so
    every answer is an index into real page text (G13). Named questions:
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
  - `jevjudge.dates(body: str) -> tuple[str | None, str | None]` — one `jev extract --json`
    call with the builtin `date` kind plus the custom kinds
    `published=/(?:published|posted|发表于|公開)[^\n]{0,40}/:the date the item was first published`
    and `updated=/(?:updated|last modified|更新)[^\n]{0,40}/:the date the item last changed`.
    Returns `(published, updated)` as `YYYY-MM-DD` or `None`. Never invents a date. It is
    its own call because its input is a regex-narrowed slice, not the body.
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
and `run.py:2162-2163 try_transplant` returns early on a null `shipped`, silently disabling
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
print('CONTRACT-OK' if ok else 'CONTRACT-FAIL')" | grep -qx CONTRACT-OK
python3 -c "
import sys; sys.path.insert(0, '$HOME/.claude/skills/exsource/scripts')
import gate
print('REGISTERED-OK' if 'claim_substantive' in gate.CHECK_NAMES
      and 'claim_substantive' in gate.CHECKS else 'REGISTERED-FAIL')" | grep -qx REGISTERED-OK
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

**Interfaces**:
- Consumes: `jevenv.worker_env`, `jevenv.material_dir`, `jevenv.log_call` (Phase 1); the
  row fields `query-url`, `query-url-alt`, `jev-task`, `jev-task-doc`, `candidates`,
  `record`, `wave`, `storage-state` (Phase 2); `jevjudge.judge`, `jevjudge.dates`, `jevjudge.matched_tokens`,
  `jevjudge.compose_why` and `jevjudge.grade` — all five of Phase 3's Produces, because
  step 5 below calls all five (Phase 3 — the two modules
  ship together and `test_jevworker.py` stubs `jevjudge` so this phase's tests run alone).
- Produces:
  - `jevworker.run(source_id: str, row: dict, queries: list[dict], question: str,
    since: str | None, run_dir: Path, pointers: list[dict] | None = None) -> dict`
    — `pointers` is `run.py`'s own shape, `[{"url", "from-post", "why"}, ...]`
    (`run.py:1447-1448`), read from the file `--pointers` names.
    — the exsource payload. Required top-level keys exactly `source, docs, tools_count,
    tools_list` (`d-ah-20260916-005`). A jev-browser result carries no
    action-surface list — a `StepRecord` has `proposed_action` and `executed_action` and
    nothing else — so `tools_list` is the **sorted distinct action kinds observed across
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
  - Each doc carries the contract's keys `url, grade, why, master, terminal-url,
    needs-chase, published, updated` plus seven new ones:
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
   logged via `jevenv.log_call`. The same value is passed to every candidate-page call in
   step 4, for the same reason the storage-state path is: a row that needs a headed context
   for its list page needs one for its documents (G20), and switching halfway would be the
   fresh-headless replay the evidence says x.com challenges.
   When `row["storage-state"]` is non-null **and the expanded path `is_file()`**,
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
   and still operates no login control (G17).
2b. **Auth check, before anything is judged.** If `row["storage-state"]` is set and the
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
   query's tokens, keeping `row["candidates"]` of them. This is the retrieve-then-judge
   shape the vendor's rerank cookbook ships and measures — shelf row
   `r-20260922-exsource-jev-literature-004`, `docs.typesafe.ai/cookbooks/rerank_typesafe`,
   crawler date 2026-09-20: "BM25 shortlist of 30 CLERC passages, one Noul per
   query-candidate pair, sort by noul. Reports top-1 5%→18% and top-10 38%→62% on 40
   queries." Code shortlists; jev judges.
4. For each shortlisted candidate, a **second** jev-browser run with the candidate URL as
   `start_url` and `row["jev-task-doc"]` as the task, `--no-typing --format markdown
   --max-chars 16000 --screenshot <material>/<slug>/<n>.jpg`, plus `--record
   <material>/<slug>/<n>.webm` when `row["record"]` is true. The markdown payload is
   written to `<material>/<slug>/<n>.md`, the result to `<n>.visit.json`, and the payload's
   `truncated` / `true_length` to `<n>.meta.json`. This is the whole of 取得: the worker is
   disposable, so the material is on disk before it exits.
5. The body text, still in memory, goes through all four of Phase 3's entry points, in
   this order, and each doc key has exactly one producer:
   ```python
   j       = jevjudge.judge(body, question, row)      # verdict, claim, shipped, self_primary
   pub, up = jevjudge.dates(body)                     # published, updated
   hits    = jevjudge.matched_tokens(body, queries)   # the "hits:" list, pure code
   doc["claim"]        = j["claim"]
   doc["why"]          = jevjudge.compose_why(hits, j["claim"])
   doc["master"]       = {"shipped": j["shipped"]} if j["shipped"] else {}
   doc["self-primary"] = j["self_primary"]
   doc["grade"]        = jevjudge.grade(row, j, j["self_primary"])
   doc["published"], doc["updated"] = pub, up
   ```
   `master` is `{}` and not `{"shipped": null}` when there is no artefact:
   `output-contract.json` types `master.shipped` as `string` and does not require it, so a
   null would fail the schema on the first payload that found nothing shipped.
   **The judgement reads the body in memory, while the worker is alive.** No human reader
   ever opens a persisted file: Phase 6's merge opens one on an `unclear` pair, and Phase
   7's `main_unread` leakage clause opens one to compare against what main wrote. Both are
   machines checking machines, which is what `残した材料を読むのは統合判定のjevだけ`
   protects — main is the reader it excludes.
6. `url` is the candidate URL; `terminal-url` is the visit's `final_url` when it differs
   under `canon.key`, else `null`.
7. When `pointers` is given (a partner row), steps 1-3 are skipped and step 4 runs once per
   pointer URL.

**Acceptance**: for one source and one query, `material/<run-id>/<source>/<slug>/` holds at
least one `.md`, one `.jpg` and one `.visit.json`, and every returned doc's
`material.body` path exists on disk.

**Validation**:
```bash
set -e
S=~/.claude/skills/exsource/scripts
SHELF=~/Projects/exsource-shelf
JW=$(mktemp -t exsource-jw); QF=$(mktemp -t exsource-qf)
python3 -m pytest -q $S/tests/test_jevworker.py
SMOKE=$(python3 $S/run.py new --shelf $SHELF --question "typed decision model" \
  --target smoke-jev --genre agent-harness --classes literature)
echo '{"queries":[{"text":"jev typed decision model","lang":"en"}]}' > "$QF"
python3 $S/jevworker.py --source literature --question "typed decision model" \
  --queries "$QF" --run "$SMOKE" --run-dir "$SHELF/runs/$SMOKE" --out "$JW"
python3 - "$JW" "$SMOKE" <<'PY' | grep -qx SMOKE-OK && echo PHASE4-PASS
import json, os, pathlib, sys
p = json.load(open(sys.argv[1]))
root = pathlib.Path(os.path.expanduser('~/.local/state/exsource/material')) / sys.argv[2] / 'literature'
docs = p.get('docs') or []
ok = bool(docs) and all(
    (root / d['material']['body']).is_file()
    and (root / d['material']['shot']).is_file()
    and (root / d['material']['visit']).is_file()
    and isinstance(d.get('self-primary'), bool)
    for d in docs)
print('SMOKE-OK' if ok else 'SMOKE-FAIL')
PY
```
Expected: the last line of output is `PHASE4-PASS`. `set -e` plus the explicit `$SMOKE`
capture mean no earlier failure can leave a stale file behind for the check to read. This
smoke calls `jevworker.py` directly, so it produces material and a payload but no
`new.json` and no adopted row; Phase 7 builds its own wired run rather than reusing it.

**Escalation**: none. A jev-browser run that returns `status: "error"` is a hole recorded
on the doc, not a reason to stop.

**When it does not work**:
- A visit returns `status: "stuck"` or `"timeout"` → record `hole: jev-browser <status> on
  <url>` for that candidate, keep the `.visit.json` (Phase 7 reads it), and continue to the
  next candidate. Visible condition: the result JSON's `status` field.
- `truncated: true` with `true_length` above the cap → re-run that one candidate once at
  `--max-chars 60000`. Do not raise the cap for every candidate: the README notes markdown
  "carries navigation chrome", and G11 caps the state at 32k. Visible condition: the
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
- modify `~/.claude/skills/exsource/scripts/run.py` (the no-terminal branch at 1430-1438,
  and `cap_unchased_grade` at 451)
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
  [six docs across three clusters], "expect": {"pointer": <the X post's url>, "primary":
  <the paper's url it points at>, "same-claim": [<two urls whose wording differs and whose
  claim does not>], "unmerged": <the url that merges with nothing>}}`. The `expect` block
  exists so the validation asserts this phase's Acceptance by name rather than by counting
  survivors; every doc in it carries a `source` and a `material.body` path

**Interfaces**:
- Consumes: the wave's payloads from Phase 4 (each doc's `source`, `url`, `terminal-url`,
  `claim`, `material.body`, `self-primary`, `grade`, `published` — `claim` is its own doc
  key, not something parsed back out of `why`), and `jevenv.material_dir` /
  `jevenv.log_call` (Phase 1). A body path is resolved as
  `jevenv.material_dir(run_id, doc["source"]) / doc["material"]["body"]`, which is why
  `source` is on the doc: a cluster routinely spans two rows.
- Produces:
  - `merge.cluster(docs: list[dict], run_id: str) -> list[dict]` — the clustered docs.
    Each survivor gains `merged-from: [<canon key>, ...]` (empty list when it merged with
    nothing) and `merge-evidence: [{"key": "<canon key>", "score": "same"|"unclear",
    "confidence": float, "read-body": bool, "why": "<the folded doc's own why>"}]`, where
    `read-body` says whether the pair needed the second, body-reading call and `why` is the
    folded document's trail — `merged-from` holds canon keys only, so the prose lives
    here. No doc is deleted: a merged doc is marked
    `merged-into: "<canon key>"` and dropped from the ranked list, so the record still
    shows what was folded.
  - `merge.report(clustered: list[dict]) -> list[dict]` — the human-readable side, derived
    from `merge.cluster`'s output and never a second clustering: one entry per cluster,
    `{"survivor": "<canon key>", "members": ["<canon key>", ...], "evidence": [<the
    survivor's merge-evidence rows>], "won-by": "url"|"pointer"|"claim"}`, where `won-by`
    names which of the three stages below folded the cluster.
  - `merge.py --run <run-id> --wave <nn> --shelf <shelf> [--apply]` — prints
    `merge.report`'s entries; `--apply` rewrites the wave's payloads in place.
  - `<shelf>/runs/<run-id>/waves/<nn>/merge.json` — **both shapes in one file**, because
    two consumers read it and they read different things:
    `{"clusters": <merge.report's list>, "docs": <merge.cluster's returned docs>}`.
    `merge.py` and any human read `clusters`; Phase 8's metric 2 and its done-criteria (1)
    assertion read `docs`, for the `merged-from` and `merged-into` fields that live on the
    documents and nowhere else. An executor writing only one of the two keys breaks the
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
   the state. That second call is the only **judgement** that reads a persisted body, and
   it is what makes Phase 4's persistence worth its disk. One other reader exists and is
   not a judgement: Phase 7's `main_unread` leakage clause diffs the bodies against what
   main wrote. 「残した材料を読むのは統合判定のjevだけ」 excludes main, not the gate.

   This shape is the vendor's, not ours: shelf row
   `r-20260922-exsource-jev-literature-002`,
   `docs.typesafe.ai/cookbooks/entity_alignment`, crawler date 2026-09-20 — "aligns records
   that share no key, asking one Score per candidate pair with three levels and no fitted
   threshold; blocking is done in code before the model is called." The cookbook supplies
   the shape — block in code, one typed call per pair, no fitted threshold; the three
   decision words are `jev match`'s own. Two texts that cite no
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

**Acceptance**: on `merge-cluster.json`, the six docs collapse to three survivors; the X
post that points at a paper folds into the paper; the two differently-worded docs
describing one release merge with score `same`; and the unrelated doc merges with nothing.

**Validation**:
```bash
set -e
S=~/.claude/skills/exsource/scripts
python3 -m pytest -q $S/tests/test_merge.py
python3 - <<'PY' | grep -qx MERGE-OK && echo PHASE6-PASS
import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path.home() / '.claude/skills/exsource/scripts'))
import merge
docs = json.load(open(pathlib.Path.home()
    / '.claude/skills/exsource/scripts/tests/fixtures/merge-cluster.json'))['docs']
import canon
out = merge.cluster(docs, 'r-fixture-jev')
by_url = {d['url']: d for d in out}
live = [d for d in out if not d.get('merged-into')]
rev = merge.cluster(list(reversed(docs)), 'r-fixture-jev')
stable = sorted(d['url'] for d in live) == sorted(
    d['url'] for d in rev if not d.get('merged-into'))
# the fixture names the three things Acceptance claims, so each is asserted by name
e = json.load(open(pathlib.Path.home()
    / '.claude/skills/exsource/scripts/tests/fixtures/merge-cluster.json'))['expect']
worded_a, worded_b = e['same-claim']
checks = {
    'count': len(live) == 3,
    'stable': stable,
    'pointer-folds': by_url[e['pointer']].get('merged-into') == canon.key(e['primary']),
    'same-claim': (by_url[worded_b].get('merged-into') == canon.key(worded_a)
                   or by_url[worded_a].get('merged-into') == canon.key(worded_b)),
    'unmerged': (not by_url[e['unmerged']].get('merged-into')
                 and by_url[e['unmerged']].get('merged-from') == []),
}
print('MERGE-OK' if all(checks.values())
      else 'MERGE-FAIL ' + ','.join(k for k, v in checks.items() if not v))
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
- The blocking step leaves more than 400 pairs in a wave → tighten the block to same-row
  pairs only and re-run; 400 pairs is about $0.02 at the row's own body sizes, so the cap
  is about latency, not cost. Visible condition: `merge.py` prints the pair count before
  calling jev.
- A cluster's claims are all CJK (G12) → stage 3 is skipped for that cluster and the docs
  stay separate; `merge.json` records `skipped: cjk` for it. Visible condition: the row id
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
    pairs and after the chase the tuple's `sid` is the **pointer's** row, not the terminal
    document's — guessing the pairing back would decide every `source` in `new.json`:
    ```python
    _merged = merge.cluster([d for _, d in candidates], run_id)
    _by_id = {id(d): sid for sid, d in candidates}
    candidates = [(_by_id[id(d)], d) for d in _merged]
    ```
    `merge.cluster` returns **every** document it was handed — survivors and folded alike,
    the same objects, mutated in place — so identity is the pairing and no `source` is
    invented. It drops nothing, and three other places in this plan depend on that: Phase 6
    says in so many words "No doc is deleted", its own `MERGE-OK` validation looks the
    folded documents up by url, `runhelp.py write-order` omits a document **because** it
    carries `merged-into` (which requires the document to be in `new.json` to be omitted
    from the order), and Phase 8's `MERGEPROOF` resolves each `merged-from` key to the
    folded document it names. A `cluster` that returned survivors only would leave every
    one of those reading an empty set, and `MERGEPROOF` would take `PHASE8-ESCALATE` on a
    correctly wired fold. What "dropped from the ranked list" means is exactly and only
    `write-order`'s omission; nothing is dropped from the record.
    It must run **before** the keying loop at 1617 so the merge keys reach `new.json`
    through the whitelist widened below. Write the report to `waves/NN/merge.json` in the
    shape Phase 6 declares — `{"clusters": [...], "docs": [...]}` — the same file
    `merge.py --apply` writes, because Phase 8 reads that file and the wired path is the
    only one a real run takes;
  - widen the `new.json` item whitelist at `run.py:1617-1631`, which today copies a fixed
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

**Interfaces**:
- Consumes: `jevworker.py`'s CLI (Phase 4), `merge.cluster` (Phase 6), `jevenv` (Phase 1),
  and the row field `bind: "jev"` (Phase 2).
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
  - `dispatch.py`: `BIND_TOOLS["jev"] = "jev_browser"`, and a new branch in the
    bind→runtime chain (713-756) that, for `bind == "jev"`, shells `jevworker.py` instead
    of building a `grok_argv`. The argv is written out here, in the two forms it takes:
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
    code: `run.py:1447-1448` writes `<dispatch dir>/<file stem>.pointers.json` before the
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
    `run.py:1447-1448` dumps the resolved pointers to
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
      This is G1 made mechanical.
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
    path**. The source-table section documents `bind: jev` with the six new row fields.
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
      else 'REG-FAIL')" | grep -qx REG-OK
! grep -q 'def http_status' $S/gate.py
# one wired run, one class, both waves, adopted -- the first run this plan can produce
SMOKE=$(python3 $S/run.py new --shelf $SHELF --question "typed decision model" \
  --target wiring-smoke --genre agent-harness --classes literature)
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
# row whose rec is not ok (run.py:1403-1405) before it writes any web-chase.* file, while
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
" | grep -qx WAVE0-OK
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
" | grep -qx LIFT-OK
python3 $S/run.py queries --shelf $SHELF --run "$SMOKE" --wave 01 --file "$QF" >/dev/null
python3 $S/run.py wave --shelf $SHELF --run "$SMOKE" >/dev/null
python3 $S/runhelp.py write-order --shelf $SHELF --run "$SMOKE" --wave 01 --out "$ORD"
python3 $S/run.py rank --shelf $SHELF --run "$SMOKE" --wave 01 --order "$ORD" >/dev/null
python3 $S/run.py qa --shelf $SHELF --run "$SMOKE" --wave 01 --stop --by planner \
  --reason "wiring smoke: one class, checks only" >/dev/null
python3 $S/run.py adopt --shelf $SHELF --run "$SMOKE" --wave 01 >/dev/null
# each of the four must PASS by name; a bare 'GATE PASS' would also print with them absent
G7OUT=$(mktemp -t exsource-gate)
python3 $S/gate.py all --shelf $SHELF --run "$SMOKE" > "$G7OUT" || true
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
- `gate.py all` BLOCKs `wave_records`, `ranking_consistent` or `stop_recorded` on the
  smoke run → those are the sweep's own bookkeeping, not this plan's: rank the wave,
  `qa --wave <nn> --continue`, then `qa --wave <nn> --stop --by planner`. Measured on
  `r-20260922-exsource-jev`, which went from three BLOCKs to `GATE PASS decisions=1` by
  exactly this route. Visible condition: the BLOCK names one of those three checks.
- A `bind: jev` row must ship before `jevworker.py` is ready → set the row's
  `bind` back to `web`; `effective_bind()` sends it to grok unchanged, and `no_foreign_api`
  tolerates a run with no jev rows. G15 then applies: no active or partner row may be left
  on a grok bind at the end of the plan.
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

**Interfaces**:
- Consumes: two completed runs in the shelf — the grok baseline and the jev run — and
  `merge.json` (Phase 6).
- Produces:
  - `compare.py --shelf <shelf> --baseline <run-id> --candidate <run-id>
    [--historical <run-id>] --out <file>` — a table and a verdict line, `COMPARE PASS` or
    `COMPARE FAIL <metric>`. The table's columns are fixed, because Phase 8's validation
    reads cells by position: `| # | metric | baseline | jev | <historical run id> |`, one
    row per metric numbered 1 to 9, and the `mode` row below takes the same five cells.
    That row's tokens are **derived from the candidate run's own records**, never passed
    in on the command line and never typed by the executor:
    - `wave0` / `wave0-absent` — the candidate's final wave-01 query file against the
      baseline's: more `shared` items means the lift landed, an equal count means
      `jevterms.py` produced no terms (G16). The lift is additive and capped, so the
      length is the whole test.
    - `x-absent` — the run holds no `waves/*/dispatch/community-x.json` at all: the row
      was stubbed before the run (Phase 2's `no-display`, or another verdict) or was never
      dispatched.
    - `x-auth-expired` — that file exists and its `skip-reason` starts `auth-expired-`
      (G17's check fired mid-run) or `no-auth-` (there was no session file to start with).
      Both are the one thing this token says: the row ran **without a working session**.
    - `x-session` — that file exists and carries neither skip-reason. It is about the
      session, not the yield: a row that ran under its session and returned nothing is
      still `x-session`, and how much it returned is what the nine metrics are for.
    - `x-headed` / `x-headless` — at least one line of the candidate's `api-calls.jsonl`
      carries `"headed": true`, or none does. The flag is passed for `community-x` and no
      other row (G20), so a single true line is that row and nothing else. Omitted
      entirely when `x-absent`, per the group rule in Acceptance.
    `--historical` adds a **third, ungated column** for the shelf
    run done_criteria names by id, `r-20260917-attack-guards`: the owner asked for the
    comparison to be lined up against that run, and it is, while the gated comparison stays
    the same-week baseline for the reason the next paragraph gives. Its column is labelled
    with its own date and class list, because it ran fourteen classes against this
    comparison's three and a column that hid that would invite a false reading.
  Both sides' order files come from Phase 7's `runhelp.py`, unchanged, and so does both
  sides' **base** query file: the comparison adds no ranking or query rule of its own,
  which is what makes the two runs differ only in the route they took. `write-queries`
  derives its text from `question.json`, so the two sides' **base** query files are
  byte-identical. The final wave-01 query files are **not**, and must not be: `run_side`'s
  third argument is `lift|nolift`, and on the `lift` side `jevterms.py` appends the wave-00
  terms G16 describes. That difference is part of what is being measured — a route that
  produced identical query files would not have exercised the jev lift at all — and it is
  bounded by the same additive rule: the jev side's `shared` starts with the base's items
  unchanged and may only grow, capped at three times the base length.
  - Nine measured metrics, each computed from the two runs' own records:
    1. **distinct claims** — survivors after merge, per unit of main's reading. Higher is
       better.
    2. **duplicate rate** — `merged-from` entries / total docs. The jev run should be
       higher (it finds and folds duplicates the baseline never noticed); a baseline whose
       rate is higher means the merge is under-clustering.
    3. **body coverage** — share of adopted docs with a `material.body` that exists.
       Baseline is 0 by construction; the jev run must be at or above 0.9.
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
    7. **cost** — dollars per adopted doc, from `api-calls.jsonl`. Reported, not gated:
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
  - The verdict: **PASS** requires metric 3 at or above 0.9, metric 4 not below baseline,
    metric 5 above baseline, metric 6 at or below baseline, metric 1 above baseline,
    **metric 8 above baseline and metric 9 above baseline**. Metrics 2 and 7 are reported
    without a threshold. Metrics 5, 8 and 9 are the three the done criteria name in so many
    words — claimが具体的事実を含む率, 採用行数, 一次成果物への到達率 — so a PASS that did
    not gate all three would not be the done criteria's PASS. Metrics 1, 3, 4 and 6 are
    this plan's own additions and are gated because a route that won on the three while
    losing main's read budget would not be the outcome slot's win either.

**How the runs are made comparable**: the same question, the same `--classes`, the same
`--since`, dispatched twice — once against `reference/sources.legacy.json` (Phase 2's
pre-plan copy, every row on its old bind), once against the edited `reference/sources.json`
(the jev rows), selected by Phase 7's `EXSOURCE_SOURCES`. The baseline is **not** a historical run: a run from another week saw a different
web. Both run ids come from `run.py new`'s stdout and are held in shell variables; neither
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

Each side runs **exactly two waves**: wave 00, the shelf-only wave, then wave 01, the
dispatched wave, closed with `qa --wave 01 --stop --by planner`. Two waves, not "until it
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
table with both runs' measured values and the historical run's third column, and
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
  session file), and **`x-absent` when the row never ran at all** — stubbed
  by Phase 2's `no-display` (G20's headed alternative), left unmeasured by `no-auth`, or
  stubbed by any other verdict. The third token is why this group is not a pair: a run
  with no X row is a real outcome of this plan and the earlier two tokens would both be
  lies about it.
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
# resolve against whatever directory the executor happens to be in.
PLANDIR=$(cd "$(dirname "$0")" 2>/dev/null && pwd || echo "$PWD")
[ -d "$PLANDIR" ] && [ -f "$PLANDIR/exsource-jev.md" ] || {
  echo "PHASE8-FAIL: run this from the directory holding exsource-jev.md"; exit 1; }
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
run_side () {   # $1 = target label, $2 = the sources table, $3 = lift|nolift
  local RID ORD QF BASEQ
  export EXSOURCE_SOURCES="$2"
  RID=$(python3 $S/run.py new --shelf $SHELF --question "$Q" --target "$1" \
    --genre agent-harness \
    --classes literature,code-github,community-x --since "$SINCE")
  ORD=$(mktemp -t exsource-order); QF=$(mktemp -t exsource-queries)
  # wave 00: shelf-only; its queries.json comes from `new`
  python3 $S/run.py wave --shelf $SHELF --run "$RID" >/dev/null
  # every helper below is redirected: run_side's ONLY stdout is the run id on its last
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
  # main fills waves/01/study.<lang>.md from the ranked survivors here; the questions
  # are written, never asked (--by planner closes the wave without an owner answer)
  python3 $S/run.py qa --shelf $SHELF --run "$RID" --wave 01 --stop --by planner \
    --reason "comparison run: two waves by design, questions not put to the owner" >/dev/null
  # wave 00 is never adopted, on either side (G13); wave0_unadopted enforces it below
  python3 $S/run.py adopt --shelf $SHELF --run "$RID" --wave 01 >/dev/null
  python3 $S/gate.py all --shelf $SHELF --run "$RID" | grep -q '^GATE PASS'
  unset EXSOURCE_SOURCES
  echo "$RID"
}
BASE=$(run_side compare-base "$REF/sources.legacy.json" nolift)
CAND=$(run_side compare-jev  "$REF/sources.json"        lift)
# done_criteria (1), asserted on the REAL run and not only on Phase 6's fixture: some
# cluster in the candidate run folded two documents that share neither a link nor a
# source row.
#
# It reads new.json, NOT merge.json. `key` is assigned inside cmd_wave's keying loop
# (`run.py:1608`), which runs after the 1556 merge call, so merge.json's docs have no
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
python3 $S/compare.py --shelf $SHELF --baseline "$BASE" --candidate "$CAND" \
  --historical "$HIST" \
  --out "$PLANDIR/exsource-jev.compare.md" | tee /dev/stderr | grep -q '^COMPARE PASS'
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
# Acceptance names three things about this file, so all three are tested: nine metric
# rows, the ungated historical column, and the mode row. A report with nine rows and
# neither of the other two would otherwise print REPORT-OK.
hist = '$HIST' in t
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
print('REPORT-OK' if len(rows) == 9 and hist and mode
      else 'REPORT-FAIL rows=%d hist=%s mode=%s' % (len(rows), hist, mode))
" | grep -qx REPORT-OK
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

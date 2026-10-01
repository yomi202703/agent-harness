# exsource-jev implementation plan

**Goal**: exsource becomes a search for primary sources — the venue the claimant
published in themselves — driven by one disposable jev worker per source row, each of
which browses the real site through jev-browser, reads the bodies its row's declared API
returns, judges relevance and primacy itself, and leaves body, image and transcript
material on disk outside the shelf repo, while `main` only ever summarises.

**Approach**: add a fifth bind, `jev`, to the source table and implement it as a new
driver (`scripts/jevworker.py`) that `dispatch.py` calls in exactly the place it calls
grok today. The driver never types: the query comes out of the wave's `queries.json` and
is baked into a per-row `query-url` template, so jev-browser only clicks, scrolls, goes
back and stops. Every judgement the driver makes — does this meet that facet of the question,
is this the claimant's own venue or someone's write-up of it, what is the date, which
sentence is the claim, are these two items the same thing — is a typed `jev` call, never
generated prose.
A secondary page is a route and never a result: what it points at is chased and the
pointer itself is dropped. `run.py`'s parallel job pool and `canon.py`'s key/project dedup
stay unchanged; a new run-level stage (`scripts/merge.py`) folds by claim where
artefact-level dedup cannot. This supersedes the founding decision `d-ah-20260906-001` in
one respect only — "driven by the main session calling the grok CLI directly" becomes
"driven by the main session calling jev-browser per source" — and leaves its other four
parts (one skill, the per-source table at the centre, the independent git shelf, no
resident fleet) exactly as they are.

**Input frame** (grill slot table, verbatim):

- **outcome**: exsourceは一次ソースを探すサーチである。一次ソース＝その主張を作った本人が自分で出した場所(repo・release・モデルカード・論文・公式blog)で、他人が書いた解説・まとめ・再掲は全て二次。二次は発見経路としてのみ使い、成果に残すのは一次だけ(例: 解説記事から code-github-032 の repo に辿り着いたとき、成果に残るのは repo の行で、解説記事は残らない)。exsourceの検索役をソースごとの並列jevワーカーにし、webサイトとsnsの閲覧・ボタン操作・関係があるかの判断をjevが担い、まとめる役はmainのみにする(例: 1ソース分をjevワーカー1本が閲覧・判断し、mainがその結果だけを受け取ってまとめる)。snsはagent側の検討対象から全て外す: x・reddit・zhihu・wechatの行と、そのchase partner 2行をstubへ移す(weiboの行は元から無く、xiaohongshuは既にstub)。他の行が閲覧中にsnsのurlに遭遇しても開かず、chase先としても記録しない。ownerがrun前に手を動かす工程は無くなる。加えて、ownerがrunの後に置く優良ページ一覧のうち候補source軍が覆っていなかった件を、ownerが書いた url・サイト名・なぜ良いか をそのまま写して候補source軍への指摘として出す成果物を持つ(例: ownerがあるブログ記事を優良として置き、24行にそのサイトが無いとき、その1件が棚repoのそのrunのディレクトリに指摘として残る)。runが出したその指摘を受けて行を書き換えるのはこの仕事の外。一方、ownerが今決めた行の設定変更(status・pointer-only・routeのエンドポイント宣言)は仕事の中で、どれかのPhaseがsource表を書く。候補source軍は削らず役割で分ける: 解説が主な記事サイト3行(csdn・juejin・segmentfault)は active のまま pointer-only にし、自分のページは成果に残さず chase が辿り着いた一次だけを採る。itch-io は status を stub へ移し、定義は表に残して既定では撃たない。web-chatgpt は残す(既に pointer-only で発見経路の形)。素人か玄人かの判定欄はどの行にも入れず、本人性の例外採用も作らない(例: reddit の I built 投稿は 312 件中 2 件しか無いので、そのための判定は持たない)。
- **constraint**: jevは使い捨てなので、関係ありと判定した件の本文・画像・動画(動画はurlとページ上の文字起こし。文字起こしはページが既に描いているテキストを取るだけで再生はせず、開くためのボタンは状態を変えないものだけ。動画ファイル自体は落とさない。対象は他のソースのページに埋め込まれている動画だけで、動画専用のソース行は増やさない)を閲覧中に取得して残す。残した材料を読むのは統合判定のjevだけで、mainは読まない。置き場は棚repoの外の作業用ディレクトリ(例: chinese-csdn の1件について本文と画像をそこに残し、new.jsonのその件はそこへのパスだけを持つ)。APIの線は 宣言されたエンドポイントか否か で引く: 各行のrouteが宣言した公開APIエンドポイントは可で、そこから返る本文をjevが読んで関連判定まで行ってよい。宣言に一致しないurl(ページ・メディア)はplaywrightMCP(jev-browser)経由のブラウザ操作のみで、直GETは不可。鍵・トークン・契約・ログイン状態のいずれかを要する要求は不可(github・x・検索apiの公式エンドポイント、gh CLI、github MCP、fetch MCPが該当)。repoのgit cloneは可。api-calls.jsonlは argv binary exit seconds ts の5欄しか持たず用途を判別できないので、用途で引く線は置かず、urlの宣言一致だけで判定する(例: hf行はHub APIの宣言エンドポイントからモデルカード本文まで読めるが、同じサイトのモデルのページはブラウザ経由)。
- **out_of_scope**: mainが本文・画像・動画を読むこと。動画を再生して内容を判断させること。ログインや投稿など状態を変えるボタン操作。jevワーカーがsnsを閲覧すること(x・reddit・zhihu・wechatなど)(xはownerが手で見てurlをrun前に置く役割に変わったので、ログイン状態で動くワーカーはこの仕事に存在しない)。codexとgrokを検索役に戻すこと(grillのregenエンジンとしてのcodex既定・grok可は別の面で、この仕事の外)。二次ページを成果に残すこと(発見経路としてのみ使う)。素人か玄人かの判定を入れること。ownerとAIの勝敗を測ること(合否はownerの発見が落ちていないかで測る)。優良ページ一覧をワーカーに見せる仕組みや隠す仕組みを作ること(一覧はrunの後に来るので存在しない)。棚の既存1398件を新しい規則で再分類すること。snsをagent側から探索経路として提案・検討すること。他の行から遭遇したsnsのurlを開くこと、chase先として記録すること。owner発見の欠けが出たときの原因究明と、それを受けて実務で使い続けながら改善を繰り返すサイクルを今回の仕事に工程として持つこと(完成後のowner運用に属する)。
- **done_criteria**: 1回のrunを最後まで回し、次の4つが確認できること: (1)互いにリンクも出典も無い2件が1件に統合されている (2)mainが本文を一度も読んでいない (3)api-calls.jsonl の全行が次のどちらかに一致する: binaryが jev-browser・jev・git のいずれか、または取得用バイナリで argv の url が route の宣言エンドポイントに一致する。一致しない行が1行でもあれば不合格。許可された公開apiの呼び出しはログに残るが違反ではない。宣言一致はどの行の宣言でもよい(ログに呼出元の行名が無いため)。ログを通らない通信までは証明しない(ログを読む検査の既知の限界) ── ここまではrunのログだけで機械的に決まる。 (4)runを最後まで回して成果が確定した後に、ownerが自分で検索して選んだ優良ページの一覧を棚repoのそのrunのディレクトリに置く。runは一覧を一度も見ない(runの時点で存在しないので、ワーカーから隠す仕組みは要らない)。ownerの後検索はrunと同じ問い・同じ期間で行い、run完了後に公開されたページは到達不能なので対象から外す。成果の確定が一覧より先であることは機械で確認するが、ownerが成果を見る前に一覧を書いたことは機械では確認せず、owner側の運用に乗る。1件ごとに url・サイト名・なぜ良いか・その件を拾うべきだった候補source軍の行名 の4項目をownerが書く。合否はAIが追いつけたかでは測らない。測るのはownerの発見が1件も落ちていないことで、一覧の各件が 成果に一致する(同じページ、または別urlでも同じ一次ソースに畳み込まれたもの) か 指摘として url・サイト名・なぜ良いか の3項目をそのまま写して残る か のどちらかに必ず振り分けられていること。どちらにも入らない件が0なら合格。振り分け漏れがあれば、AIが負けたのではなく工程が情報を落としたので不合格。1件が成果一致と指摘の両方に当たる場合は両方に残す。ownerが明示した件はフィルターを上書きして成果に入れる。star0や--sinceより古いrepoをownerが挙げた件は不合格の材料ではなく、フィルターが強すぎることの信号として指摘に残す。指摘は原因別に分けず1つの成果物にまとめる(mainはページを開かず文字を移すだけ)。AIが確定した分とowner補完分は区別して残す。ownerの主観による より優れている の上乗せ判定は入れない。ownerがrun前に手渡すものは無くなったので、渡した件を除外する規定も要らない。そのrunで何も拾わなかったソース行は誤りとしない。一覧が0件のrunと一覧が置かれていないrunは、この照合を動かさず今までどおり終わる(例: 棚の既存run r-20260917-attack-guards と同じ問い・同じ期間指定でjev構成で回し、run後にownerが手で選んだ一覧と突き合わせて、成果に一致した件と指摘に回った件に振り分ける。既存runの採用行との3指標比較は行わない) 一覧外を網羅的に探す追加確認は置かない。合格の分母はowner一覧のままで、私が見つけて今回のが見つからなかったらそれは不整合だとして原因究明を求める。つまり実務でどんどん使い続けて改善をし続けるを繰り返すを今回のskillの改善案とする。 この原因究明と改善の繰り返しは完成後の運用であって、今回のrunの合否条件には入らない。今回の仕事が負うのは後から原因究明ができる痕跡が残っていることまでで、それは指摘の各件(ownerが書いたurl・サイト名・なぜ良いか・行名)と、フィルターが落ちて復元された件の一覧から、どの段階で落ちたかを読み分けられる形で既に満たされる。

## Global Constraints

Every phase's requirements implicitly include this section. G-numbers are stable: the
companion documents under `_dev/plan/exsource-jev/` cite them by number.

**Reading the `(d-ah-…)` citations.** A bolded `d-ah-…` id in this plan is a unit in
`docs/decisions/units/`, and it carries that decision's rejected forms, its open unknowns,
what would retrigger it, and the session and model that made it. It is provenance, never a
deferral: everything an executor needs to build and check the thing is on the line that
cites it. Do not add the rejected forms back into this plan ── the ledger is where they are
read, and a plan that re-argues them is the shape this plan was cut out of.

- G1. **The API line is drawn at the declared endpoint, not at the word "API".**
  Allowed: a public API endpoint a source row's `route` declares, and the body it returns
  may be read by jev all the way to a relevance judgement. **A URL matches a declaration
  only at a path boundary**: after lower-casing scheme and host, the URL must equal the
  declaration, or continue from it with `?`, `#` or `/`. A bare string prefix is not enough
  and is a rejected design — `https://export.arxiv.org/api/query-not-declared` starts with
  the arXiv declaration and is a different endpoint. Any URL that does not match a
  declaration — a page, an image, a video — is reached through jev-browser only; a direct
  GET of one is forbidden. **What the declared endpoint returns is not part of the line.**
  The frame draws it at 宣言されたエンドポイントか否か and then permits jev to read the body
  that comes back; it says nothing about content type. The three declared endpoints
  return three different things — arXiv Atom XML, the Hub's JSON, CSDN's JSON — and one
  returning HTML would be the same case, not a page fetched behind the browser's back. A URL is
  a page for this rule when **no row declared it**, not when its response is HTML. Forbidden outright, whatever the URL: any request needing a
  key, a token, a contract or a login state — named in the frame as the official github,
  x and search-API endpoints, the `gh` CLI, the github MCP and the fetch MCP. `git clone`
  of a repository is allowed.
- G2. **Four binaries may make a network call on exsource's behalf, and the fourth is
  gated on G1's declaration.** `jev-browser` (acquisition), `jev` — the command `jevctl`
  installs, and both spellings are allowed in the log — (judgement), `git` (clone), and
  `curl` (declared endpoints only). Every invocation of any of them is appended to
  `<shelf>/runs/<run-id>/api-calls.jsonl`. `curl` is the fourth rather than a Python
  `urllib` call for one mechanical reason: the log is written by the subprocess wrapper,
  so an in-process fetch would not appear in it at all, and an unlogged fetch is exactly
  what G1 exists to make impossible.
- G3. The worker environment carries no provider key other than the jev key. That key is
  read from **either** name, `TYPESAFE_API_KEY` or `JEV_API_KEY`, and exported by
  `worker_env()` under **both**. Measured on this machine 2026-09-23, with the packages
  installed: the client reads `TYPESAFE_API_KEY` only — `jev config` lists that name and
  never `JEV_API_KEY` — while the shell provides the key under `JEV_API_KEY`. The mapping
  is what bridges them. The failure it closes was measured the same day and is not
  hypothetical: bare `jev config` on this machine prints `provider auto → openrouter`,
  `TYPESAFE_API_KEY unset`, `openrouter key source env`. Out of the box, with a valid jev
  key present under the other name, every call would have gone to OpenRouter and nothing
  would have errored. `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `ANTHROPIC_API_KEY`,
  `GEMINI_API_KEY`, `GOOGLE_GENERATIVE_AI_API_KEY`, `CLOUDFLARE_API_TOKEN`,
  `CLOUDFLARE_ACCOUNT_ID`, `AI_GATEWAY_API_KEY`, `GH_TOKEN` and `GITHUB_TOKEN` are removed
  from it, and `JEV_PROVIDER=typesafe` is pinned. Records name credential env vars by
  name, never by value.
- G4. Typing is off on every jev-browser call (`--no-typing`). Measured 2026-09-23 from
  the installed copy and re-read 2026-09-30, `@jkudish/jev-browser@0.4.1` README line 157:
  "Jev never generates text. It returns typed decisions only: which option, with what
  probabilities. So when a task needs a string, typing a search query or filling a field,
  that string comes from a small model you choose." That second model is a keyed API under
  G1. The keyless fallback is rejected on the same
  file's measurement rather than on principle; see Rejected alternatives.
- G5. Material root is `~/.local/state/exsource/material/<run-id>/<source>/`, outside the
  shelf repo. `~/Projects/exsource-shelf/.gitignore` line 15 is `!runs/**`; measured
  2026-09-22, `git check-ignore -v runs/r-20260922-exsource-jev/waves/01/dispatch/scratch/literature/`
  prints `.gitignore:15:!runs/**` and exits 0 — the negation rule matched, and the path is
  in fact tracked, as that day's `git add runs/<run-id>` commit proves. Material must not
  go there.
- G6. `main` reads no material file — no body, no screenshot, no transcript. `new.json`
  carries the material's path and never its content.
- G7. Shared-shelf rules stay: stage by pathspec only (`git add runs/<run-id>` and, in
  adopt, `index.md` plus each touched `rows/<id>.json`); never `git add -A`, `git add rows`,
  `git clean`, `git stash`, or `git checkout` of paths this session did not write. Select a
  run by its id, never by "the newest dir under runs/". Another session's run may be live.
- G8. Every record stores home paths in `~/...` form; the shelf's leak-check hook rejects
  absolute home paths. **A retained page body that enters a git repository is stored
  redacted**: before it is judged and before any transcript records it, every email address,
  every absolute `/home/<name>` or `/Users/<name>` path and every key-shaped token run in
  `page.content` is replaced by a **same-length** placeholder fill, and the manifest beside it
  records the substitution count per class. Same-length is what keeps every oracle offset and
  every recorded span valid. The key-token class's generic long-run branch also blanked two
  50-character heading anchors in `model-card`, page text naming the judged artefact, so that
  branch **excludes a hyphen-separated word run** and the manifest's counts are provenance,
  not a contract: what is asserted is that no address, home path or key-shaped token
  **survives** a body (**d-ah-20261001-130642**). This binds the
  fixture corpora only — production retains material in a working directory outside the shelf
  repo and the doc carries a path to it (**d-ah-20261001-005645**).
- G8b. **A pointer is a page, not an embedded asset.** A URL the page uses as an embedded
  image is not offered as a link candidate, never enters `points-at`, a `pointers/` line or a
  chase. The test is computed from the body: the URL is the target of a markdown image
  construct, which `jev-browser`'s export writes with escaped brackets, so the rule reads the
  body through the same unescape every other pointer rule uses. Measured 2026-10-01 over the
  decoded `page.content` of all eight fixtures: the rule finds **225** image targets and keeps
  **94** raw URLs out of the candidate lists, 59 of them on `round-up`, which offers 64 of its
  123 URLs as link candidates (**d-ah-20261001-012222**, **d-ah-20261001-124348**).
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
  `"provider": "typesafe"`, and `usage` of 315 input / 34 output tokens. The input was one
  short sentence with two choices; 315 input tokens for a sentence that short is the
  measurement that matters, because it means the per-call state overhead dominates a short
  call and the 32k cap below is not generous. **That call's exact text was not kept**, so what
  is recorded here is the reproducible stand-in the check runs -- a 54-character sentence of
  the same shape, one sentence and two labels. Its length is **not** claimed to bound the
  original's, which is unknown; the 315 figure stands as the 2026-09-23 observation it is,
  and the floor below is asserted against the argv the check actually runs:
  `jev classify "Is this about a software release or about the weather?" --labels
  release,weather --json`, under `JEV_PROVIDER=typesafe` (the installed CLI takes the text
  positionally and the label set as `-l/--labels`; `jev classify --help`, read 2026-09-30).
  `checks/phase1.sh`'s **network arm** -- which this phase writes; the file carries no `jev`
  call today (read 2026-09-30) -- runs exactly that argv and asserts three things rather than
  printing them: the returned `model` is `jev-1.13.0`, `usage.input_tokens` is **above 200**
  for an input of 54 characters, and `usage.output_tokens` is under 100. Those two are the
  pinned CLI's own field names, read from `dist/output.d.ts:26-29` and
  `dist/core/classify.js:147` of the installed `jevctl@0.2.3`; there is no `usage.input`
  anywhere in that package (**d-ah-20260930-213256**). The floor is the assertion that
  matters — it is the per-call state overhead this constraint is about, and a check that
  merely prints the numbers passes on a zero. The rest is from the vendor's own models page (shelf row
  `r-20260922-exsource-jev-web-general-003`, `docs.typesafe.ai/models`, adopted 2026-09-22):
  jev-1.13.0 is aliased `jev-latest` / `jev-preview`; input $0.042/MTok, output free;
  250k tok/s and **1200 rpm**; **64k per request and 32k for state plus the longest
  question**. Every jev call this plan makes stays under the 32k state cap — Phase 3 slices
  each body to 16000 characters in code, the pinned CLI having no flag for it
  (**d-ah-20260930-231521**) — and the worker pool stays
  under 1200 rpm. When that ceiling binds, Phase 1's local-weights alternative applies.
- G12. The same row states CJK is **not** handled equally well. The `chinese-*` rows and
  any Japanese body therefore keep their existing `ceiling` and never `raise` on a jev
  judgement alone. That is the whole remedy: **no call windows a CJK body**. The fan-out
  already asks one short facet per call, which is what windowing was for, and OR-ing windows
  against a 0.8 gate would drive the false positive per facet past a half and empty the
  zero-facet filter (**d-ah-20260930-233002**).
- G13. jev returns typed answers only. No string in any record this plan writes is
  generated by a model: a claim, a shipped-artefact name or a date is always a span that
  code sliced out of the page, with jev choosing which span. This is the shape the vendor's
  own citation-check cookbook ships (shelf row `r-20260922-exsource-jev-literature-003`,
  `docs.typesafe.ai/cookbooks/citation_check`, crawler date 2026-09-20): "exact quote
  locate in code, then Choice supports/contradicts/says_nothing with confidence gate 0.8".
  G16's wave 00 is the one place a generative model's output enters the run, and this is
  the line it may not cross. A string produced by `web-chatgpt` may become **a query** and
  may become **a URL to visit**. It may never become the value of `claim`, `why`,
  `master.shipped`, `published` or `updated` in any record. Mechanically: **wave 00 is
  never adopted** — no `run.py adopt --wave 00` is issued, and Phase 8's `wave0_unadopted`
  check fails the gate when any shelf row's `run`+`wave` pair names wave 00.
  `needs-chase: true` is *not* the enforcement: `cmd_adopt` filters on grade at
  `run.py:2239` — `if doc.get("grade") not in AB` — and never reads `needs-chase`
  (re-read 2026-09-30), so a grade-B
  wave-00 document would be adopted if adopt were called on that wave. Not calling it is
  the whole fence.
- G14. No jev-browser run may take a state-changing action. Three fences, in the order they
  are trusted, specified in `_dev/plan/exsource-jev/worker.md`:
  1. **Structural** — no worker is authenticated (G17), so a state-changing control either
     is not rendered or leads to a login wall, which the worker leaves — recording it under
     G19's drop shape, host and `skipped: needs-login`, never its URL.
  2. **Budget** — every jev-browser call carries `--max-steps`, so a worker that starts
     clicking cannot click indefinitely.
  3. **Post-hoc** — the visit record names every URL the worker loaded **and could
     legitimately open**; for a forbidden one it carries G19's host and reason instead, and
     Phase 8's `five_no_state_change` fails the gate on a login, signup, checkout or compose
     path among the URLs the worker loaded — a drop record is a refusal and is not read there.
  `<button>` stays clickable by tag name, because pagination and load-more are buttons on
  every row; an allowlist over button text was rejected (see Rejected alternatives).
- G15. When Phase 7 ends, no `active` or `partner` row in `sources.json` carries bind
  `web`, `x`, `shell` or `mixed`. Every document-adopting row is bind `jev` or bind `local`
  (`shelf`); anything that cannot be reached that way is a `stub` with a recorded
  skip-reason. **Bind `chatgpt` is the one exception, and it is the owner's decision** — said#44,
  verbatim: 「web-chatgptは削らない方が良い気がする。」 The earlier draft of this plan also
  attributed a 2026-09-23 sentence to the owner here. **That sentence is not in this grill's
  `said` record** (checked 2026-09-30 with `slots.py said --list`), so it has been removed
  rather than carried: said#44 is the whole of the owner's word on this row. The row adopts nothing: it is
  already `pointer-only: true` in the registry and G13's boundary holds it there. The grok
  code paths are **retired in Phase 10**, on the owner's word (said#74, verbatim:
  「退役で良いと思う」). An earlier draft of this constraint kept them because the
  shelf's historical rows were produced by them (measured 2026-09-22: `ls rows/*.json | wc
  -l` is 1398, of which 49 are run `r-20260922-exsource-jev`); that reason does not hold the
  code, because those rows are data already on the shelf and the code that produced them
  stays in git history. Until Phase 10 runs, nothing dispatches to them.
- G16. The run has two dispatched waves plus the chase exsource already runs inside a wave.
  - **Wave 00 — leads.** `web-chatgpt` (its own search layer, given the run's question
    loosely rather than as a crafted query) and `shelf` (local grep, no model call, no
    cost). Neither adopts a document. Both exist to yield candidate query terms and
    pointer URLs.
  - **Wave 01 — acquisition.** The jev workers, one per `active` row, all parallel, over
    `query-url`. Each row runs `main`'s original queries **plus** queries built from wave
    00's terms. Additive only: an enriched query is appended, never substituted, so a wrong
    term cannot reduce recall below what wave 01 would have had alone.
  - **Chase — inside wave 01, not a third wave.** The `partner` rows consume pointer URLs
    the wave-01 rows emitted. Under G21 this is where most adopted documents now come from:
    a `pointer-only` row's entire output is pointers.
- G17. **No worker authenticates, and no worker arrives authenticated.** Every browser this
  plan starts is anonymous. Concretely: no `--password-file`, no `JEV_PASSWORD_*` name (G14
  strips the whole prefix), no Playwright storage state file, and no login URL anywhere in
  the plan. The owner's credentials never enter any process this plan starts, and there is
  no state file for a later reader to find, copy or leak. This is what makes
  `out_of_scope`'s 「ログインや投稿など状態を変えるボタン操作」 a property of the structure
  rather than of a denylist.
- G18. **jev-browser is installed from npm, stock and pinned, and this plan patches
  nothing.** `npm i -g @jkudish/jev-browser@0.4.1` (owner's ruling, said#38, 2026-09-27:
  「クローンは残さなくてOK — G18のforkは作らない。jev-browserはnpmのstock
  @jkudish/jev-browser@0.4.1 をpinして使い、navigate.js:159 の submit を落とすpatchも入れない。」).
  The pin is load-bearing, not hygiene: the registry lists 0.4.1 as published 2026-09-20 and
  its `latest` dist-tag as **0.8.0** (`https://registry.npmjs.org/@jkudish/jev-browser`,
  checked 2026-09-28), so an install without `@0.4.1` silently invalidates every `dist/*.js`
  line number this plan cites.
- G19. **SNS is outside the agent's consideration entirely.** The rows `community-x`,
  `community-reddit`, `chinese-zhihu` and `chinese-wechat-mp`, and the two chase partners
  `community-x-chase` and `community-reddit-chase`, all move to `status: stub` with a
  recorded skip-reason. (`chinese-xiaohongshu` is already `stub`; there is no weibo row.)
  Beyond not dispatching them: **nothing a forbidden source says can be retained, and the
  fence is the write path, not the load.** Stock `jev-browser` 0.4.1 offers no hook that could
  refuse a destination before it loads and no URL per step to refuse, so every retention the
  driver makes — body, images, a video's URL and on-page transcript, every doc field, every
  `pointers/` line — passes through **one** function that **raises** on a forbidden source
  rather than returning, which is what makes it impossible rather than forbidden.
  **Forbidden is enumerable from what the package returns**, so no executor invents the
  classification: `sns_host()` matches the host against `sns-hosts.json` — on the start URL,
  on every
  emitted pointer, on `final_url`, on the URL inside each `steps[].outcome` of the package's
  own form `navigated to <url>` (`navigate.js:404`), and on each `console_events[].page`.
  Those last three are the fields of a return that name a page the browser **was on**, and
  `steps[].outcome` is among them because an in-loop landing the agent then left is a page
  `final_url` no longer shows. **A `console_events[].text` is deliberately not matched.** A
  `request_failed`'s `text` does carry `${req.method()} ${req.url()}` (`:255`) and so can
  name a redirect target `.page` does not, but nothing in the trace says whether a failed
  request was a navigation or a subresource: `navigate.js` records neither
  `isNavigationRequest` nor `resourceType` anywhere in `dist/` (grepped 2026-10-01), and
  `step` is **timing, not type** — every subresource that fails while `page.goto` waits for
  `domcontentloaded` is stamped `0` as well, and a click at a later step can begin a document
  navigation that fails. Matching `text` would therefore drop a permitted page for a failing
  embedded SNS widget, losing a primary source to protect nothing. **And it is not needed**:
  the one case where `text` is the only evidence of a destination is a goto that threw, which
  clause 2 forbids anyway for carrying no `final_url`, so that visit is discarded and its
  trace is never written. What a `text` can still leave behind on a *permitted* page is
  handled by the scrub below, not by dropping the page. The cost is stated where it falls: a
  return with no `final_url` **in which no field clause 1 still reads names a forbidden
  host** is residue — where a retained `navigated to` outcome or an event's `page` does name
  one, clause 1 matched and the host rule below puts that host in the drop — **or**
  the return carries **no `final_url`**, the one
  observable that says the package returned nothing it had loaded, needing no status list
  at all — **or**
  `status` is `stuck` and the body matches the login pattern `rows.md` already carries for
  `measure.py`'s `login-wall` verdict (`rows.md:33-34`). **Clause 3 is independent and
  load-bearing**, not a reason-selector: `stuck` breaks the step loop at `:327` into the same
  extraction as the others, so its return carries a `final_url` and clause 2 permits it. The
  login wall is forbidden by clause 3 alone, and an executor reading that clause as merely
  naming a reason would retain the wall's body, screenshot and pointers. Clause 2 tests
  `final_url` and **not a status**
  because no status partitions the two cases: `dist/navigate.js` sets six (`done` 317,
  `goal_achieved` 322, `stuck` 327, `max_steps` 424, `timeout` 282, `error` 237/467), and
  five of them `break` the step loop into the one extraction at `:425-446` that returns
  `final_url`, the page payload and the screenshot — `timeout` among them, set at `:281-283`
  when `--max-seconds` runs out. Only the catch branch returns without a `final_url`
  (`:467-478`), reached by `error` and by an aborted deadline. So **`max_steps` and an
  in-loop `timeout` are visits that happened** and their material is retained, the same
  call-limited outcome Phase 4's alternative "one `jev-browser` call exhausting
  `--max-steps` or `--max-seconds`" already keeps. This is deliberately **not**
  `worker.md:274-276`'s failure set: that one answers whether a row was fetchable, this one
  whether the package returned a page it opened, and they differ on `stuck`, `timeout` and
  `max_steps`.
  **The retained trace is scrubbed, not discarded.** `<n>.visit.json` keeps `steps` and
  `console_events` verbatim (`worker.md`), so a permitted page whose trace names an SNS URL
  would put it on disk in a file G5 places outside the run directory. Before that file is
  written, every `http://` or `https://` URL **in `console_events[].text`** whose host is in
  `sns-hosts.json` is replaced by that **bare host**, and **`steps[].detail`** is reduced the
  same way from a form that is scheme-less already: `navigate.js:383` sets `detail =
  element.description`, whose clicked-link tail `lib.js:57` writes as the href **minus its
  scheme** — 70 characters of host and path — so a forbidden host and the identifying part of
  a path reach disk in the one shape Phase 8's `http(s)://` test cannot see. A host alone is
  not a page, a medium or a pointer, and it is strictly less than the full URLs
  `api-calls.jsonl` already keeps as G14's own evidence. **The scrub reaches those two fields
  and no other.** `final_url`, a
  navigation `outcome` and an event's `page` are left exactly as the package returned them,
  because a forbidden value in any of the three means clause 1 held and the visit should
  never have been written at all — scrubbing them would erase the evidence and leave Phase
  8's check unable to fail, which is the whole point of its being a separate check. Phase 8
  therefore tests **every URL anywhere in the file** rather than a list of fields — a field
  list kept in two places is how this fence drifted before, and a bare host is not a URL.
  **The two files the package writes itself are fenced by quarantine, not by the function.**
  `--screenshot` and `--record` are paths handed to `jev-browser`, which writes the image and
  the recording *before* returning, so a start URL that redirects onto a forbidden host
  is on disk before the driver has seen `final_url`. Both paths therefore point into
  `<material>/<slug>/.pending/`, and the retention function either **promotes them by rename
  or unlinks them**: nothing a forbidden source produced survives the visit, even though the
  package wrote first. **`--record` is handed a directory and never a `.webm`**: `cli.js:75`
  routes a path ending in `.webm` through `fs.mkdtemp("jev-browser-record-")` — a *relative*
  prefix, so the raw video lands in the worker's own CWD — and `:95` copies it to the asked
  path **without unlinking the original**, leaving a forbidden source's footage outside
  `.pending/` where the function cannot reach it. Any other path is passed straight through
  as `recordDir` (`cli.js:75`) into `recordVideo: { dir }` (`navigate.js:263`), so the only
  copy Playwright writes is already inside the quarantine. All that survives a forbidden
  source is a drop record naming the **host and never the URL**, plus `landed` — a fact
  about **the worker's own action** and
  never read off `final_url`: `false` where the worker refused the URL before invoking the
  browser, `true` where it invoked it at all. The error and timeout return carries no
  `final_url` and can carry an empty `steps` (`navigate.js:467-478`), so a page reached and
  then lost would otherwise record as a refusal. **There is no route class**: the reason
  already carries what one would have said, and the reasons are exactly the three the
  clauses select — `sns`, `needs-login`, `not-loaded`. **There is no `blocked`**: a block
  page returns a `final_url` and a body, so no clause forbids it, and a reason no clause can
  select is a value the worker has no rule for writing; it gets one when a clause detects it,
  which is the open question on **d-ah-20261001-014639**. `host` is **the host the predicate
  matched** where it matched one, else `final_url`'s, else that of the URL the worker asked
  for — so a clause-1 match on a `console_events[].page` puts that host in the record even
  though the return named no `final_url`.
  `five_no_state_change` does not read this record at all, because a drop record is a
  refusal to retain and can never be the state change G14 forbids; what that check reads is
  the path of a URL the worker **did** load, which is not forbidden and so keeps its path.
  Phase 8's `four_no_sns_visited` fails the gate when a forbidden host appears in a
  `final_url`, a visit record or a pointer file, and on **any** drop record whose `landed`
  is `true` and whose `host` is in `sns-hosts.json` — **independent of the reason**, which
  is what removes any need for a precedence between them: a permitted URL can land on an SNS
  login wall and satisfy clauses 1 and 3 at once, and a reason-scoped gate would let
  whichever reason the worker happened to write decide whether the run fails. What is left
  over is a return with no `final_url` **that names no forbidden host in any field clause 1
  still reads**: nothing of it is retained, clause 2 having forbidden it, and the run cannot
  name where it went. Where an outcome or an event's `page` does name one, clause 1 matched,
  the drop carries that host and the gate fails on it. The residue stays on
  **d-ah-20261001-014639**. So a stray landing
  voids the run rather than passing quietly
  (**d-ah-20261001-014639**, **d-ah-20261001-021725**, **d-ah-20261001-024648** and
  **d-ah-20261001-025820**, **d-ah-20261001-030816**, **d-ah-20261001-031514** and
  **d-ah-20261001-032150**, **d-ah-20261001-032904**, **d-ah-20261001-034124** and
  **d-ah-20261001-034953**, the last eight correcting the spellings this paragraph now
  carries, said 73). **Every one of these tests is `sns_host()` (Phase 1) and never an `in`** —
  the clauses, the scrub, the drop record's `host` and both of Phase 8's host tests — because
  the entries are suffixes matched at a label boundary, which is what makes `www.reddit.com`
  match a `reddit.com` entry. The list starts from what `canon._x_id` already recognises —
  `canon.py:86-87`, four hosts: `x.com`, `twitter.com`, `mobile.twitter.com`,
  `www.twitter.com` (re-read 2026-09-30) — of which the **last two are dropped**, covered by
  `twitter.com` under the rule; `_x_id` keeps all four because it matches exactly, reading an
  id off a path, which is a different job. Extended to the other platforms, the list lives in
  one constant that Phase 2 writes.
- G20. **Every worker runs headless.** `dist/navigate.js:260` reads
  `chromium.launch({ headless: process.env.JEV_BROWSER_HEADED !== "1" })` (measured
  2026-09-24), so one variable is the whole switch. `JEV_BROWSER_HEADED` is in `STRIP_KEYS`,
  so a value left in the owner's shell cannot turn every worker headed, and `worker_env()`
  never sets it.
- G21. **A primary source is the venue the claimant published in themselves** — their own
  repo, release, model card, paper or official blog. Anything written *about* it by someone
  else — an explainer, a round-up, a repost — is secondary. Secondary pages are a discovery
  route and nothing else: they are followed, and what they point at is adopted, while the
  secondary page itself is not. No row carries an amateur-versus-professional field, and no
  row carries an exception that adopts a secondary page because its author happens to be the
  claimant. (Measured 2026-09-30 on the shelf: 312 rows carry `class` in the six explainer
  classes — `community-reddit` 100, `chinese-csdn` 50, `chinese-segmentfault` 50,
  `chinese-wechat-mp` 49, `chinese-juejin` 40, `chinese-zhihu` 23. Of those, **136 carry no
  `source-urls` entry off their class's platform host, and every one of the 136 is grade B —
  none is grade A**, because those rows' `ceiling` values already forbid A. Recounted
  2026-10-01, when the earlier 171 did not reproduce: 136 under that reading, 157 under the
  looser one that asks only for a single hostname, and every row of both sets is grade B, so
  the conclusion does not turn on which reading is meant. So the secondary page is
  not where the gradeable material was. The frame states the author-announcement case as
  「reddit の I built 投稿は 312 件中 2 件しか無い」; reproduced 2026-09-30 by matching
  `I built|I made|I created|I wrote|I released|I open-sourced` in each row's JSON, which
  returns those same 2 rows. A looser matcher over post-title slugs returns 8 (recounted
  2026-10-01; the earlier 7 did not reproduce). The decision
  does not turn on which matcher is right: both are single digits out of 312.)
- G22. **Two filters, applied before acquisition, and both are overridable by an owner's
  explicit item.** (a) A `code-github` repository with **0 stars** is not cloned. (b) An
  item whose newest of `published` / `updated` is older than the run's `--since` is dropped.
  Both are cheap signals rather than judgements of worth, and Phase 9 treats an owner item
  that either filter would have dropped as evidence the filter is too strong — recorded in
  the 指摘 — never as a failure. (Measured 2026-09-30 over the 329 rows with
  `class: code-github`: exactly two record a repository of 0 stars —
  `r-20260915-selftracking-ingest-code-github-004` (Whereabouts) and the same run's `-043`,
  an Ultrahuman OTel exporter whose own `master.shipped` reads "no README, no license, 0
  stars" — and **both are graded A**. That is why (a) is overridable and is scoped to
  `code-github` alone: on this shelf, star 0 has never once predicted a bad row. (b) applies
  to new acquisition only and never retroactively, because most historical rows carry no
  date at all while the newest runs do.) **Where (a)'s count comes from**: no route this plan
  allows can look a star count up — the official github endpoint, the `gh` CLI and the github
  MCP are forbidden by the API line, and `git clone` carries none — so it is read from the
  repository's own page by **one anonymous `jev-browser` load placed immediately before the
  clone**, a page rather than an API and therefore the browser's job, costing less than the
  clone it gates. **A load that returns no count keeps the item**, an unmeasured probe never
  being read as a verdict (**d-ah-20261001-015319**).
- G23. **The row-configuration change is inside this work; the 指摘-driven revision is
  not.** Writing `status`, `pointer-only` and the route's endpoint declaration into
  `sources.json` is Phase 2's deliverable and is a permanent table change, not a per-run
  switch. The owner's word for each is a bare `OK`, and what each one approved is the
  question it answered, which is where the ledger records it: **q112** — the table edits are
  inside this work and only a 指摘-driven rewrite is outside it; **q113** — the declaration
  goes on every active row whose `route` already names a public API, not only the three the
  owner listed; **q119** — the change is permanent and no per-run switch is built; **q114** —
  the owner's list is keyed to the changed table. The `OK`s are cited through those question
  ids and are not quoted as sentences. Rewriting rows *in response to* a 指摘 a run produced is outside it.
  The shelf's existing 1,398 rows are history and are not reclassified under G21.
- G24. **Relevance is judged per facet, and a facet is a span of the owner's own question.**
  A run's question is a paragraph of independent requirements, not one topic — the run Phase 9
  proves against carries **at least seven**, counted from
  `~/Projects/exsource-shelf/runs/r-20260917-attack-guards/question.json` (read 2026-09-30).
  (**d-ah-20260930-154618**: why one whole-question choice, a facet label, and a majority
  gate were each rejected, and that the **granularity** of the cut is left to the frame's
  use-and-improve loop.) Therefore:
  - `runhelp.py write-facets --shelf <s> --run <id> --spans <s:e,s:e,…> --out <file>` writes
    `{"question-sha256": <hex of question.json's question>, "facets": [[start, end], …]}` —
    ordered, disjoint, in-range character offsets into the **decoded** question, so a Japanese
    question is counted in characters and never in bytes. **A facet's text is
    `question[start:end]`, sliced by code, and there is no label**, so no string this adds is
    generated by a model and G13 needs no new clause. `--spans` is a comma-separated list of
    `start:end` integer pairs and is **the only input carrying a cut**: the writer validates
    what it was handed and never derives one, refusing overlap, reversal, out of range, and
    any run of non-punctuation characters left uncovered. The sha256 makes editing the
    question invalidate the file instead of silently shifting every offset.
  - jev is asked **one typed question per facet** and only `yes` at or above the 0.8 gate
    counts, so a question of `n` facets multiplies the per-candidate judgement calls by `n`
    — bounded by `row["candidates"]` times the nine dispatched rows, spent against G11's
    1200 rpm ceiling, and when that binds G11's local-weights alternative applies.
  - **The record carries indices, never facet text**: `facets-matched` on the doc.
  - A candidate matching **zero** facets is dropped to `filtered.jsonl` with
    `reason: "no-facet"`; one matching **one or more** is a document. **Phase 9's restoration
    is the one exception**: `jevworker.py --no-filters` suspends this fence along with G22's
    two, so an owner item the cut would have rejected still comes back as a document
    (「振り分け漏れがあれば、AIが負けたのではなく工程が情報を落としたので不合格」).
  - `facets-matched` has **three** states and they are not interchangeable: **non-empty**
    where a body was judged and matched; **`[]`** where a body was judged and matched nothing,
    legal only on a doc carrying `restored-from-filter`; **`null`** where no body was judged at
    all, the acquisition having failed, with `grade`, `material` and `primacy` `null` beside
    it. `[]` on a restored doc **is a finding** — this run's cut would not have kept a page the
    owner calls good
    (「私が見つけて今回のが見つからなかったらそれは不整合だとして原因究明を求める」) — while `null` is a
    failed fetch and is never reported as one.
  - **The facet count orders `rank` and gates nothing.** `runhelp.py write-order` sorts by
    grade `A`/`B`/`C`, then `published` descending with undated last, then the canon key
    (`_dev/plan/exsource-jev/wiring.md:651-655`, read 2026-10-01); descending
    `len(facets-matched)` enters as a **second key, after grade and before `published`**, so it
    breaks ties inside a grade and can never lift a `B` above an `A`. A restored doc's `[]` or
    `null` sorts last inside its grade.

## Rejected alternatives

An executor who cannot see the corpses will re-invent one of them mid-run. Each entry is
what it was and the sentence that killed it; where the reasoning behind a rejection was
recorded, the unit id carries it. Frame-level rejections are the grill session's,
plan-level ones were added while drafting.

**The frame's own reversals — these were live decisions, not straw men.**

- **The contest verdict: the owner searches, the AI searches, and the AI wins by matching
  or beating the owner's picks.** This was done_criteria (4) for most of the grill. Killed
  by the owner, said#64: 「そもそも私とaiを比べる,という発想自体間違っているのではないだろうか。
  協力が前提のskillにするべきではないか？」 Phase 9 measures the process instead: every owner
  item lands in 成果一致 or in the 指摘, and an item in neither fails the run.
- **The owner's list placed *before* the run, with the source rows judged against it.**
  Killed by said#62: 「めんどくさいから優良ページ判定はjevよりあとでやろうかな。設計がややこしく
  なるので.」 Because the list does not exist while the run executes, **no mechanism to hide
  it from the workers is needed and none is built**; Phase 9 checks the ordering as a git
  ancestry fact and does not attempt to check that the owner did not peek
  (**d-ah-20260930-154335**).
- **x browsed by a jev worker under a replayed session**, and its successor **x handed to
  the owner as leads before the run** (`x-leads.json`, the `LEAD-X-URL` host refusal,
  `community-x` stubbed with `skip-reason: owner-supplies-x-leads`). The first died on G17,
  the second on said#67: 「sns系はagent側から全く提案する必要がない、考える必要がないという前提
  でOK. x, reddit, zhifu, weibo, wechatなどなど.」 With it goes every pre-run owner step
  (「ownerがrun前に手を動かす工程は無くなる」). The host list survives, inverted: it was a check
  on a file the owner wrote and is now G19's check on what a worker may open.
- **Deleting the SNS rows from `sources.json` instead of stubbing them.** `status: stub` is
  the table's existing way to say "defined but not fired", and deleting them would make
  reopening the question a rediscovery.
- **A blanket ban on every API** (the frame's earlier 「jevのapi以外のapiは使わない」). Killed
  by the owner, said#49-50: 「apiをとってjevが中身を確認しそれが今回の探索と関連あるかの判定まで
  行う、は無理なの？」 The line moved from the word "API" to the declared endpoint (G1).
- **Allowing a public API only to enumerate URLs, never to read a body.** This was the
  planner's own narrowing of the owner's answer and it was retracted in front of the owner:
  `api-calls.jsonl` holds no field naming a call's purpose, so a purpose rule could not be
  checked by the one artefact that decides criterion (3) (**d-ah-20260930-154131**).
- **An amateur-versus-professional column on any row**, and **an author-announcement
  exception** that would adopt a secondary page when the poster turns out to be the
  claimant. Killed by said#47-48 and by G21's measurement: the exception would have earned
  2 rows out of 312.
- **`itch-io` as an `active` row.** Killed by the owner, said#44: 「itch-ioって最初から上がる
  候補ではない気がする..スコープが狭いし.」 The measurement agrees — 40 of its 56 shelf rows sit
  under one genre pair — so it is a row for one kind of question. It keeps its `stub`
  definition.
- **Deleting `web-chatgpt`.** Killed by the owner, said#44: 「web-chatgptは削らない方が良い気が
  する。」 Its 0 adopted rows cannot decide the question either way: the row is
  `pointer-only: true`, so it adopts nothing by construction.
- **Reclassifying the shelf's existing 1,398 rows under G21.** Named in `out_of_scope`
  (「棚の既存1398件を新しい規則で再分類すること」). They stay as they were graded.
- **Deciding by machine whether the source table covers a URL.** The owner writes the row
  name on each item. A domain-to-row matcher was tried and is not in the plan:
  `web-general`'s route is "the open web", so it matches everything and decides nothing.
- **Proving the run by comparing it to an existing exsource run** (nine metrics across an
  old run and a new one), and **the same-week baseline run** that was the comparison's
  other column. Both died with the contest: 「既存runの採用行との3指標比較は行わない」.
- **The owner's subjective 「より優れている」 as an extra criterion.** Killed in the frame:
  「ownerの主観による より優れている の上乗せ判定は入れない」.
- **Splitting the 指摘 into separate artefacts by cause** (uncovered site / filter too
  strong / row existed but missed it). Killed by 「指摘は原因別に分けず1つの成果物にまとめる」.
- **Dropping every item with no date.** Rejected on measurement: most of the shelf's rows
  carry neither `published` nor `updated`, so a hard undated-drop would discard the majority
  of what the shelf has historically adopted. G22 (b) drops what is *dated and old*.

**Plan-level rejections.**

- **jev as the A/B/C grading layer with grok keeping the search.** Killed by the owner's
  「jevのみを検索役として」: jev takes the search, not the grading.
- **A typing provider (OpenAI / OpenRouter / Anthropic / Google) so jev-browser can fill a
  search box**, and **the keyless typing fallback**. The first is a keyed API under G1. The
  second died on measurement: `@jkudish/jev-browser@0.4.1` README line 181, re-read
  2026-09-30 — "With no provider at all, typing falls back to a keyword heuristic built from
  the task text. … it is meaningfully worse" — so the fallback is a keyword guess, not a
  working search box. The query reaches the site through a `query-url` template instead,
  which is why no worker ever types.
- **OpenRouter, Cloudflare Workers AI or the Vercel AI Gateway as the jev provider.** Each
  needs its own key; G3 strips all of them and pins `JEV_PROVIDER=typesafe`.
- **`gh` CLI / github MCP for `code-github`.** Named in the constraint as forbidden. The row
  is rebuilt instead as a *read* row (said#57): it consumes repository URLs the other rows
  found, clones with `git`, and reads the working tree.
- **A Python `urllib` fetch for declared endpoints instead of `curl`.** Rejected under G2:
  an in-process fetch never reaches `api-calls.jsonl`, and criterion (3) is decided by that
  file alone.
- **Arctic Shift for login-free Reddit bodies**, **`old.reddit.com` as the Reddit surface**,
  and **a persistent logged-in browser profile for X or Reddit.** All three are moot under
  G19 — no Reddit or X row is dispatched at all — and each was independently dead: the first
  is a third-party API, the second returns "You've been blocked by network security" before
  login state is consulted (measured 2026-09-23), the third violates G17.
- **`web-chatgpt` as an ordinary search row that adopts documents.** Killed by G13: a
  generative layer's output may become a query or a URL to visit, never the value of a
  recorded field.
- **URL-based deduplication alone.** Killed by 「urlというよりも内容ベース」: two items with no
  link and no citation between them must still fold when they name the same artefact, which
  is Phase 6's whole purpose.
- **Deleting `canon.py` / `project_key` / the fingerprint dedup and letting jev do all of
  it.** Rejected on cost and determinism: the cheap exact folds stay in code, and jev is
  asked only about the pairs code cannot decide.
- **Keeping fetched material inside the shelf repo.** Killed by G5's measurement:
  `.gitignore` line 15 (`!runs/**`) means a path under `runs/` is tracked, not ignored.
- **Downloading the video file itself**, and **a screenshot as the video's サムネ.** The
  first is barred by 「動画ファイル自体は落とさない」; the second by the owner, 「サムネは必要
  ないだろうな…youtubeは正直文字起こしで十分だと思う」.
- **Reopening `video-youtube` with a browser route.** Considered once the transcript became
  the deliverable, and rejected: 「動画専用のソース行は増やさない」. Embedded video on another
  row's page is in scope; a video row is not.
- **`superagents-lab/jev-search` wholesale**, and **`browser-use/jev-ultrafast`,
  `Ying-Kai-Liao/jev-browser` or `tontoko/jev-browser` as the browser layer.** The closest
  shipped prior art was read and not adopted: each brings its own provider assumptions and
  typing path, which G1, G3 and G4 then have to be re-fought inside someone else's code.
- **A forked jev-browser build**, and **a patch dropping `dist/navigate.js:159`'s submit
  classification.** Killed by the owner, said#38 (G18).
- **A separate grok chase phase after the jev workers.** Killed by G15: nothing dispatches
  to grok, and the chase is a wave-01 partner row, not a third wave.
- **A phase that carries the improvement cycle** — re-searching outside the owner's list,
  investigating the cause of a miss, or rewriting a source row from what a run reported.
  Killed by the frame twice: 「runが出したその指摘を受けて行を書き換えるのはこの仕事の外」 was
  already in outcome, and the owner settled the rest with 「完成後、です。今回のskillにて考える
  必要はない」. No phase, field or check is added for it
  (**d-ah-20260930-155217**, which records what discharges the traceability instead).
- **A single `relevant` / `unrelated` / `cannot_tell` choice over the whole question**, its
  fourth-choice successor **`partial`**, **facets taken from the run's `--genre` list**, and
  **measuring the three-valued call's answer distribution over the shelf before choosing.**
  The first was Phase 3's first draft and the owner killed it on 2026-09-30 (「関係ありがクエリ
  によっては部分的に満たす、とかがありそうだ…むしろ部分的,ばかりになる可能性が高い」); G24 replaced
  it. All four, and why each fails on the arithmetic of a seven-requirement question rather
  than on preference, are in **d-ah-20260930-154618**.
- **An allowlist or denylist over `<button>` text** to stop state-changing clicks. Rejected
  under G14: the structural fence (no worker is authenticated) already does it, and a text
  allowlist would break pagination and load-more on every row while adding a list
  maintained per site and per language.

### Phase 1: the jev runtime and its fence

The two binaries are installed at pinned versions, the worker environment is built so that
no key but jev's can reach a worker, and every network call any of the four binaries makes
is logged. Nothing searches yet: this phase exists so that criterion (3) is decidable.

**Targets**:
- create `skills/exsource/scripts/jevenv.py` — `worker_env()`, `STRIP_KEYS`,
  `log_call()`, `fetch_declared()`, `sns_host()`
- create `skills/exsource/scripts/tests/test_jevenv.py`
- modify `_dev/plan/exsource-jev/checks/install.sh` — the pinned install
- modify `_dev/plan/exsource-jev/checks/phase1.sh` — the gate for this phase
- modify `_dev/plan/exsource-jev/local-jev.md` — the alternative, when the hosted model is
  unavailable or the rpm ceiling binds

**Interfaces**:
- Consumes: nothing from an earlier phase. From the machine: `node` ≥ 20 (G10), and the jev
  key under `TYPESAFE_API_KEY` or `JEV_API_KEY` (G3).
- Produces:
  - `worker_env() -> dict[str, str]` — the environment every later phase passes to a
    subprocess. Removes `STRIP_KEYS`, exports the jev key under both names, sets
    `JEV_PROVIDER=typesafe`, and never sets `JEV_BROWSER_HEADED`.
  - `STRIP_KEYS: frozenset[str]` — the names in G3, plus the prefix rule `JEV_PASSWORD_*`
    (G17: no worker may be handed a credential, so the whole prefix goes), plus
    `JEV_BROWSER_HEADED` (G20: one variable is the entire headless switch, so a value left
    in the owner's shell must not reach a worker). `worker_env()` writes no Playwright
    storage-state file and no login URL anywhere, which is G17 as structure.
  - `log_call(log_dir: Path, binary: str, argv: list[str], exit: int, seconds: float,
    ended_at: datetime) -> None` — appends one JSON object to `<log_dir>/api-calls.jsonl`
    with **exactly** the five keys `argv`, `binary`, `exit`, `seconds`, `ts`, in that sorted
    order, `ts` in UTC ISO-8601 with a `Z`. No sixth key, ever; Phase 8's check asserts the
    key set. `log_dir` is the run directory for a run's calls and
    `~/.local/state/exsource/measure/<YYYYMMDD>/` for `measure.py`, which runs before any run
    exists; no caller reads an ambient path. `ts` is the instant the **subprocess exited**,
    `seconds` its wall duration **alone** — no wait before it started — so a call's start is
    `ts - seconds`. `ended_at` comes from the caller, which captures the instant `wait()`
    returned; `log_call` reads no clock (**d-ah-20260930-153849**, which also records the two
    companion lines this signature corrected, both since brought into line).
  - `fetch_declared(log_dir: Path, url: str, endpoints: list[str], budget: Budget) -> bytes`
    — the **only** way this plan performs a direct GET. `log_dir` is here because it calls
    `log_call` above and reads no ambient path, and `budget` for the same reason: **a helper
    that starts a subprocess is passed the live budget and never builds one**, because a
    budget it constructed itself would start at the wrong instant
    (**d-ah-20260930-172640**). It raises `UndeclaredEndpoint` unless `url` matches one
    of `endpoints` under **G1's boundary rule** — equal, or continuing with `?`, `#` or `/`,
    compared on `urlsplit`'s scheme and `netloc` lower-cased with the path left
    case-sensitive, never a bare `str.startswith`, and refused outright when the URL carries
    a `..` segment or userinfo (Phase 2 supplies the list from the row's declaration). On a
    match it
    runs exactly
    `curl -q -g --noproxy '*' -sS --max-time 30 --fail-with-body -w '%{http_code}' <url>`
    through `log_call` — the fourth binary of G2, and the only one this plan adds — never
    `-K`, `--config` or `-L`, and with no `Authorization`, no `Cookie` and no `-u`, which is
    G1's forbidden clause enforced at the one call site. **`-g` is load-bearing, not
    tidy-up**: it turns off brace and star expansion, which is the only reason Phase 8 may
    read a logged operand as the URL requested (**d-ah-20261001-134039**); without it
    `.{.,x}/private` reaches the network as `/private`. It raises `NotOK` on any response
    status but `200`. Phase 8's gate derives its permitted option set from this argv and
    **requires** `-q` in first position and `--noproxy '*'` rather than permitting them.
    (**d-ah-20260930-153912**.)
  - `sns_host(host: str, hosts: list[str]) -> str | None` — G19's one host predicate,
    returning the entry that matched or `None`. `host` is lower-cased with a trailing dot
    stripped, and it matches an entry when it is **equal** to it or **ends with a dot plus**
    it — the same label-boundary discipline `fetch_declared` applies to a URL, and never a
    bare `str.endswith`, which matches `notreddit.com`, nor a substring test, which matches
    `reddit.com.example.org`. **Membership alone is not enough**, and this tree measures why:
    `sources.json` names `www.reddit.com` and `old.reddit.com` in `community-reddit`'s
    `route`, `www.zhihu.com` in `chinese-zhihu`'s `failure-modes` and `mp.weixin.qq.com` in
    `chinese-wechat-mp`'s `route` (read 2026-10-01), and a `reddit.com`, `zhihu.com` or
    `weixin.qq.com` entry matches none of the four under `in` — so an `in` would leave the
    fence, the scrub and the gate open on the ordinary spelling of three of the five
    platforms said 67 names. Every G19 clause, the trace scrub, the drop record's `host` and
    both of Phase 8's host tests call this and nothing else.
  - `budget(deadline_epoch: float | None) -> Budget` — the one converter from a worker's
    deadline into a per-call wall cap, so no phase decides this twice. `Budget.cap(own: int)
    -> int | None` returns `min(own, remaining - 60)` and `None` once that is not positive;
    **every subprocess a worker starts is started with the number it returns, and skipped
    when it returns `None`**, the 60 being the reserve that writes the payload. A `None`
    deadline makes `cap` the identity, which is how `measure.py` and the tests reach the same
    code. The ceilings it clamps are declared where the calls are: `jev-browser`'s
    `--max-seconds 180` and `git clone`'s **300** (Phase 4), `curl`'s `--max-time 30` above,
    and a typed `jev` call's **120** (Phase 3). The pacing wait below is bounded the same way
    but **not by its own interval**: `flock` is taken with `cap(33)`, because the holder holds
    across its `curl --max-time 30` *and* its own wait of up to 3, so a waiter capped at the
    3-second interval would time out against a lock that is behaving correctly. 33 is composed
    from those two, not chosen. The other two new figures **are** chosen ceilings, not
    measurements: **the clamp is what makes a deadline hold**, and a ceiling only decides how
    long a stalled call is waited out before the worker abandons it. When `cap` returns `None`
    or the `flock` wait expires, `fetch_declared` raises `BudgetExhausted` — declared here,
    the one exception every budget-refused call raises, so no caller invents a second name
    (**d-ah-20260930-165923**, **d-ah-20260930-172640**).
  - **Pacing, on the same function**: two calls to the same host **start** at least 3 seconds
    apart, the wait taken while holding `flock` on
    `~/.local/state/exsource/locks/<host>.lock`, held across the wait **and** the subprocess,
    with the previous call's start written inside the lock file. 3 seconds is one floor for
    all three declared endpoints. The figure is **cited, not measured here**: it is arXiv's
    published limit, and the frame forbids this session the fetch of `info.arxiv.org`.
    **What the lock reaches is this machine**, and arXiv states its limit over every machine
    under one person's control, so two machines running exsource for the same person break it
    however well each paces itself. No file in this repository can enforce that, and none
    pretends to (**d-ah-20260930-153932**, whose `unknown-then` records this reach and whose
    `retrigger` names the second machine).

**Acceptance**:
`jev config` run under `worker_env()` reports provider `typesafe` and reports the key
present; the installed `@jkudish/jev-browser` is `0.4.1`, read from the `package.json` of
the package that owns the `jev-browser` on PATH — **not** from `jev-browser --version`,
which 0.4.1 does not implement: the argument falls through to the MCP stdio server and the
command exits 0 having printed nothing (**d-ah-20260930-211740**); a `fetch_declared` call against
a URL outside the declaration list raises without a network call being made, and one
inside it appends exactly one line to `api-calls.jsonl`. Pacing is asserted as **two** properties of
one host's lines, both computed from `ts` and `seconds` and nothing else: consecutive
**starts** (`ts - seconds`) at least 3 seconds apart, **and no pair overlapping** — the later
start at or after the earlier `ts`. Both are asserted, because neither implies the other
(**d-ah-20260930-153932**). Four calls: three issued back to back, of which **one runs longer
than the interval** — a local endpoint sleeping about 4 seconds, so it is still open when the
next one's 3 seconds are up and the overlap inequality can fail — plus one issued from a
second process while the first two run, asserted against each.

**Validation**:
```
bash _dev/plan/exsource-jev/checks/install.sh   # → INSTALL-OK
bash _dev/plan/exsource-jev/checks/phase1.sh "$(mktemp -d)"   # → PHASE1-PASS
```
`phase1.sh` runs in two arms, and prints `PHASE1-PASS` only when both pass. **Offline** it
asserts: `STRIP_KEYS` covers every name G3 lists (the list
is read from this plan's G3 by the check, not retyped); `worker_env()` applied to a polluted
environment containing every stripped name returns none of them; `JEV_PROVIDER` is
`typesafe`; `JEV_BROWSER_HEADED` is absent from the result even when present in the input
(G20); no `JEV_PASSWORD_`-prefixed name survives `worker_env()` (G17);
`log_call` output parses as JSON with `sorted(keys) == ['argv','binary','exit','seconds','ts']`;
`fetch_declared` raises `UndeclaredEndpoint` for `https://export.arxiv.org/api/query-not-declared`
(the case a bare prefix test admits), for a URL whose host matches but whose scheme is
`http` where the declaration says `https`, and for a path differing only in case; and it
**accepts** `https://export.arxiv.org/api/query?search_query=x` and
`https://EXPORT.ARXIV.ORG/api/query`; and `python3 -m pytest skills/exsource/scripts/tests/test_jevenv.py` passes.
**Then, with the network**, it runs G11's recorded argv and asserts that call's three values,
as G11 states them. The two arms are one script because the phase is one deliverable; the
offline arm never touches the network and the network arm never re-asserts an offline fact.

**Escalation**:
Only if the jev key is absent from both env names — the executor must not create, request
or guess a credential, and must not print a key's value anywhere. Report the *names* checked
and stop. Everything else in this phase is reversible.

**When it does not work**:
- `node` is below 20 → install Node 20+ via the machine's existing version manager before
  the npm install; visible condition: `node -v` prints `v1x` or lower.
- `npm i -g` cannot write its prefix → install into `~/.local` with
  `npm i -g --prefix ~/.local` and put `~/.local/bin` first on the worker `PATH`; visible
  condition: the install exits non-zero with `EACCES`.
- `0.4.1` has been unpublished from the registry → **stop and escalate**, because G18 pins
  it and every `dist/*.js` line number in this plan and its companions is read against that
  version. Visible condition: `npm view @jkudish/jev-browser@0.4.1 version` exits non-zero.
  Do not silently take `latest`.
- The hosted model is unreachable, or G11's 1200 rpm ceiling binds under the full worker
  pool → run jev against local weights as specified in
  `_dev/plan/exsource-jev/local-jev.md`; visible condition: `jev classify` returns HTTP 429
  or a connection error on three consecutive attempts.
- `curl` is absent → **stop and escalate**: there is no second fetcher in this plan, and
  substituting an in-process fetch would take the call out of `api-calls.jsonl` and make
  criterion (3) undecidable. Visible condition: `command -v curl` exits non-zero.

### Phase 2: the source table's new shape

`sources.json` is rewritten once, permanently (G23). Eleven rows fire and thirteen are
`stub`s that keep their definitions. Each firing row gains a `query-url` template so no worker
types (G4), and the rows whose route already names a keyless public endpoint gain a
machine-readable `api-endpoints` declaration, which is what `fetch_declared` (Phase 1) and
criterion (3) decide against.

**The one thing this phase does not have to build.** Marking a row `pointer-only: true` is
already implemented: `run.py:1407` reads it, forces `needs-chase: true` on every document
that row produced, and `cap_unchased_grade` (`run.py:451`) drops an unchased A or B to C —
while `cmd_adopt` filters on `grade in AB` (verified 2026-09-30). So a pointer-only row's
own page **cannot** be adopted, and what its chase partner reaches is graded on its own
terms. G21 for these four rows is a table edit, not code.

**Targets**:
- modify `skills/exsource/reference/sources.json` — the 24 rows — and the pointer-only set in
  `skills/exsource/scripts/tests/test_sources.py`
- create `skills/exsource/reference/sns-hosts.json` — G19's host list, one constant
- create `skills/exsource/scripts/measure.py` — measures each `query-url` against the live
  site once, as specified in `_dev/plan/exsource-jev/rows.md`
- modify `_dev/plan/exsource-jev/rows.md` — `measure.py` in full, the per-row values, and the
  removal of `code-github`'s `query-url` (`rows.md:96`; line 95 is `literature`'s, whose
  template Phase 2 must measure as serving), which the read role above leaves without a search
- modify `_dev/plan/exsource-jev/checks/phase2.sh`

**The eleven firing rows, by role**

| role | rows | `pointer-only` | `api-endpoints` |
|---|---|---|---|
| the claimant's own venue | `literature`, `hf`, `web-general`, `code-github` | false | all but `web-general` and `code-github` |
| discovery route | `web-chatgpt`, `chinese-csdn`, `chinese-juejin`, `chinese-segmentfault` | **true** | `chinese-csdn` only |
| hand-off | `web-chase`, `api-probe` (`partner`) | false | none |
| local | `shelf` (`bind: local`) | false | none |

The thirteen `stub`s: `community-x`, `community-reddit`, `chinese-zhihu`,
`chinese-wechat-mp`, `community-x-chase`, `community-reddit-chase` (all six under G19),
`itch-io` (owner, said#44-45) — seven newly stubbed — and the six already stubbed:
`video-youtube`, `video-bilibili`, `video-bilibili-chase`, `forums`, `wikis`,
`chinese-xiaohongshu`. Every one keeps `route`, `send-shape` and `failure-modes`, and gains
a `skip-reason` naming why it does not fire.

**The three declarations**, each keyless. All three are already named in prose in that
row's existing `route`, so this phase only makes them machine-readable:

- `literature` → `["https://export.arxiv.org/api/query"]`
- `hf` → `["https://huggingface.co/api/models"]`
- `chinese-csdn` → `["https://so.csdn.net/api/v3/search"]`

**`web-general` gets no declaration**, although a keyless search endpoint would have been
permitted (said#70: 「OK.普通のaiによるwebsearchと思ってもらったらOKだと思う」, answering
q181). The candidate, `https://html.duckduckgo.com/html/?q=<terms>`, was **measured
2026-09-30 with `fetch_declared`'s own argv and does not serve this client**: three queries
each returned **HTTP 202, about 14.2 kB, zero `result__a` links**, over a body containing
`challenge` and `anomaly`. So the row carries **no `api-endpoints` entry** — no direct GET is
permitted for it and its searching is browser work like every other searching row's. It
stays one of the six rows measured below, but **its `query-url` does not survive**: the
DuckDuckGo endpoint was refuted for the browser too, so the row takes the zero-result
alternative below and its starting template becomes `https://www.bing.com/search?q={q}`
(`rows.md`'s table), measured 2026-09-30 serving **6** — `measure.py` excludes `bing.com`
and `microsoft.com` from the results it counts, so the row yields destinations rather than
the engine (**d-ah-20260930-225652**). No alternative in this phase re-admits the DuckDuckGo
endpoint; a later session that measures it serving `200` with results re-declares it as a
table change (**d-ah-20260930-154433**, which carries the three queries, the superseded
single measurement, and why a fallback state was rejected).

`code-github` gets **no** declaration: the frame names the official github endpoint and the
`gh` CLI as forbidden regardless of keylessness. Its route is rewritten to the read role: it consumes
repository URLs other rows emitted, applies G22 (a), clones with `git`, and reads the
working tree. **The owner's word here is an `OK` (said#57) to question q126**, whose text
named the problem (「gh search code は gh CLI なので不可…探す側の経路が無い」) and whose
disposition records the answer (「code-githubは読む行へ。repo urlは他の行が見つけ、git clone
して中を読む。」). said#57's own sentence is about the filters, not about this role, so it is
cited as the answer to q126 and not quoted as if it said so. `code-github` and `web-general`
are the two searching rows that end this phase with no declaration, for two different reasons
— one forbidden by the frame, one measured dead — and `web-general`'s old `web_search` route
becomes browser search, not nothing.

**Interfaces**:
- Consumes, all from Phase 1: `worker_env()` and `log_call()`, which every jev-browser
  measurement runs under and is logged through — to the measure directory's own
  `api-calls.jsonl` and never a run's, since a measurement is no run's evidence
  (`rows.md:14-27`, **d-ah-20261001-152126**); `fetch_declared(log_dir, url, endpoints,
  budget)`; `budget(deadline_epoch) -> Budget`, called here with `None` so `cap` is the
  identity (`measure.py` has no caller timeout); and `sns_host(host, hosts) -> str | None`.
- Produces:
  - `sources.json` rows carrying `api-endpoints: list[str]` (absent or `[]` means *no direct
    GET is permitted for this row*), `query-url: str | null` — a single `{q}` placeholder on
    the six searching rows, `null` on the other five, so the type itself separates a row that
    searches from one that is fed URLs — and `bind: "jev"` on every firing row but `shelf`
    (`local`) and `web-chatgpt` (`chatgpt`).
  - the **six other fields** a firing row carries, named here because Phase 4's worker
    and Phase 7's skill section read them by name and a field declared nowhere is a field an
    executor invents: `query-url-alt: str | null`, the second template step 3b tries once on
    zero candidates, `web-general`'s being its own with `+site%3A<domain>` appended;
    `jev-task: str` and `jev-task-doc: str`, the two browser task texts, the search step's
    and the document step's (`worker.md:18`, `worker.md:63`); `record: bool`, whether a
    document visit also records a video; `candidates: int`, the counted result total
    `--apply` writes from the measurement; and `wave: 0 | 1`, G16's wave **as an int**,
    which `checks/phase2.sh:68` must assert as **exactly `int`**, never by membership
    (**d-ah-20261001-122405**); `:69` and `:84` pin the value. **No row carries it yet**:
    `wave` is absent from all twenty-four in this tree's `sources.json`, and this phase is where
    it first appears — nine `1`, two `0`, `stub` free, the check reading only live rows.
    G16's `00` and `01` are the wave *directory* names, not this value. **Seven fields in
    all**, `query-url` among them (`wiring.md:623-624`'s count).
  - `sns-hosts.json`: `{"hosts": [...]}`, lower-cased host **suffixes**, each the shortest
    spelling covering its platform's subdomains, never a bare public suffix and **not
    required to be registrable**; `sns_host()` (Phase 1) is the only reader. Phase 4 drops a
    pointer whose host matches, Phase 8 fails the gate on one that was visited.
  - `measure.py --out <file> [--rows <csv>] [--log-dir <dir>]` and
    `measure.py --apply <file>`, the two commands `rows.md:11-60` carries in full and the
    **only** two: each measured row prints `ROW-OK <id> <browser-status> <result-count>`,
    `--out` writes the JSON array of measurements to `<file>` (`rows.md:28`) and `--apply`
    reads that file and writes each row's verdict into `sources.json` (`rows.md:51`). **That
    direction and not its inverse**, which would put measurement records where the registry
    lives; `--out` is required, so no invocation of either command omits its file. The middle
    field is jev-browser's **execution** status (`rows.md:31`), never an HTTP code: stock
    0.4.1 has none to give (**d-ah-20260930-214916**).
  - **Three ways a measurement is void rather than a verdict**, each a token the gate fails
    on; `rows.md` has the rule table (**d-ah-20260930-223357**, **d-ah-20260930-225652**).
    - `ROW-OFFSITE <id>` — `final_url`'s host is not the template's.
    - `ROW-INCONCLUSIVE <id>` — zero links inside a **truncated** export. A bigger
      `--max-chars` is not the remedy by itself; the levers are the export `--format` and the
      step budget, either satisfied when result links appear inside the cap.
    - The **count** decides `serves`, never the execution status; `login-wall` keeps precedence.
  - **Up to three attempts per row, stopping at the first that serves.** One browser run is
    not a measurement — `rows.md`'s window rule already runs its pair twice. A void attempt
    is retried and `ROW-EMPTY` needs all three on-host, untruncated and empty; **any other
    mixture reports the first void attempt's token**, so the rule is total. Three is a
    ceiling, not a target (**d-ah-20260930-225443**).

**Acceptance**:
`sources.json` parses, carries 24 rows, and the role table above is what it says. Each of
the **six searching rows**' `query-url` returns results for the **probe term `python`** —
not every firing row, because five of the eleven deliberately carry `null` and are fed URLs
instead. The probe term is **not** the run's subject: this gate tests that the template
returns a result list and asserts nothing about what the row holds
(**d-ah-20260930-221447**, the owner's choice among four). No firing row has `bind` in `{web, x, shell, mixed}` (G15).

**Validation**:
```
bash _dev/plan/exsource-jev/checks/phase2.sh   # → PHASE2-PASS
```
It asserts, from the file and without the network, **by name rather than by total**, so
that an unrelated row added later does not fail a phase that is still correct: the eleven
ids in the role table above are present with the `status` that table gives them, and each of
the thirteen stub ids named above is present with `status: stub` — twenty-four ids in all,
which is every row the file holds today; a row added later under some other id is not named
by this check and does not fail it. Every remaining assertion is scoped the same way — it
ranges over **those twenty-four ids**, never over the file as a whole, so one later row
cannot fail a phase that is still correct: among the twenty-four, the set with
`pointer-only: true` is exactly the discovery-route set; every `stub` has a non-empty
`skip-reason`; the six searching rows have a `query-url` containing `{q}` exactly once and
the other five (`shelf`, `web-chatgpt`, `code-github`, `web-chase`, `api-probe`) carry
`null`; no firing row's `bind` is in `{web, x, shell, mixed}`; every
`api-endpoints` entry begins `https://`; their `api-endpoints` union is a **subset** of the
three URLs above, each absent one named in `rows.md` with the status it answered, and
**`web-general` is not among the rows carrying one**; and no row on
a host `sns_host()` matches carries `status: active` or `partner`. Then, with the network,
`mkdir -p ~/.local/state/exsource/measure && python3 skills/exsource/scripts/measure.py --out ~/.local/state/exsource/measure/phase2.json --rows literature,hf,web-general,chinese-csdn,chinese-juejin,chinese-segmentfault`
prints `ROW-OK` for each of those six **with a result count above zero** and `MEASURE-OK 6`
last, the query being the probe term `python` from the Acceptance above. The out path is
absolute because `runs/` here is gitignored (`.gitignore:15`) and in the shelf **tracked**
(`!runs/**`). Six of the eleven, because only a searching row has a `query-url`:
`shelf` (`local`) and `web-chatgpt` (`chatgpt`) do not go through the browser, `code-github`
no longer searches under the read role above, and `web-chase` and `api-probe` are partners
whose `query-url` is null and which `--rows` refuses by contract (`rows.md`: exit 2
`PARTNER-NOT-MEASURABLE`). Naming any of those five would make this validation unreachable
rather than strict. The six are named rather than taken from the `--rows`-less form, whose
every-active-row count a later phase or a later session would move. A zero-result row
prints `ROW-EMPTY` and `MEASURE-OK` is not reached: without that, every template could be
wrong and the phase would still pass, since a wrong template returns 200 with no results.

**Escalation**:
None. Every change here is a file edit under git and is revertable.

**When it does not work**:
- A `query-url` returns zero results → the template is wrong, not the site. The probe term
  satisfies "a query that plainly has answers" **by construction**, which is what makes this
  alternative reachable rather than a judgment call: re-derive the template from **that
  row's own search form, never a third-party engine** — `web-general` excepted, being a
  general engine by definition (**d-ah-20260930-225652**) — and record it in
  `rows.md`. Visible condition: `measure.py` prints `ROW-EMPTY <id>` for that row **on the
  template's own host and out of an untruncated export** — the two void tokens above are
  not this case and do not select this remedy (**d-ah-20260930-223357**).
- A declared endpoint answers **any status but `200`** — `403`, a `202` challenge page — or
  answers `200` with zero extractable results, or demands a key its own docs call optional →
  **drop the declaration for that row**, record the row, URL and status in `rows.md`, and
  leave it browser-only; the Validation's union is a subset for this reason. The visible
  condition is **two-armed** because `fetch_declared` returns `bytes`: it raises `NotOK`
  carrying the status from `-w '%{http_code}'`, **or** returns `200` whose body yields zero
  items under the row's result path, logged in `rows.md` as `200 empty`. Not `measure.py`,
  which has no HTTP status (**d-ah-20260930-214916**). No key (G1).
- `so.csdn.net/api/v3/search` requires a signature parameter it did not require when the
  route was recorded → same remedy; `chinese-csdn` is `pointer-only` anyway, so losing its
  endpoint costs pointers' speed and not their existence.
- A site rejects the datacentre the run executes from → mark that single row
  `skip-reason: network-refused-from-this-host` and continue; a row that yields nothing is
  not a failure (「そのrunで何も拾わなかったソース行は誤りとしない」).

### Phase 3: the typed judgement — facets, primacy, dates, the claim span

Every decision a worker makes is one typed `jev` call returning a choice or a span, never
generated prose (G13). This phase builds the **seven** calls below and nothing else; who calls
them is Phases 4, 5 and 6. Separating them lets the judgement be tested offline against fixed
pages, with no browser and no network.

**Targets**:
- create `skills/exsource/scripts/jevjudge.py` — the seven typed calls and three helpers
- create `skills/exsource/scripts/tests/test_jevjudge.py`
- create `skills/exsource/scripts/tests/fixtures/judge/facets.json` — one cut of the Phase 9
  run's own question, so the facet arm runs against a real question and not a toy one
- create `skills/exsource/scripts/tests/fixtures/judge/` — the eight saved pages and their
  manifest, each `jev-browser`'s whole export judged on its `page.content`, every one admitted
  by `_dev/plan/exsource-jev/checks/judge-fixtures/contract.json`, which fixes each page's
  kind, row, required `primacy`, pointer floor, span shape and the three `same_artefact`
  pairs; the `README.md` beside it says why each is there and what the redaction is
  (**d-ah-20261001-000809**, **d-ah-20261001-005645**, **d-ah-20261001-005709**)
- create `_dev/plan/exsource-jev/checks/judge-fixtures/expected.json` — the oracle: one entry
  per fixture with its row, its `ceiling`, its expected facet index set and its expected letter
- create `_dev/plan/exsource-jev/checks/red-baseline.txt` — the exsource suite's 54 failing
  ids, measured before phases 4 to 9 run, with the command that measured them; Phase 10
  compares against it
- create `skills/exsource/scripts/jevredact.py` — G8's same-length fill for the three classes
  and the one key-token definition the fixture build and this phase's check both import; no
  committed code performs the redaction today (**d-ah-20261001-145102**)
- modify `_dev/plan/exsource-jev/checks/judge-fixtures/contract.json` — `cut_at` alone
- create `_dev/plan/exsource-jev/checks/phase3.sh`
- modify `_dev/plan/exsource-jev/judge.md` — the seven signatures in full, lifted out of the
  Interfaces block below, and the dataclass fields every later phase reads by name

**Interfaces**:
- Consumes: `worker_env()`, `log_call()` and `budget()` from Phase 1, and the admission
  contract `checks/judge-fixtures/contract.json`, of which this phase writes **one field** —
  `cut_at`, below — and never another; the check asserts the rest (**d-ah-20261001-145102**).
- Produces, all in `jevjudge.py`, each returning a dataclass. **Every one ends with the same
  two parameters, `log_dir: Path` and `budget: Budget`**: `log_dir` because each call logs
  itself through `log_call`, which takes it and reads no ambient path, and `budget` because
  each starts a subprocess with `budget.cap(120)`. Neither is constructed here — a budget
  built inside the helper would start its clock at the wrong instant, and a log path derived
  here would guess the run. When `cap` returns `None` the entry point raises Phase 1's
  `BudgetExhausted` rather than returning a half-filled dataclass, which is what makes the
  caller's rule a single rule (**d-ah-20260930-172640**). **Every signature in full, its
  dataclass fields and the reasoning behind each one are in
  `_dev/plan/exsource-jev/judge.md`, lifted unchanged**; the seven are:
  - `facets(question, spans, body, log_dir, budget) -> Facets`
  - `primacy(url, body, log_dir, budget) -> Primacy`
  - `dates(body, log_dir, budget) -> Dates`
  - `same_artefact(a, b, log_dir, budget) -> Same`
  - `claim_span(question, body, log_dir, budget) -> Span`
  - `shipped_span(body, log_dir, budget) -> Span | None`
  - `grade(ceiling, raise_, primacy, body, log_dir, budget) -> Grade`
- Produces, in the same module, **three helpers that make no `jev` call and take no budget**,
  because every string they return is already sliced and G13 forbids a model writing one.
  Declared here because `worker.md` step 5 calls all three and no phase named them
  (**d-ah-20260930-172658**):
  - `title_of(anchor: str | None, body: str, fallback: str) -> str` — the anchor step 3
    scored, else the body's first heading, else the canon key handed in.
  - `matched_tokens(body: str, queries: list[str]) -> list[str]` — the query tokens the body
    contains, which is the `hits:` list.
  - `compose_why(hits: list[str], claim: str) -> str` — the `why` string, at most 200
    characters (the ceiling `wiring.md` reads), built from those two and nothing else.
- Every typed call **writes its text to the subprocess's stdin, never on argv**, and slices
  it to **16000 characters** in code first. The pinned `jev` has no input-cap flag, and
  `buildClassifyRequest` returns the text as `state`, so the slice is G11's 32k state
  ceiling; stdin is what keeps a judged body out of `api-calls.jsonl`, whose argv field
  Phase 1 writes whole (**d-ah-20260930-231521**, **d-ah-20260930-231708**). It is not the
  only bound: a span call lists every sentence candidate as an option, so the question carries
  a second copy of the slice and **state plus question is what G11's 32k ceiling bounds**,
  which the Validation asserts on the longest fixture rather than the slice alone. **A second
  ceiling is the option count**: TypeSafe Choice takes at most **255** options and **nothing
  in the path enforces it**: `jevctl@0.2.3`'s `MAX_CANDIDATES` of 250 is read only by `find`
  and `rerank`, and `dist/core/ask.js` types a choice's `criteria` as `z.record(z.string(),
  entry)` with no maximum, so 255 is this plan's to hold (**d-ah-20261001-145036**).
  **Nothing windows** (G12, **d-ah-20260930-233002**). The option ceiling lands at **two**
  call sites, because two calls build one option per match and only one of them has a loop.
  `_pick_span` pops the **last** span, drops its option and reslices the state, and today
  carries the state term **alone** — `jevjudge.py:250` reads `... json.dumps(questions,
  ensure_ascii=False)) > 32000 and spans:` with no option term — so **the option count is a
  second condition this phase adds to it**: it runs until state plus question is at or under
  32000 **and** the option count — **`none` counted, added before the loop runs** — is at or
  under 255. `dates` (`:178-193`) has **no loop at all** and offers `none` plus one choice per
  ISO date in the bounded body to **both** its questions, so this phase gives it its own trim
  to the first **254** candidates in document order. A dropped tail candidate becomes
  unselectable and the judgement is made over the body the surviving options cover, which the
  state term already does unwritten: `chinese-juejin` yields **190** candidates and the loop
  keeps **175** for `claim_span` and **176** for `shipped_span`, whose `none` makes 177. The
  state term does not stand in for the option one: 300 twelve-character sentences offer 300
  options at 17504 for `claim_span` and 301 at 17475 for `shipped_span`, and 300 repetitions
  of one ISO date offer 301 per `dates` question at 27820 (**d-ah-20261001-152031**).

**Acceptance**:
Over the eight fixtures, with the network off and jev's responses replayed from recorded
transcripts: **every judgement equals its entry in `checks/judge-fixtures/expected.json`, and
that oracle satisfies `checks/judge-fixtures/contract.json`** — which fixes each fixture's
required `primacy`, the round-up's pointer floor with no image target **among the candidates
offered**, not merely among those accepted, so the floor does not rest on jev having declined
one (G8b, **d-ah-20261001-124348**), the
explainer's own repository among its pointers, the two abstracts' `None` shipped span, the
manifest's per-class counts being **provenance, not a contract** — what is asserted is that
no address, home path or key-shaped token survives any body, and that the key-token matcher
excludes a hyphen-separated word run so a heading anchor is not read as a secret
(**d-ah-20261001-130642**) — and the three `same_artefact` pairs including **how the
mid-sentence side is built**, since every committed export records `"truncated": false` and
nothing saved is a fragment: the cut falls inside the abstract's **own first sentence**, so
the fragment is asserted to **name the artefact** and to **carry no sentence terminator**,
leaving the completion as the only thing absent. The committed `cut_at` of 100 lands inside
arXiv's navigation chrome, which the call declines for a second reason entirely, so this
phase moves it to **380** — inside the abstract, past "garak" at 120 and short of the first
terminator at 442 — and **re-records that one transcript**, the only state the move
invalidates (**d-ah-20261001-141450**). **At least two letters are `A` or `B`**, the
ceiling-bound assertion alone having passed on an implementation returning `C` for every body
(`run.py:2239`). **The facet count is kept out of the letter by `grade`'s signature**, which
the Validation asserts (**d-ah-20260930-174710**). Every `claim_span` and every non-`None`
`shipped_span` satisfies `text == body[start:end]`; because identity holds for a whole-page
span too, the check also asserts **no returned span exceeds 600 characters** and that each
ends at a sentence terminator or the body's end (**d-ah-20260930-234851**). For `facets`, over the fixture cut of the Phase 9
question, every `matched` **equals by set that fixture's index list in the same oracle
file**, the transcripts being replayed. `confidence` has `len(spans)` entries on all eight.
**Two fixtures exist for the 0.8 gate alone**: a facet answered `yes` at exactly `0.8` is in
`matched`, and one answered `yes` at `0.79` and one answered `unclear` at `0.99` are not
(**d-ah-20260930-155400**).

**Validation**:
```
bash _dev/plan/exsource-jev/checks/phase3.sh   # → PHASE3-PASS
```
It runs `python3 -m pytest skills/exsource/scripts/tests/test_jevjudge.py -q` against the
replayed transcripts, then asserts the span identity on all eight fixtures by recomputing
`body[start:end]` in the check itself rather than trusting the returned `text`, then asserts
that the fixture run produced **at least one** `api-calls.jsonl` line per judgement function.
There are **seven** — `facets`, `primacy`, `dates`, `same_artefact`, `claim_span`,
`shipped_span`, `grade` — so the check asserts seven distinct calls and names which is
missing when it is not seven, and asserts the three helpers produced **no** line at all. It
asserts `inspect.signature(jevjudge.grade).parameters` is exactly `ceiling, raise_, primacy,
body, log_dir, budget` — G24's "gates nothing" enforced at the one place the count would have
to enter (**d-ah-20260930-174710**). `facets` has a floor of its own: the check counts its
lines for a single judged body and asserts **exactly `len(spans)`**. It also asserts no
line's `binary` is anything but `jev`, and asserts the positive half beside it
(**d-ah-20260930-155400**). From the replay, which sees every submitted text: for the longest
fixture the state is at most **16000** characters and **state plus question is at most 32000**,
G11's ceiling being what a span call's candidate list actually presses against; and **no
`argv` element of any line exceeds 200 characters**, the visible sign a body reached the
command line instead of stdin (**d-ah-20260930-231708**). Three corpus-wide assertions close
the escaping defect (**d-ah-20261001-124348**): **no candidate offered for any fixture
contains a backslash** — 43 of 185 did, every one an escaped underscore the URL character
class admitted — **none ends at the 16000-character boundary** while its body runs past it,
which is what offered a page that does not exist; and the image rule's yield is recomputed
rather than printed, by a second normalization written independently of the one under test,
so the rule cannot silently stop finding the 225 targets it finds today. **Three** assertions
no fixture reaches use **synthetic** input. First, 300 twelve-character sentences:
**each** span call offers exactly **255** options with the state ending at its last surviving
span's end — 255 spans for `claim_span`, 254 plus `none` for `shipped_span`. Second, a body
of 300 repetitions of one ISO date: **each** `dates` question offers exactly **255** choices,
the trim keeping the first 254 in document order — and no committed transcript moves, the
eight fixtures offering at most 4 (`chinese-csdn`'s three dates). Third, the
key-token class **imported from `jevredact.py` by both the fixture build and this check**,
asserted **on strings and not on a fixture**: it leaves a 50-character hyphen-separated word
run unblanked — `model-card`'s heading anchor is the real one — while every key shape still
is. The committed fixtures are **not** re-redacted: those two anchors stay blanked, so
`model-card`'s `body-sha256` and all of its recorded states are unchanged and the manifest's
counts stay provenance (G8). Narrowing one copy of the class leaves this check's own
`[A-Za-z0-9_-]{48,}` branch disagreeing with the redactor, which is why there is one
definition (**d-ah-20261001-145036**, **d-ah-20261001-145102**).

**Escalation**:
One. If `same_artefact` answers `cannot_tell` on the same-release pair when **both sides are
complete and sentence-terminated**, the call cannot do Phase 6's job and that is a human's
question, not a fixture's (**d-ah-20261001-005554**). Everything else, including the live
model differing from the recorded transcripts, is a finding for the alternatives below.

**When it does not work**:
- `primacy` returns `secondary` for a page plainly the claimant's own (a personal blog on a
  custom domain) → **accept it and add nothing**: a false `secondary` costs one chase that
  finds the same page again and folds to it in Phase 6.
- `primacy` returns `primary` for a round-up → re-ask **once**, with the round-up example in
  the prompt, when the body's outbound-link count exceeds 12 **and** its longest paragraph is
  under 400 characters. Both numbers are computed by code from the body.
  (**d-ah-20260930-155401**: why these two directions are guarded asymmetrically, and the
  domain allowlist and second model call that were rejected.)
- A facet's answer is `unclear`, or `yes` below 0.8 → that facet does not count as matched,
  and the candidate stands or falls on its other facets. 0.8 is the vendor's own gate value
  (G13's cookbook row).
- Every facet comes back matched on every fixture → the boundaries are too coarse to
  separate anything, which is a `facets.json` defect and not a judgement defect. Visible
  condition: `matched` has the same length as `spans` on all eight fixtures. Re-cut the
  boundaries; do not add a second model call to break the tie.
- The round-up's `points_at` comes back empty → the page is a bibliography, not a round-up of
  projects; re-acquire one naming projects by repository URL (**d-ah-20261001-005709**).
- A Chinese explainer article refuses an anonymous direct fetch (`chinese-csdn` answers a
  WAF page) → navigate the row's serving search page to a result, which is the production
  chase; when that refuses too the article comes from `chinese-segmentfault`, which Phase 2
  measured as serving (**d-ah-20261001-000809**).
- A CJK body overruns the state cap at 16000 characters → halve the slice to 8000, which is
  the one lever left now that nothing windows (G12); visible condition: the call returns the
  provider's context error.
- The hosted model's typed-output shape changes → `local-jev.md`'s local-weights path from
  Phase 1 applies; visible condition: a response that does not parse into the dataclass on
  three consecutive fixtures.

### Phase 4: the acquisition layer — one disposable worker per source

One worker per firing row, all parallel, each browsing its own site and dying when its row
is done. Because it dies, it takes everything it will ever need *while it is alive*: the
body, the images, and the transcript text already rendered on the page (G5, G6). Its eight
steps are in `_dev/plan/exsource-jev/worker.md`; this phase is the driver and its contract.

**Targets**:
- create `skills/exsource/scripts/jevworker.py` — the driver `dispatch.py` will call
- create `skills/exsource/scripts/tests/test_jevworker.py`
- modify `_dev/plan/exsource-jev/worker.md` — the eight steps, **step 7 reading the `--urls`
  file of one URL per line, not a `--pointers` array** (`:177`), the budget's placement, the
  doc keys, `tools_list`, the slug and visit record, the output contract, the fixture arm,
  **the three SNS fixtures and the trace scrub**, the `.pending/` quarantine both capture
  flags write into (`--record` a directory, never a `.webm`) and the promote-or-unlink on
  them, and the `code-github` read role's pre-clone page load that writes `stars` (G19, G22a)
- modify `_dev/plan/exsource-jev/checks/phase4.sh`

**Interfaces**:
- Consumes: `worker_env()`, `log_call()`, `fetch_declared()`, `budget()` and
  `sns_host(host, hosts) -> str | None`, the matched entry or `None` (Phase 1); the row's
  `query-url`, `query-url-alt`, `api-endpoints`, `jev-task`, `jev-task-doc`, `record`,
  `candidates` (`worker.md:42`'s shortlist bound, G24's per-row multiplier), `pointer-only`,
  `ceiling` and `raise`, plus `sns-hosts.json` (Phase 2); all seven typed
  calls and the three helpers (Phase 3, signatures in `judge.md`, **d-ah-20260930-172658**);
  `<run-dir>/facets.json` (Phase 7) as `--facets` — and, on the fixture arm, Phase 3's
  `tests/fixtures/judge/facets.json`, so no arm needs a live run to have written one.
- Produces:
  - `python3 jevworker.py --row <id> --run <run-id> --urls <file> --facets <file> --question-file <file> [--no-filters] --deadline-seconds <n> --out <file>`
    — the **URL-list form**, the same driver taking a file of one URL per line instead of a
    query file. It has three callers and is not built for one: the two `partner` rows, fed
    by `chase_prep` from `pointers/*.jsonl` (Phase 7); `code-github`, whose read role (Phase
    5) hands it repository URLs other rows found; and Phase 9's restoration, which adds
    `--no-filters` so G22 cannot drop the item the owner just named. Without it those three
    rows have no interface to call. **One call per row, not per URL** — the payload is per row,
    so a per-URL call would overwrite its own `--out`. It writes the same payload shape as
    the query form, and **no `ok` key**: that belongs to `dispatch.py`'s outer envelope.
    Without `--no-filters`, `docs` holds one entry per URL that resolved and an unacquirable
    URL contributes **nothing**, as in the query form, so `resolve()` never meets a doc whose
    `primacy` is `null`. **With `--no-filters`** — the restoration, and only it — `docs`
    holds **one entry per input URL**, an unacquirable one carrying `grade`, `material` and
    `primacy` all `null` plus `acquisition-failed: <reason>`: the same failure document Phase
    9's rule 3 defines; `worker.md` records why the two forms differ. **G19 does not collide
    with this**: the input URL is one a row or the owner declared and is therefore not the
    forbidden thing — what the fence refuses is retaining what the forbidden page said, so
    the failure document carries the input URL and `acquisition-failed`, and no `final_url`,
    body, pointer or `material` path (**d-ah-20261001-021725**).
    `skip-reason` stays for a whole-call skip and is `null` otherwise — **including when the
    step budget runs out**, every unreached URL carrying `acquisition-failed:
    step-budget-exhausted`, so **one entry per input URL holds in the budget case too**;
    `worker.md` carries what `--no-filters` guarantees and what it suspends
    (**d-ah-20260930-154523**).
  - **A candidate whose judgement the budget refuses is abandoned whole.** `BudgetExhausted`
    from any Phase 3 entry point is caught at the candidate loop and **nothing partial is
    emitted for that candidate**. Under `--no-filters` that URL returns
    `acquisition-failed: judgement-budget-exhausted`, never `step-budget-exhausted`: one URL
    was read and not judged, the other never reached. `worker.md` carries the rest
    (**d-ah-20260930-172640**).
  - **`--question-file <file>`, required on both forms.** `facets` and `claim_span` take the
    question text and `facets.json` holds only `question-sha256` and the offsets (G24), so the
    text arrives by an explicit path, and the worker exits non-zero before its first call
    unless that file's `question` hashes to it (**d-ah-20260930-172658**).
  - **`--deadline-seconds <n>`, required on both forms.** The caller's kill does not reach
    what the worker started — `subprocess.run`'s timeout kills the immediate child at `-9`
    and discards its output while the `os.killpg` beside it never fires
    (**d-ah-20261001-134100**) — so the worker holds its own deadline. **Every** subprocess
    uses Phase 1's `Budget.cap`, the typed `jev` calls and `code-github`'s clone included,
    and callers pass the effective timeout **minus 240** — **960** against `WAVE_TIMEOUT`
    1200 (`run.py:30`, `:599-601`), derived in `worker.md` (**d-ah-20260930-163609**,
    **d-ah-20260930-165923**).
  - `python3 jevworker.py --row <id> --run <run-id> --queries <file> --facets <file> --question-file <file> --deadline-seconds <n> --out <file>` — the **query form** (**d-ah-20260930-183300**: why it carries no `--wave`)
  - **`--queries` is `<dispatch-dir>/<row id>.queries.json`**, whose shape is `{"queries":
    [{"text": str, "lang": str}, ...]}` and **not** the wave plan's four-key one.
    `run.py:1314-1316` already writes it, so this form reads an existing file and this phase
    adds no writer for it (`wiring.md:496-500`).
  - **the out file is `dispatch.py`'s existing payload, not a new shape.** Read 2026-09-30:
    `REQUIRED_KEYS` (`dispatch.py:49-54`) is `source`, `docs`, `tools_count`, `tools_list`;
    `OPTIONAL_DEFAULTS` (`:60-65`) supplies `question`, `sent`, `rejected`, `skip-reason`;
    and **`ok` belongs to the outer result envelope `dispatch.py` writes, not the payload**.
  - each doc carries `DOC_KEYS` (`dispatch.py:66-75`) — `url`, `grade`, `why`, `master`,
    `terminal-url`, `needs-chase`, `published`, `updated` — plus `api` from
    `DOC_OPTIONAL_DEFAULTS`, plus **five keys this plan adds**, which Phase 7 admits by
    extending both: `primacy` (`"primary" | "secondary" | "self_primary"`), `points-at`
    (`list[str]`, empty unless `secondary`), `facets-matched` (`list[int] | None`, indices
    and **never facet text** — G24), `material` (**a path, never content** — G6,
    `~/.local/state/exsource/material/<run-id>/<source>/<slug>/`) and `stars`
    (`int | None`, written **only** by the `code-github` read role's pre-clone page load and
    `None` everywhere else, including on a load that returned no count — the one key G22 (a)
    reads, `None` and never absent where no page load produced it, **d-ah-20261001-015319**).
    `worker.md` gives each producer and empty value; the claim sentence Phase 3 sliced is
    carried in `why`, and no `claim`, `title` or `class` key is added.
  - `<run-dir>/pointers/<source>.jsonl` — one JSON object per line,
    `{"from": <url>, "to": <url>, "row": <source id>}`, written by the worker and read by
    `chase_prep` (Phase 7) and by `four_no_sns_visited` (Phase 8). This is the only pointer
    file this plan defines, and every later phase names this path.
  - `<run-dir>/visits/<source>.jsonl` — one line per navigation the driver can see,
    `{"url": <url>, "action": <str>, "ts": <iso>}`, or a drop record
    `{"skipped": <reason>, "host": <host>, "landed": <bool>, "ts": <iso>}` — **four keys
    and no route class** — with `reason` exactly one of `sns`, `needs-login` or `not-loaded`
    (G19's clause 2, the return with no `final_url`), `host` the host G19's predicate
    matched, and `landed` false where the worker refused the URL before invoking the browser,
    true where it invoked it at all: the worker's own action, never read off `final_url`.
    Any record with `landed: true` whose `host` `sns_host()` matches fails the run in
    Phase 8, whatever its reason (**d-ah-20261001-021725**, **d-ah-20261001-025820**).
    `action` is the browser operation, one of `goto`, `click`, `back` or `reload`.
    **No `method` and no `status`**: stock 0.4.1 reports neither
    (**d-ah-20260930-214916**, **d-ah-20261001-014639**); `worker.md` says what replaces them.

**The three fences this phase owns**

1. **The declared-endpoint fence.** A worker calls `fetch_declared` only with its own row's
   `api-endpoints`, all else going through jev-browser. G1, where a direct GET can happen.
2. **The retention fence (G19).** Every retention the driver makes passes through one
   function that raises on a forbidden source, so nothing it said reaches `pointers/`,
   `points-at`, the retained material or a doc. The two files `jev-browser` writes itself are
   fenced by quarantine instead: `--screenshot` and `--record` point into
   `<material>/<slug>/.pending/` and that same function promotes them by rename or unlinks
   them. The drop record names the host, `landed` and the reason, never the URL
   (**d-ah-20261001-021725**).
3. **The zero-facet fence (G24).** A candidate whose `facets-matched` is empty is not emitted
   as a doc; it is appended to `<run-dir>/filtered.jsonl` in the shape Phase 5's `filters`
   writes, with `reason: "no-facet"` — that file and not a second one. G22's **two** filters
   are unchanged: this is a third reason in the same record, not a third filter.
   **`--no-filters` suspends this fence together with G22's two** (G24) and **not** fences 1
   and 2, which are constraints on where a worker may go (**d-ah-20260930-154523**).

**Acceptance**:
A single worker run against the fixture arm (no network) produces a payload carrying all
four `REQUIRED_KEYS`, at least one doc, a material directory whose `body.txt` is non-empty,
a pointer file and a visit record. A worker whose fixture page links to `x.com` records the
`sns` skip and does not load it.

**Validation**:
```
bash _dev/plan/exsource-jev/checks/phase4.sh   # → PHASE4-PASS
```
It runs the fixture arm for three rows (`literature`, `chinese-csdn`, `code-github`) and
asserts, **counting before it quantifies** — each assertion is preceded by a non-emptiness
one, a worker returning nothing satisfying every "for all" test: the three payloads have the four
`REQUIRED_KEYS`; the three hold at least 3, 3 and 1 docs (fixture properties, not the live
web's); every doc's `material` path exists and lies outside
`~/Projects/exsource-shelf`; no doc carries a `body`, `content` or `html` key; every path is
in `~/...` form (G8); each row wrote at least one `visits/` line and **every line carrying a
`url`** carries `action` too, with `action` in `{goto, click, back, reload}` — and **no
`method`**, which stock 0.4.1 does not report and whose replacement is Phase 8's
`--no-typing` argv assertion. The drop record carries no `url`, so no `action` is asserted
of it; it is asserted against its four keys on the `x.com` record and on **the three
fixtures `worker.md` constructs**, in this phase's terms and not the gate's (Phase 8's):
the overlap fixture's drop carries `landed: true` and an SNS `host` under either reason;
neither arm of the redirect-then-throw fixture writes `<n>.md` or `<n>.visit.json`, and its
first arm's drop carries the permitted start host where its second's carries the SNS one; and
the failing-subresource fixture keeps its doc and body, the SNS host bare in both
`console_events[].text` and `steps[].detail`. The URL-list form is run
**twice** over a two-line file whose first URL is the fixture page and whose second 404s, and
both arms of the asymmetry are asserted: **with** `--no-filters` it returns `docs` of length
two -- the fixture's doc, then one with `grade`, `material` and `primacy` all `null` and
`acquisition-failed` naming the 404 -- and **without** it, length one, the unacquirable URL
contributing nothing; both with `skip-reason` null and no `ok` key. A **third** arm runs the
same two-line file with `--no-filters` and **`--deadline-seconds 0`**, and asserts `docs` is
**still length two** with **both** entries carrying `acquisition-failed:
step-budget-exhausted`, `skip-reason` still `null`, exit code **0**, the out file written,
and **that run's `api-calls.jsonl` holds no row at all** — the last fails a worker guarding
the browser and letting a typed `jev` call start anyway, and the rest fail one returning a
call-level `skip-reason`, fewer entries than input URLs, or nothing at all. `0` and not a
small positive number: a clock-timed trip is not decidable (**d-ah-20260930-163609**). The
`x.com` fixture produced one `sns` drop; `pointers/` lines fit
the three-key shape above; `api-calls.jsonl` is non-empty and names only `jev`, `jev-browser`,
`git` and `curl`. Every `code-github` doc carries `stars`, an `int` or `None`
and never absent — G22 (a)'s field, produced nowhere else (**d-ah-20261001-015319**).
`facets-matched` is asserted **by the three cases G24 defines and never universally**, told
apart **by a property of the doc, never by naming the fixture that produced it**: a doc
carrying `acquisition-failed` carries `null`,
since no body was judged — the 404 and the step-budget doc both; a doc acquired and matching
nothing carries `[]` — the no-facet page; every other doc carries a **non-empty** list whose
every index is a facet the fixture `facets.json` defines. One added `chinese-csdn` page
matching no facet checks both sides: without `--no-filters` it appears in **no** payload's
`docs` and as one `filtered.jsonl` line whose `reason` is `no-facet`, with it as the `[]` doc.

**Escalation**:
Only a `git clone` that would write outside the run's material root — the one irreversible
operation here. Everything else is a file under that root, disposable by design.

**When it does not work**:
- A page renders its body only after an interaction jev-browser will not perform → record
  `skip-reason: body-requires-interaction` and keep the URL as a pointer. Visible condition:
  `body.txt` under 200 characters on an export carrying `final_url` and no error status —
  jev-browser reports no HTTP code (**d-ah-20260930-214916**).
- A worker runs out of `--deadline-seconds` → it steps down on its own and everything it
  finished is kept, which is what the flag exists for: the caller's timeout **discards the
  output and orphans whatever the worker started** (**d-ah-20261001-134100**). The budget is
  in the two Interfaces bullets above; a partial row is normal, not an error. **Not this
  case**: a `jev-browser` call out of `--max-steps` or `--max-seconds` — one call, not a row.
- `git clone` of a repository fails (private, removed, or over a size limit) → fall back to
  reading the repository's rendered file pages through jev-browser; visible condition: the
  clone exits non-zero. Do not reach for the GitHub API (G1).
- The transcript element is present but empty → keep the video URL, drop the transcript, do
  not attempt playback (`out_of_scope`). Visible condition: the element matched, text empty.
- Two workers collide on one material slug → the slug already carries the source id; append a
  short hash of the URL. Visible condition: the directory exists before the worker writes.

### Phase 5: the primary resolution — from a secondary page to the claimant's venue

G21 turned into routing. A document whose `primacy` is `secondary` is **not** a result: it
is a route, and what it points at becomes the candidate. `self_primary` is a result, because
an arXiv abstract, a Hugging Face model card and a GitHub release are the venues the
claimant themselves published in — the domain belongs to the platform, the page belongs to
the author. This phase also applies G22's two filters, because the thing a filter must judge
is the resolved primary and not the page that mentioned it.

**Targets**:
- create `skills/exsource/scripts/primary.py` — `resolve()` and `filters()`
- create `skills/exsource/scripts/tests/test_primary.py`
- modify `skills/exsource/scripts/run.py` — one call site, between the worker's return and
  `chase_prep`, which also takes `apply_since_window`'s drop arm over (Produces below)
- modify `skills/exsource/scripts/tests/test_run.py` — the one test that pins
  `dropped-before-since.json` and the `before-since` count (`:2944-2948`)
- create `_dev/plan/exsource-jev/primary.md` — the resolution table and the self-primary
  host list, in full
- create `_dev/plan/exsource-jev/checks/phase5.sh`

**Interfaces**:
- Consumes: `primacy()` (Phase 3); a worker's docs (Phase 4); `sns-hosts.json` (Phase 2);
  and `sns_host(host, hosts) -> str | None` (Phase 1), the matched entry or `None`, which is
  how this phase tests a pointer's host — never an `in`.
- Produces:
  - `resolve(doc: dict) -> list[dict]` — zero or more candidate docs. For `primary` and
    `self_primary` it returns `[doc]` unchanged. For `secondary` it returns one doc per
    entry in `points-at`, each with `needs-chase: true`, `terminal-url` set to that entry,
    `grade` capped by `cap_unchased_grade`, and `found-via` carrying the secondary page's
    URL — the one field in which a secondary page survives, the frame keeping the discovery
    route while dropping the page (「成果に残すのは一次だけ」). A `secondary` with an empty
    `points-at` returns `[]`: a write-up that points at nothing reachable leaves nothing
    behind.
  - `filters(doc: dict, since: str) -> str | None` — `None` to keep, or the reason to drop:
    `"star-0"` (G22 a, `code-github` only) or `"older-than-since"` (G22 b, on the **newest**
    of `doc["published"]` and `doc["updated"]`, either of which may be absent). The `"star-0"`
    branch fires only on `doc["stars"] == 0`, an int the read role below writes from its
    pre-clone page load; a missing key or `None` keeps the item (**d-ah-20261001-015319**).
    Every drop is appended to `<run-dir>/filtered.jsonl` as
    `{"url": <url>, "source": <source id>, "reason": <str>, "ts": <iso>}`. All four fields
    are read by Phase 9: the `reason` separates an owner item a filter removed from one the
    run never saw, and `source` is what a restoration is grouped by
    (**d-ah-20260930-154323**).
  - **`filters` is the run's only `--since` filter.** `apply_since_window` (`run.py:268`)
    drops on `doc.get("published")` alone at `run.py:1660` and records the drop in
    `waves/NN/dropped-before-since.json`, which **no restoration reads** — `verdict.py`
    restores from `filtered.jsonl`. So a doc published 2020-01-01 and updated 2026-09-30 is
    kept by G22 (b) and then dropped by that function, with the only record of it in a file
    Phase 9 never opens. This phase's call site takes the drop over: that function keeps its
    undated count and loses its drop arm, `dropped-before-since.json` is no longer written,
    and `counts["before-since"]` is the number of `older-than-since` lines this wave's call
    site appended to `filtered.jsonl` — a number the call site has in hand. `SKILL.md:109`
    and `test_run.py:2944-2948` both pin the old shape, and are Targets of Phase 8 and of
    this phase (**d-ah-20261001-152011**).
- `code-github`'s new read role lands here: a repository URL that arrives from any row's
  `points-at` is handed to `code-github`'s worker for the clone-and-read, rather than
  `code-github` searching for repositories itself. It is handed over by the **URL-list form**
  (Phase 4) that `chase_prep` already uses for the two `partner` rows — `code-github` is fed
  the same way they are, and no second hand-off interface exists. The worker's **first** step
  on each URL is the anonymous page load that writes `stars`, before the clone G22 (a) may
  refuse (**d-ah-20261001-015319**).

**Acceptance**:
Over the Phase 3 fixtures: the round-up resolves to **one candidate per pointer that survives
G8b**, a count the check reads from the Phase 3 oracle rather than fixing — Phase 3's own
floor replaced an exact four for the same reason (**d-ah-20261001-005709**) — and itself
disappears; the explainer resolves to its repository with `found-via` naming the explainer;
the model card and the arXiv abstracts survive untouched; a `code-github` doc whose `stars`
is `0` is dropped with `filtered.jsonl` naming `star-0`; and **one whose `stars` is `None` is
kept**, which is the half of G22 (a) an unmeasured page load lands on — `None` and not an
absent key, because the producer always writes it, though `filters` tolerates both
(**d-ah-20261001-015319**).

**Validation**:
```
bash _dev/plan/exsource-jev/checks/phase5.sh   # → PHASE5-PASS
```
It asserts: no output doc's URL is a page that `primacy` called `secondary` (the resolution
is total, not advisory); every resolved doc carries either a `primacy` of
`primary`/`self_primary`, or a `found-via` whose value **is the URL of the secondary page it
came from**, asserted by identity against the fixture's own input
(**d-ah-20260930-155506**); the `filtered.jsonl` lines **whose `reason` is one of G22's two**
— the worker already wrote `no-facet` lines to the same file before this phase ran
(**d-ah-20260930-154523**) — number the input docs minus the output docs plus the round-up
expansions, computed by the check rather than asserted as a constant; no `points-at` entry
survives on an `sns-hosts.json` host (G19 again, at the second place a pointer can be born);
the two G22 drops fire on their fixtures and on nothing else; and a doc whose `published`
precedes `--since` while its `updated` follows it **survives the whole wave** — written into
`new.json`, absent from `filtered.jsonl` — which is the assertion `apply_since_window`'s own
drop arm fails today.

**Escalation**:
None. Every drop is recorded in `filtered.jsonl`, so nothing this phase discards is
unrecoverable within the run.

**When it does not work**:
- A `secondary` page's `points-at` names the aggregator's own search page rather than an
  artefact → drop that entry; visible condition: the URL matches the row's own `query-url`
  host and path prefix. This is the common failure on round-ups and it costs nothing.
- The same primary is reached from six secondaries → all six `found-via` values are kept on
  the one document as a list, and Phase 6 folds the duplicates. Do not deduplicate here;
  the merge is where folding is tested.
- `filters` would drop an item the run has no other route to → it is still dropped, and
  `filtered.jsonl` is the record. G22 is deliberately overridable **by an owner item in
  Phase 9**, not by the run second-guessing itself mid-flight.
- A repository has no star count on its page at all → treat as *not* 0 and keep it; the
  filter fires on a measured 0, never on a missing value. Visible condition: the count
  element is absent.
- `--since` is not set on the run → G22 (b) does not fire, and only the star filter applies.

### Phase 6: claim-level merge — folding by what is said, not by where it lives

`canon.py` already folds two records that share a key or a project fingerprint. It cannot
fold two records with no link and no citation between them that nevertheless describe the
same artefact — which is criterion (1), and the one thing the frame asks the merge to prove.
The four stages, the fixture and the two record shapes are specified in full in
`_dev/plan/exsource-jev/merge.md`.

**Targets**:
- create `skills/exsource/scripts/merge.py` — the run-level stage
- create `skills/exsource/scripts/tests/test_merge.py`
- modify `_dev/plan/exsource-jev/merge.md` — the four stages, the fixture and what each
  cluster proves, `merge.json` and `merge.cluster` in full
- create `_dev/plan/exsource-jev/checks/merge-fixtures/expected.json` — the oracle, kept
  outside any file this phase rewrites
- modify `_dev/plan/exsource-jev/checks/phase6.sh`

**Interfaces**:
- Consumes: the resolved docs of every row (Phase 5); `canon.key()` and `project_key()`,
  unchanged; `jevjudge.same_artefact(a: str, b: str, log_dir: Path, budget: Budget) -> Same`
  (Phase 3) for the one question code cannot answer, taking the live budget from Phase 1's
  factory, never building one (**d-ah-20260930-172640**). **This stage is the only
  reader of the material Phase 4 left on disk** — 「残した材料を読むのは統合判定のjevだけ」 — so
  when two documents must be compared by what they say, `merge.py` opens their `body.txt`
  from the material root and passes the text to jev. It never returns that text to `main`
  (G6): what leaves this stage is a cluster of URLs.
- Produces:
  - `python3 merge.py --run <run-id> --out <run-dir>/merge.json`
  - `merge.json`: `{"clusters": [{"members": [url, ...], "representative": url,
    "folded-by": "key"|"project"|"jev", "found-via": [url, ...], "independence":
    {"pairs": [{"a": url, "b": url, "shared-links": [url, ...],
    "cites": [[from, to], ...]}, ...]}}], "unmerged": [url, ...]}`.
    The `independence` block is what criterion (1) is decided from, and it is recorded **per
    pair** because the criterion is: **one entry per unordered pair of `members`, every pair
    present**. A pair's `shared-links` is the intersection of those two members' outbound
    links; its `cites` is every direction in which one of the two names the other's URL.
    Neither cluster-level form can answer it, and the two fail in opposite directions: three
    members linking out to `{p,q}`, `{p,r}` and `{q,r}` share a source in every pair and
    intersect in nothing, while three linking out to `{p}`, `{q}` and `{p}` hold an
    independent pair and union to `{p}` — and it is the second that costs a passing run
    (**d-ah-20261001-151952**). Phase 8 reads those entries and never re-opens a page.
  - the representative is always the member with the strongest primacy — `primary` or
    `self_primary` over anything else — so a cluster never elects a route as its result.
    `found-via` is the union of the members' routes, which is how a discovery path survives
    a fold without the secondary page surviving it.
- The `jev` fold runs only on pairs that `canon` left apart **and** that share at least one
  content signal computed by code (a shipped-artefact name, a repository owner, an author
  surname). Asking about every pair is quadratic and was never affordable at G11's rates.

**Acceptance**:
On the fixture: two documents with no shared URL, no citation of one another and different
titles, both describing the same release, land in one cluster with `folded-by: "jev"`, and
the representative is the one whose primacy is highest. Two documents about genuinely
different releases by the same author stay apart.

**Validation**:
```
bash _dev/plan/exsource-jev/checks/phase6.sh   # → PHASE6-PASS
```
It runs the merge over the fixture and asserts each cluster lands as expected — membership,
`folded-by`, representative, and the `independence` block. Two clusters are asserted, not
one: the criterion-(1) cluster, whose one pair entry has `shared-links` and `cites` both
empty, **and** a second cluster whose two members genuinely share an outbound link and cite
each other, whose pair entry's two lists the check asserts are non-empty and equal to the
expected values.
**The expected clusters live in `checks/merge-fixtures/expected.json`, not in `merge.md`**,
which this phase modifies; they are changed only with a stated reason.
(**d-ah-20260930-155506**, which records both the must-fail second cluster and why the oracle
sits outside a file the phase rewrites.)

**Escalation**:
None.

**When it does not work**:
- The `jev` fold merges two distinct releases → tighten the gate, not the model: require
  **two** code-computed content signals rather than one before the pair is asked. Visible
  condition: a fixture cluster with more members than `merge.md` states.
- Pair count exceeds what G11's rpm allows → cluster by the code signal first and ask jev
  only about the largest cluster's pairs; visible condition: the projected call count
  exceeds 1200 for the run.
- Two members tie on primacy → break the tie by earlier `published`, then by shorter URL.
  Deterministic, so the fixture stays stable.

### Phase 7: wiring — the wave order, the jev bind, and the terms lift

Everything built so far is reachable only by hand. This phase puts it in the run: the `jev`
bind becomes a thing `dispatch.py` can dispatch, the waves run in G16's order, and wave 00's
terms are lifted into wave 01's queries. The edits are enumerated file by file and line by
line in `_dev/plan/exsource-jev/wiring.md`.

**Targets**:
- modify `skills/exsource/scripts/run.py` — the wave order and the nine edits, the ninth
  being the `--urls` file nothing wrote, at **both** sites that feed a URL-fed row:
  `chase_prep`'s, and the probe's own at `run.py:1573-1577`, which builds
  `api-probe.pointers.json` and calls `run_dispatch` directly rather than through
  `chase_prep` (**d-ah-20260930-184701**)
- modify `skills/exsource/scripts/dispatch.py` — the `jev` bind, the worker invocation, the
  result normalisation, `--run`, and the dead kill at `:584-591` (**d-ah-20261001-134100**)
- modify `skills/exsource/scripts/tests/test_run.py` — `test_chase_dispatches_run_concurrently`
  mirrors `run_dispatch`'s parameter list and forwards it positionally, so it gains `--run`'s
  parameter with it
- create `skills/exsource/scripts/jevterms.py` — the wave 00 → wave 01 term lift
- modify `skills/exsource/SKILL.md` — the sentences that change
- modify `skills/exsource/templates/study.md` — it still carries 「## SNS で話題の project」
  and `{{sns_items}}` at lines 17 and 19 (read 2026-09-30). Under G19 no row produces an SNS
  item, so the section and its placeholder are removed
- modify `_dev/plan/exsource-jev/checks/study-fixtures/` — the fixtures for that template
- create `skills/exsource/scripts/runhelp.py` — write-order, write-queries, write-study,
  write-facets
- modify `_dev/plan/exsource-jev/wiring.md` — all of the above in full
- modify `_dev/plan/exsource-jev/checks/phase7.sh`
- create `_dev/plan/exsource-jev/checks/jevterms-fixtures/` — the lift's own `--wave0`

**Interfaces**:
- Consumes: `worker_env()`, `log_call()` and `budget()` (Phase 1) — the first is the
  environment `dispatch.py` hands every jev worker, the other two are what `jevterms.py`'s
  own typed calls take, since it starts `jev` itself; the row's `bind` and its `wave: 0 | 1`
  **as an int** (Phase 2), which is what the wave-0 predicate here reads; `jevworker.py`
  (Phase 4), `primary.resolve` and `primary.filters` (Phase 5), `merge.py` (Phase 6).
- Produces:
  - `BIND_TOOLS["jev"] = "jev_browser"` — the jev worker's only tool is the browser, so the
    declared-endpoint fetch is a `curl` subprocess under `fetch_declared` (G2), never a tool
    the model may reach for (**d-ah-20260930-153912**).
  - **`dispatch.py` gains `--run <id>`, and `run_dispatch` the matching parameter.** It holds
    no run id today — its parser declares eleven options and not one of them is a run
    (`dispatch.py:982-992`), and `run_dispatch` passes none (`run.py:562-601`, both read
    2026-09-30) — so the worker's `--run` and the `--question-file` below both rested on a
    value this process does not have. It is **carried, never sliced out of `--out` or
    `--cwd`**, which is the rule Phase 4 already states for the worker: a run is named, not
    derived from a path. One parameter reaches all three dispatch paths — the ordinary, the
    chase and the probe (`run.py:1577`) — because each goes through `run_dispatch`
    (**d-ah-20260930-174724**). **One test pins that parameter list by duplicating it** and
    is in Targets for it: `test_chase_dispatches_run_concurrently`
    (`test_run.py:2412-2439`) monkeypatches `run_dispatch` with a stand-in that re-declares
    all ten parameters and forwards them positionally, so a parameter added here and not
    there fails the wave inside a thread (**d-ah-20260930-183300**).
  - **The worker invocation passes `--question-file`** as
    `<shelf>/runs/<run-id>/question.json`, which it can now name,
    and **computes and passes `--deadline-seconds`**: the
    effective timeout it already resolves (`run.py:599-601` — `EXSOURCE_TIMEOUT` or
    `WAVE_TIMEOUT`, clamped to `WAVE_TIMEOUT` when under 1) **minus 240**. No caller is
    trusted to derive it, because the timeout is dispatch's own number. An
    `EXSOURCE_TIMEOUT` at or below 300 therefore yields a worker that starts nothing, writes
    an empty payload and exits 0 — the honest reading of a caller that left it no room, and
    visible as `docs: []` with the budget named in `skip-reason`
    (**d-ah-20260930-165923**).
  - `run.py new` writes wave 00's `queries.json`; **`run.py wave --shelf <s> --run <id>`
    takes no wave number** — `next_wave_to_run` picks it from which waves already hold a
    `new.json` (`run.py:1045-1053`, read 2026-09-30), so the first call is wave 00 and the
    second is wave 01 and this phase adds no flag. Wave 00 dispatches `web-chatgpt` and
    `shelf`; then `runhelp.py write-queries --wave 01 --out <base>` writes wave 01's base query
    file and `python3 jevterms.py --wave0 <run-dir>/waves/00 --question <text> --base <base>
    --log-dir <run-dir> --out <file>` lifts terms into it — each row's original queries
    **plus** the lifted terms
    — and `run.py queries --shelf <s> --run <id> --wave 1 --file <file>` installs it (the
    existing subcommand, `run.py queries --help`). `jevterms.py` takes no `--shelf` and no
    `--run` — it is named its inputs, as `wiring.md` specifies — but it **does** take
    `--log-dir`, because it asks `jev` one typed question per candidate term
    (`wiring.md:320-322`) and criterion (3) is decided from the run's own `api-calls.jsonl`,
    which a tool holding no run id cannot name (**d-ah-20261001-152126**). The lifted
    items are appended in **first-seen term order**, the extractors applied in the order
    `wiring.md` lists them, so the three-times-base cap truncates deterministically and the
    fixtures below can assert the result exactly rather than only its length.
    `runhelp.py write-facets --shelf <s> --run <id> --spans <s:e,s:e,…> --out
    <run-dir>/facets.json` writes G24's cut of this run's question **before the second
    `run.py wave`**, since every worker takes `--facets`. **`--spans` is where main's
    boundaries enter, and it is the only input that carries a cut**: a comma-separated list
    of `start:end` integer pairs, character offsets into the decoded question, which the
    writer validates and never derives — it opens `question.json` for the text and its
    sha256 and reads nothing else (**d-ah-20260930-154618**). It exits non-zero rather than
    writing a file whose spans overlap, run backwards, fall outside the question, or leave
    any of its non-punctuation characters uncovered.
    The second `run.py wave` then dispatches the
    **six searching rows** in parallel over the query form, then `chase_prep` (which reads
    `pointers/*.jsonl` from Phase 4), then the **three URL-fed rows** — `web-chase`,
    `api-probe` and `code-github` — over the URL-list form. Six plus three is the nine jev
    rows; the split is by which form feeds them, and the second group cannot start before
    `chase_prep` because its input is what the first group emitted.
  - **Three run files later phases consume, all produced here and nowhere else:**
    - `<run-dir>/waves/01/new.json` — the run's result set, one entry per resolved doc,
      carrying the doc keys Phase 4 lists and no page text (G6). It is wave-scoped because
      `run.py` already writes and reads it that way (`wave_path(rd, n) / "new.json"`,
      `run.py:1673` and `:2217`, read 2026-09-30) and this phase does not move it; wave 00
      adopts nothing (G13), so wave 01's file is the whole result set. Phases 8 and 9 both
      read it, and `adopt --wave 01` is the call that sees it.
    - `<run-dir>/main-reads.jsonl` — one line per file the main session opened **through
      `run.py`'s file helper** during the run, `{"path": <~-form path>, "ts": <iso>}`. Main's
      whole input surface is **three files** — `new.json`, `verdict.json` and
      `table-gaps.json` (Phase 9) — and `two_main_unread` asserts all three of: (a) no doc in
      `new.json` or `restored.json` carries a `body`, `content` or `html` key; (b) no file
      under `~/.local/state/exsource/material/` is referenced by any of those three other
      than as an opaque path string; (c) `main-reads.jsonl` names no path under that root.
      (a) and (b) carry the criterion whatever any process did; (c) corroborates
      (**d-ah-20260930-154219**).
    - `run.py new --print-id` — writes the minted run id to stdout and nothing else, so a
      check can bind `$RID` instead of guessing at the newest directory (G7).
    - `<run-dir>/frozen.json` — `{"run": <run-id>, "frozen-at": <iso>}`, written by **one new
      run-level subcommand, `run.py freeze --shelf <s> --run <id>`** and nothing else; Phase
      9's Validation calls it **before** `git add runs/<run-id>`, and it carries no commit
      sha — Phase 9 recovers that from git (**d-ah-20261001-145145**).
  - `DOC_KEYS` and `DOC_OPTIONAL_DEFAULTS` in `dispatch.py` are extended to admit **eight**
    new keys — a missed one is rejected at validation with no other symptom: `primacy`,
    `points-at`, `material`, `facets-matched` and `stars` from Phase 4; `found-via` from
    Phase 5; `restored-from-filter` and `acquisition-failed` from Phase 9. The last four
    default to `None` in `DOC_OPTIONAL_DEFAULTS`, being absent on almost every doc; `stars`
    on every row but `code-github`, so `filters` keeps a missing one (**d-ah-20261001-015319**).
  - **`run.py` no longer reads any owner-supplied lead file.** The `x-leads.json` path, the
    `LEAD-X-URL` host refusal at the top of `cmd_wave`, and every mention of an owner step
    before the first wave are removed — 「ownerがrun前に手を動かす工程は無くなる」. The host
    list they used survives as `sns-hosts.json` (Phase 2), consumed by Phases 4 and 5.

**Acceptance**:
`python3 run.py new --shelf <s> --question <q> --target <t> --genre <g> --since <d>` — all
four required arguments, as `run.py new --help` gives them (read 2026-09-30) — followed by
both waves completes on the fixture arm with no network, producing `new.json`, `merge.json`
and `api-calls.jsonl`, and no grok or codex process is started at any point.

**Validation**:
```
bash _dev/plan/exsource-jev/checks/phase7.sh   # → PHASE7-PASS
```
It asserts: every line this phase adds to `SKILL.md` and to the scripts is English, with
only `templates/explain.md`, `templates/qa.md` and `templates/study.md` keeping Japanese
headings (G9), checked by scanning the diff's added lines for CJK outside those three paths;
`BIND_TOOLS` maps `jev`; **the dispatched fixture worker's argv carries `--run` with that
run's own id and `--question-file` with a path that exists**; a fixture-arm full run reaches the end **with `code-github`,
`web-chase` and `api-probe` each invoked through the URL-list form at least once, each with a
`--urls` file whose lines are exactly the URLs that row was owed — `chase_prep`'s
`pointers/*.jsonl` entries for the two `partner` rows, `web-chase` and `api-probe`, and the
repository URLs other rows emitted for `code-github` — and each writing at least one doc to
its `--out`**, asserted by comparing those files against what the earlier rows recorded
(**d-ah-20260930-155506**); wave 00 is
dispatched before wave 01 and is never adopted (G13); `write-facets` exits non-zero on each
of four bad `--spans` values — overlapping, reversed, out of range, and leaving a run of the
question's characters uncovered — and zero on the good one, and every doc in `new.json`
carries a non-empty `facets-matched` whose every index is a facet `facets.json` defines
(G24); `write-order` puts **descending `len(facets-matched)` immediately after grade** (G24),
asserted on two equally graded docs whose facet counts and publication dates disagree;
**every** wave-01 row carrying a query list holds every one of that row's original queries —
all **six** searching rows, because the lift is applied per row (the comparison is set
containment, not equality, since the lift appends) — **and at least one term occurring only in
wave 00's documents appears in the wave-01 list**; the three URL-fed rows have none to check;
after `runhelp.py write-study` the wave-01 guide contains **no `{{`** and
`gate.py check study_present` prints a **non-zero** wave count, the check passing vacuously
as `PASS waves 0` when no wave qualified; `grep -rn "x-leads" skills/exsource/` returns
nothing; and the process table recorded during the run names no `grok` and no `codex`.

`phase7.sh` also runs `jevterms.py` alone, because the arm above checks the lift is
**wired**, not what it lifts. **Sixteen fixture runs**, each over its own `--wave0`, each
asserting that `shared` **begins with `--base`'s items, in order and byte-identical**, and
each asserting its added items — everything after that prefix — by **set equality** against
a named expectation, never containment. jev is stubbed `yes` at 0.9 unless the run says
otherwise. The sixteen are **four coverage runs**, one per extractor `wiring.md` fixes; **six
place runs**, one per place the lift reads (`title`, `url` and `why`, each in `new.json` and
in `dispatch/web-chatgpt.json`); **two partial runs**, one file present and then the other;
**one rejection run**, five strings that must not appear anywhere in the output — a
2-character hit, a 61-character one, a token of `--question`, one the stub answers `no` to,
one it answers `yes` to at 0.7; **one boundary run**, `yes` at exactly `0.8` survives and
`unclear` at `0.99` does not; **one cap run**, a one-item `--base` against four surviving
hits, so `shared` is the base item plus the first two in term order; **one absent run**, both
files missing, output equal to `--base`. `wiring.md` builds them case by case — each run's
`--wave0` files, its `--base` and its expected additions.
(**d-ah-20260930-155610**: set equality over containment, what each kind fails, the cap.)

Every run also asserts `wave` is `1` and that `site`, `probe-sites` and `since` are absent,
the three shapes `cmd_queries` dies on (`run.py:1126-1142`).

**Escalation**:
Only `run.py adopt`, which writes to the shared shelf — that is the irreversible operation,
and the executor runs it only as Phase 9 directs, staging by pathspec (G7).

**When it does not work**:
- Wave 00 returns no terms → wave 01 runs with `main`'s original queries alone. This is the
  designed degradation, not an error: the lift is additive.
- A jev row throws inside the pool → the pool records that row's `skip-reason` and the other
  rows finish. One dead row is not a dead run.
- `dispatch.py`'s normalisation rejects the worker's out file → the shape is
  `dispatch.py:49-54`'s `REQUIRED_KEYS` plus `:66-75`'s `DOC_KEYS` (re-read 2026-10-01;
  `:60-65` is `OPTIONAL_DEFAULTS` and is not the contract); Phase 4's fixture asserts it, so
  re-run Phase 4's check before touching `dispatch.py`.
- The parallel pool saturates G11's rpm → lower the pool width; the rows are independent, so
  width is a throughput knob and nothing else. Visible condition: HTTP 429 from jev.

### Phase 8: the gate checks and the skill's own words

The gate is what makes criteria (1) to (3) decidable from the run's own files. **None of
these six checks exists yet**: `gate.py` today carries `check_class_coverage`,
`check_wave_records`, `check_study_present` and their siblings (read 2026-09-30), and a grep
of that file finds none of the six names below. This phase writes all six, and their exact
predicates go in `_dev/plan/exsource-jev/wiring.md`.

**A rename happens first, and the order matters.** The old plan's Phase 8 check becomes
Phase 9's, and the old Phase 7b check becomes this phase's. Run them in this order or the
first move overwrites the second's target:
```
git mv _dev/plan/exsource-jev/checks/phase8.sh  _dev/plan/exsource-jev/checks/phase9.sh
git mv _dev/plan/exsource-jev/checks/phase7b.sh _dev/plan/exsource-jev/checks/phase8.sh
```
`checks/study-fixtures/run.py` names both scripts in code — line 54 builds its block map
from `phase7.sh` and `phase8.sh`, line 57 compares the two, line 59 reads `phase8.sh` (re-read
2026-10-01) — so it is a Target of this phase and its three references move to `phase9.sh`
in the same commit as the rename. A rename without that edit leaves it comparing the STUDY
block of `phase7.sh` against a script that no longer contains one.

**Targets**:
- modify `skills/exsource/scripts/gate.py` — the six new checks
- modify `skills/exsource/SKILL.md` — the criteria, and `:109`'s since sentence (Phase 5)
- modify `_dev/plan/exsource-jev/wiring.md` — the six checks in full
- rename then modify `_dev/plan/exsource-jev/checks/phase8.sh` (was `phase7b.sh`) — the
  modify includes its success token, which reads `PHASE7B-PASS` before the rename and is
  what this phase's Validation asserts (**d-ah-20260930-183700**)
- create `_dev/plan/exsource-jev/checks/gate-fixtures/expected.json` — the oracle: one
  entry per fixture run, naming the check it must fail and the clause it isolates, or
  naming none where the run must pass all six
- modify `_dev/plan/exsource-jev/checks/study-fixtures/run.py` — the three references
- modify `_dev/plan/exsource-jev/checks/stub-jev-rows.py` — it stubs the SNS rows now

**Interfaces**:
- Consumes: `api-calls.jsonl` and `sns_host(host, hosts) -> str | None`, the matched entry
  or `None` (Phase 1), `sources.json`'s `api-endpoints` (Phase 2),
  `sns-hosts.json` (Phase 2), `visits/*.jsonl`, `pointers/*.jsonl` and the per-page exports
  `<material>/<run-id>/<source>/<slug>/<n>.visit.json`, which carry `final_url` and which G5
  places **outside** the run directory (Phase 4, `worker.md:268-270`),
  `merge.json` (Phase 6), `<run-dir>/main-reads.jsonl` and `<run-dir>/waves/01/new.json`
  (Phase 7), and `<run-dir>/restored.json`, which `two_main_unread` reads **when the file is
  there** and which only a Phase 9 restoration ever writes. That is not a backwards
  dependency: the file is optional input to a predicate, Phase 8 is written, validated and
  accepted without it, and what Phase 9 adds is a second invocation of the finished
  `gate.py`, not a change to it.
- Produces: `python3 gate.py all --shelf <shelf> --run <run-id>` → `verdict.json` — the
  existing CLI unchanged (`gate.py all --shelf SHELF --run RUN`, `gate.py --help` read
  2026-09-30); this phase adds checks inside `all`, not a new entry point. One object per
  check with `pass: bool` and the evidence it read. **Six** objects, named exactly as written here and
  in every other phase that refers to them — three criteria and three constraint gates.
  **`gate.py` writes only the six keys it authors** and preserves every other top-level key
  already in `verdict.json` byte-identical, because Phase 9 runs it a second time after
  `verdict.py` has added `four_picks` and `reconciliation` to the same file, so a
  whole-file rewrite would delete the criterion the fourth report row reads. The checks:
  - **`one_merge_independent`** — criterion (1). At least one `merge.json` cluster has
    `folded-by: "jev"` and **one `independence.pairs` entry** (Phase 6) whose `shared-links`
    and `cites` are both empty. The check reads that recorded evidence; it does not re-open
    pages to establish it. A cluster whose `pairs` does not cover every unordered pair of its
    `members`, or an entry missing either key, fails the check, because an implementation
    writing empty lists unconditionally would otherwise satisfy criterion (1) without
    comparing two pages. Phase 8's fixtures include a cluster whose only pair shares a link.
  - **`two_main_unread`** — criterion (2). `<run-dir>/main-reads.jsonl` exists and names no
    path under `~/.local/state/exsource/material/`, and no doc in `new.json` — **nor in
    `restored.json`, when Phase 9 has written one** — carries a `body`, `content` or `html`
    key. The second file is named because a predicate scoped to `new.json` alone would pass
    a restored doc full of page text; Phase 7 names both files for the same reason.
  - **`three_no_foreign_api`** — criterion (3). `api-calls.jsonl` **exists and is non-empty**
    — an empty log satisfies every "for all" test — and **every** line satisfies one of two
    clauses: its `binary` is one of `jev-browser`, `jev`, `git`; or its `binary` is `curl` and
    its `argv`, read left to right **from `argv[1]`** (`argv[0]` is the binary itself), (a)
    **begins with `-q`** and **carries `-g` and `--noproxy` with the value `*`**, (b) carries
    **no option token outside** `-q`, `-g`, `--noproxy`, `-sS`, `--max-time`,
    `--fail-with-body`, `-w` — the token set of `fetch_declared`'s one argv and nothing else,
    `-L` included in the exclusion — (c) holds **at least one** operand, and (d) has **every**
    operand match a declaration under G1's boundary rule. Parsing: a `-` token is an option;
    `--max-time`, `--noproxy` and `-w` each consume the token after them as their value, and
    **that value is checked at every occurrence, not just the first** — `--noproxy`'s must be
    `*` and `-w`'s must be `%{http_code}` each time either appears. curl settles a repeat by
    the last one ("If --noproxy is provided several times, the last set value is used", and the
    same sentence stands at `--max-time` and `--write-out`; `man curl` on curl 8.7.1, read
    2026-09-30), so a clause met by one `--noproxy '*'` would admit an argv whose effective
    setting is a later `--noproxy example.com`. Checking every occurrence is deliberately
    stricter than curl's precedence, and `fetch_declared` emits each option once.
    `--max-time`'s value is unconstrained — (3) is about where a request goes, not how long.
    Every other token is an **operand**, and an operand is **parsed, not scanned**: split
    with `urlsplit`, matched on scheme and **`netloc`** lower-cased so an undeclared port or
    userinfo is a violation, the path case-sensitive, and refused outright on a `..` segment,
    which `curl` normalizes with globbing on or off. **`-g` is why there is no glob rule**:
    without it `.{.,x}/private` is requested as `/private`, with it `search_query=all:*` is
    requested verbatim (**d-ah-20261001-134039**). Two consequences are intended: a permitted
    public-API call **appears in the log and is not a violation**, the declaration may belong
    to **any** row, and the log records no calling row. A request that never passed the log
    is not proven absent (「ログを通らない通信までは証明しない」) — a log's limit, not a hole. `-q`'s
    **position** is part of the rule: it suppresses the default config file only "if used as
    the first parameter on the command line" (`man curl` at `-q, --disable`, curl 8.7.1, read
    2026-09-30), so a later `-q` would admit a call `.curlrc` had altered — which is why (a)
    reads **begins with**, the oracle isolating each falsifiable part of it separately
    (**d-ah-20260930-154131**, **d-ah-20260930-201041**).
  - **`four_no_sns_visited`** — G19. No `visits/*.jsonl` entry's **`url`**, no
    `pointers/*.jsonl` line's `to`, no `merge.json` member, and **no `http(s)://` URL
    anywhere in any `<n>.visit.json` under `<material>/<run-id>/`** — every URL in the file
    and not a field list — has a host `sns_host()` matches, **and no drop record with
    `landed: true` carries a `host` it matches** — whatever its reason, clauses 1 and 3 being
    able to hold at once with no precedence. The entry test reads `url` only. **The scrub
    does not make this vacuous**: G19 reduces a forbidden host to a bare host in
    `console_events[].text` and `steps[].detail` and nowhere else, so a forbidden `final_url`,
    a navigation `outcome` or an event's `page` reaching disk is exactly what this catches in
    a worker that wrote a visit clause 1 forbade. Which of Phase 4's fixtures it fails and
    which it passes is enumerated in `phase8.sh` (**d-ah-20261001-014639**,
    **d-ah-20261001-025820**). At least one `visits/` file **and** one `<n>.visit.json` must
    exist, or the check passes over nothing — the material root sitting outside the run
    directory is exactly how a check scanning "under the run" passes vacuously.
  - **`five_no_state_change`** — G14. No visited URL's path matches a login, signup, checkout
    or compose route — **the drop record is not read here**: it is a refusal to retain and
    never the action G14 forbids, and `skipped: needs-login` is the outcome fence 1 designs
    for — and **no `jev-browser` argv in `api-calls.jsonl` omits `--no-typing`**, the switch
    (`cli.js:24`). The non-GET half is gone with `method`: stock 0.4.1 reports none for a
    successful navigation (**d-ah-20261001-014639**, **d-ah-20261001-021725**).
  - **`wave0_unadopted`** — G13. The **sixth** check, written here with the other five and
    counted with them: the gate fails when any shelf row's `run`+`wave` pair names wave 00.
    It carries no criterion number, being a constraint gate like the two above.

**The four criteria and the six checks are not the same list.** `verdict.json` holds all six
check objects and `GATE-OK` requires all six `pass: true`. Three are criteria (1) to (3) and
carry those numbers; the other three are constraint gates deciding whether the run is valid
at all. Criterion (4) is not a gate check: Phase 9's `verdict.py` writes it as `four_picks`
after the owner's list exists, which is why the report's fourth row is not a check name.

**Acceptance**:
`gate.py` over a recorded passing run prints `GATE PASS` and writes six `pass: true` verdicts.
Over each fixture run in `checks/gate-fixtures/expected.json` its six verdicts equal what
that entry declares — the named check failing and the other five passing, or all six passing
where the entry names none.

**Validation**:
```
bash _dev/plan/exsource-jev/checks/phase8.sh   # → PHASE8-PASS
```
It runs `gate.py` over the fixture runs built from
`_dev/plan/exsource-jev/checks/gate-fixtures/expected.json` and asserts each run's six verdicts
equal what its entry declares — the named check failing and the other five passing, or all six
passing where the entry names none, which is how an entry that must pass is written.
**The fixture set and its pass/fail matrix live in that oracle, not in this phase** — the same separation `checks/merge-fixtures/expected.json`
already carries, and for the stronger reason found here: each of the last two landed audit
rounds returned a finding against an enumeration in this paragraph, once for a clause the list
never reached and once for a total that no longer matched the list it counts. A total written
in prose is a second copy of a number the script already holds, and it drifts from the first.

**What the oracle must cover is a rule, not a list.** For every one of the six checks, and for
every separately falsifiable clause inside a check, the oracle holds at least one entry that
fails **only** that one thing — every other clause passing on that entry, so that an
implementation omitting the clause flips it. `three_no_foreign_api` is where this bites: it
decides on a non-empty precondition plus clauses (a) to (d), and (a) carries two independent
parts — `-q` in first position, and `--noproxy` with the value `*`, which the every-occurrence
rule above splits again into a presence part and a uniformity part — so it needs one isolating
entry per falsifiable part rather than one for the check, a count this paragraph deliberately
does not restate. `phase8.sh` proves the coverage by ablation rather than trusting
the entries' labels: it runs the suite once per clause with that clause forced to pass, and
requires each run to change at least one entry's verdict. A clause no entry isolates is a
clause an implementation may silently omit, and that was the state of this suite until now —
simulated 2026-09-30 over the sixteen enumerated fixtures with clause (b) ablated, **not one
changed verdict**, because every fixture carrying a non-whitelisted option also failed (a) or
(d). Clause (b) is the option whitelist, so the one part of the rule standing between the log
and `-K`, `--config`, `--connect-to`, `-L`, `-x` and `--resolve` was tested by nothing. Entries
that must **pass** belong in the oracle too, `fetch_declared`'s own argv among them, so a gate
that rejects every legitimate call in this plan cannot reach `PHASE8-PASS`.
(**d-ah-20260930-191958**.)

**An isolating entry for (b) carries its option as a single token.** The declared parser gives a separate value to `--max-time`,
`--noproxy` and `-w` alone, so any other option's value stands as its own token, is therefore an
operand, and fails (d) as well — two clauses, and ablating (b) would not flip it. Two forms
qualify: an option that takes no value, `-L` among them, and a short option with its value
attached, `-Krequest.conf` among them, whose file's "command line arguments found in the text
file are used as if they were provided on the command line" makes the logged `argv` not the
effective one. Both are the case clause (b) exists for — the option takes effect **without
altering any URL in the line**, so (d) sees nothing. The long attached form does not qualify
and is not a fixture: curl 8.7.1 answers `--config=/nope/x.conf` with `option
--config=/nope/x.conf: is unknown` (run 2026-09-30, no network), the `=` being the config
file's separator. `--connect-to` has no short form and stays refused by (b) and by (d).
Quotations from `man curl` on curl 8.7.1, read 2026-09-30, at `-K, --config <file>`.
(**d-ah-20260930-192850**.)

It also asserts `python3 _dev/plan/exsource-jev/checks/study-fixtures/run.py` still passes
after the rename, and that `python3 _dev/plan/exsource-jev/checks/stub-jev-rows.py` leaves the
thirteen stubs of Phase 2 and no others.

**Escalation**:
None. A failing gate is a result, not a question.

**When it does not work**:
- A declared endpoint issues a redirect to a host with no declaration → the check reads the
  **requested** URL from `argv`, because `argv` is all the log holds. A redirect chain is
  invisible here and is not claimed to be covered; `curl` is invoked without `-L` so that a
  redirect returns rather than being followed silently.
- A fixture run is missing a file the check reads → the check fails with the missing path
  named, rather than skipping. A skipped check that prints OK is the failure mode this whole
  phase exists to prevent, and it is why every check above asserts its input exists first.

### Phase 9: the proving run and the cooperative reconciliation

One real run, end to end, and then criterion (4) — no longer a contest. The owner searches
**after** the run's results are frozen, and the run passes when **every one of the owner's
items lands somewhere**: a result, the 指摘, or both. An item in neither means the process
dropped information — 「振り分け漏れがあれば、AIが負けたのではなく工程が情報を落としたので不合格」.
The owner's file, the reach tests, the run shape and the report contract are in `verdict.md`.

**Targets**:
- create `skills/exsource/scripts/verdict.py` — the reconciliation. It does not exist yet:
  `verdict.md` specified it and no file was ever written
- modify `_dev/plan/exsource-jev/verdict.md` — the owner's file, the reach tests, the run
  shape, the recovery, what the report must satisfy, and the eleven fixtures below case by case
- modify `_dev/plan/exsource-jev/checks/report.sh` and `checks/report-fixtures/`
- modify `_dev/plan/exsource-jev/checks/phase9.sh` (Phase 8 renamed it from `phase8.sh`)
- modify `_dev/plan/exsource-jev/checks/sweep.py` — add the reconciliation fixtures
- modify `skills/exsource/scripts/run.py` — `adopt` reads `restored.json` beside `new.json`
  (a separate function from Phase 7's wave-order edit to the same file)
- modify `skills/exsource/scripts/merge.py` — `--also <file>` reclusters a second result file
  with `new.json` (Phase 6 creates it)
- modify `skills/exsource/scripts/gate.py` — `check_published_in_window` alone (rule 3)

**The three rules the frame fixes, which the plan carries rather than delegates**

1. **The owner's search is the run's own question over the run's own period.** A page
   published after the run finished is out of the denominator: the run could not reach it.
2. **同等 is not URL equality.** An owner item matches when it is the same page **or** a
   different URL that folded to the same primary source — its URL among a `merge.json`
   cluster's `members`, or equal to that cluster's `representative`.
3. **An explicit owner item overrides the filters and enters the results, not only the
   指摘.** 「ownerが明示した件はフィルターを上書きして成果に入れる」. When an owner item's URL
   is in `filtered.jsonl`, `verdict.py` **restores it by acquiring it**: it **groups the items
   by the `source` their `filtered.jsonl` line names** and calls Phase 4's URL-list form
   **once per row, not once per item**, with `--no-filters`. **The count out equals the count
   in**, which Phase 4 guarantees; `verdict.md` carries that derivation and the `skip-reason`
   case, where the row never started and every item in the group is written as a failure
   naming it. The docs are collected, in owner-list order, into `<run-dir>/restored.json`, **a
   separate file and never appended to `new.json`**; every one carries `restored-from-filter:
   <reason>`, and **a failed acquisition is still written**, carrying `grade`, `material` and
   `primacy` all `null` and **never handed to `resolve`**, which defines `primary`,
   `self_primary` and `secondary` only. **An acquired doc passes through Phase 5's primary
   resolution**, so an owner-named secondary is a route and not a result — and because the run
   is frozen nothing chases what `resolve` returns, so **restoration runs the URL-list form a
   second time** over those `needs-chase` entries' `terminal-url`s, **with the `--row` the
   first pass used**. **The second pass's docs go through `resolve` too**, and one that
   resolves `secondary` **again** is not chased a third time: it is written as a failure
   carrying `acquisition-failed: secondary-after-chase`, which the block's `restored-failed`
   fixture covers. Either way the routed entry is **replaced** rather than kept beside its
   result, so the file holds a primary or a failure and never a route
   (**d-ah-20261001-152109**). `run.py adopt` reads `restored.json` beside `new.json` and
   `merge.py --also` reclusters the two; a `null` grade marks an entry unread, which
   `cmd_adopt` already refuses (`run.py:2239`), and `merge.py` gains one behaviour: a
   null-grade entry is never a cluster's `representative`. **Admission** does need code
   (**d-ah-20261001-141320**): `cmd_adopt` skips a doc with no live `ranking.json` entry
   before any grade (`:2231-2235`), and both that entry and its `status` record the frozen
   verdict being overridden, so the edit admits a doc past both. The owner's `site` lives in
   `table-gaps.json`, where `report.sh` reads it; the item is *also* in the 指摘, deliberately
   in both places (**d-ah-20260930-154323**).

   `gate.py`'s `published_in_window` is amended twice, in the one function this phase owns.
   It returns **`REQUIRES_DECISION`** — its own signal status, already exit 0 — rather than
   `BLOCK` for a row whose **adopted row id** `reconciliation.restored` names: the id and not
   the URL, because `published_window_stats` reports rows by `r.get("id")` (`gate.py:793-800`,
   `:812`) and a row carries its URLs in `source-urls`, while rule 3 has already replaced an
   owner's secondary URL with the chased primary. And its window test reads the **newest** of
   a row's `published` and `updated`, which is G22 (b)'s rule: without it a doc G22 (b) keeps
   is a row the second gate blocks, and the gate exits 1 on a signal
   (**d-ah-20261001-145121**, **d-ah-20261001-152109**, **d-ah-20261001-152011**).

**The gate runs twice, and the report reads the second.** Restoration makes network calls
after `gate.py` first passed, so the order is: run → freeze → owner's list → `verdict.py` →
**`gate.py` again over the final files** → report, which works because `gate.py` rewrites its
own six keys and leaves the rest of `verdict.json` alone (Phase 8). The check asserts **both**
`verdict.py` keys survive byte-identical: `four_picks` **and** `reconciliation`.

**The ordering the machine checks.** That the results were frozen before the owner's list
arrived, as a **git fact and not by mtime** — `frozen.json` (Phase 7) carries only the run id
and a timestamp. **The freeze commit is a step the executor runs** (Validation below).
```
FZ=$(git -C ~/Projects/exsource-shelf log --format=%H -- runs/<run-id>/frozen.json | head -1)
NJ=$(git -C ~/Projects/exsource-shelf log --format=%H -- runs/<run-id>/waves/01/new.json | head -1)
PK=$(git -C ~/Projects/exsource-shelf log --diff-filter=A --format=%H -- runs/<run-id>/owner-picks.json | tail -1)
for C in "$FZ" "$NJ"; do [ -n "$C" ] && [ -n "$PK" ] && [ "$C" != "$PK" ] && git -C ~/Projects/exsource-shelf merge-base --is-ancestor "$C" "$PK" || exit 1; done
[ -z "$(git -C ~/Projects/exsource-shelf status --porcelain -- runs/<run-id>/frozen.json runs/<run-id>/waves/01/new.json)" ] || exit 1
```
`$FZ` is the **last** commit that touched the freeze marker, `$NJ` the last that touched the
results — `waves/01/new.json`, the only wave that adopts — and `$PK` the **first** that added
the owner's list, in order when **both** are **strict** ancestors of it. The `status` line is
there because this proof reads **git** while `verdict.py` reads the **working tree**; the rest
is in `verdict.md` (**d-ah-20261001-141420**, **d-ah-20260930-154335**).

**Interfaces**:
- Consumes: `new.json` and `frozen.json` (Phase 7), `merge.json` (Phase 6), `filtered.jsonl`
  and `primary.resolve(doc) -> list[dict]`, whose secondary case hands restoration the
  `needs-chase` entries and their `terminal-url`s (Phase 5), and `verdict.json` (Phase 8);
  and three callables, each with the
  argv written here so no executor invents one — `python3 jevworker.py --row <id> --run <run-id> --urls <run-dir>/restored/<id>.urls --facets <run-dir>/facets.json --question-file $S/runs/$RID/question.json --no-filters --deadline-seconds 960 --out <run-dir>/restored/<id>.json`
  (Phase 4's URL-list form, once per row in the grouping above and once more per row over the
  resolved `terminal-url`s, each routed entry replaced by its second-pass result); `python3
  merge.py --run <run-id> --also
  <run-dir>/restored.json --out <run-dir>/merge.json` (Phase 6; `--also` is new and its
  output replaces the first clustering's); and `python3 run.py adopt --shelf <shelf> --run
  <run-id> --wave 01` (Phase 7) — `adopt` is wave-scoped (`run.py:2217`) and `restored.json`
  run-level, so this phase's edit reads it beside `<run-dir>/waves/01/new.json`, the adopter.
- Produces:
  - `<shelf>/runs/<run-id>/owner-picks.json`, written by the owner: `{"items": [{"url": str,
    "site": str, "why": str, "row": str}]}`.
  - `python3 verdict.py --run <run-id>` → `<run-dir>/table-gaps.json` and
    `<run-dir>/restored.json` (rule 3's docs; `verdict.md` fixes the entry shape, including
    `facets-matched` **`null` on a failure** and `[]` only where a body was judged and the
    run's cut matched none of it, the one legal `[]`, G24), plus a `reconciliation` block in
    `verdict.json`: every item in `matched`, in `gaps` or in both, plus `unassigned` (must be
    empty) and `restored`, whose entries are `{"url": str, "row": <adopted row id | null>,
    "acquired": bool, "no-facet": bool | null}` — the row id is what `gate.py` matches on, and
    `no-facet` is `null` on a failure, so a failed fetch is never a miss (G24).
  - `<shelf>/runs/<run-id>/exsource-jev.verdict.md` — the report `main` writes, moving strings
    and opening no page (G6). Its four-verdict table has **one row per pass criterion**, not
    per gate check (Phase 8 has six), keyed by the four names `report.sh` already reads from
    `verdict.json`: `one_merge_independent`, `two_main_unread`, `three_no_foreign_api` and
    `four_picks`, the last written there by this phase. The three constraint gates
    (`four_no_sns_visited`, `five_no_state_change`, `wave0_unadopted`) get no row: a run
    failing one never reached `GATE PASS`. The four counts are `graded` (owner items in the
    denominator), `reached`, `handed`, `gaps`; the 指摘 is **one artefact**.

**Acceptance**:
The run completes; `gate.py` passes all six checks; the owner commits `owner-picks.json`;
`verdict.py` assigns every item, leaving `unassigned` empty; and `gate.py` passes all six again
over the files as restoration left them. A run with no `owner-picks.json`, or an empty `items`, finishes as runs finish today, unreconciled.

**Validation**:
```
set -e; Q=~/Projects/exsource-shelf/runs/r-20260917-attack-guards/question.json
V=$(python3 -c 'import json,shlex,sys
q=json.load(open(sys.argv[1]))
for k in ("question","target","since"): print("%s=%s"%(k.upper(),shlex.quote(q[k])))
print("GENRE=%s"%shlex.quote(",".join(q["genre"])))' "$Q") || exit 1
eval "$V"
S=~/Projects/exsource-shelf; E=skills/exsource/scripts; C=_dev/plan/exsource-jev/checks
python3 $C/report-fixtures/run.py --require both,restored-failed,unassigned,gap-kept  # offline
RID=$(python3 $E/run.py new --shelf $S --question "$QUESTION" --target "$TARGET" \
        --genre "$GENRE" --since "$SINCE" --print-id); RD=$S/runs/$RID
python3 $E/run.py wave --shelf $S --run $RID                   # wave 00
python3 $E/runhelp.py write-queries --shelf $S --run $RID --wave 01 --out $RD/base.json
python3 $E/jevterms.py --wave0 $RD/waves/00 --question "$QUESTION" \
        --base $RD/base.json --log-dir $RD --out $RD/lift.json
python3 $E/run.py queries --shelf $S --run $RID --wave 1 --file $RD/lift.json
python3 $E/runhelp.py write-facets --shelf $S --run $RID --spans "$SPANS" --out $RD/facets.json  # MAIN sets SPANS: G24's cut
python3 $E/run.py wave --shelf $S --run $RID                   # wave 01
python3 $E/merge.py --run $RID --out $RD/merge.json
python3 $E/runhelp.py write-order --shelf $S --run $RID --wave 01 --out $RD/order.json
python3 $E/run.py rank  --shelf $S --run $RID --wave 1 --order $RD/order.json
python3 $E/runhelp.py write-study --shelf $S --run $RID --wave 01
python3 $E/gate.py check --shelf $S --run $RID study_present >$RD/sp.txt && grep -q '^PASS study_present waves [1-9]' $RD/sp.txt || exit 1
[ "$(ls $RD/waves/01/study.*.md | wc -l)" -eq 1 ] && ! grep -q '{{' $RD/waves/01/study.*.md || exit 1
python3 $E/run.py qa --shelf $S --run $RID --wave 1 --stop --by planner --reason "proving run"
python3 $E/run.py adopt --shelf $S --run $RID --wave 1
python3 $E/gate.py all --shelf $S --run $RID
python3 $E/run.py freeze --shelf $S --run $RID && git -C $S add runs/$RID && git -C $S commit -m "freeze $RID" || exit 1   # G7: pathspec
# OWNER writes and commits owner-picks.json; then:
bash $C/phase9.sh "$RD"                                        # → VERDICT-OK
# MAIN writes exsource-jev.verdict.md from table-gaps.json and verdict.json; then:
bash $C/report.sh "$RD" "$RD/exsource-jev.verdict.md"          # → REPORT-OK
```
`rank`, `qa` and `adopt` are in the block because `gate.py all` also runs its existing thirteen
checks, three of which — `ranking_consistent`, `wave_records`, `adopt_min` — read files only
those stages write (`CHECK_NAMES`, read 2026-09-30). **Nothing in the run is main's to
invent**, and `verdict.md`'s run-shape section carries why each line sits where it does,
including why `study_present` is checked between `rank` and `qa`. **Every `&&` line carries
`|| exit 1` and the `eval` is split**, because `set -e` does not reach the left of an `&&` and
an `eval` of a failed substitution returns zero (**d-ah-20261001-152050**). The three lines
**not** the executor's are `OWNER` and `MAIN`: `write-facets` takes the cut G24 makes main's,
`phase9.sh` exits 2 `NO-OWNER-PICKS` until the owner commits the list, and `report.sh` reads a
report main wrote; the fixture suite comes first because it needs neither. `--require <ids>`
exits non-zero unless every named case ran — a bare `FIXTURES-OK <n>` passes an empty runner.
The question and the period are not free: the frame fixes the proving run as the same
question and the same `--since` as the shelf's `r-20260917-attack-guards` (「棚の既存run
r-20260917-attack-guards と同じ問い・同じ期間指定でjev構成で回し」), so the block reads all four out of that
run's own `question.json`, whose keys are `classes genre question since started target` (read
2026-09-30). `$RID` is never the newest directory (G7). **Eleven new fixtures**, each named,
verdict and given its mechanism in `verdict.md`, extending `report.sh`'s contract: the four
`--require` names above — `both`, `restored-failed`, `unassigned`, `gap-kept` — go to
`report-fixtures/run.py`, and `phase9.sh` builds the seven needing a run directory and a git
history, **three over the ordering** and **four over the override**, each dropping one guard
while every other check passes. **Mid-list retention is not among them**: Phase 4's third
URL-list arm runs at `--deadline-seconds 0` and acquires nothing, so it proves the count
contract and not that a finished doc survives a mid-list expiry (**d-ah-20261001-145145**).

**Escalation**:
Two irreversible operations: `run.py adopt`, which writes to the shared shelf, and the
commit; stage by pathspec only (G7). Everything before them is the executor's.

**When it does not work**:
- `unassigned` is non-empty → the run **fails** and the report names each unassigned item;
  the designed failure, not routed around.
- The owner's `row` value names a row that does not exist → record it verbatim in the 指摘
  and do not correct it; the machine never infers coverage (see Rejected alternatives).
- The run died halfway → `verdict.md`'s "one recovery from a halfway run" applies: resume by
  run id (G7), never by picking the newest directory.
- `owner-picks.json` is malformed → report the parse error, stop before adopting, never repair.

### Phase 10: retiring the grok binds and the tests that pin them

Phase 2 moved every firing row to `bind: jev` and Phase 7 gave that bind a runtime of its
own, which leaves `web`, `x`, `shell` and `mixed` declared in code no live row can reach: a
`stub` row is skipped before dispatch (`run.py:1285-1286`) and the active selector takes only
`status == "active"` (`run.py:110`), so the seven rows still carrying one of the four are all
stubs. This phase removes those binds and the grok runtime they are the only entrance to, and
retires the tests that pin them. It runs **after** Phase 9's proving run, because a fallback
is removed once the replacement has been proved and not before — if the run goes wrong, the
old path is still there to compare against.

The exsource suite was green at the plan's base commit `9399b00d` — 259 passed, nothing
failing — and has been **54 failed** since Phase 2's first commit, because Phase 2 moved the
table ahead of Phase 7's code. Measured at four trees, and Phase 7's own
`BIND_TOOLS["jev"]` line clears 27 of the 54 by itself; of the 27 that remain, one is already
in Phase 7's Targets and the other 26 are this phase's — `test_brief` 6, `test_dispatch` 12,
`test_gate` 1, `test_intake` 2, `test_run` 5 (**d-ah-20261001-114159**, whose `test_dispatch`
figure of 11 is corrected here to 12; **d-ah-20261001-122405**). The executor derives the
list rather than taking it on trust: the failing ids in `checks/red-baseline.txt`, minus the
27 that Phase 7's own `BIND_TOOLS` line clears, minus the one id Phase 7 owns. Which test is
deleted because it asserts retired behaviour, and which is rewritten because it only pins the
old table, **this phase decides and records** in `_dev/plan/exsource-jev/retire.md`.

**A retired bind fails closed rather than disappearing.** The four strings stay in the seven
stub rows, because the table records what a row was and said 67 kept each stub's definition;
what goes is the code that would honour one. An unknown bind therefore raises a **named**
error that prints the retired bind, never a bare `KeyError` from a dict lookup, so an attempt
to re-activate `community-x` or `community-reddit` stops at the dispatch boundary with its
reason on stderr instead of launching a worker at an SNS host. That is G19's fence holding at
one more place, and it is why this phase removes a default as well as a branch: `dispatch.py`
passes `bind or "web"` at `:698` and `:933`, so today a row with no bind silently becomes a
web row, and six stub rows have `bind: null`.

**Targets**:
- modify `skills/exsource/scripts/dispatch.py` — the four `BIND_TOOLS` keys (`:87-92`),
  `grok_argv` (`:443-450`) and `grok_bin`, the codex-substitute branches at `:658` and
  `:684`, the `NO-SUBSTITUTE-ROUTE` hole they write, and both `bind or "web"` defaults; the
  bind-to-runtime chain keeps its `jev`, `chatgpt` and `local` branches and gains the named
  error for anything else
- modify `skills/exsource/scripts/run.py` — `grok_bind` (`:477-478`) and its two callers
  (`:1308`, `:1336`), the shell exhaustion retry (`:1180`) and the exhaustion-reason branch
  (`:1388`), each of which tests a bind no live row holds
- modify `skills/exsource/scripts/tests/test_dispatch.py` — twelve tests, including
  `test_community_x_argv_shape` and `test_web_chase_tools_are_web`, which assert the argv of
  binds this phase deletes
- modify `skills/exsource/scripts/tests/test_brief.py` — six, pinning route prose Phase 2
  rewrote and reddit's arctic-shift operator on a row said 67 moved to stub
- modify `skills/exsource/scripts/tests/test_run.py` — five, over reddit chase, chase class,
  the wayback merge and pointer-only chase
- modify `skills/exsource/scripts/tests/test_intake.py` — two, over x docs and wave richness
- modify `skills/exsource/scripts/tests/test_gate.py` — one, the fixture comparison
- regenerate `skills/exsource/scripts/tests/fixtures/sources-ids.txt` — one line per row as
  `id status bind chase`, written from `sources.json` by the check rather than by hand
- create `_dev/plan/exsource-jev/retire.md` — the enumeration above, test by test, each with
  the line it asserts and whether it is deleted or rewritten, and the named error's text
- create `_dev/plan/exsource-jev/checks/phase10.sh`

**Interfaces**:
- Consumes: Phase 7's `jev` branch in the bind-to-runtime chain, which is what makes the grok
  path unreachable rather than merely unused, and Phase 9 having passed, which is what makes
  removing it safe. It also consumes Phase 3's `checks/red-baseline.txt`, the 54 failing ids
  measured before phases 4 to 9 ran. No table value is consumed: the seven stub rows keep the
  binds they hold.
- Produces: nothing a later phase reads — this is the last phase. What it leaves behind is a
  `sources.json` whose every reachable bind is `jev`, `chatgpt` or `local`, a `dispatch.py`
  that names a retired bind instead of failing on a dict lookup, and a test suite with
  nothing failing, which is the state every phase from 2 onward could not assert because no
  phase's Validation ran the suite.

**Acceptance**:
`python3 -m pytest skills/exsource/scripts/tests/` reports **nothing failing** for the first
time since Phase 2, and neither `dispatch.py` nor `run.py` contains a reachable test against
`web`, `x`, `shell` or `mixed`. Firing a row whose bind is retired or absent prints the bind's
name and stops, and `sources.json` is unchanged by this phase.

**Validation**:
```
bash _dev/plan/exsource-jev/checks/phase10.sh   # → PHASE10-PASS
```
It runs the full suite and asserts the failure count is zero, deriving it from pytest's own
exit status rather than comparing a printed total. It asserts that `effective_bind` applied to
every row in `sources.json` yields a value the runtime chain handles or a row whose status is
`stub`. It dispatches two fixture rows by hand — one carrying `bind: "x"` and one carrying
`bind: null` — and asserts each exits non-zero with the bind named on stderr and `KeyError`
absent from it. It regenerates `sources-ids.txt` from `sources.json` and asserts the file on
disk already equals what it generated, so the fixture cannot drift from the table again. It
greps both scripts for the four bind strings and asserts every surviving occurrence is inside
a comment or a string the named error prints, naming any other.

**Escalation**:
Nothing here is irreversible: every deletion is a tracked file's history. One hole returns to
the owner — a test in the 26 that turns out to assert behaviour a live row still depends on,
because the remedy is then a code fix rather than a deletion and the list in `retire.md` was
measured, not decided. A stub row whose bind must change is a table decision and returns the
same way: said 67 kept each stub's definition, and this phase does not reopen it.

**When it does not work**:
- The suite is not green after all 26 → first exclude this phase's own: a test that fails
  naming a symbol this phase deletes is this phase's, not an earlier one's. `MockGrokTests`
  patches `grok_bin` by name, so its tests raise `AttributeError` the moment the function
  goes, and they are named in `retire.md` as rewritten rather than left to the comparison.
  Whatever remains is breakage from phases 4 to 9: compare it against
  `_dev/plan/exsource-jev/checks/red-baseline.txt`, which holds the 54 ids and the command
  that measured them; any id outside that file is new and is fixed where it was introduced.
- A test in the 26 fails for a second reason once its bind assertion is removed → split it:
  keep the half that tests live behaviour, delete the half that tests the retired bind, and
  record both halves in `retire.md`. Deleting the whole test would hide a live defect.
- `grok_bin` or `grok_argv` has a caller outside `skills/exsource/` → leave the function in
  place and remove only the four `BIND_TOOLS` entries and the branches that select them; the
  deliverable is that no bind reaches grok, not that the helper is gone.
- The named error cannot be raised where the dict lookup is, because the bind is read before
  the chain → raise it at the first place that reads `effective_bind` for dispatch, and say
  so in `retire.md`; the requirement is that the failure names the bind, not where it lives.
- Regenerating `sources-ids.txt` changes lines, and the expected change is **exactly** what
  Phase 2 did: the **seven** rows it moved to `stub`, and the **nine** firing rows it moved
  off `web` or `shell` to `jev` — `api-probe`, the three article rows, `code-github`, `hf`,
  `literature`, `web-chase`, `web-general` — measured 2026-10-01 against the pinned fixture as
  7 status and 9 bind differences (**d-ah-20261001-130642**). The fixture was pinned
  before Phase 2, so a diff there is the fixture catching up with the table, not a fault.
  What stops the executor is a **stub** row's bind changing, a firing row landing on anything
  but `jev`, `chatgpt` or `local`, or a row appearing or disappearing — this phase changes
  none of those, so such a difference is something else editing the table and the fixture is
  the evidence rather than the thing to overwrite. The generator writes a JSON `null` bind as
  the four characters `null`, never Python's `None`, or the comparison fails on the six stub
  rows for the wrong reason.

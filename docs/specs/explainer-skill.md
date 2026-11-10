# explainer: a skill that builds claim-ledger explainer decks

## Scope

### The owner's words (verbatim)

「業務やシステムを 0 から解説する HTML 資料の形を、skill（skills/explainer/）として作りたい。

  今は ~/Projects/TDF/_dev/intro/aws/ にあり、~/Projects/MSprimary/_dev/intro/aws/
  がそのコピーで、手で追いつかせていて差が開き始めている。左が問いの見出しと説明文、右が drawio の図で、図の部品は
  model/business.dsl（Structurizr）の 1 つのモデルから引き、盤面の図に全部品が載ることを強制している。

  決めたこと：
  1. tool ではなく skill にし、エンジン（compose.py、build_pages.py、deck.js、drawio_figs.py など）は skill の scripts/
  に入れる。プロジェクト側は設定と中身だけにする。
  2. 主張の台帳をプロジェクトに 1 つ持ち、ページはそのビューにする。別々の agent が書いても主張は 1
  つの台帳にまとまり、食い違いは止める。
  3. 全主張に根拠を必須にする。根拠は原本の場所の指定で、引用を画面に出す必要はない。根拠が主張を支えているかは sonnet
  などの軽いモデルが主張ごとに判定し、変わった分だけやり直す。
  4. 主張の about は必ずモデルの部品にする。足りなければ概念の部品をモデルに足す。光らせる部品は about から自動で決める。
  5. 見出しなどは構造化した出力にし、見た目は自然な文章にする。小見出しの下に主張をいくつまとめてもよく、100
  文字程度に細切れにしない。本文が台帳にない事実を言っていないかは、機械（数字・日付・固有名詞）と軽いモデルで確かめる。
  6. 図の中で事実を言う箱は、主張を参照して文字を取る。自由な箱には数字と固有名詞を書かない。

  調べて Spec にしてほしいこと：何を強制（スクリプトの検査）にし、何をワークフロー（手順と owner の関門）にし、何を agent
  の自由にするか。台帳とモデルと本文と図の書式。TDF と MSprimary の 2
  つのコピーの差を、汎用・設定・プロジェクト固有に仕分けたもの。業務用と自分の勉強用の 2
  種類で、根拠として認めるものの違い。既存の TDF と MSprimary をどう載せ替えるか。」

「質問への答え：
  1. この skill は業務以外にも使う。根拠として認めるものは種類を固定せず、explainer.toml で決める。よく使う組を business と
  study の 2 つ用意する。study で根拠と認めるのは、公式文書、本、Web ページ、コード、自分で動かしたコマンドの結果。AI
  の説明は根拠にしない。Web ページの場所の指定は URL と見出しにする。保存した写しは要らない。
  2. 主張の食い違いが見つかったら check
  が止まり、両方の主張を名指しする。直すのは書いている人で、どちらを残すかを自動で決める規則は作らない。
  3. 仮説は消さず、台帳の中の別の種類の主張にする。根拠の代わりに、何から推したかを主張 ID
  で必ず付ける。画面では仮説と分かるように出す。
  4. この Spec は skill と import のコマンドまでにする。TDF と MSprimary
  の載せ替えは、それぞれのリポジトリの別の作業にする。
  5. TDF の見出しの規則（見出しに 、。 を入れない、小見出しに は／が の主語、【前提】を先頭に、「どうなっている」に日付を入
  れない）はエンジンから外す。ただし節の見出し（H3）は必ず疑問の形にする。これは全プロジェクトで必須にする。私の SEO
  の経験則から来ている。
  6. 業務のプロジェクトでも、主張ごとの判定を Claude API で行ってよい。
  追加：owner の関門は 2 つ。本文を書く前に、問いの組み立て（部・ページ・節の問い）を owner が確認する。外に出す前に、owner
  が読む。」

「質問への答え：
  1. 本の根拠は、書名とページに加えて、その箇所の抜き書きを場所の指定に持たせ、判定にはその抜き書きを渡す。抜き書きは画面に
  出さない。判定の免除はしない。
  2. コマンドの結果はプロジェクトの中のファイルに保存し、そのファイルと行を指す。
  3. 末尾が「？」かどうかだけでよい。
  4. 仮説も判定する。from の主張から推せるかを見る。
  5. 問いの組み立ての確認は、承認を記録し、承認したあとに問いが変わっていたら build を止める。外に出すのは owner
  が自分でするので、外に出す前に読むことは手順として書くだけにする。」

「質問への答えと変更：
  1. 承認は設定ファイルの隣のファイルに記録し、承認した部・ページ・節の問いをそのまま持たせる。変わったとみなすのは、部の名
  前、ページの問い、節の問いが変わったとき。タブ名などの短いラベルが変わっても、変わったとはみなさない。
  2. 仮説の from に書けるのは事実の主張だけにする。仮説から仮説は推さない。
  変更：これらのファイルは AI しか読み書きしないので、人が読みやすい形式である必要はない。agent
  が間違えずに書けて検証しやすい形にする。モデルと図のビューは Structurizr DSL
  のままにする。部品・関係・ビューの整合性を言語が保証するから。主張の台帳は 1 主張 1 行の JSONL
  にし、ページ・設定・承認の記録は JSON にして、それぞれ JSON Schema を持たせる。主張の about には DSL の部品 ID
  を書き、エンジンは DSL を書き出した workspace JSON で ID が実在するかを確かめる。agent
  は台帳・ページ・設定を直接編集せず、explainer.py
  のサブコマンドに構造化した入力を渡して書き、コマンドがスキーマと検査を通したものだけを書き込む。人が見るのは描画した HTML
  だけで、問いの組み立ての承認用に outline の表示を用意する。」

「質問への答えと変更：
  1. 図の座標と箱は、今の Spec のとおり図ごとの配置の JSON に置く。ページの JSON
  には入れない。同じ図を複数のページで使うから。
  4. explainer.json と claims.jsonl でよい。
  変更：問いの組み立てを本文の前に承認する関門はやめる。approve と outline-approval.json はなくす。outline
  だけを見ても判断できず、全部作り終えてからでないと分からない。作り終えてからが本当の始まりで、この skill
  は微調整をくり返すための基盤にする。微調整とは、文言の調整と小見出しの追加で、私が指示して agent が直す。
  そのために要るもの：
  - 画面の節と小見出しに ID が見え、私がチャットでその ID を言えばどこか分かる。
  - CMS の画面（cms_server.py）は skill に入れる。記事の形で見られ、直接編集もできる。直接編集も agent
  と同じスキーマと検査を通す。
  - 文言を直したときは、直した文の検査と判定だけをやり直す。小見出しを足したときは、足した分だけ判定する。
  指摘の記録や、対応済み・未対応の管理は作らない。外に出す前に私が読むことは、手順として書くだけにする。

  この文章でよければ、打ち込んでください。」

### Now

- The toolkit lives in `~/Projects/TDF/_dev/intro/aws/`. Its engine files are `compose.py` (622 lines), `build_pages.py`, `build_sources.py`, `build_docs.py`, `build_sheets.py`, `build_lists.py`, `drawio_figs.py` (518 lines), `cms_server.py`, `live_server.py`, `qa.py`, `deck.js`, `deck.css`, `figs.js`, `outline.js` and `data.js`, with `model/business.dsl`, `model/karte.dsl` and the view modules `model/views.py` and `model/business_views.py`.
- `~/Projects/MSprimary/_dev/intro/aws/` is a hand copy. `compose.py` and `build_pages.py` open with "Copied from the TDF explainer toolkit … snapshot TDF HEAD 88ab9af … A copy, not a link". It has `compose.py`, `build_pages.py`, `build_sources.py`, `build_docs.py`, `cms_server.py`, `build_samples.py`, `deck.js`, `deck.css`, `figs.js`, `outline.js`, `data.js`, and 22 page YAML files under `parts/a`–`parts/g`. It has no `drawio_figs.py`, no `model/`, no `qa.py`, no `build_sheets.py`, no `build_lists.py` and no `live_server.py`.
- A page is `parts/<p>/<page>.yaml`: `label`, `ask`, `figs`, and `sections`, each with `q`, `short`, `fig`, `hl`, an optional `table`, and `answers`. Each answer has a heading `h`, a free `text`, an optional `hl` and optional `shots`. `compose.py render` writes `<page>.frag` and the page's `pages.json` entry; `build_pages.py` builds the HTML.
- `compose.py check` enforces: no lead; `ask` ends with `？`; no `、。` in `label`, `ask`, `q` or `h`; each `h` is a statement with a subject (`は`/`が`), not a question and not "→ 次へ"; 【前提】 headings first in their section; `original` sections first, followed by a section whose table answers the page question; one figure per section and none switched by an answer; every `hl` id is a part of that figure; every paragraph, bullet and table row cites `[label](src:key)` whose registered path is a decision record or data; no dates in a "どうなっている" section; no raw HTML; shown `shots` are registered sources with an image. It prints a WARN when sections share a figure. Its docstring says that judgment rules (whether a question matches what a first-time reader asks, whether an answer only restates the table) are not decided there.
- TDF counts as decision or data: `docs/decisions/`, `data/`, `scripts/gov.py entry`, `main:docs/decisions`, and a sent deck rebuilt as `<script>.py@<commit>`. TDF also checks `qa.py` coverage (an answered question is cited by a sub-heading, an open one is listed by exactly one section), rejects the word 当方, and runs the TDF repository's `scripts/check_outbound_words.py` on the rendered fragment before writing it.
- MSprimary counts `docs/decisions/`, `docs/reference/knowledge.md` and `data/`; code, plans, `data/aws_capture/` and the TODO queue may be cited but do not count. It adds `[未確認](nosrc)`, which stands in for a citation and is listed as a NOTE, not an error. It has no `qa.py`, so an `open:` entry is an error, and no workbook parts.
- TDF marks a reading no source states with `[仮説](hyp)`.
- `drawio_figs.py` writes each figure as a draw.io file at fixed coordinates, exports it to SVG with `drawio`, and writes `figs.js` with each cell id and its region in the SVG, which `deck.js` lights. A model part's figure is drawn from a Structurizr DSL exported by the `structurizr/structurizr` docker image. `model_view` stops the build with "not in the model" when a view names a part or line the model lacks. `board_check` stops it when the model has a part or line the board view does not show. `Fig.edge` stops it when a line between two model parts is not a line of `model/business.dsl`.
- Hand-drawn figures (`PARTS`, for example `a1_sell` and `a2_pass`) place free `box` and `text` cells whose strings carry numbers, dates, percentages and proper nouns. `hl` is written by hand on sections and answers.
- In agent-harness, `registry.toml` lists 9 skills and no `explainer`. `skills/herdr-ops/scripts/non_grill_inventory.py` refuses a skill directory with a `SKILL.md` that is not in `SPEC_SKILLS`. `scripts/skillctl.py validate` requires a generated command block in SKILL.md when `scripts/script_ownership.json` declares entrypoints, and reports any other Markdown file in the skill. `scripts/check.py` runs `skillctl validate --all`, `check_skill_lifecycle.py` and `non_grill_inventory.py`.

### Finished behaviour

1. **Skill and engine.** Create `skills/explainer/SKILL.md` and `skills/explainer/scripts/script_ownership.json`. Create the engine under `skills/explainer/scripts/`: one command-line entrypoint, `skills/explainer/scripts/explainer.py`, and its modules, ported from the TDF engine (`compose.py`, `build_pages.py`, `build_sources.py`, `build_docs.py`, `drawio_figs.py`, `cms_server.py`) with `deck.js` and `deck.css` as assets beside them, and create the JSON Schemas of item 2a under `skills/explainer/scripts/schemas/`. `registry.toml` gains `[skills.explainer]` and `SPEC_SKILLS` in `skills/herdr-ops/scripts/non_grill_inventory.py` gains `explainer`. SKILL.md holds its title, at most one caller-choice table and the generated command list; the record declares `explainer.py` as its entrypoint and is `reviewed-clear`. The engine contains no project name, person name or business term; anything project-specific is read from the project.
2. **Project side.** A project holds only an `explainer.json` and its content: the model and figure views (Structurizr DSL), the ledger (`claims.jsonl`), the page files (JSON), the figure layouts (JSON, one per figure, so one figure can be used on several pages), the judgment caches, and its own optional hooks. Every command takes the project directory (default: the directory holding `explainer.json`) and writes only inside it. No engine file is copied into a project.
2a. **File formats and writing.** These files are read and written only by agents, so they are shaped for exact writing and validation, not for human reading. The ledger is JSONL with one claim per line; the configuration, each page and each figure layout are JSON. Each has a JSON Schema under `skills/explainer/scripts/schemas/`. The model and the figure views stay Structurizr DSL, because the language keeps parts, relationships and views consistent; agents edit the DSL directly. Agents do not edit the ledger, pages, figure layouts or configuration by hand: they pass structured JSON input to `explainer.py` subcommands that add, replace or remove a claim, a page, a figure layout or a configuration entry. A subcommand validates the input against its schema and runs the checks of items 6, 10 and 11 that need no model judgment, and writes nothing when any fails, naming each failure. Writes to the ledger take a lock, so claims added by separate agents at the same time all land in the one ledger. `check` also validates every file against its schema, so a hand edit is caught. The owner sees only rendered HTML: the built deck and the CMS editor of item 2b.
2b. **CMS editor.** `cms_server.py` is part of the skill, started through `explainer.py`. It shows each page in article form, keyed by the same section and sub-heading ids as the deck (item 9), which it does not show, and lets the owner edit a page's text directly. A direct edit goes through the same schema and checks as the subcommands of item 2a, including the re-judgment of item 10 for the changed sentences; when any fails, the editor writes nothing and shows each failure.
3. **Configuration.** `explainer.json` declares:
   - the evidence classes it admits (item 8), either as a list of classes or by naming one of the two supplied sets, `business` or `study`, which it may extend; the engine fixes no list of kinds;
   - the model files and the ledger path;
   - the light model used for the judgments of items 7 and 10, called through the Claude API, which business projects use too;
   - the deck title and the parts, each with its name and a short tab label;
   - optional features: open questions (TDF `qa.py`), workbook sheets (TDF `build_sheets.py`), shown original pages (`shots`), the original-documents index (`build_docs.py`);
   - an optional outbound-words command run on every rendered fragment (TDF `scripts/check_outbound_words.py`);
   - words the text must not use, with the replacement (TDF 当方 → its configured name);
   - extra pages a project builds itself (MSprimary `build_samples.py`), linked from the header.
4. **Model.** The model stays a Structurizr DSL, exported to workspace JSON as now. Every part has a DSL identifier. The engine reads the identifiers from the exported workspace JSON and checks every `about`, figure view and fact box against them. A concept that the ledger needs and the model lacks is added to the model as a part tagged as a concept; there is no other place to declare a subject. The board check, the "not in the model" check and the model-line check apply to every model in `explainer.json`.
5. **Ledger.** One `claims.jsonl` per project, one claim per line. Each claim has:
   - `id`, unique and stable;
   - `kind`: `fact` or `hypothesis`;
   - `about`: one or more DSL part identifiers;
   - `says`: the claim as one sentence;
   - `evidence`: one or more locators, each a source key and a place in the original (page, sheet and cell range, line range, or heading). A locator carries no quoted text, except a book locator (item 8), which also carries an excerpt of the cited passage;
   - the evidence class, derived from the source's registered path.

   A hypothesis is a second kind of claim in the same ledger. It has `id`, `about` and `says` like a fact claim, no `evidence`, and a required `from`: one or more ids of fact claims it was inferred from. A `from` never names a hypothesis. Wherever a hypothesis is shown, on a page or in a figure, it is marked as 仮説. TDF's `[仮説](hyp)` becomes this kind.

   Separate agents add claims only through the `explainer.py claim` subcommands (item 2a); the build reads one ledger. Pages and figures refer to claims by id and never restate a claim elsewhere.
6. **Enforced: ledger.** `explainer.py check` refuses and names the claim when:
   - a line does not match the claim schema;
   - an `about` identifier is not an element identifier in the exported workspace JSON;
   - a fact claim has no evidence, or a locator names an unregistered source or a place the source does not have;
   - a hypothesis has no `from`, a `from` id is not a claim in the ledger, or a `from` id names a hypothesis;
   - a source's evidence class is not admitted by the project's `explainer.json` (item 8);
   - two claims share an `id` with different content, or one id is defined twice;
   - the judgment (item 7) for a fact claim or a hypothesis is missing, stale or not "supports";
   - the judgment reports that two claims contradict each other. The refusal names both claim ids. No rule chooses which claim stays: the writer changes or removes one, and `check` stays stopped until then.

   A refused claim stops the build. `[未確認](nosrc)` and an uncited sentence no longer exist: a fact without evidence cannot enter the ledger.
7. **Support judgment.** For each fact claim, the light model configured in item 3 (Sonnet class), called through the Claude API, receives the claim, the text at each locator, and the other claims about the same model parts. For a book locator the text passed is the locator's excerpt; book evidence is judged like any other and is never exempt. For each hypothesis the model receives the hypothesis and the claims named in its `from`, and judges whether the hypothesis can be inferred from them. It returns one of supports, does not support, or contradicts claim X, with a short reason. The result is stored beside the ledger keyed by a hash of the claim, the located text (or the `from` claims) and the compared claims; only claims whose hash changed are judged again. The judgment and any excerpt are never shown on the page.
8. **Evidence by kind.**
   - `business` admits the classes both copies count today: decision records (`docs/decisions/`, including entries read through the project's decision tool), originals under `data/`, documents received from the customer registered as sources, a deck the owner sent rebuilt from its generator at the sent commit, and a project knowledge file the configuration names (MSprimary `docs/reference/knowledge.md`). Code, plans, cloud read-outs and the TODO queue are not evidence.
   - `study` admits official documentation, books, web pages, code, and the output of a command the owner ran. A web page's locator is its URL and a heading; no saved copy is kept. A book's locator is its title, a page and an excerpt of that passage. A command's output is saved to a file inside the project, and its locator is that file and a line range. An explanation written by an AI is not evidence.
   - Any project may list its own classes in `explainer.json` instead of, or in addition to, one of these sets. A project that admits no class is refused by `check`.
9. **Pages.** A page is one JSON file under the project's page directory, validated by the page schema. It keeps `label`, `ask` and its sections. A section has `id`, `q`, `short`, `fig`, optional `table` and its sub-headings. A sub-heading has `id`, `h`, the claim ids it rests on (one or more, without an upper limit), and `text`: natural prose that may join several claims into paragraphs and bullets. A table row names the claim ids it rests on. There is no hand-written `hl`: the lit parts of a sub-heading are the union of its claims' `about`, and of a section the union over its sub-headings, restricted to the parts present in the section's figure. A claim whose `about` has no part in the section's figure is refused.

   Section and sub-heading ids are unique across the project and do not change when the heading or text changes. Neither the built deck nor the CMS editor shows the ids; each heading carries its id as the element id, so `#<id>` opens the page there and the page subcommands still address it (owner, 2026-11-10: 「s1とかh1とかいらないな.管理のために使っても良いが画面上で見える必要はない」). The page subcommands of item 2a address a section or sub-heading by its id, to change its wording or to add a sub-heading after it.
10. **Enforced: pages.** The existing `compose.py` heading and section rules in Now carry over, with citations replaced by claim ids, except four TDF rules that leave the engine: no `、。` in headings, a `は`/`が` subject in each `h`, 【前提】 headings first, and no dates in a "どうなっている" section. In every project, each section heading `q` (the H3) must be a question; `check` refuses a `q` that does not end with `？`. In addition `check` refuses:
    - a number, a date, or a proper noun in `h`, `text` or a table cell that does not occur in a referenced claim's `says`, where proper nouns are the model part names, the source labels and the names listed in configuration;
    - a sub-heading or table row with no claim id;
    - a sentence the light model reports as stating a fact that its referenced claims do not state.

    Both the mechanical check and this judgment work per sentence and are cached by a hash of the sentence and its referenced claims. When wording is changed, only the changed sentences are checked and judged again; when a sub-heading is added, only its sentences are. Unchanged sentences keep their results.
11. **Figures.** Which parts and lines a figure shows is a Structurizr DSL view in the model files. Its drawing is a figure layout JSON, written through an `explainer.py` subcommand: coordinates for the view's parts and lines, and boxes. A fact box names one claim id and shows that claim's `says`, or a configured short form of it. A free box takes a short label and may contain no digit and no proper noun (item 10's list). A layout naming a part, line, view or claim that does not exist stops the build. The board check stays.
12. **Workflow.** The order is a contract, because each step reads the previous one: model, ledger, judgment, pages, figures, build. `explainer.py build` runs `check` first and writes nothing when it fails. There is no owner approval of the question outline before text is written, and no approval record: the whole deck is built first. A contradiction between two claims is not an owner gate: `check` stops, names both claims, and the writer resolves it (item 6).

    After the first build the skill is the base for repeated fine-tuning: changing wording and adding sub-headings. The owner names a section or sub-heading id (item 9) and says what to change, and the agent makes the change through the subcommands of item 2a; or the owner edits directly in the CMS editor (item 2b). Each change is rechecked as in item 10 and rebuilt. The skill keeps no record of the owner's remarks and no done or open status for them.

    Before a deck is sent outside, the owner reads it. The owner sends decks themselves, so this is a step written in SKILL.md and no script checks it.
13. **Agent's freedom.** The question outline (part names, page `ask`, section `q`); how claims are grouped under a sub-heading and phrased in `text`; figure layout and coordinates; adding a concept part to the model when a claim needs one; the tab labels. These are not checked beyond items 6–11.
14. **Sorting the two copies.**
    - General (engine): the page-to-fragment renderer (reading page JSON instead of YAML), the heading and section rules, `build_pages.py`, `build_sources.py`, `deck.js` and `deck.css`, `drawio_figs.py` with the model and board checks and the SVG region export, the CMS editor (`cms_server.py`), the source registry.
    - Configuration: the evidence classes, the page parts and their labels, the deck title and header links, words replaced, the outbound-words command, which optional features are on.
    - Project-specific: the model, the ledger, the page files, the figure views, the sources and originals, TDF `qa.py` ledgers and workbook sheet specs, MSprimary `build_samples.py`, and every hand-drawn figure function in `PARTS`.
15. **Import command.** `explainer.py import` reads an existing `parts/<p>/<page>.yaml` deck and its source registry, and writes the project-side files without overwriting any. It writes through the same schema and checks as the subcommands of item 2a, so only what passes enters the ledger, pages and layouts; everything else is written, with its reason, to an import report JSON in the project for the writer to resolve through the subcommands:
    - each section and each answer is given a new id (item 9);
    - each answer becomes a sub-heading whose `text` is kept, and each cited paragraph, bullet or table row becomes a claim, with its `src:` key as evidence and `about` taken from the answer's `hl` when those ids are model part identifiers;
    - each `[仮説](hyp)` sentence is reported as a hypothesis lacking `from`;
    - each `[未確認](nosrc)` sentence is reported as a fact lacking evidence;
    - each claim that lacks an `about` part, a locator place or admitted evidence is reported, and so is a sub-heading or table row left with no written claim;
    - free boxes with digits or proper nouns in hand-drawn figures are reported, to be turned into fact boxes.

## Owned paths

- `README.md`
- `docs/failures/collected.jsonl`
- `docs/failures/failures.jsonl`
- `docs/human-input.jsonl`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/commit-auto.md`
- `docs/specs/cross-platform-mac-linux.md`
- `docs/specs/direct-fix.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/guard-removal.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/main-sync.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-deadcode.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/script-owned-work-report.md`
- `docs/specs/script-owned-xlsx-router.md`
- `docs/specs/skill-commands.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-bare-check.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261015-213020.md`
- `docs/specs/todo-v3.md`
- `docs/specs/tool-simplify.md`
- `harness/global/reference/HARNESS.md`
- `harness/global/reference/absorbed-agency-agents.md`
- `harness/global/reference/governance-decisions.md`
- `harness/global/reference/governance-failures.md`
- `registry.toml`
- `scripts/check.py`
- `scripts/check_leak_wiring.py`
- `scripts/check_skill_lifecycle.py`
- `scripts/check_skill_policy.py`
- `scripts/check_spec_tests.py`
- `scripts/check_test_evidence.py`
- `scripts/git-hooks/pre-commit`
- `scripts/harnessctl.py`
- `scripts/prune_tests.py`
- `scripts/seams.py`
- `scripts/skill_policy.py`
- `scripts/skillctl.py`
- `scripts/todo_v3.py`
- `skills/codex-ops/scripts/client.py`
- `skills/deadcode/scripts/deadcode.py`
- `skills/explainer/SKILL.md`
- `skills/explainer/scripts/script_ownership.json`
- `skills/herdr-ops/scripts/non_grill_inventory.py`
- `skills/opencode-ops/scripts/script_ownership.json`
- `tests/DELETED.jsonl`
- `tests/EVIDENCE.jsonl`
- `tests/test_harnessctl.py`
- `tests/test_skill_lifecycle.py`

## Non-goals

- Moving TDF or MSprimary onto the skill: running `import` there, building MSprimary's model, fixing the refusals, and removing the copied engine files are separate work in each repository.
- Changing the content of either project's pages, model or sources.

## Execution notes

- Added `skills/explainer` with one CLI, `scripts/explainer.py`, and these subcommands: `init`, `config`, `source`, `export`, `claim`, `page`, `layout`, `judge`, `check`, `build`, `cms` and `import`. Each write is validated against a JSON Schema in `scripts/schemas/` (config, claim, page, layout), runs every check that needs no model judgment, and writes nothing when one fails. Writes take a project lock.
- Sources are registered in `explainer.json` under `sources`. A source's evidence class is derived from its path through `evidence.classes`; it is never stored on the claim. A figure id is the DSL view key, and its layout file has the same stem. A `Concept` tag marks a subject that is not a thing in the system, and a view whose key starts with `board` must show the whole model. Read-out paths a business project holds under `data/` are named in `evidence.readouts` and are evidence of no class. Under `study`, official documentation is a file kept under `official/` or a path an `official-doc` entry in `evidence.classes` adds, as a `knowledge` entry adds the knowledge file and a `decision` entry's `commands` the decision tool; a file is not official by its extension. A figure draws a part by its name, its DSL technology on a small second line (the file or tool it is), the shape its tag `s:<shape>` names (store, gate, worker, person) and, on a rectangular part, the icon its tag `i:<icon>` names from the skill's CC0 icon set; a line is drawn without a label. No DSL description is drawn, so the only figure text that states a fact is a fact box. The owner asked for this after reading a built deck: 「ぱっと見の今の課題って,スクリプト名をそのままにしてboxで囲っているだけで,それぞれが何なのかがわからないてんだと思うんだよね。見た目で表現しきれていない。代替案はある」. A sent deck is rebuilt by the generator command `sent.build` in `explainer.json`, which writes `sent.pdf`, in a copy per source and generator; a failed rebuild or an unreadable workbook is a named refusal.
- Judgment goes through the Claude API (urllib; the key comes from the variable named in `judge.api_key_env`). Results are cached in `claims.judged.json` and `sentences.judged.json` beside the ledger, keyed by a hash of each input. A web-page locator's text is fetched when the key is computed (by `judge`, `check` and `build`, once per run) and enters the key as item 7 says, so a changed page is judged again; no copy is saved. A fetched page that lacks the locator's heading is refused as a missing place; a page that cannot be fetched is reported by `judge`. The mechanical sentence checks (digit runs, proper nouns) are cached under a digest of the noun list. `judge` judges only what changed. Claim, section and sub-heading numbers ever given are kept in `.explainer/ids.json`, so a removed id is never given again; `import` records the ids it proposes for a page it could not write. The `page` subcommands do not judge; `check` and `build` refuse unjudged, stale, contradicting or unsupported items. The editor judges on save.
- A configuration write is refused when the project under the new configuration fails any check that needs no model judgment, the model's board and identifier checks included; a figure with no layout yet is left to `check`, since layouts come after pages. A refused write leaves no file behind. A replace or remove of a claim, page or layout whose file line the schema rejects repairs it; any other broken file blocks the write. The original-documents index takes its title from `features.docs_label`.
- `build` runs the full check, then `hooks.before_build`, then the check again (a hook rewrites inputs it reads), then writes figures, sources, the docs index, extra pages and pages. `deck.css` and `deck.js` are inlined into each page, so no engine file is copied into the project.
- `import` reads an old deck in the `parts/<p>/<page>.yaml` + `build_sources.py` shape without writing to it: its subprocesses run with `-B`, so no bytecode is written. A disposable run against the first project wrote 358 sources and 0 claims, pages and layouts, and listed 2318 items in its import report. The main reasons: the answers' `hl` ids are not model identifiers, and the figure views are defined in Python rather than in the DSL. Resolving these is the per-repository migration listed in Non-goals.
- Verified in disposable exploration with a demo project, real Structurizr export and a fake judge API. That covered each refusal named in Finished behaviour, including a contradiction stopping `check` and `build`, judgment caching (only the changed sentence is judged again), and the editor's GET/POST with a rebuild. No permanent tests were added.
- On the owner's answer, the lane was rebased onto main (`24110b712`). The first run had stopped only at `check_leak_wiring.py`, because the installed global hooks had been reinstalled from a newer main. After the rebase, `python3 scripts/todo_v3.py acceptance --row t-ah-20261109-140925` gives `CHECK-SUMMARY 19/19 passed`.

Reconciliation dd25b9b2227692057288eadd30a53879416fc5e9 t-ah-20261109-140925 DONE: Landed PR #55 for 140925-1 at bbb506b16c791c8e075d2957d532d1f09a82c2d1


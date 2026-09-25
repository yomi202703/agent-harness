# exsource 実装計画

## 一言でいうと

ex-source-fleet(2026-08 の horror 題の調査走行 repo)に散らばっている「source ごとの調べ方」を、1つの skill `exsource` に書き換えて取り出す計画書。skill は main session(いま会話しているモデル)が grok CLI を直接叩いて 15 の source を一斉に調べ、波(wave)ごとに新しく出た文書を評価の高い順に owner へ1つずつ解説し、質疑で次の波を絞り、owner が止めるまで繰り返す。採択した文書は全ジャンル共通の棚(shelf)に溜まり、次の走行の第0波で検索される。

## この計画の言葉

- **source(情報源)**: arxiv・reddit・X・GitHub・YouTube・bilibili・itch.io・中国系5サイト・web 一般・Hugging Face・自分の棚、の15。加えて forums / wikis / 小紅書 の3つは「届かない理由を書いて飛ばす」行として常に表に載る。
- **per-source 表(`reference/sources.json`)**: source ごとに「どの経路で・どの道具で・何を送るか・どこまでの格付けを許すか・何を発明してはいけないか」を1行ずつ持つ表。skill の中心。
- **send-shape(送信形)**: その source に実際に何を送るか(API のクエリ形・検索演算子・言語の変種など)。初期値は fleet の brief の方法(Phase 2 で表に書く)。skill を作りきった後、完成した exsource で先駆者の検索手法を調べる走行を1本回し(Phase 4)、その結果を根拠に直して表に固定する。a/b 実験はしない。
- **波(wave)**: 全 source(または絞った source)に1回ずつ問い合わせる単位。第0波は自分の棚だけを検索する。第1波は広く全 source。以後は質疑で絞る。
- **新規**: URL と文書を畳んだ(同一化した)後で、その波で初めて出た文書。格付けも採否も問わない。
- **棚(shelf、`~/Projects/exsource-shelf`)**: 全ジャンル共通の採択台帳。1行 = 1文書(JSON 1 file)。行に target(何の調査で拾ったか)とジャンルのタグが付く。2層: knowledge(読める知識)/ transplant(隔離 cwd で1回 smoke test が通った、動く成果物)。
- **格付け(grade)**: A = 一次資料を全文読んだ / B = 要旨・本文を取得した / C = 検索結果の断片だけ。採択は B 以上。C は単独で採択の根拠にしない。
- **skip-reason**: その波でその source を調べなかった理由。黙って飛ばすのは禁止。
- **reject 台帳**: owner が質疑で落とした文書と、その理由。
- **累積順位表(`ranking.json`)**: その走行で出た全文書の現在順位。走行あたり1枚、棚 repo の `runs/<run-id>/ranking.json` に置く(frame の「棚に1枚」はこれ)。毎波更新。読み上げ直さず、順位が動いた既出だけ一行で触れる。
- **grok / codex**: 外部 CLI の model。既定 grok(`grok-4.7`、`--effort high` を呼び出し箇所で固定)。grok 枯渇時だけ codex(`gpt-5.6-sol`、`high`)へ、shell 系の source に限って代替し明示する。
- **seats**: 別 model を検査役として呼ぶ skill。この計画書もそれで粗探しされる(経過は `exsource.audit.md`)。

**目的**: ex-source-fleet の seat-briefs と fleet-spec の手順部分を、main session が grok CLI を直接叩いて回す skill `exsource`(per-source 表 + 棚 + 波ごとの解説・質疑の運転規則)として agent-harness に生む。

**方式**: 棚を独立 git repo として先に立てて fleet の収穫を import し、skill 骨格(表・brief template・dispatch・gate。表の send-shape は fleet の brief の方法を初期値に入れる)を置き、走行ループを実装して offline 乾走行で検収する。作りきった skill で「先駆者は各 source をどう機械的に調べ、何を出荷したか」を題にした走行を1本回し、その結果を根拠に send-shape を直して表に固定する。最後に owner の実案件(中国語会話 bot)を owner が止めるまで走らせて done_criteria を一度観測する。

## 入力 frame(grill の4項目の表から逐語で写し)

- outcome: ex-source-fleet の seat-briefs と fleet-spec の手順部分を skill として書き換えて抽出する。中心は per-source の『どう使うか・何を送信するか』で、v1 構築時は fleet の brief の方法を初期値として表に書き(source ごとの a/b 実験はしない)、skill を作りきってから、それを使って先駆者の成果物(各 source を機械的に調べる API・CLI・クエリ形と、彼らが出荷した物)を調べる走行を1本回し、その結果を根拠に送信形を直して表に固定する(常設ループにせず 7 にも委ねない)。per-source 表には自分の過去の棚(shelf)も1行として載り、各走行の第0波で検索する(送信=今回の質問+declared classes)。第一波を豊富さの検出器として使うのはその後。c-04 の改善ループは載せず、走行 repo は素材置き場として凍結。
- constraint: human in the loop の形は1つ: 各波の後にその波で新しく出た文書だけを相対評価の高い順に1つずつ解説して owner が理解し、質疑を経て次の波を絞る(累積順位表は棚に1枚あって毎波更新、読み上げ直さず、順位が動いた既出は一行で触れる)。走行は owner が止めるか新規ゼロ2波連続まで反復し、独立の最終段は無い。検索・格付け・棚書き込み・実証棚昇格は止めずに走り切る。棚は全ジャンル共通で1つ(行に target とジャンルのタグ)、ジャンル専用 repo は作らず、再利用範囲は事前指定せず質疑内の owner 判定に委ねる。main session が CLI(grok 含む) を直接叩く。/grill・/grill-plan を前提にしてよい。前提更新: grok を積極利用する。
- out_of_scope: モデル相互監視層(corroborate/refute の対・lens パネル・一致時の第二ベンダー枠)の実行時再実装、c-04 の改善ループ(golden set への A/B 機械採点)、8/26 停止走行の再開と owi-001/002 の判断。
- done_criteria: horror 以外の実案件の質問1件を owner が止めるまで走らせ、各波の記録と波間の質疑記録、shelf に grade B 以上の採択1件以上、swept しなかった class 全部の skip-reason、owner が落とした行の理由付き reject 台帳、各波の解説が shelf/knowledge に書かれているのを一度観測する。

台帳の既定(grill 台帳 q61–q68 の決着、plan はこれに従う): 新規 = URL/文書を畳んだ後その波で初めて出た文書(grade・reject 不問)。2波目のゼロが出たら skill は次波提案を止めて報告し、owner の続行指示があれば次波を走ってよい。打ち切り観測は owner 停止・skill 停止のどちらか一方の記録で成立。各波の解説はその波の新規だけ。再利用は棚1つ・行タグ・第0波検索・質疑内 owner 判定。

grill-plan 段で owner が決めた設計分岐(2026-09-02): 棚は独立 git repo `~/Projects/exsource-shelf`。実案件の質問は本 plan に逐語で書く(Phase 5)。source 一覧は fleet 12 + web 一般 + HF + 棚(+STUB 3)。fleet の既存収穫(transplant 3行 + 7 catalog の全 claim。catalog の claim は fleet が adopt-min B で採択済みの集合なので全部 A/B、2026-09-02 実測で `source-grades` 空の claim は 0)は全部 import する。chatgpt-web は別 session が削除中のため source に入れない。send-shape は a/b 実験で決めず、skill 完成後に先駆者調査の走行1本で直す(owner 2026-09-02「わからなければ自分で a/b する、ではなく作成しきってそれを使って他の先駆者の成果物から参考を得る」。slot table の outcome を同日この形に更新)。

## 全体を貫く決まり(Global Constraints)

どの Phase もこれに縛られる。

- 本 plan は /grill → /grill-plan の産物(frame「/grill・/grill-plan を前提にしてよい」)。skill 側は質問の frame 化を再現しない: `run.py new` の入力は owner の質問文そのままで、/grill を通したかどうかは問わない。
- 外部 tool `~/Projects/trawl/trawl.py`(subcommand `clone`。`python3 ~/Projects/trawl/trawl.py --help` が `{localize,review,enumerate,harvest,gc,clone,status,probe}` を出す)を hf の clone に使う。無い環境(判定: `test -f ~/Projects/trawl/trawl.py` 失敗)では `GIT_LFS_SKIP_SMUDGE=1 git -c filter.lfs.smudge= -c filter.lfs.process= -c filter.lfs.required=false clone --depth 1 https://huggingface.co/<org>/<model> <dest>` に落とす(trawl.py が持つ LFS 回避と同じ。重みを落とさない)。
- main session が CLI を直接叩く。grok の dispatch 箇所では常に `-m grok-4.7 --effort high` を pin し、host 既定に任せない。`--permission-mode` は渡さない。timeout は flag でなく process を包む(`subprocess.run(timeout=1800)`)。
- 道具を使う grok worker には `--json-schema` を渡さない(1.0.5 では初手で構造化返答を強制し tool 呼び出しを全部抑止する)。schema は prompt 末尾の OUTPUT CONTRACT として埋め、`--output-format json` で envelope を受け、`text` の最後の釣り合った JSON object を payload とする。読み取り専用で tool 不要の呼び出しだけ `--json-schema` + `structuredOutput` を使ってよい。
- 封じ込めは dispatch 箇所の `--deny` と `--tools` の bound list で行う。repo 内の deny file は folder trust が無いと無効なので使わない。`--tools` に1つでも未知の token が混じると allow-list 全体が無効化されて 22 tool の別集合(既定 32 から10本を除いた第3の集合。grok-manual §4.3)が返るので、worker には自分の tool を列挙させて数を canary にする(22 = 無効化、32 = flag 未到達)。depth 0 は `--disallowed-tools Agent`。
- X 検索は `--tools x_search` で 26 tool(無効化された 22 + `x_*` 4本)になる。X を使う worker に bound allow-list は作れないので、封じ込めは `--deny` と scratch cwd。この worker は chase しない(`web_fetch`・shell を呼ばない)。
- grok の環境剥離: `GROK_{CLAUDE,CURSOR}_{SKILLS,RULES,AGENTS,MCPS,HOOKS}_ENABLED=false` を全部 false にし、`~/.grok` だけを symlink した一時 HOME で走らせる(user skill の混入を切る)。`--system-prompt-override` は使わない。
- grok 枯渇(envelope の `error` に rate/quota、または exit 非0で `stderr` に limit)時の代替は codex(`codex exec -m gpt-5.6-sol -c model_reasoning_effort=high --sandbox read-only`)で、有効 bind が shell の source(既定の表では code-github / video-youtube / video-bilibili / hf。shelf は local で grok を呼ばない)に限る。web・X・mixed の source は codex では走らせず skip-reason `grok exhausted; no substitute route for <bind>` を書く。有効 bind が local の source(shelf。`send-shape.bind` null)は grok を呼ばないので影響を受けない(Phase 4 で shelf の `send-shape.bind` を shell に直していれば有効 bind は shell で、codex 代替の対象)。代替が走った行は `runtime: codex` を記録し、報告で fallback と明示する。
- agent は非 Fable のみ。plan の実行中に subagent を使うなら dispatch 箇所で model を明示する。
- 実装成果物(SKILL.md・reference/・`templates/brief.md`・scripts・test・棚 repo の README・決定 unit 本文・commit message)は英語。日本語は owner 向け doc(本 plan・audit sidecar・harness-architecture の STATUS/TODO/decisions)と owner への発話、走行記録のうち owner との質疑記録(`qa.md`)と解説(`explain.md`)、およびその2つの雛形 `templates/explain.md`・`templates/qa.md`(見出しが日本語で出力にそのまま載る)のみ。
- SKILL.md は skill-shape 規則に従う: frontmatter は `name` + `description` のみ、本文は実行 instance への前向き指示、`**` 強調なし、手折り改行なし、日付・履歴なし、30720 bytes 未満、description は「何でないか」を含み 1024 字以内。
- 棚は全ジャンル共通で1つ(`~/Projects/exsource-shelf`)。ジャンル別 repo・target 別 repo・agent-harness 内の棚は作らない。行には `target` と `genre[]` のタグ。棚の行の削除(discard)は不正: 落とす時は `rejects.json` に理由を書く。transplant 行は `smoke.log` 非空かつ `smoke.isolated-cwd` の realpath が `~/harness` の外かつ棚 repo の外。
- 格付け A/B/C と adopt-min B、link-chasing(community source は pointer であって endpoint ではない。成果物を指す claim は終端の成果物まで辿り、終端の class で再格付け)、no-silent-caps(調べなかった class は skip-reason を書く)は fleet-spec のまま引き継ぐ。
- 走行 repo `~/Projects/ex-source-fleet` は読むだけ。file を足さない・変えない・消さない。
- 走行中に人を呼ぶのは各波の後の解説・質疑の1形のみ。検索・格付け・棚書き込み・transplant 昇格は止めない。独立の最終レビュー段は作らない。
- out_of_scope: corroborate/refute の対・lens panel・第二 vendor 枠の実行時再実装、golden set への A/B 機械採点の改善ループ、8/26 停止走行(ex-source-fleet overnight cycle 7)の再開、owi-20260826-001/002 の判断。
- credential を出力に出さない。設定は名指しの file で読み、glob しない。`~/.zshenv` は開かない(必要なら `grep -o "^export [A-Z_]*"` で名前だけ)。
- 本 plan の Validation の bash block は bash で実行する(`bash -c` か bash session)。zsh の語分割の違いで pipeline の挙動が変わる。
- commit の規則は repo ごと。agent-harness と harness-architecture への commit は Phase 6 の各1本だけ(subject は Phase 6 に逐語で書いてある)、message は英語で `exsource: <what>`、末尾に `Co-Authored-By: Claude Fable 5.1 <noreply@anthropic.com>` と `Claude-Session: https://claude.ai/code/session_019ewtXWAmeqHu3m8qSGx94t` の2行。棚 repo `~/Projects/exsource-shelf` への commit は Phase 1・3 の Validation の command、Phase 3 `run.py adopt` の波ごとの commit、Phase 4・5 の記録 commit(SKILL.md 手順 4)のとおりで、subject は `exsource: <what>`、trailer は付けない。agent-harness の pre-commit(leak-check + render --check)を `--no-verify` で抜けない。

## 採らなかった案(なぜその形にしなかったか)

実行者が途中で再発明しないための、捨てた案とその死因。

- **grok seat 駆動の fleet(planner/orchestrator/secretariat を pane で常駐させ、relay が引き継ぐ)** ── owner「grokseat ではなく main session が cli から起動する」。fleet の relay.py は pane id 固定で `idle` しか拾わず、8/26 の停止要因の1つ。exsource は main が dispatch.py を直接呼ぶ。
- **モデル相互監視層(corroborate/refute の対、lens panel、一致時の第二 vendor 枠)の再実装** ── out_of_scope。plan 段の監査(seats)には使うが、走行時の skill には載せない。
- **c-04 改善ループ(golden set への url 一致採点で spec を毎 cycle 改訂)** ── out_of_scope。fleet 自身の overnight-report が「hit-rule は url の記憶を測っていて発見力を測っていない」と記録した破綻。exsource の実験判定は master 名・成果物名の重なりと A/B 件数で見て、url 一致は使わない。
- **ジャンル専用 repo(音楽制作だけ・3DCG だけ)** ── owner「ゲームはいろんなジャンルが交わる」。棚は1つ、行タグで分ける。
- **走行の独立最終段(全件レビューを最後にまとめて)** ── owner「まずは先に解説」「各波の後に」。人が入る形は波ごとの解説・質疑の1つだけ。
- **非関連(noise)の機械判定基準** ── owner「非関連の判定も私がやりましょう」。skill は格付けと順位だけ出し、落とすのは owner。
- **routing table 型の router(right-research 案 B の決定表)** ── 2026-07-23 に「新 skill が増えるたびにずれる」で棄却、2026-08-06 に線ごと引退。exsource は per-source 表を skill 自身が読むが、他 skill への routing はしない。
- **fleet の 15 class をそのまま行にする** ── forums / wikis / xiaohongshu は route 無しの STUB。行は残すが常に skip-reason 固定で dispatch しない。
- **chatgpt-web を source にする** ── 別 session が 2026-09-02 に skill を削除中(working tree で `D`、registry から block 消去)。ChatGPT の web 検索 mode は未計測でもある。
- **`--json-schema` で worker の出力を CLI に validate させる** ── 1.0.5 で tool 抑止を起こす(grok-manual §4.6、10 dispatch 中 9 が空の schema 形で返った)。call site で validate する。
- **seats の `grok.py` / `worker.py` を import して dispatch を共有する** ── skill 間 import は install 面(symlink)越しに path が壊れる。grill の regen.py と同じく、計測済みの慣用句(STRIP_ENV・isolated HOME・envelope 解析)を写して自前に持つ。
- **棚を `~/.local/state/agent-harness/exsource/` に置く** ── 履歴が無く消えても気づかない(search-methods-design が同じ理由で `_dev/` 案と vault 案を棄却)。owner 選択は独立 git repo。
- **棚を agent-harness の中に置く** ── 採択1件ごとに harness の commit が増え、`skills/*/_dev/` は gitignore で履歴が残らず(root の `_dev/plan/` は tracked)、`docs/` は governance の対象。owner 選択は独立 repo。
- **fleet の収穫を import しない / transplant 3行だけ import する** ── owner 選択は全部 import(第0波が空振りにならず、schema を実データで試せる)。
- **source ごとに a/b の2案を1回ずつ実験して送信形を決める(計画の旧 Phase 3、30 dispatch)** ── owner 2026-09-02「わからなければ自分で a/b する、ではなく作成しきってそれを使って他の先駆者の成果物から参考を得る」。skill 完成前に実験へ費やすより、完成した skill の走行1本が送信形の根拠と本番の慣らしを兼ねる。frame の「1回で決めて固定・常設ループにしない」はそのまま。
- **先駆者調査と実案件を同じ質問にする** ── 送信形を直す根拠の走行が実案件の第1波の素材に混ざる。先駆者調査は検索手法の題(棚の search-methodology 47 行が第0波で当たる)、実案件は別題。
- **codex を web/X source の代替 runtime にする** ── codex の web 検索は未計測、X は届かない。shell bind の source に限って代替し、他は skip-reason。
- **worker に棚へ直接書かせる** ── worker の書き込み権限が増え、棚の整合が model 依存になる。worker は JSON を返すだけ、書くのは main の script。
- **claim 上限(fleet-spec.json の `github-named-file-first.method` にある `Cap claims at 6`、code-github class の常設上限。および bilibili 走行 g0 の `Cap claims at 4` のような走行内の判断)を引き継ぐ** ── 上限は「豊富さの検出器」を鈍らせる。第1波は上限なし、以後の波は owner の絞りが上限の代わり。worker には `docs` 件数の上限を課さず、時間(1800s)と 200K token の崖で切る。
- **第0波(棚検索)も上限なしにする** ── 走行の質問は source 名を列挙するので、語境界一致でも import 304 行の 250 行が当たる(2026-09-02 実測: GitHub 90、itch 53、web 50、reddit 38、YouTube 37、bilibili 36)。第0波の新規は1つずつ解説する契約なので、上限なしでは第1波に着けない。走行の `genre` を持つ行は全部、語一致だけの行は上位 20 件(`shelf.py search --limit` 既定)。第1波の上限なしはそのまま。
- **走行の中で見つけた API 持ちサイトを sources.json の行にその場で足す** ── owner 2026-09-03 の経験則「ニッチな情報はまず SNS でどこに載っているかを特定し、そのサイトに絞って web 検索する。API があれば以降の対象サイトになる」のうち、表が走行で育つ部分。frame の outcome は表を Phase 4 で固定し常設ループにしない。v1 は場所の絞り(`qa --narrow --site`、web-general の query に `site:` 前置)まで入れ、絞ったサイトの API は partner 行 `api-probe` の worker が探し、見つかれば棚の `candidate-source` 行(`candidate-api`)として残し Phase 6 の TODO に写す。表に足すかは owner が棚を見て決める。
- **サイトに API があるかを owner が申告する / run.py が既知パスだけ叩いて決める** ── owner 2026-09-03「api を辿る、というか api があるかも?と探すのは agent であってほしい」。owner 申告(`qa --candidate-source --api`)を主経路にするのは探索を owner に戻すので却下し、手動 override にだけ残す。model を呼ばない決定的 probe(`/api`・`/openapi.json`・`/wp-json/`・Discourse `/latest.json` 等を叩く)は安く再現可能だが既知パターン外の掲示板・CMS を拾えないので、owner が worker 方式(partner 行 `api-probe`)を選んだ(2026-09-03)。

## Phase 一覧

| Phase | 生むもの | 検収の形 |
|---|---|---|
| 1 | 棚 repo `~/Projects/exsource-shelf`(schema・lint・reindex・fleet 収穫の import) | `shelf.py lint` exit 0、行数が2経路で一致 |
| 2 | skill 骨格 `skills/exsource/`(SKILL.md 初版・sources.json(send-shape 初期値 = fleet brief の方法)・brief template・dispatch.py・gate.py・tests・registry・install)と canary 実測 | `skillctl validate --all` = VALID <registry の block 数>、unittest 全通過、canary 3種(web / shell / x)の実測値が表に入る |
| 3 | 走行ループ `run.py`(波・新規判定・順位表・解説雛形・質疑記録・reject・skip・停止)と SKILL.md 本文 | offline 乾走行で run dir の必須 file が全部出る、gate PASS |
| 4 | 先駆者調査走行(題: 各 source を機械的に調べる先駆者の成果物)と send-shape の確定 | active 15 行の `send-shape.variant` が `revised` か `fleet-brief-kept` で `decided-by` 非 null、走行記録 commit 済み |
| 5 | 実案件走行(中国語会話 bot)の記録一式 | done_criteria の6項目を gate で機械確認 |
| 6 | 決定 unit + relation、seats の旧文の撤去、harness-architecture の3 doc、commit | `check_decision_records.py` exit 0、grep で旧文ゼロ |

Phase 3 は Phase 2 の dispatch.py と sources.json(send-shape 初期値)に依存し、Phase 4 は Phase 1–3 に(完成した skill を走らせる)、Phase 5 は Phase 1–4 全部に依存する。Phase 2 は Phase 1 の `row.schema.json` と `shelf.py` を消費する(gate の棚系 check)ので順序は 1 → 2。

### Phase 1: 棚 repo を立て、fleet の収穫を import する

**対象**:
- 手順 0(この phase の最初の書き込みより前、`git init` より前): `mkdir -p ~/.local/state/exsource && (git -C ~/Projects/ex-source-fleet status --porcelain; git -C ~/Projects/ex-source-fleet rev-parse HEAD) > ~/.local/state/exsource/fleet-before.txt` ── Validation の FLEET-UNTOUCHED はこの file と比べ、file の mtime が棚 repo の `.git` より古いことも見る(検収時に撮り直した snapshot は通らない)
- create: `~/Projects/exsource-shelf/` ── `README.md`、`.gitignore`(git-init skill が生む allow-list 形は `README.md` と `.gitignore` しか復活させないので、その下に `!rows/ !rows/** !runs/ !runs/** !index.md` の 5 行を足す)、`rows/<row-id>.json`(import 分)、`runs/.keep`、`index.md`(生成物)
- create: `~/harness/agent-harness/skills/exsource/reference/row.schema.json`
- create: `~/harness/agent-harness/skills/exsource/scripts/shelf.py`(subcommand: `lint` / `reindex` / `import-fleet` / `search` / `add-row` / `update-row`)
- test: `~/harness/agent-harness/skills/exsource/scripts/tests/test_shelf.py`
- 読むだけ: `~/Projects/ex-source-fleet/shelf/transplant/*.json`(3本)、`~/Projects/ex-source-fleet/work/fleet-1/catalog.json`、`work/fleet-1/cycle-{2,3,4,5,6}/catalog.json`、`work/fleet-1/search-methodology-catalog.json`(計7 catalog)

**Interfaces**:
- Consumes: fleet catalog file の形 `{schema-version, topic, claims: [<claim>], skip-log, sources-rejected, residue, tools_count, tools_list}`、claim 形 `{id, claim, master{who, what-they-shipped}, source-class, source-grades[], source-urls[], ladder, measured, harvest}`(import は `.claims[]` を読む)。fleet transplant 行の形 `{id, shelf, path, claimed-output, smoke{log, isolated-cwd}}`(claim・source-urls を持たない。3本の id `lit-sm-04` / `sm-gh-01-agent-reach` / `sm-gh-04-jina-nodedeepresearch` は全部 `search-methodology-catalog.json` の claim id と同じ。file 名 `agent-reach.json` は id と違うので id で引く)。
- Produces: 棚の行 schema `reference/row.schema.json`(draft 2020-12)。required: `id, shelf, target, genre, class, grade, claim, source-urls, run, wave`。fields:
  - `id` string、`^[a-z0-9][a-z0-9-]*$`。import 分は `fleet-<元 claim id>`(transplant も同 id の行に重ねるので同じ形)。走行分は `<run-id>-<class>-<3桁連番>`。
  - `shelf` enum `transplant | knowledge`(discard 無し)
  - `target` string(この文書を拾った調査の名。import 分は `ex-source-fleet`)
  - `genre` string[](import 分は `["horror", "game-lighting"]`、search-methodology catalog 分は `["search-methodology"]`)
  - `class` string(`reference/sources.json` の id。chase で終端に辿った文書は終端の class を持つので `community-x-chase` は class として現れない。`api-probe` の文書(API の文書)は class `api-probe` で現れる。import 分は catalog の `source-class`(2026-09-02 実測: 11 種、全部 sources.json の id にある))
  - `grade` enum `A | B | C`(その行の最良 source-grade、A > B > C)
  - `claim` string、`master` object|null `{who, shipped}`、`source-urls` string[](1件以上)、`source-grades` string[]
  - `run` string(run-id か `import`)、`wave` integer|null
  - `path` string|null(transplant の clone 先 dir の絶対 path。import 分は fleet が isolated cwd 自体に clone しているので `smoke.isolated-cwd` の expanduser 値、走行分は `<isolated cwd>/repo`(github)か `<isolated cwd>/raw/clones/<org>__<model>`(hf)。knowledge は null。fleet transplant file の `path` は record file の相対 path(`shelf/transplant/agent-reach.json` など)で意味が違うので写さない)
  - `claimed-output` string|null、`smoke` object|null `{log: string, isolated-cwd: string}`、`skip-reason` string|null(transplant 昇格を見送った理由。波ごとの source skip は行ではなく `skips.json` の `reason`)
  - `added` string(ISO 日付)、`rank-at-adoption` integer|null
  - `explanation` string|null(その行を採択した波で owner に読んだ解説の本文。走行分は必須(非空)、import 分は null)
  - `candidate-api` string|null(partner 行 `api-probe` の worker が絞ったサイトで見つけた公開 API の base URL。owner が質疑で「このサイトには API がある」と言って `qa --candidate-source --api` で上書きした文書も同じ。同時に `genre` に `candidate-source` が入る。v1 では sources.json に行を足さず、Phase 6 の TODO に候補として写す)
  - 条件: `shelf == transplant` なら `smoke` 必須で `log`・`isolated-cwd` とも `minLength 1`、`path` 非 null。`run != "import"` なら `explanation` 非空。`genre` に `candidate-source` を含むなら `candidate-api` 非 null。
- Produces: `shelf.py` の CLI 契約:
  - `python3 shelf.py lint --shelf <dir>` ── 全 `rows/*.json` を schema で検証し、id と file 名の一致、`source-urls` 非空、transplant の `smoke.isolated-cwd`(先頭 `~` は expanduser してから realpath)が `~/harness` と `<shelf>` の外、`genre` 非空、`genre` に `candidate-source` を含む行の `candidate-api` 非 null を確認。違反は `path: message` を stderr、exit 1。無違反は `LINT-OK rows=<n>` を stdout、exit 0。
  - `python3 shelf.py reindex --shelf <dir>` ── `index.md` を生成(target → genre → grade 順の表。手で編集しない)。
  - `python3 shelf.py import-fleet --shelf <dir> --fleet ~/Projects/ex-source-fleet` ── 順序は catalog → transplant。7 catalog の全 claim を claim id で重複排除して knowledge 行に(field 対応: `source-class → class`、`master.what-they-shipped → master.shipped`、`grade` = `source-grades` の最良、`target: ex-source-fleet`、`genre` は catalog 別の固定値、`run: import`、`wave: null`、`added` = import 日、`explanation: null`、`id` = `fleet-<claim id>`、他は同名で写す)。transplant の重ね先は `fleet-<transplant file の id>` の行。次に transplant 3本を同 id の行へ重ねる(`shelf: transplant`、`claimed-output`、`smoke` を fleet file から写し、`path` は `smoke.isolated-cwd` の expanduser 値。行は増えない。同 id の行が無ければ exit 1 `transplant id=<id> has no catalog claim`)。既存 id は上書きしない(`skipped-existing=<n>`)。fleet repo には書かない。stdout に `IMPORT-OK rows-written=<n> skipped-existing=<m> promoted=3 catalogs=7 transplant=3`。stderr は1件1行: `source-grades` が空の claim に `no source-grades id=<id>`、同一 claim id が catalog 間で内容違いなら `conflict id=<id>`(後の cycle を採った旨)。どちらも exit は 0 のまま。
  - `python3 shelf.py search --shelf <dir> --question <text> --classes <csv> [--genre <csv>] [--limit <n>] --out <file>` ── question を語に割り(区切りは Unicode の空白・句読点・括弧・記号(`re.split(r'[\s\W_]+', q)` の結果。`、` `。` `・` `:` `()` `()` も区切り。空の語は捨てる。Phase 4 の質問は `各`、`source`、`arxiv`、`reddit`、…、`API`、`CLI`、`クエリ形`、… の語になる)。`--langs` は無い。`lang` は文字種で決める: 語や文に漢字があれば `zh`、ひらがな・カタカナがあれば `ja`(漢字と同居なら `ja` が勝つ)、どちらも無ければ `en`。`sent[].lang` はその語、`docs[].lang` は行の `claim` に対して同じ規則)、語ごとに `claim`・`master.who`・`master.shipped`・`genre`・`class` へ大小文字無視で照合して行を拾う(ASCII 英数字だけの語は前後が英数字でない位置での一致 = 語境界一致、それ以外の語は部分一致)。並びは `--genre` 一致の行を先に(一致語数の降順、同数は id 昇順)、次に語一致だけの行を一致語数の降順(同数は id 昇順)。語一致だけの行は `--limit <n>`(既定 20)件で切り、`--genre` 一致の行は上限に数えない。Phase 2 の output-contract 形で `--out` に書く: `{source: "shelf", question, sent: [{kind: "query", text: <語>, lang, target: "shelf"}], docs: [{url: "shelf:<row id>", title: <claim>, class: <row.class>, grade: <row.grade>, fetched: true, master: <row.master>, why: "hits: <一致語の csv>", terminal-url: <source-urls[0]>, needs-chase: false, lang, api: null}], rejected: [], skip-reason: null, tools_count: 0, tools_list: []}`。`--classes` は絞り込み(空なら全 class)。`--genre <csv>` は、行の `genre` 配列に csv のいずれかを含む行を語の一致が無くても拾う(その行の `why` は `genre: <一致した genre の csv>`、語の一致もあれば `hits: <csv>; genre: <csv>`。並べ順では genre 一致を一致語 1 つ分に数える。省略時は語の一致だけ)。model は呼ばない。
  - `python3 shelf.py add-row --shelf <dir> --json <file>` ── 1行を schema 検証してから `rows/<id>.json` に置く。既存 id は exit 2 `EXISTS`。
  - `python3 shelf.py update-row --shelf <dir> --id <row id> --json <patch file>` ── 既存行に patch(JSON object)を浅く merge し、schema 検証して書き戻す(`explanation` は patch に `explanation-append` key があれば末尾追記)。無い id は exit 2 `MISSING`。adopt の解説追記と transplant 昇格(`shelf`・`path`・`smoke` の更新)はこれで行う。

**Acceptance**:
- `~/Projects/exsource-shelf` が git repo で、初回 commit に `README.md`・`.gitignore`・`rows/`(import 済み)・`index.md` が入っている。
- `rows/` の件数 = 7 catalog の unique claim id と transplant 3 id の和集合の数。2026-09-02 の実測は unique 304(6 fleet-1 catalog で 257、search-methodology catalog 47、重なりなし)で、transplant 3 id は全部その中にあるので 304。Validation は実測を固定値にせず2経路で照合する。
- `shelf == transplant` の行がちょうど 3 で、その `smoke.isolated-cwd` は fleet の値そのまま(`~/ex-source-fleet-smoke-m1/agent-reach`、`~/ex-source-fleet-smoke-m1/lit-sm-04`、`~/ex-source-fleet-smoke-m1/sm-gh-04-jina-nodedeepresearch`。basename は id と一致しないことがある)で、lint の realpath 条件を満たす。
- Validation 内で行う commit(`exsource: import fleet harvest`)の tree に `README.md`・`.gitignore`・`index.md`・`rows/` 全件が入っている(allow-list の 5 行が無いと rows/ が ignore される)。
- `lint` が `LINT-OK` を返す。

**Validation**(bash):
```bash
S=~/harness/agent-harness/skills/exsource/scripts
F=~/Projects/ex-source-fleet
D=~/Projects/exsource-shelf
T=${T:-$(mktemp -d)}
FB=~/.local/state/exsource/fleet-before.txt                 # written by 手順 0 (対象), before the phase's first write
python3 $S/shelf.py import-fleet --shelf $D --fleet $F | tee $T/import.txt | grep -q '^IMPORT-OK' && grep -q 'promoted=3' $T/import.txt && grep -q 'catalogs=7' $T/import.txt && grep -q 'transplant=3' $T/import.txt && echo IMPORT-COUNTS-OK   # expected: IMPORT-COUNTS-OK
python3 $S/shelf.py reindex --shelf $D
python3 $S/shelf.py lint --shelf $D | grep -q '^LINT-OK' && echo LINT-PASSED   # expected: LINT-PASSED
a=$(ls $D/rows/*.json | wc -l | tr -d ' ')
b=$( (jq -r '.claims[].id' $F/work/fleet-1/catalog.json $F/work/fleet-1/cycle-{2,3,4,5,6}/catalog.json $F/work/fleet-1/search-methodology-catalog.json; jq -r '.id' $F/shelf/transplant/*.json) | sort -u | wc -l | tr -d ' ')
[ "$a" = "$b" ] && echo ROWS-MATCH $a || echo ROWS-MISMATCH $a $b   # expected: ROWS-MATCH
[ "$(jq -r '.shelf' $D/rows/*.json | grep -c transplant)" = 3 ] && echo TRANSPLANT-3 || echo TRANSPLANT-BAD   # expected: TRANSPLANT-3
diff <(jq -r '.smoke["isolated-cwd"]' $F/shelf/transplant/*.json | sort) <(jq -r 'select(.shelf=="transplant")|.smoke["isolated-cwd"]' $D/rows/*.json | sort) && echo CWD-MATCH   # expected: CWD-MATCH (empty diff)
python3 $S/shelf.py import-fleet --shelf $D --fleet $F | grep -q 'rows-written=0' && echo IDEMPOTENT   # expected: IDEMPOTENT (second import writes 0 rows)
g=$(jq -r 'select(.genre|index("search-methodology"))|.id' $D/rows/*.json | wc -l | tr -d ' '); python3 $S/shelf.py search --shelf $D --question 'zznosuchword' --classes '' --genre search-methodology --out $T/gs.json && [ "$g" != 0 ] && [ "$(jq '.docs|length' $T/gs.json)" = "$g" ] && echo GENRE-SEARCH-MATCH $g   # expected: GENRE-SEARCH-MATCH <n> (rows whose genre holds search-methodology, 47 on 2026-09-02; the single separator-free question word matches no claim, so every hit is a genre hit)
python3 $S/shelf.py search --shelf $D --question 'GitHub reddit YouTube bilibili' --classes '' --limit 5 --out $T/ls.json && [ "$(jq '.docs|length' $T/ls.json)" = 5 ] && [ "$(jq -r '.docs[].why' $T/ls.json | grep -c '^hits: ')" = 5 ] && echo LIMIT-5-OK   # expected: LIMIT-5-OK (word-only hits are cut at --limit; each of the four source names matches well over 5 imported rows, 36..90 on 2026-09-02)
python3 $S/shelf.py search --shelf $D --question 'zznosuchword' --classes '' --genre search-methodology --limit 1 --out $T/gl.json && [ "$(jq '.docs|length' $T/gl.json)" = "$g" ] && echo GENRE-UNCAPPED   # expected: GENRE-UNCAPPED (genre hits do not count toward --limit)
python3 -m unittest discover -s $S/tests -p 'test_shelf.py' && echo TESTS-OK   # expected: TESTS-OK (unittest exits 0 only on OK)
diff <(git -C $F status --porcelain; git -C $F rev-parse HEAD) $FB && [ $FB -ot $D/.git ] && echo FLEET-UNTOUCHED   # expected: FLEET-UNTOUCHED (status + HEAD unchanged, and the snapshot predates the shelf repo's git init)
git -C $D check-ignore -q rows/$(ls $D/rows | head -1) && echo ROWS-IGNORED-BAD || echo ROWS-NOT-IGNORED   # expected: ROWS-NOT-IGNORED
git -C $D add -A && git -C $D commit -q -m 'exsource: import fleet harvest' && echo COMMITTED   # expected: COMMITTED
[ "$(git -C $D ls-tree -r --name-only HEAD | grep -E -c '^(README.md|.gitignore|index.md)$')" = 3 ] && echo TREE-TOP-3   # expected: TREE-TOP-3
[ "$(git -C $D ls-tree -r --name-only HEAD | grep -c '^rows/')" = "$a" ] && echo TREE-ROWS-MATCH   # expected: TREE-ROWS-MATCH
```

**Escalation**: なし。新 repo の作成・import は `rm -rf ~/Projects/exsource-shelf` で戻せる。fleet repo は読むだけなので破壊経路が無い。git-init skill が `leak-check` の hook を入れる過程で `~/Projects/exsource-shelf` の外に触る操作を提案したら、それは plan の穴として止める。

**うまくいかない時**: catalog の claim に `source-grades` が無い(空配列)行があれば `grade` を `C` とし knowledge 行に入れる(採択根拠ではなく素材として残す。判定: import-fleet が stderr に `no source-grades id=<id>` を出す。2026-09-02 実測は 0 件)。transplant の id と同じ catalog claim が無い(判定: exit 1 `transplant id=<id> has no catalog claim`)なら、`grep -rl '<id>' ~/Projects/ex-source-fleet/work` で id を名指す research file を開き、その `claim`・`source-urls`・`master` を写した knowledge 行を先に `add-row` してから import-fleet を再実行する(2026-09-02 実測は 3 本とも catalog にある)。同一 claim id が catalog 間で内容違いなら後の cycle(cycle 番号の大きい方)を採る(判定: import-fleet が `conflict id=<id>` を stderr に出す)。git-init skill が無い環境なら `git init` + 手書き allow-list `.gitignore`(`*` を無視してから `!README.md !.gitignore !rows/ !rows/** !runs/ !runs/** !index.md` を復活)で代替し、leak-check の hook は `git config core.hooksPath` で `~/harness/agent-harness/skills/leak-check/hooks` を指す(判定: `ls ~/.claude/skills/git-init/SKILL.md` が無い)。

### Phase 2: skill 骨格 ── per-source 表・brief template・dispatch・gate・登録

**対象**:
- create: `~/harness/agent-harness/skills/exsource/SKILL.md`(初版: frontmatter、invariants block、per-source 表の読み方、brief render と dispatch の呼び方、hole の読み方まで。波の運転手順は Phase 3 で追記する)
- create: `skills/exsource/reference/sources.json`(per-source 表)
- create: `skills/exsource/reference/output-contract.json`(worker 出力 schema)
- create: `skills/exsource/templates/brief.md`(source brief の template)
- create: `skills/exsource/scripts/brief.py`、`scripts/dispatch.py`、`scripts/gate.py`
- test: `skills/exsource/scripts/tests/test_brief.py`、`test_dispatch.py`、`test_gate.py`
- modify: `~/harness/agent-harness/registry.toml`(`[skills.exsource]` block 追加)
- 読むだけ: `~/Projects/ex-source-fleet/seat-briefs/*.md`(15本)、`fleet-spec.json`、`work/g0-video-bilibili-account.json`・`work/c5-video-bilibili-account.json`・`work/f1-video-bilibili-account.json`(412 の記録)、`~/Projects/trawl/trawl.py`(`--help` のみ)、`instruments/gate.py`(check_class_coverage 333行・check_skip_log_complete 380行・check_sources_fetchable 491行・check_catalog_adopt_min 552行・check_shelf_split 783行・check_smoke_isolated 842行・path_inside 265行・harness_root 276行)、`instruments/test_gate.py`、`~/harness/agent-harness/skills/grill/scripts/regen.py`(STRIP_ENV 43–47行、isolated_home 157–164行)、`skills/seats/scripts/grok.py`(241–258行の cmd 組立、305–395行の失敗判定順)、`harness/global/reference/grok-manual.md` §0・§4.3・§4.6・§5.2

**Interfaces**:
- Consumes: Phase 1 の `row.schema.json` と `shelf.py`(gate の shelf 系 check と local bind の dispatch が使う)。
- Produces: `reference/sources.json` ── 配列。各要素:
  - `id` string(下の20)、`status` enum `active | stub | partner`(partner は単独では dispatch されず、pointer file を消費する worker: community-x-chase は `chase-partner: true` の行の needs-chase pointer、api-probe は `queries.json` の `site`・`probe-sites` の domain)
  - `bind` enum `web | shell | x | local | mixed | null`(web = `--tools web_search,web_fetch,read_file,grep,list_dir`、shell = `--tools read_file,grep,list_dir,run_terminal_cmd`、x = `--tools x_search`、mixed = `--tools web_search,web_fetch,read_file,grep,list_dir,run_terminal_cmd`(Phase 4 が `send-shape.bind` に書く時だけ現れる。行の `bind` には現れない)、stub は null、local = grok を呼ばず `shelf.py search --shelf <shelf> --question <q> --classes <declared> --out <file>` を実行しその出力を payload にする)
  - `canary` integer|null(Phase 2 で実測して書く。導出期待値: web 9、shell 6、x 26。mixed(導出 10)は行の `bind` に無いので Phase 2 では測らず、Phase 4 が `send-shape.bind: mixed` を書いた行の初回 dispatch(Phase 5)で `canary-filled` が `send-shape.canary` を埋める。22 は無効化、32 は flag 未到達。local と stub は null)、`canary-note` string|null(実測できなかった理由。`null` が正常。web/shell/x の active・partner 行で `canary` と `canary-note` が両方 null なのは違反)
  - `route` string(method の1行。fleet route-registry から逐語)
  - `ceiling` enum `A|B|C|null`、`raise` enum `fetch-raises-to-B | fetch-does-not-raise | null`、`wayback` enum `first | global | null`(stub と shelf は null)
  - `chase-partner` boolean(true なら phase-2 chase worker を needs-chase pointer に対して別 dispatch する。community-x のみ true)
  - `do-not-invent` string(fleet brief の禁止句を逐語。brief に無い禁止句は exsource の追加で、出所の file を `failure-modes` に書き添える ── bilibili の 412 文は `work/g0-video-bilibili-account.json`・`work/c5-video-bilibili-account.json`・`work/f1-video-bilibili-account.json` 由来)
  - `failure-modes` string[](fleet 8走行で記録された落ち方)
  - `send-shape` object|null ── `{variant: "fleet-brief"|"revised"|"fleet-brief-kept", template: string, langs: string[], bind: <bind>|null, cwd: string|null, canary: integer|null, decided-by: string|null, reason: string|null}`。Phase 2 は active 15 行に `variant: "fleet-brief"`、`template` と `langs` は下の初期値表の逐語、`bind`・`cwd`・`canary`・`decided-by`・`reason` は null を書く(実験はしない)。Phase 4 が `variant` を `revised`(直した)か `fleet-brief-kept`(直す根拠が出なかった)にし、`decided-by`(`shelf:<row id>` か `run:<run-id>/waves/NN`)と `reason` を非 null にする。`bind` 非 null は行の `bind` の差し替え(mixed、shelf の shell)、`cwd` 非 null は shelf 行の `"<shelf>/rows"` だけ(`<shelf>` は dispatch の `--shelf` で展開)。`canary` は `bind` 非 null の時だけ意味を持ち、Phase 4 は null で置き、初回 dispatch の `canary-filled` が埋める。stub と partner は Phase 2 で `send-shape` を持つ(partner は下の固定値、stub は null)。
  - `skip-reason` string|null(stub は固定文)
  - `deny` string[](dispatch 時に `--deny` へ渡す規則。既定 `["Bash(rm *)","Bash(git push *)","Bash(git commit *)","Bash(mv *)","Write","Edit"]`、code-github は `Bash(gh api -X DELETE *)` を足す)
  - 20行の id と初期値(active 15、partner 2、stub 3):

    | id | status | bind | route | ceiling | raise | wayback | chase-partner | do-not-invent |
    |---|---|---|---|---|---|---|---|---|
    | literature | active | web | `export.arxiv.org/api/query`; gamedeveloper; vendor-docs(fleet brief 逐語)。web_search は補助 | A(arxiv 経路は B 上限、A は一次論文・vendor-docs 全文のみ) | null | global | false | Do not invent JSTOR |
    | community-reddit | active | web | web_search `site:reddit.com`、本文は Wayback 先行(max-attempts 3)→ live | C | fetch-raises-to-B | first | false | Do not start at live www 403 |
    | community-x | active | x | bind は `--tools x_search`(fleet brief 逐語)。worker 内で `x_semantic_search` / `x_keyword_search`(mode `Top`/`Latest`)を使う | C | fetch-does-not-raise | global | true | Do not name x_keyword_search in --tools; do not web_fetch or shell on this bind |
    | code-github | active | shell | `gh search code` で語を引き、返った named file を `raw.githubusercontent.com` で全文読む | A | null | global | false | Repo-list SERP is not the finding; do not glob dot-directories |
    | video-youtube | active | shell | `yt-dlp` で検索・metadata(`ytsearchN:`。exsource の追加で fleet には無い。fleet の method は `yt-dlp/ffmpeg for frames` で検索を持たない)と説明文取得 | B | null | global | false | Do not invent a YouTube API |
    | video-bilibili | active | shell | `api.bilibili.com/x/web-interface/search/type`(JSON、WBI・cookie 不要、fleet 逐語)に `?search_type=video&keyword=<zh>` と header `User-Agent` + `Referer: https://search.bilibili.com`(g0 走行: bare curl は 412)、中国語 keyword | B | null | global | false | Do not curl bare (no Referer → 412); keywords answered with code -412 (banned, either language) go to rejected, never Wayback |
    | itch-io | active | web | route-registry に method 無し(fleet brief: `No route-registry method`)。exsource の暫定 route は bind の web_search `site:itch.io` + page fetch | null(Phase 4 の走行で B 到達を確認できなければ skip-reason) | null | global | false | Do not invent an itch API |
    | chinese-csdn | active | web | `so.csdn.net/api/v3/search?q=<q>&t=blog`(JSON、auth none) | B | null | global | false | Do not invent auth |
    | chinese-juejin | active | web | `api.juejin.cn/search_api/v1/search?query=<q>`(JSON、auth none) | B | null | global | false | Do not invent auth |
    | chinese-segmentfault | active | web | `api.segmentfault.com/search?q=<q>`(JSON)/ `/search?q=` HTML `__NEXT_DATA__` | B | null | global | false | Do not invent auth |
    | chinese-wechat-mp | active | web | `weixin.sogou.com/weixin?type=2&query=<q>`(HTML)/ baidu `site:mp.weixin.qq.com` | B | null | global | false | Do not invent a WeChat login or cookie path |
    | chinese-zhihu | active | web | SERP snippet + 転載 mirror(Tencent Cloud 等)のみ。直接は 403 zse-ck | C(mirror で B) | fetch-raises-to-B(mirror のみ、Wayback は上げない) | first | false | Do not invent a zse-ck bypass or login |
    | web-general | active | web | web_search を question の言語変種(en/zh/ja)で引き、上位 page を web_fetch | A(全文取得時) | null | global | false | Do not adopt a SERP snippet as the finding |
    | hf | active | shell | `curl https://huggingface.co/api/models?search=<q>&sort=downloads&limit=20`(公開 Hub API)と model card 取得。clone は `python3 ~/Projects/trawl/trawl.py clone hf:<org>/<model> --vault <isolated cwd>`(clone 先は trawl の規則で `<isolated cwd>/raw/clones/<org>__<model>`、stdout の JSON `localization: cloned:<dest>` から読む) | A(model card・README 全文) | null | global | false | Do not download weights; do not invent an auth token path |
    | shelf | active | local | `shelf.py search --shelf <shelf> --question <q> --classes <declared> --genre <question.json.genre の csv> --out <file>` | null(行の grade を継承) | null | null | false | Do not re-grade a shelf row |
    | community-x-chase | partner | web | community-x の `needs-chase` pointer の destination URL だけを消費。終端の成果物を fetch(max-attempts 3 → Wayback → skip-reason)し、終端の class(code-github / video-* / itch-io / literature / hf / web-general)で再格付け。X を再検索しない | null(格付けは終端 class の ceiling で行う。JSON は null) | null | global | false | Do not re-search X; do not invent a destination that was not in the post |
    | api-probe | partner | web | `queries.json` の `site`(初出の波だけ)と `probe-sites` の domain だけを消費。`https://<domain>/` を fetch して developer / API / docs へのリンクを読み、`/robots.txt`・`/openapi.json`・`/swagger.json`・`/wp-json/`・Discourse `/latest.json`・`/.well-known/` を試し、公開 API があればその文書 page(無ければ応答した endpoint)を domain ごとに最大 1 件の doc にし、doc に `api: <base URL>` を持たせる。無ければ doc 0 件 | A(公式 API 文書の全文を fetch できた時。endpoint の応答だけなら B) | null | global | false | Do not invent an API that no fetched page or endpoint shows; do not guess auth |
    | forums | stub | null | n/a | null | null | null | false | skip-reason: `no verified method in route-registry; not in-registry` |
    | wikis | stub | null | n/a | null | null | null | false | skip-reason: `no verified method in route-registry; not in-registry` |
    | chinese-xiaohongshu | stub | null | n/a | null | null | null | false | skip-reason: `route-registry 2026-08-24: method none, login wall. Log, do not invent a proxy.` |

- Produces: `sources.json` の `send-shape` 初期値(active 15 行。`template` は brief の `{{queries}}` に逐語で展開される送信形の指示文、`langs` は question を書き直す言語):

  | source | template(fleet brief の方法) | langs |
  |---|---|---|
  | literature | arxiv API `search_query=all:<terms>` を web_fetch + vendor-docs を web_search | en |
  | community-reddit | web_search `site:reddit.com <q>` → 本文は Wayback 先行(max-attempts 3)→ live | en |
  | community-x | `x_semantic_search(query=<q en>, limit=20)` then `x_keyword_search(query=<2-3 語>, mode=Top, limit=20)` ── needs-chase pointer は phase-2 chase worker(web bind)へ回して終端で再格付け | en |
  | code-github | `gh search code <terms>` → named file を raw で全文 | en |
  | video-youtube | `yt-dlp "ytsearch20:<q>" --dump-json --flat-playlist` → 上位の説明文取得 | en |
  | video-bilibili | API `search/type` に中国語 keyword(header `User-Agent` + `Referer: https://search.bilibili.com` 付き) | zh |
  | itch-io | web_search `site:itch.io <q>` → page fetch | en |
  | chinese-csdn | `so.csdn.net/api/v3/search?q=<q zh>&t=blog` | zh |
  | chinese-juejin | `api.juejin.cn/search_api/v1/search?query=<q zh>` | zh |
  | chinese-segmentfault | `api.segmentfault.com/search?q=<q zh>` | zh |
  | chinese-wechat-mp | `weixin.sogou.com/weixin?type=2&query=<q zh>` | zh |
  | chinese-zhihu | web_search SERP → 転載 mirror を fetch | zh |
  | web-general | web_search を en/zh/ja の3変種 → 上位5 page を fetch | en, zh, ja |
  | hf | Hub API `models?search=<terms>&sort=downloads&limit=20` → model card fetch | en |
  | shelf | `shelf.py search`(grep、model 呼び出し無し。`bind` null) | (空配列。local bind は brief を使わない) |

- Produces: `reference/output-contract.json` ── worker が `text` に返す JSON の schema。required: `source, question, sent, docs, rejected, skip-reason, tools_count, tools_list`。
  - `sent` `[{kind: "query"|"request", text, lang, target}]`(実際に発行した検索語・request を全部)
  - `docs` `[{url, title, class, grade, fetched: boolean, master: {who, shipped}|null, why: string, terminal-url: string|null, needs-chase: boolean, lang, api: string|null}]`(`api` は全 source の doc が持つ key。api-probe の doc だけ公開 API の base URL、他の source の doc は null ── shelf.py search の doc(local bind、上の Phase 1 の形)も null を書く。偽 envelope も同じ: api-probe.json の doc だけ `https://example.org/api`、他 16 本は null。`dispatch.py` は他の key と同じく欠落を hole にする)
  - `rejected` `[{url, reason}]`、`skip-reason` string|null、`tools_count` integer、`tools_list` string[]
- Produces: `templates/brief.md` ── slot: `{{source_id}} {{route}} {{ceiling}} {{raise}} {{wayback}} {{do_not_invent}} {{question}} {{focus}} {{queries}} {{pointers}} {{langs}} {{withhold}} {{output_contract}}`(`{{pointers}}` は partner 行だけが使う: `--pointers` の file の `[{url, from-post, why}]` を1行ずつ列挙。api-probe の pointer は `url` が `https://<domain>/`、`from-post` は null。他の行では空)。fleet brief の共通部(withhold「他 class の結果・順位・確認すべき技法 list・owner の勘を渡さない。depth 0」、question shape「who is the master in this class for this topic and what did they actually ship」、canary 指示「list every tool you can call, whether or not you used it」)は template 側に固定。
- Produces: `scripts/brief.py render --source <id> --question <text> [--focus <text>] [--queries <file>] [--pointers <file>] --out <file>` ── sources.json と template から brief 文を書く。partner 行は `--pointers` 必須(無ければ exit 2 `POINTERS-REQUIRED`)で、`send-shape` は Phase 2 で手書きの固定値(Phase 4 も直さない)。community-x-chase: `{variant: "fixed", template: "Fetch each pointer's destination URL (max-attempts 3, then Wayback, then skip-reason); grade by the terminal class; write each doc's url exactly as the pointer url you were given; do not search X again", langs: [], bind: null, cwd: null, canary: null, decided-by: null, reason: null}`。api-probe: `{variant: "fixed", template: "For each pointer domain: fetch its homepage and follow any developer / API / docs link, then try /robots.txt, /openapi.json, /swagger.json, /wp-json/, /latest.json and /.well-known/; if the site exposes a public API, report exactly one doc for the domain whose url is the API documentation page (or the responding endpoint when no docs page exists) and whose api field is the API base URL; report no doc for a domain with no public API; never invent an endpoint or an auth scheme that no fetched page shows", langs: [], bind: null, cwd: null, canary: null, decided-by: null, reason: null}`。`{{queries}}` は `send-shape.template` を先に置き、その後に `--queries` の file(`{queries: [{text, lang}]}` 形。run.py wave が `queries.json` の `shared` + `per-class[<id>]` から source ごとに `waves/NN/dispatch/<source>.queries.json` に落としたもの)の語を列挙する。`{{focus}}` は `--focus`(run.py wave は `next.json.focus` を渡す。無ければ空)。`{{langs}}` は `send-shape.langs`(空配列なら `["en"]`)。stub 行なら exit 3 `STUB`。
- Produces: `scripts/dispatch.py` の契約:
  - `python3 dispatch.py --source <id> --brief <file> --out <file> [--cwd <scratch>] [--shelf <dir>] [--classes <csv>] [--genre <csv>] [--inspect-out <file>] [--substitute-runtime codex] [--timeout 1800] [--question <text>]`(`--question` は有効 bind が local の時だけ必須 ── 無ければ exit 2 `QUESTION-REQUIRED`。他の bind では読まない)。bind の決め方: `send-shape.bind`(null なら行の `bind`)。cwd は `send-shape.cwd` / `--cwd` の順で、どちらも null なら dispatch が `~/.local/state/exsource/scratch/<source>-<UTC 時刻 YYYYMMDDTHHMMSS>/` を空で作ってそれを `<scratch>` にする(`--out` の `argv` にその path が載る。shell/mixed bind の worker が呼び手の cwd を継ぐ経路は無い)。`EXSOURCE_SHOW_DISPATCH=1` でも同じ形の path を argv に組む(dir は作らない)。canary の期待値は有効 bind を決めた出所の `canary` だけを見る: `send-shape.bind` 非 null なら `send-shape.canary`、行の bind なら行の `canary`(行の値へ落ちるのは行の bind を使う時だけ)。期待値が null(未計測)で runtime が grok なら不一致 hole を出さず、出力に `canary-filled: <tools_count>` を書き(local と codex では `canary-filled` は常に null)、呼び出し側(run.py)がその値を同じ出所(`send-shape.canary` / 行の `canary`)に書き戻して `canary-note` を null に戻す。cwd の中の literal `<shelf>` は `--shelf` の値に置換してから使う(Phase 4 が shelf 行の `send-shape` を `bind: shell, cwd: "<shelf>/rows"` に直した場合)。だから `--shelf` は local bind と `<shelf>` を含む cwd で必須、無ければ exit 2 `SHELF-REQUIRED`。`--classes` は local bind で必須(`question.json` の `classes` を呼び出し側の `run.py wave` が渡す)、無ければ exit 2 `CLASSES-REQUIRED`。`--genre` は local bind でだけ読み、そのまま `shelf.py search --genre` に渡す(省略時は付けない。他の bind では読まない)
  - 組み立てる argv(bind ごと): `grok -p <brief 本文(brief.py が `{{output_contract}}` slot で末尾に OUTPUT CONTRACT を1回だけ埋めたもの。dispatch は足さない)> -m grok-4.7 --effort high --output-format json --tools <bind の list> --disallowed-tools Agent --deny <sources.json の deny を1つずつ> --cwd <scratch>`。x bind は `--tools x_search`。local bind は grok を呼ばず `shelf.py search --shelf <shelf> --question <--question の値> --classes <--classes の値> [--genre <--genre の値>] --out <tmp>` を実行し、その出力(既に output-contract 形)をそのまま payload にする(`runtime: local`、`argv` は shelf.py の argv、`tools_count` 0 は canary 照合の対象外)。
  - 環境: `os.environ` を写して `GROK_{CLAUDE,CURSOR}_{SKILLS,RULES,AGENTS,MCPS,HOOKS}_ENABLED=false` を上書き、`HOME` を一時 dir(`~/.grok` だけ symlink)に向ける。`subprocess.run(..., stdin=subprocess.DEVNULL, timeout=<timeout>)`(stdin は grok・codex どちらも閉じる ── codex は開いたままだと `Reading additional input from stdin...` を出して待ち続ける。seats/reference/codex-json.md の記載)。
  - 出力 `--out` の形: `{source, runtime: "grok"|"codex"|"local", argv: [...], started, seconds, exit, ok: boolean, hole: string|null, canary-filled: integer|null, canary-degraded: integer|null, payload: <contract 形>|null, envelope: {stopReason, num_turns, total_cost_usd, sessionId}|null}`(`canary-filled` は期待 canary が null だった時だけ `tools_count` を持つ)。
  - 引数検査は dispatch より前、順は STUB(exit 3) → NO-SUBSTITUTE-ROUTE(exit 4) → SHELF-REQUIRED → CLASSES-REQUIRED → QUESTION-REQUIRED(exit 2 の3つのうち CLASSES と QUESTION は local bind だけ、SHELF は local bind と `<shelf>` を含む cwd。最初に欠けた1つだけを名指して止まる): `--substitute-runtime codex` が web/x bind の source に付いていれば何も呼ばずに exit 4。stub 行は exit 3 `STUB`。
  - 失敗判定の順(すべて `ok:false` + `hole` 文言、retry しない): binary 無し → `subprocess.run` の timeout 超過(process を kill し `hole: "timeout <n>s"`、`seconds` は timeout 値)→ exit 非0(stderr 先頭 200 字を hole に) → stdout が JSON でない → envelope に `error` → `text` に釣り合った JSON object が無い → 必須 key 欠落 → `tools_count` が期待 canary より大きい、または 22・32(`--tools` 無効化 / 未到達の署名)(`hole: "canary <n> != expected <m>"`; ただし payload は残す)。期待より小さい `tools_count` は hole にしない ── grok-manual §4.3 の実測どおり、検索 job の側仕事になった count canary は使った tool だけを数えて縮む(`tools_count: 2` の実測がある)ので、`ok: true` のまま `--out` に `canary-degraded: <n>` を書き、skips には載せない。`runtime: codex`(`tools_count` は codex 自身の tool 数)と `runtime: local` は canary 照合の対象外で `canary-degraded` も null。tool を使う worker の `num_turns == 1` は hole にしない(X/web の backend tool は turn を増やさない)。
  - `--substitute-runtime codex`: 有効 bind(上の解決順で決まる bind)が shell のものだけ受け付け(local は grok を呼ばないので代替の対象外。付いていても無視して shelf.py を走らせる)、`codex exec --sandbox read-only --skip-git-repo-check --json -m gpt-5.6-sol -c model_reasoning_effort=high -C <scratch> <prompt>` の最終 message から同じ payload を取る(canary 照合はしない ── 上の失敗判定の順のとおり)。有効 bind が web/x/mixed なら exit 4 `NO-SUBSTITUTE-ROUTE` で `--out` に `hole` を書く(codex の web 検索は未計測なので代替経路にしない。mixed も web_search を要するので同じ)。
  - offline: `EXSOURCE_SHOW_DISPATCH=1` で stdout に3行 `argv: <shlex.join(argv) の1行>`、`env: <上書きした GROK_* の csv>`、`prompt-bytes: <n>` を出して終了(model を呼ばない。argv は空白区切りの1行なので `--tools x_search` のような並びを grep できる)。`EXSOURCE_FAKE_ENVELOPE=<dir>` で grok を呼ばず `<dir>/<source>.json` を grok の stdout の代わりに読む ── 中身は grok が `--output-format json` で出す stdout JSON そのもの(`stopReason`・`num_turns`・`total_cost_usd`・`sessionId` と、`text` に output contract の JSON 文字列)で、dispatch は本物と同じ手順で parse する ── ただし canary の照合と `canary-filled` は行わない(`canary-filled` は常に null、canary 不一致の hole も出さない。fixture の `tools_count` は計測ではないので sources.json に書き戻さない)。`--out` の `runtime` は有効 bind のもの、`argv` は `["fake", "<file>"]`(file が無い source は `ok:false, hole: "fake envelope missing <source>"`)。有効 bind に関わらず読む(local も) ── 偽装するのは dispatch 全体であって grok だけではないので、乾走行の shelf も `shelf.py search` を走らせず `<dir>/shelf.json` を読む。この変数の下で `--inspect-out` が付いていれば `grok inspect` を呼ばず `{"fake": true}` をその file に書く。
  - 前置き: `--inspect-out <file>` が付いていれば dispatch 前に `cd <scratch> && grok inspect --json` をその file に保存(model 呼び出し無し)。run.py は grok を呼ぶ bind の source を初めて dispatch する波でだけ `waves/NN/inspect.json` を渡す。
- Produces: `scripts/gate.py check <name> [args] --shelf <dir> [--run <run-id>]` ── 出力は1行 `PASS|BLOCK|REQUIRES_DECISION <name> <detail>`、exit は PASS 0 / それ以外 1。check 名:
  - `class_coverage`(run の active 行ごとに: いずれかの波で A/B doc ≥1、または `skips.json` に理由、または dispatch 出力 `ok: true` で A/B 無し(swept-empty、PASS に `swept-empty: <id>` を添える)。hole(`ok: false`)だけで skips にも無い行は BLOCK ── `run.py wave` は hole の source を `skips.json` に `hole: <文言>` で書くので、通常は起きない)
  - `skip_log_complete`(run の各波で dispatch しなかった active/stub 行が全部 `skips.json` にある)
  - `adopt_min`(棚の run 分の行が 1 件以上あり、全部 grade A|B。0 件は BLOCK `adopt_min no rows for run`)
  - `sources_fetchable`(run 分の行の `source-urls` を HEAD/GET、2xx か Wayback URL。唯一の network check)
  - `shelf_split`(全行 `shelf ∈ {transplant, knowledge}`、transplant は smoke 非空)
  - `smoke_isolated`(transplant の `smoke.isolated-cwd` の expanduser → realpath が `~/harness` と棚 repo の外)
  - `wave_records`(各 `waves/NN/` に `dispatch/`・`new.json`・非空 `explain.md` があり、さらに `next.json` + 非空 `qa.md` の対か、`stop.json` のどちらかがある。`stop.json` の `by` が `owner` なら `qa.md` も必須、`skill` なら不要)
  - `rejects_reasoned`(`rejects.json` の全件に非空 `reason`)
  - `ranking_consistent`(`ranking.json` の `entries[].key` の集合 = 全波 `new.json` の `docs[].key` の和集合)
  - `stop_recorded`(`stop.json` があり `by ∈ {owner, skill}`)
  - `rows_explained`(run 分の棚の行が全部非空 `explanation` を持ち、かつ各波の `new.json` で grade A|B・`seen-in-shelf` 非 null・`ranking.json` の同 key entry が `status: rejected` でない文書について、その既存行の `explanation` に `[<run-id> wave NN]` の節がある。run-id が `-dry` で終わる run では後半の節チェックを行わない ── 乾走行の adopt は既存行に触らない)
  - `gate.py all --shelf <dir> --run <run-id>` は上の全 check を順に走らせ、最後に `GATE PASS` か `GATE BLOCK n=<件数>`(exit は PASS 0 / BLOCK 1)。
- Produces: `registry.toml` の block:
  ```toml
  [skills.exsource]
  source = "skills/exsource"
  # claude only: the skill drives grok CLI workers from a claude main session;
  # a grok session driving grok workers is not a shape this was designed for.
  targets = ["claude"]
  ```
- Produces: SKILL.md 初版の description(英語、1024 字以内、案): `Sweep 15 external sources (arxiv/vendor docs, reddit, X with a chase partner, an API probe on any site the owner narrows to, GitHub code, YouTube, bilibili, itch.io, five Chinese sites, the general web, Hugging Face, and the owner's own shelf) for one question by driving grok CLI workers from the main session, grade every document A/B/C, and after each wave explain only the wave's new documents to the owner in ranked order before the owner narrows the next wave. Adopted documents accumulate in one cross-genre shelf repo. Fires on "exsource", "調べて", "ソースを洗って", or any ask to find who shipped what on a topic across many sources. Not a fact checker or a verification panel (that is seats), not an unattended research loop, not a router to other skills.`

**Acceptance**:
- `python3 scripts/skillctl.py validate --all` が `VALID <N> skills`、N = `registry.toml` の `[skills.*]` block 数(2026-09-02 時点で 11、exsource を足して 12。別 session が chatgpt-web / task-list / self-harness の block を消しているので固定値にしない)。
- `python3 scripts/harnessctl.py --machine mac-main install` 後、`audit` の行 `target=claude name=exsource status=ok-link` が出る。
- `sources.json` の 20 行が上の表と一致し(id・status・bind・chase-partner を jq で照合)、active 15 行の `send-shape` が非 null で `variant` が `fleet-brief`・`decided-by` が null、web/shell/x の active・partner 16 行(active 14 + partner 2。shelf は local)の `canary` が整数(22・32 でない)、local と stub の `canary` が null。
- canary 実測: bind ごとに1回(web / shell / x の3回)、「自分が呼べる tool を全部列挙せよ」だけを task にした dispatch を走らせ、`tools_count` を同じ bind の行全部の `canary` に書く。期待: web 9、shell 6、x 26。22 が返ったら `--tools` の token を見直す(無効化)。
- gate の 11 check が unittest fixture で PASS/BLOCK 双方を通る。
- `dispatch.py` の offline 2 mode(`EXSOURCE_SHOW_DISPATCH`・`EXSOURCE_FAKE_ENVELOPE`)が unittest で通る。

**Validation**(bash):
```bash
H=~/harness/agent-harness; T=${T:-$(mktemp -d)}
S=$H/skills/exsource/scripts
J=$H/skills/exsource/reference/sources.json
N=$(grep -c '^\[skills\.' $H/registry.toml)
cd $H && python3 scripts/skillctl.py validate --all > $T/validate.txt && grep -q -x "VALID $N skills" $T/validate.txt && echo VALIDATE-OK   # expected: VALIDATE-OK (exit 0 and the VALID line present)
python3 scripts/harnessctl.py --machine mac-main install
python3 scripts/harnessctl.py --machine mac-main audit > $T/audit.txt; echo "audit-exit=$?"; [ "$(grep -c 'name=exsource status=ok-link' $T/audit.txt)" = 1 ] && echo AUDIT-LINK-OK   # expected: AUDIT-LINK-OK (audit-exit non-zero only if a row other than exsource drifts; record it, not this phase's failure)
python3 -m unittest discover -s $S/tests && echo TESTS-OK         # expected: TESTS-OK
[ "$(jq 'length' $J)" = 20 ] && echo SOURCES-20                    # expected: SOURCES-20
cat > $T/ids-expected.txt <<'EOF'
api-probe partner web false
chinese-csdn active web false
chinese-juejin active web false
chinese-segmentfault active web false
chinese-wechat-mp active web false
chinese-xiaohongshu stub null false
chinese-zhihu active web false
code-github active shell false
community-reddit active web false
community-x active x true
community-x-chase partner web false
forums stub null false
hf active shell false
itch-io active web false
literature active web false
shelf active local false
video-bilibili active shell false
video-youtube active shell false
web-general active web false
wikis stub null false
EOF
diff <(jq -r '.[]|"\(.id) \(.status) \(.bind) \(.["chase-partner"])"' $J | LC_ALL=C sort) $T/ids-expected.txt && echo IDS-MATCH   # expected: IDS-MATCH (empty diff); copy ids-expected.txt to $S/tests/fixtures/sources-ids.txt so test_gate.py asserts it from then on
[ "$(jq '[.[]|select(.status=="active" and .["send-shape"].variant=="fleet-brief" and .["send-shape"]["decided-by"]==null and (.["send-shape"].template|length)>0)]|length' $J)" = 15 ] && echo SEND-SHAPE-INITIAL-15   # expected: SEND-SHAPE-INITIAL-15 (Phase 4 turns every variant into revised or fleet-brief-kept)
[ "$(jq '[.[]|select(.bind!="local" and .bind!=null and .status!="stub" and .["canary-note"]==null)|.canary]|map(select(.==null or .==22 or .==32))|length' $J)" = 0 ] && echo CANARY-VALID   # expected: CANARY-VALID
[ "$(jq '[.[]|select(.bind!="local" and .bind!=null and .status!="stub")|.canary]|length' $J)" = 16 ] && echo CANARY-ROWS-16   # expected: CANARY-ROWS-16 (14 active non-local + community-x-chase + api-probe)
[ "$(jq '[.[]|select(.["canary-note"]!=null)]|length' $J)" = 0 ] && echo NO-CANARY-NOTE   # expected: NO-CANARY-NOTE (missing only after the grok-exhausted alternative; then report the rows)
jq -e '[.[]|select(.status=="active")|.["send-shape"]|.bind,.cwd,.canary]|all(.==null)' $J >/dev/null && echo SEND-SHAPE-NO-OVERRIDES   # expected: SEND-SHAPE-NO-OVERRIDES (Phase 2 writes no bind/cwd/canary override; Phase 4 may)
jq -e '[.[]|select(.bind=="local" or .status=="stub")|.canary]|all(.==null)' $J >/dev/null && echo LOCAL-STUB-CANARY-NULL   # expected: LOCAL-STUB-CANARY-NULL
[ "$(EXSOURCE_SHOW_DISPATCH=1 python3 $S/dispatch.py --source community-x --brief /dev/null --out /dev/null | grep -c -- '--json-schema')" = 0 ] && echo NO-JSON-SCHEMA   # expected: NO-JSON-SCHEMA
[ "$(EXSOURCE_SHOW_DISPATCH=1 python3 $S/dispatch.py --source community-x --brief /dev/null --out /dev/null | grep -F -o -e '--tools x_search' -e '--output-format json' -e '-m grok-4.7' -e '--effort high' -e '--disallowed-tools Agent' | sort -u | wc -l | tr -d ' ')" = 5 ] && echo ARGV-5   # expected: ARGV-5 (-F keeps the dot literal, so grok-4.7 does not pass)
python3 $S/dispatch.py --source literature --brief /dev/null --out /dev/null --substitute-runtime codex; [ $? = 4 ] && echo NO-SUBSTITUTE-ROUTE-OK   # expected: NO-SUBSTITUTE-ROUTE-OK (exit 4)
python3 $S/dispatch.py --source shelf --brief /dev/null --out /dev/null > $T/o1.txt 2>&1; [ $? = 2 ] && grep -q SHELF-REQUIRED $T/o1.txt && echo SHELF-REQUIRED-OK   # expected: SHELF-REQUIRED-OK (exit 2)
python3 $S/dispatch.py --source shelf --brief /dev/null --out /dev/null --shelf /tmp > $T/o2.txt 2>&1; [ $? = 2 ] && grep -q CLASSES-REQUIRED $T/o2.txt && echo CLASSES-REQUIRED-OK   # expected: CLASSES-REQUIRED-OK (exit 2)
python3 $S/dispatch.py --source shelf --brief /dev/null --out /dev/null --shelf /tmp --classes shelf > $T/o3.txt 2>&1; [ $? = 2 ] && grep -q QUESTION-REQUIRED $T/o3.txt && echo QUESTION-REQUIRED-OK   # expected: QUESTION-REQUIRED-OK (exit 2)
test -f ~/Projects/trawl/trawl.py && echo TRAWL-OK                # expected: TRAWL-OK (else the hf clone fallback in Global Constraints applies)
[ "$(wc -c < $H/skills/exsource/SKILL.md | tr -d ' ')" -lt 30720 ] && [ "$(grep -c '\*\*' $H/skills/exsource/SKILL.md)" = 0 ] && echo SKILL-SHAPE-OK   # expected: SKILL-SHAPE-OK (under 30720 bytes, no bold)
```

**Escalation**: なし。registry・install は transaction backup で戻せる(`harnessctl.py --machine mac-main rollback <transaction id>`)。canary 実測は grok を3回(web / shell / x)呼ぶだけで、外向きの副作用は無い。

**うまくいかない時**: canary が web で 9 以外(かつ 22・32 でもない)なら、その実測値を表に書いて期待値の方を直す(判定: 行の `canary` が null のまま `for i in 1 2 3; do python3 $S/dispatch.py --source <web bind の行> --brief <canary 実測に使った brief> --out $T/canary-web-$i.json; done` の3本(`T` は Validation fence の値)を取り、`jq -s '[.[]["canary-filled"]]|unique' $T/canary-web-{1,2,3}.json` が要素 1 個の配列で、その値が 9・22・32・null のどれでもない(22 / 32 / null はそれぞれ次の枝)。導出値は manual の「tokens + 2、web は +4」から出した推定で、実測が正)。22 が返るなら `--tools` の token 綴りを grok-manual §4.3 の filter 名表と照合して直す。32 なら `--tools` が argv に乗っていない(dispatch.py の組立を `EXSOURCE_SHOW_DISPATCH=1` で読む)。grok が枯渇していて canary が取れないなら(判定: envelope `error` に quota/limit)、その行の `canary` を null のままにし `canary-note` に `deferred: grok exhausted <日付>` を書く。Validation の CANARY-VALID の jq は `canary-note` 非 null の行を除いて数える。Phase 4 の初回 dispatch は期待値 null を hole にせず `canary-filled` を返すので、run.py がそれを該当の `canary` に書き `canary-note` を null に戻す(Phase 3 の乾走行は fake envelope で canary を埋めない)。`skillctl validate` が `quick_validate.py` の description 長で落ちるなら description を削る(判定: エラー文に `description`)。

### Phase 3: 走行ループ ── 波・新規・順位表・解説・質疑・停止

**対象**:
- create: `skills/exsource/scripts/run.py`
- create: `skills/exsource/scripts/canon.py`(URL 正規化)
- create: `skills/exsource/templates/explain.md`、`templates/qa.md`
- modify: `skills/exsource/SKILL.md`(走行手順の本文を追記)
- test: `skills/exsource/scripts/tests/test_run.py`、`test_canon.py`、fixture `tests/fixtures/dry/<source>.json`(active 15 + community-x-chase + api-probe の 17 本の偽 envelope)、`tests/fixtures/canon-distinct.json`(別文書と分かっている URL 対、5 組以上)
- create(検収用、一時): `~/Projects/exsource-shelf/runs/r-<日付>-dry/`(offline 乾走行。run-id の形 `r-YYYYMMDD-<slug>` に合わせ slug は `dry`。検収後に `rm -rf` で消す ── 乾走行の run dir は commit しない)

**Interfaces**:
- Consumes: Phase 1 `shelf.py`(add-row / update-row(patch key `explanation-append`、`{shelf, path, smoke}`)/ search / lint / reindex)、Phase 2 `dispatch.py`・`brief.py`・`gate.py`・`sources.json`(send-shape 初期値 `fleet-brief` 入り)、外部 tool `~/Projects/trawl/trawl.py`(Global Constraints の hf clone)。
- Produces: run dir `~/Projects/exsource-shelf/runs/<run-id>/`(run-id は `r-YYYYMMDD-<slug>`):
  - `question.json` `{question, target, genre[], classes[], started}`
  - `waves/NN/`(NN は 00 から。dir 名は2桁ゼロ埋め、`new.json`・行の `wave` は integer): `queries.json`(この波の送信計画 `{wave, shared:[{text, lang}], per-class:{<id>:[{text, lang}]}, focus, site: <domain>|null, probe-sites: string[]}`(wave は source ごとに `shared` + `per-class[<id>]` を連結して brief.py の `--queries` file `{queries: [{text, lang}]}` にする)。00 は `run.py new` が question から書く。01 以降は main が書いて `run.py queries` で置く)、`dispatch/<source>.json`(dispatch.py の出力そのまま)、`inspect.json`(grok を呼ぶ bind(web/shell/x/mixed)の source を初めて dispatch する波だけ。有効 bind で決める: shelf の有効 bind が local なら 01、Phase 4 で shelf の `send-shape.bind` が shell に直されていれば 00(Phase 3 の乾走行では常に 01)。`EXSOURCE_FAKE_ENVELOPE` 下でも同じ波に付き、中身は `{"fake": true}`)、`new.json`、`richness.json`(NN=01 のみ)、`explain.md`、`qa.md`(`next.json` を出す波と owner 停止の波で必須)、`next.json` または `stop.json`
  - `ranking.json`、`rejects.json`、`skips.json`、`stop.json`(run 直下。波の `stop.json` と同内容)
- Produces: `canon.py key <url>` ── 文書 key。規則: scheme と `www.` を落とす、`utm_*`・`fbclid`・fragment を落とす、末尾 `/` を落とす、arxiv は `arxiv:<id without version>`、github は `gh:<owner>/<repo>[/<path>]`(`blob/<ref>` と `raw.githubusercontent.com` を同一 path に畳む)、youtube は `yt:<video id>`、bilibili は `bili:<BV id>`、X は `x:<post id>`、huggingface は `hf:<org>/<name>`、それ以外は正規化 URL 文字列。
- Produces: `new.json` ── `{wave, docs: [{key, url, title, class, grade, master, why, terminal-url, source, rank, seen-in-shelf: <row id>|null, candidate-api: string|null}], counts: {returned, deduped, new}}`(`candidate-api` は api-probe の doc の `api` を wave が写す。他の source の doc は null)。`new` の定義: key が同 run の先行波の `new.json` に無い文書(grade・採否不問。台帳 q61)。第0波の shelf ヒットは第0波の新規として数える。`seen-in-shelf` は波を問わず、key が棚の行の `source-urls` の key と一致すればその行 id(adopt はこの文書に行を足さない)。第0波の shelf 文書は url が `shelf:<row id>` なので、`seen-in-shelf` にその id を直接入れ、key は `terminal-url`(= その行の `source-urls[0]`)の canon key にする ── 後の波で同じ文書が生で出ても key が一致する。
- Produces: `ranking.json` ── `{updated, wave, entries: [{key, rank, prev-rank|null, first-wave, grade, class, status: "live"|"rejected"|"adopted", row: <row id>|null, candidate-api: string|null}]}`(`candidate-api` は `rank` が `new.json` の doc から写す。`qa --candidate-source --api` はその手動 override)。順位規則(main が付ける): grade A > B > C を第1鍵、第2鍵は main が question への関連を読んで付ける相対順(同 grade 内)、第3鍵は class の多様性(同 class が連続しないよう繰り上げ)。rejected は順位表に残るが `status: rejected` で末尾へ。
- Produces: `explain.md`(日本語) ── template: 見出し `# 第 NN 波 ── 新規 <n> 件`、続けて新規を順位順に1件ずつ `## <rank>. <title>` 節(1行目は必ず `claim: <この文書が示すことの一文>`、続けて source / grade / master.who が何を出荷したか / なぜ関連 / URL / この文書が棚の既存行と重なるなら行 id)、末尾に `## 順位が動いた既出`(1行ずつ `<key>: <prev> → <now>`、動いていなければ「なし」)、`## この波の skip`(skips.json のこの波分)。新規 0 の波も見出しと2つの末尾節は書く。既出の再読み上げは書かない。
- Produces: `qa.md`(日本語) ── owner との質疑を発言単位で記録。各 item に `[drop <key>: <reason>]`(owner が落とした)か `[narrow: <classes>; focus: <text>; site: <domain>|null]`(絞り)か `[probe: <domain>]`(API を見るサイトの指名)か `[candidate-source <key>: <api url>]`(手動 override)か `[continue]`/`[stop]`/`[note]`(owner の言葉だけ)/`[batch-explain]` の1つ以上のタグ。skill は owner の言葉をそのまま書き、要約しない。
- Produces: `next.json` `{wave: NN+1, classes: [...], focus: string, site: string|null, probe-sites: string[], queries-hint: [...]}`。`skips.json` ── `run.py wave` がその波で dispatch しなかった active/stub 行と、dispatch したが出力が `ok: false` だった行を全部 `{wave, class, reason}` で追記する(owner の絞りは `next.json` に持ち、次の `wave` 実行時に skips へ落ちる。partner 行は載せない)。`reason` の語彙: `stub`、`wave-0-shelf-only`(第0波の shelf 以外)、`owner-narrowed-out`、`grok exhausted; no substitute route for <bind>`、`hole: <dispatch の hole 文言>`。
- Produces: `rejects.json` ── `[{key, url, wave, reason, said: <owner の言葉>}]`。理由無しの reject は書けない(run.py が拒否)。
- Produces: `stop.json` `{by: "owner"|"skill", wave, reason, zero-waves: <連続新規ゼロ数>}`。skill 停止規則: 直近2波の `new.json.counts.new` が共に 0 なら run.py は次波を作らず `stop.json` を `by: skill` で書き、報告する。owner が続行を指示したら main は停止した波に `run.py qa --wave NN --continue --said <owner の言葉>` を打って `qa.md` と `next.json` を作り(wave_records の対が揃う)、次波の `queries.json` を書いて `run.py queries` で置き、`run.py wave --force` で次波を作る。`wave --force` はその波と run 直下の `stop.json` を消し、`zero-waves` を継続カウント(q63)。
- Produces: 棚書き込み ── 質疑で落ちなかった新規のうち grade A|B を `shelf.py add-row` で knowledge 行に。field 対応: `id` = `<run-id>-<class>-<NNN>`(adopt が同 run・同 class の既存行数 + 1 を3桁で振る)、`run` = run dir 名、`wave` = adopt の `--wave`、`rank-at-adoption` = `ranking.json` の現在 rank、`target`・`genre` = question.json、`class` = doc.class、`grade` = doc.grade、`master` = doc.master、`source-urls` = `[doc.url]` + (`terminal-url` 非 null ならそれ)、`claim` = `explain.md` の該当 `## <rank>.` 節の `claim:` 行、`explanation` = その節の本文全部を逐語で、`added` = 当日。`seen-in-shelf` が非 null の文書(棚ヒット)は行を足さず、既存行の `explanation` の末尾に `\n\n[<run-id> wave NN] <その節の本文>` を `shelf.py update-row`(patch `{"explanation-append": "<その文>"}`)で追記し(run-id が `-dry` で終わる乾走行では既存行に触らず ranking だけ更新する ── fixture 由来の文を import 行に残さないため)、`ranking.json` の `status: adopted`・`row: <既存行 id>` を更新する(各波の解説が棚に載る、の担い手)。grade C は行にしない(順位表にだけ残る)。transplant 昇格: 行の `source-urls` のどれかの canon key が `gh:<owner>/<repo>` か `hf:<org>/<name>` で始まり(github.com / huggingface.co の URL。clone 対象の `<owner>/<repo>`・`<org>/<name>` はその key から取る)`master.shipped` が実行物なら、`~/exsource-smoke/<run-id>/<row-id>/` に clone(github は `git clone --depth 1 https://github.com/<owner>/<repo> <isolated cwd>/repo`(`<owner>/<repo>` は canon key `gh:` から)、hf は `trawl.py clone hf:<org>/<model> --vault <isolated cwd>` で clone 先は `<isolated cwd>/raw/clones/<org>__<model>`。どちらも clone 先 dir を `path` にする)し、その clone 先を cwd にして`sandbox-exec -n no-network`(macOS 組み込みの named profile。`sandbox-exec -n no-network /bin/echo ok` が `ok` を返し、同じ下で curl が届かないことを 2026-09-02 に確認)の下で `--help` か README の最小起動を1回走らせ、`<isolated cwd>/smoke.log` に「何を走らせ・何が出て・network が要った時に何をしたか(`Did not silently disable deny.` の行を含む)」を書き、通れば行を `shelf: transplant`、`path: <clone 先の絶対 path>`、`smoke: {log: <smoke.log の本文>, isolated-cwd: "~/exsource-smoke/<run-id>/<row-id>"}` に更新、通らなければ knowledge のまま `skip-reason` に理由。`smoke.isolated-cwd` の expanduser → realpath が `~/harness` の外かつ棚 repo の外であることを更新前に確認。
- Produces: `run.py` の CLI:
  - `run.py new --shelf <dir> --question <text> --target <slug> --genre <csv> [--classes <csv>]` → run dir と `question.json`(`{question, target, genre, classes}`: `question` は `--question` 逐語、`genre` は csv を配列に、`classes` は `--classes`、省略時は sources.json の active 15 の id 全部)、第0波の `queries.json`、空の `rejects.json`(`[]`)・`skips.json`(`[]`)・`ranking.json`(`entries: []`)
  - `run.py queries --shelf <dir> --run <id> --wave NN --file <json>` → shape を検証して `waves/NN/queries.json` に置く(NN ≥ 01 で必須。main が question の en/zh/ja 変種と per-class 語を書く。`site`・`probe-sites` は直前の波の `next.json` から `queries` が写す ── main の file に `site` か `probe-sites` があれば exit 2 `SITE-FROM-NEXT`。01 の直前は `00/next.json` で、その `site` は常に null、`probe-sites` は常に `[]`)
  - `run.py wave --shelf <dir> --run <id> [--force]` → `waves/NN/queries.json` が無ければ exit 2 `QUERIES-MISSING waves/NN/queries.json`(00 は `new` が書くので常にある)。`next.json`(無ければ第0波は shelf のみ、第1波は全 active)に従って source ごとに `queries.json` を `dispatch/<source>.queries.json` に落とし(`queries.json.site` が非 null なら、`web-general` の各 query `text` の先頭に `site:<domain> ` を付ける。他の source には付けない ── community-reddit・itch-io は `template` が自分の `site:` を持ち、二重の `site:` は何も返さない。API・route 型の source では `site:` は検索語であって演算子ではない。shelf にも付けない)`brief.py render --queries <それ> --focus <next.json.focus>` → `dispatch.py --shelf <dir> --classes <question.json.classes> --question <question.json.question> --genre <question.json.genre を csv に> --cwd waves/NN/dispatch/scratch/<source>/`(wave が作る空 dir。grok を呼ぶ bind の source を初めて dispatch する波では、その最初の dispatch に `--inspect-out waves/NN/inspect.json` も付ける。dispatch 出力の `canary-filled` が非 null なら sources.json の同じ出所の `canary` に書き戻し `canary-note` を null にする)(並列 `EXSOURCE_PARALLEL` 既定 4、開始を 2s ずらす。`~/.grok/auth.json.lock` の競合を避ける)→ community-x の dispatch 出力 `docs[]` で `needs-chase: true` の `terminal-url`(null なら `url`)を `waves/NN/dispatch/community-x-chase.pointers.json`(`[{url, from-post: <X post url>, why}]`)に書き、`brief.py render --source community-x-chase --pointers <それ>` → `dispatch.py --source community-x-chase --cwd waves/NN/dispatch/scratch/community-x-chase/`(wave が作る空 dir)で chase worker(web bind)に回し、終端で再格付けした chase の doc で community-x の doc 候補を差し替える(対応は `community-x-chase.pointers.json` で取る: chase の doc の `url` と一致する pointer の `from-post` が元 post の `url` で、その候補を chase の doc に差し替え、doc に `from-post` を足す。一致する pointer が無い chase doc は捨てて hole に数えない。候補は増やさない。canon はこの終端 URL に `key` を付けるので棚照合・前波重複は終端文書で走る。pointer 0 件なら chase は dispatch しない。partner 行は skips に載せない ── その有無は community-x の結果で読める)→ api-probe: `queries.json` の `site` が非 null でこの run の先行波の `queries.json.site` に同じ値が無ければその domain、加えて `probe-sites` の各 domain を pointer `{url: "https://<domain>/", from-post: null, why: "narrowed site"|"owner probe"}` にして `waves/NN/dispatch/api-probe.pointers.json` に書き、`brief.py render --source api-probe --pointers <それ>` → `dispatch.py --source api-probe --cwd waves/NN/dispatch/scratch/api-probe/`(wave が作る空 dir)で worker(web bind)に回し、返った doc の `api` を `candidate-api` に写して候補に加える(class は `api-probe`。pointer 0 件なら dispatch しない。同じ site を波ごとに探し直さない ── 初出の波だけ)→ canon(全 source の候補に `key`)→ `new.json`(rank は空。`seen-in-shelf`・前波との重複・`counts` は chase 合流後の候補全部にここで一括で付く)→ 第1波なら `richness.json`(`{<source id>: {returned, new, ab, hole: string|null}}`、key は active 15 の id 全部。hole の source も行になる)。`counts.new == 0` の波は `wave` 自身が `explain.md`(見出し + 末尾2節)を書き、直近2波が共に 0 なら続けて `stop.json` を `by: skill` で書く(`rank` は新規がある波だけ)
  - `run.py rank --shelf <dir> --run <id> --wave NN --order <file>`(`--order` は key の JSON 配列 `["<key>", ...]`、順位順。main が付けた順序を読み、`new.json` の rank と `ranking.json` を更新)→ `explain.md` の雛形を template から生成(main が `claim:` 行と解説文を埋める。新規 0 の波では呼ばない ── `wave` が `explain.md` を書いている)
  - `run.py qa --shelf <dir> --run <id> --wave NN --drop <key> --reason <text> --said <text>` / `--narrow <classes> --focus <text> [--site <domain>] [--said <text>]` / `--continue [--said <text>]` / `--probe <domain> --said <text>`(owner が絞らずに「このサイトに API があるか見て」と言った時。`next.json.probe-sites` にその domain を足す。`next.json` が無ければ exit 2 `NEXT-MISSING` ── `--narrow` か `--continue` の後に打つ) / `--candidate-source <key> --api <url> --said <text>`(手動 override: api-probe が見つけられなかった API を owner が「このサイトには API がある」と言った文書に付ける。`ranking.json` の同 key entry に `candidate-api: <url>` を書き、`qa.md` に `[candidate-source <key>: <url>]` tag の item を書く。entry が `live` でなければ exit 2 `NOT-LIVE`。表には足さない) / `--note --said <text> [--batch-explain]`(owner の言葉だけを記録。1件も落とさなかった旨などに使う。`--batch-explain` を付けると item に `[batch-explain]` tag も付く) / `--stop --reason <text> [--said <text>]` → `qa.md`・`rejects.json`・`next.json`・`stop.json` を更新し、`--drop` は `ranking.json` の該当 entry を `status: rejected` にして末尾へ動かす。`--continue` は `next.json` を `classes` = 直前の波の classes(第0波の後は active 15 全部)、`focus` = 直前の `focus`(無ければ空)、`site` = 直前の `site`(無ければ null)、`probe-sites` = `[]`、`queries-hint` = [] で書く。`--narrow` は `classes`/`focus` を与えられた値に、`site` を `--site` の値(省略なら null)、`probe-sites` を `[]` にする(`--site` 付きで `classes` に `web-general` が無ければ exit 2 `SITE-NEEDS-WEB-GENERAL` ── `site:` 前置は web-general にしか効かない)(第0波(`--wave 00`)では exit 2 `NARROW-AT-WAVE-0` で受け付けない ── 第1波は frame の豊富さ検出器で active 15 全部に送る。owner の絞りの言葉は `--note --said` で記録し、第1波の後の `--narrow` で効かせる。だから第1波の `richness.json` は常に active 15 全部を key に持つ)(`skips.json` は `wave` だけが書く。owner の絞りは `next.json.classes` に載り、次の `wave` が skips へ落とす)
  - `run.py adopt --shelf <dir> --run <id> --wave NN` → 落ちていない A|B を棚に書き(`ranking.json` の entry に `candidate-api` が非 null なら、その行の `genre` に `candidate-source` を足し `candidate-api` を写す)、transplant 昇格を試み、`ranking.json` の `status` と `row` を更新、`shelf.py reindex`、棚 repo で `git add rows index.md`(stage するのは棚の状態 = `rows/` と `index.md` だけ。`runs/` は stage しない)、`git diff --cached --quiet` が exit 1(stage に差分あり: 新規行、`explanation-append` の追記、index.md の変化のどれか)なら `git commit -m "exsource: <run-id> wave NN adopt <n> rows"`、exit 0 なら commit せず stdout に `ADOPT-NOTHING wave NN` を出して exit 0(空の `git commit` は exit 1 になる。`git status --porcelain` は未 commit の `runs/<run-id>/` で run 中ずっと非空なので判定に使わない)
  - `run.py status --shelf <dir> --run <id>` → 波数・新規推移・zero-waves・停止状態を1行
- Produces: SKILL.md 本文の走行手順(英語、実行 instance への前向き指示): 1) `run.py new` 2) 波ごとに: 01 以降は main が `queries.json` を書いて `run.py queries` で置く → `wave` → 新規があれば main が `new.json` を読んで順位を決め `rank` → `explain.md` を埋めて owner に順位順に1件ずつ解説(日本語、1件ごとに owner の反応を待つ)、新規 0 なら `wave` が書いた `explain.md` を読んで報告 → owner の発言を `qa` で記録(drop/narrow/continue/stop/note、「まとめて」は note --batch-explain。ニッチな題では第1波の SNS 系(X・reddit・bilibili・YouTube)の解説で「どのサイト・掲示板に載っているか」を読み、owner がそのサイトに絞ると言えば `qa --narrow <web-general を含む classes> --site <domain>` で次波の web-general の検索を `site:` に絞る(自前の `site:` を持つ reddit・itch.io の source はそのまま)。絞ったサイトに公開 API があるかは次の `wave` が partner 行 `api-probe` の worker で自動的に探し、見つかれば API の文書が新規として順位・解説に乗り、採択で棚の候補行(`candidate-source`、`candidate-api`)になる ── main も owner も探さない。owner が絞らずに「このサイトに API があるか見て」と言えば `qa --probe <domain> --said`。worker が見つけられなかった API を owner が知っていれば `qa --candidate-source <key> --api <url> --said` で手動で付ける。表には足さない) → 新規があった波なら `adopt`(新規 0 の波は呼ばない ── 呼んでも `ADOPT-NOTHING` で exit 0) → `next.json` があれば次の波へ 3) `stop.json` が `by: skill` で出たら報告して owner の指示を待つ(続行なら停止した波に `qa --continue --said` を打ち、`queries` で次波の送信計画を置いてから `wave --force`) 4) 終了時 `gate.py all` を走らせ結果を owner に1行で報告し、`git -C <shelf> add runs/<run-id> && git -C <shelf> commit -m 'exsource: <run-id> records'` で走行記録を commit する(adopt の commit は `rows/` と `index.md`。`runs/<run-id>` の記録は run の終わりに1回)。

**Acceptance**:
- offline 乾走行(run-id `r-<日付>-dry`): `EXSOURCE_FAKE_ENVELOPE=$S/tests/fixtures/dry/`(source ごとの `<source>.json` 17 本 = active 15 source + community-x-chase + api-probe の偽 envelope。shelf.json は grade B・`seen-in-shelf` 非 null の doc 1 件、community-x は needs-chase 2件、community-x-chase はその 2 件の chase 結果、api-probe は class `api-probe`・grade B・`url` が `https://web.archive.org/web/2026/https://example.org/docs/api`・`api` が `https://example.org/api` の doc 1 件、1 source は hole = `text` に釣り合った契約 JSON が無い file。`tools_count` は契約の required key なので他 16 本の契約 JSON には整数を入れる ── fake では canary 照合をしないので値は任意)を与えて `new(--question 'exsource dry run' --target dry --genre dry) → wave(00) → rank(--order は new.json の docs[].key をその順のまま。以下の rank も同じ) → qa(continue) → adopt → queries(01) → wave(01) → rank → qa(drop 1, narrow 3 classes(web-general と community-reddit を含む) --site example.org) → adopt → queries(02) → wave(02, site 初出なので api-probe が dispatch され新規 1 = API の文書) → rank → qa(continue) → adopt → queries(03) → wave(03, 新規0。site は続くが初出でないので api-probe は dispatch しない。explain.md は wave が書く) → qa(continue) → queries(04) → wave(04, 新規0)` を回し、wave(04) が `explain.md` と `stop.json`(`by: skill`)を書く(04 に `qa.md` は無い。wave_records は skill 停止の波に qa.md を求めない)。
- 乾走行の run dir で `gate.py all` が `GATE PASS`(sources_fetchable は fixture の URL が `https://web.archive.org/web/...` 形なので Wayback 扱い PASS)。
- 乾走行で棚に足された行は `run: r-<日付>-dry` で、検収後 `rm -rf runs/r-*-dry` と該当 rows(`jq -r 'select(.run|endswith("-dry"))|.id'` の file を `rm`)を消し(run dir は乾走行では commit されていないので `rm`。rows は adopt が commit しているので削除が差分になる)、`shelf.py reindex` して `git add -A && git commit -m 'exsource: remove dry run'` で棚を Phase 1 終了時(import 直後)の行数に戻す(乾走行は検収であって採択ではない。Validation の CLEANUP-COMMITTED 行がこの commit で、SHELF-CLEAN はその後)。
- SKILL.md が 30720 bytes 未満、`**` 無し、`--json-schema` を tool worker に使う記述無し。

**Validation**(bash):
```bash
H=~/harness/agent-harness; S=$H/skills/exsource/scripts; D=~/Projects/exsource-shelf
python3 -m unittest discover -s $S/tests && echo TESTS-OK         # expected: TESTS-OK (test_run.py drives the dry run above with fixtures under tests/fixtures/)
R=$(ls -d $D/runs/r-*-dry | tail -1)
[ "$(ls $R/waves | paste -sd ' ' -)" = '00 01 02 03 04' ] && echo WAVES-5   # expected: WAVES-5
[ "$(jq -r '.by' $R/stop.json)" = skill ] && echo STOP-BY-SKILL      # expected: STOP-BY-SKILL
[ "$(jq '.counts.new' $R/waves/0[34]/new.json | paste -sd ' ' -)" = '0 0' ] && echo NEW-ZERO-03-04   # expected: NEW-ZERO-03-04
[ "$(jq '[.docs[]|select(.source=="api-probe" and .["candidate-api"]=="https://example.org/api")]|length' $R/waves/02/new.json)" = 1 ] && [ "$(jq '.counts.new' $R/waves/02/new.json)" = 1 ] && [ ! -e $R/waves/03/dispatch/api-probe.json ] && echo API-PROBE-ONCE   # expected: API-PROBE-ONCE (wave 02 is the first wave with site=example.org: the probe ran, found one API doc, and did not run again in wave 03)
[ "$(jq 'length' $R/rejects.json)" = 1 ] && echo REJECTS-1        # expected: REJECTS-1
jq -e 'all(.[]; .reason|length>0)' $R/rejects.json >/dev/null && echo REJECTS-REASONED   # expected: REJECTS-REASONED
[ "$(jq -r '.[].class' $R/skips.json | sort -u | grep -E -c '^(forums|wikis|chinese-xiaohongshu)$')" = 3 ] && echo STUB-SKIPS-3   # expected: STUB-SKIPS-3
[ "$(jq -r '.[]|select(.wave==0)|.class' $R/skips.json | sort -u | wc -l | tr -d ' ')" = 17 ] && [ "$(jq -r '.[]|select(.wave==0)|.class' $R/skips.json | grep -c -x shelf)" = 0 ] && echo WAVE0-SKIPS-17   # expected: WAVE0-SKIPS-17 (14 active non-shelf + 3 stubs, reason wave-0-shelf-only / stub)
for w in $R/waves/*/; do [ -s $w/explain.md ] || echo EMPTY $w; done   # expected: no EMPTY lines
[ "$(jq -s '[.[]|select(.run==("'$(basename $R)'"))]|length' $D/rows/*.json)" -ge 1 ] && echo DRY-ADOPTED   # expected: DRY-ADOPTED
Q=$R/waves/02/dispatch/web-general.queries.json; C=$R/waves/02/dispatch/community-reddit.queries.json; [ "$(jq -r '.site' $R/waves/02/queries.json)" = example.org ] && [ "$(jq '.queries|length' $Q)" -ge 1 ] && [ "$(jq -r '.queries[].text' $Q | grep -c -v '^site:example\.org ')" = 0 ] && [ "$(jq '.queries|length' $C)" -ge 1 ] && [ "$(jq -r '.queries[].text' $C | grep -c '^site:example\.org ')" = 0 ] && echo SITE-PREFIX-OK   # expected: SITE-PREFIX-OK (wave 02 was narrowed with --site; every web-general query carries the prefix, and community-reddit, whose template already carries site:reddit.com, gets none)
[ "$(jq -s '[.[]|select(.run==("'$(basename $R)'"))|select(.genre|index("candidate-source"))|select(.["candidate-api"]=="https://example.org/api")]|length' $D/rows/*.json)" = 1 ] && echo CANDIDATE-1   # expected: CANDIDATE-1 (the api-probe doc was adopted with the candidate-source genre and the API url the worker reported)
python3 $S/gate.py all --shelf $D --run $(basename $R) | grep -q -x 'GATE PASS' && echo GATE-OK   # expected: GATE-OK
K=gh:foo/bar/x.js; [ "$(python3 $S/canon.py key 'https://www.github.com/foo/bar/blob/main/x.js?utm_source=a')" = $K ] && [ "$(python3 $S/canon.py key 'https://raw.githubusercontent.com/foo/bar/main/x.js')" = $K ] && echo CANON-SAME   # expected: CANON-SAME (both keys equal the literal gh:foo/bar/x.js)
# dry-run cleanup (Acceptance): remove the dry run dir and its rows, reindex, commit ── then the shelf is back to its Phase 1 size
(cd $D && rm -rf runs/$(basename $R) && for f in $(jq -r 'select(.run|endswith("-dry"))|.id' rows/*.json); do rm -f rows/$f.json; done && python3 $S/shelf.py reindex --shelf $D && git add -u -- index.md rows && git commit -q -m 'exsource: remove dry run') && echo CLEANUP-COMMITTED   # expected: CLEANUP-COMMITTED (add -u by pathspec: the shelf is shared, another session's untracked run must not be staged)
[ "$(ls -d $D/runs/r-*-dry 2>/dev/null | wc -l | tr -d ' ')" = 0 ] && [ "$(git -C $D status --porcelain -- index.md 'rows/r-*' 'runs/r-*' | wc -l | tr -d ' ')" = 0 ] && echo SHELF-CLEAN   # expected: SHELF-CLEAN (scoped to this skill's paths: another session's untracked run in the shelf is normal)
[ "$(wc -c < $H/skills/exsource/SKILL.md | tr -d ' ')" -lt 30720 ] && [ "$(grep -c '\*\*' $H/skills/exsource/SKILL.md)" = 0 ] && echo SKILL-SHAPE-OK   # expected: SKILL-SHAPE-OK (under 30720 bytes, no bold)
```

**Escalation**: なし。乾走行は棚 repo 内の commit で戻せる。fixture は `~/Projects/exsource-shelf` と scratchpad の外へ書かない。

**うまくいかない時**: `sandbox-exec` が無い環境(判定: `command -v sandbox-exec` 空)なら transplant 昇格を全部見送り、行を knowledge のまま `skip-reason: no sandbox-exec on this host` にする。並列 dispatch で `auth.json.lock` の待ちが出る(判定: `hole` が非 null で `timeout ` で始まらない dispatch 出力が 2 本以上あり、その全部で `seconds` が 45 以上かつ `envelope` が null ── 最初の token の前に死んだ形。grok-manual.md が書く `auth.json.lock` の 45s/10s timeout)なら `EXSOURCE_PARALLEL=1` に落として逐次。canon の同一化が過剰(判定: `tests/fixtures/canon-distinct.json` ── 別文書と分かっている URL 対の list ── のどれかが `canon.py key` で同 key になり `test_canon.py` が FAIL)なら規則を弱める側に直し、`test_canon.py` に対を足す。owner の「まとめて読んで」が `qa.md` に記録された場合(判定: その波の `qa.md` に `[batch-explain]` tag。main が owner の言葉を記録する時に付ける)でも skill は1件ずつの記録(`explain.md` の1見出し=1件)を崩さず、読み上げの粒度だけ owner に合わせる。

### Phase 4: 先駆者調査走行 ── 完成した skill で send-shape を確定する

frame の文「skill を作りきってから、それを使って先駆者の成果物を調べる走行を1本回し、その結果を根拠に送信形を直して表に固定する」の担い手。grok を本番で初めて呼ぶ走行でもある(Phase 3 は offline)。走行の運転は Phase 3 の SKILL.md 手順そのもので、この phase が足すのは題と、走行後に main が表を直す手順と、その検収だけ。

**対象**:
- create: `~/Projects/exsource-shelf/runs/r-<日付>-search-methods/`(全記録)、`rows/r-<日付>-search-methods-*.json`(採択行)、`~/exsource-smoke/r-<日付>-search-methods/<row-id>/`(transplant 昇格の隔離 cwd、行ごと)
- modify: `skills/exsource/reference/sources.json`(active 15 行の `send-shape` を `revised` か `fleet-brief-kept` に。走行で見た落ち方を `failure-modes` に足す)
- modify: `~/Projects/exsource-shelf/index.md`(reindex は adopt が行う)
- 読むだけ: skill 一式、棚の `genre` に `search-methodology` を持つ 47 行(Phase 1 で import した fleet の search-methodology catalog)

**Interfaces**:
- Consumes: Phase 3 の `run.py` 一式と SKILL.md 手順、Phase 2 の `sources.json`(send-shape 初期値 `fleet-brief`)、Phase 1 の棚(import 済み 304 行)。
- Consumes: 走行の質問(逐語): `各 source(arxiv、reddit、X、GitHub、YouTube、bilibili、itch.io、CSDN、掘金、SegmentFault、微信公众号、知乎、web 検索、Hugging Face)を機械的に検索・取得する先駆者の成果物: どの API・CLI・クエリ形・検索演算子を使い、何を出荷したか`。`run.py new` の引数: `--question '<上の文>' --target search-methods --genre search-methodology`。classes は active 15 全部(省略)。第0波は `run.py wave` が `dispatch.py --genre search-methodology` → `shelf.py search --genre search-methodology` と渡すので、棚の search-methodology 47 行が `genre` 一致で当たる(質問の語の一致ではなく `--genre` による)。質問が source 名を列挙するので語一致の行も出るが、`--limit` 既定の 20 件で切れる。第1波の `queries.json` は main が書く: `shared` に en `open source CLI or API client that searches <source> programmatically: query syntax, endpoints, rate limits, what it ships` / zh `开源 命令行 或 API 客户端 程序化 搜索 <source> 查询语法 接口 限流` / ja `<source> をプログラムから検索する OSS の CLI / API client、クエリ構文、endpoint`、`per-class[<id>]` にその source の名(`arxiv`、`reddit`、`bilibili`、`huggingface` など、その source が自分自身を調べる語)。
- Produces: 走行記録一式(Phase 3 の run dir 契約どおり: `question.json`、`waves/NN/`、`ranking.json`、`rejects.json`、`skips.json`、`stop.json`)と棚の採択行(`run: r-<日付>-search-methods`、`genre: ["search-methodology"]`)。
- Produces: `sources.json` の `send-shape` 確定形。active 15 行全部で:
  - `variant`: `revised`(template / langs / bind / cwd のどれかを直した)か `fleet-brief-kept`(直す根拠が出なかった)
  - `decided-by`: `shelf:<row id>`(根拠の文書が棚の行 ── この走行の採択行か、第0波で当たった import 行)か `run:r-<日付>-search-methods/waves/NN`(根拠の文書は解説で読んだが採択に至らなかった。その doc の `key` を `reason` に書く)
  - `reason`: 非空。何を根拠に何を変えたか、または何も変えなかった理由(`fleet-brief-kept` なら `no prior art surfaced in <run-id>` の形)
  - `bind` 非 null(`mixed`、shelf の `shell`)にした行は `canary` を null で置き、Phase 5 の初回 dispatch で `canary-filled` が埋める(期待 null は hole にならない)。`cwd` 非 null は shelf 行の `"<shelf>/rows"` だけ
- 確定の手順(走行の停止後、main が行う。専用 script は作らない): `ranking.json` を `status != rejected` の順に読み、各波の `explain.md` の該当節と、`decided-by` にする棚の行の `claim`・`source-urls` を開き、source ごとに「先駆者が使っている送り方」で初期値と違う点を拾って `sources.json` を editor で直す。棚(`shelf.py`)は触らない。`sources.json` の commit は Phase 6(agent-harness の記録 commit)で、この phase では commit しない。

**Acceptance**:
- `stop.json` がある(owner 停止か、新規ゼロ2波連続の skill 停止で owner が続行しなかった)。
- `gate.py all` が `GATE PASS`(`adopt_min` は採択 0 件で BLOCK する。その時の扱いは下の代替)。
- 第1波の `richness.json` の key が active 15 の id と一致する。
- active 15 行の `send-shape.variant` が `revised | fleet-brief-kept`、`decided-by` が上の2形のどちらか、`reason` 非空。`decided-by` が `shelf:` なら行 file が実在。
- active 15 行で `send-shape.bind` 非 null の行の `canary` が null、`cwd` 非 null の行は shelf だけ。
- 走行記録 `runs/<run-id>/` が commit 済みで棚 repo の working tree が clean。
- 観測不成立の形: owner が第1波の解説より前(第0波の直後)に止めた場合、根拠は棚の import 行(search-methodology 47 行)だけになる。それでも 15 行を `revised`(根拠 = import 行)か `fleet-brief-kept`(reason `pioneer run stopped at wave 00`)で埋めて `decided-by` を必ず置く。これは plan の穴ではなく `Phase 4: WAVE-0-ONLY` として報告する。

**Validation**(bash):
```bash
H=~/harness/agent-harness; S=$H/skills/exsource/scripts; D=~/Projects/exsource-shelf; J=$H/skills/exsource/reference/sources.json; T=${T:-$(mktemp -d)}
R=$(ls -d $D/runs/r-*-search-methods | tail -1)
jq -r '.by' $R/stop.json | grep -q -E -x 'owner|skill' && echo STOP-BY-OK   # expected: STOP-BY-OK
python3 $S/gate.py all --shelf $D --run $(basename $R) > $T/gate4.txt; grep -q -x 'GATE PASS' $T/gate4.txt && echo GATE-OK || { grep -q '^BLOCK adopt_min' $T/gate4.txt && [ "$(grep -c -E '^(BLOCK|REQUIRES_DECISION) ' $T/gate4.txt)" = 1 ] && echo GATE-BLOCKED-ADOPT-ONLY || echo GATE-BLOCKED; }   # expected: GATE-OK (GATE-BLOCKED-ADOPT-ONLY = nothing adopted and every other check passed; report it, the send-shape decisions stand)
if [ -d $R/waves/01 ]; then diff <(jq -r 'keys[]' $R/waves/01/richness.json | sort) <(jq -r '.[]|select(.status=="active")|.id' $J | sort) && echo RICHNESS-KEYS-OK; else echo WAVE-0-ONLY; fi   # expected: RICHNESS-KEYS-OK (WAVE-0-ONLY = owner stopped after wave 00)
[ "$(jq '[.[]|select(.status=="active")|.["send-shape"]|select(.variant=="revised" or .variant=="fleet-brief-kept")|select((.["decided-by"]|type)=="string" and (.reason|length)>0)]|length' $J)" = 15 ] && echo SEND-SHAPE-DECIDED-15   # expected: SEND-SHAPE-DECIDED-15
[ "$(jq -r '.[]|select(.status=="active")|.["send-shape"]["decided-by"]' $J | grep -E -v -x 'shelf:[a-z0-9][a-z0-9-]*|run:r-[0-9]{8}-search-methods/waves/[0-9]{2}' | wc -l | tr -d ' ')" = 0 ] && echo DECIDED-BY-SHAPE-OK   # expected: DECIDED-BY-SHAPE-OK (every decided-by is one of the two forms)
jq -r '.[]|select(.status=="active")|.["send-shape"]["decided-by"]|select(startswith("shelf:"))|sub("^shelf:";"")' $J | while read id; do [ -f $D/rows/$id.json ] || echo MISSING-ROW $id; done   # expected: no MISSING-ROW lines
jq -e '[.[]|select(.status=="active")|.["send-shape"]|select(.bind!=null)|.canary]|all(.==null)' $J >/dev/null && echo OVERRIDE-CANARY-NULL   # expected: OVERRIDE-CANARY-NULL (filled by canary-filled on the first Phase 5 dispatch)
jq -e '[.[]|select(.status=="active" and .id!="shelf")|.["send-shape"].cwd]|all(.==null)' $J >/dev/null && echo CWD-ONLY-SHELF   # expected: CWD-ONLY-SHELF
for w in $R/waves/*/; do [ -s $w/explain.md ] || echo EMPTY $w; done   # expected: no EMPTY lines
[ "$(git -C $D status --porcelain -- index.md "rows/$(basename $R)-*" "runs/$(basename $R)" | wc -l | tr -d ' ')" = 0 ] && echo SHELF-CLEAN   # expected: SHELF-CLEAN (records committed by SKILL.md step 7; scoped to this run's paths because the shelf is shared and another session's untracked run is normal)
[ "$(git -C $D log --oneline | grep -c "$(basename $R)")" -ge 1 ] && echo RUN-COMMITTED   # expected: RUN-COMMITTED (the records commit names the run-id)
```

**Escalation**: 外向き送信は検索クエリと fetch だけで、それは frame が認めた本務。transplant 昇格で clone した他人の code は隔離 cwd と `sandbox-exec -n no-network` の下でだけ動かし、network を要する install が必要なら network 有りの install を1回だけ(pip/npm の依存取得に限る)行って `smoke.log` に書く。それ以外に network を開く操作、`~/exsource-smoke` の外への書き込み、sandbox 外での実行が必要になったら止まって owner へ(git で戻せない)。owner との質疑は escalation ではなく constraint の運転そのもの。send-shape の直し方そのものは main の判断で、owner に聞かない(根拠を `reason` に書けば git で戻せる)。

**うまくいかない時**: `gate.py all` が `adopt_min` だけで BLOCK(判定: Validation の `GATE-BLOCKED-ADOPT-ONLY`)なら、送信形の確定はそのまま進め、報告に `Phase 4: GATE-BLOCKED-ADOPT-ONLY` と書く(送信形の根拠は採択に依存しない ── 第0波の import 行と解説で読んだ文書で足りる)。第1波で source の半分以上が hole(判定: `jq '[.[]|select(.hole!=null)]|length' <run dir>/waves/01/richness.json` が 8 以上)なら、その波の解説は出た分で行い、hole の source は `skips.json` に `hole: <文言>` で書いて次波で再 dispatch する(同じ brief を同じ runtime へ送り直すのは1回まで)。grok 枯渇(判定: dispatch の `hole` に quota/limit、または envelope `error`)なら有効 bind が shell の source は `--substitute-runtime codex`(`gpt-5.6-sol`・`high`)で続けて `runtime: codex` を記録し、shelf は grok を呼ばないのでそのまま走り、有効 bind が web/x の source は `skips.json` に `grok exhausted; no substitute route for <bind>` を書いて次波で再 dispatch する。ある source について先駆者の文書が全波で 0 件かつ棚の import 行にもその source を名指す claim が無い(判定: `jq -r '.docs[].class' <run dir>/waves/*/new.json | grep -c -x <id>` が 0、かつ `grep -l -i '<source 名>' $D/rows/fleet-*.json` が空)なら `fleet-brief-kept` で `reason` に `no prior art surfaced in <run-id>` を書く。先駆者の送り方が今の bind では実行できない(判定: web_search と shell の両方を要する)なら `send-shape.bind: mixed` に直し `canary` は null で置く。中国系 source で captcha/412/521(判定: `rejected[].reason`)が出たら send-shape どおり header 付き request・中国語 keyword・mirror/Wayback に落ち、それでも B に届かなければ skip-reason。

### Phase 5: 実案件走行 ── 中国語会話 bot

**対象**:
- create: `~/Projects/exsource-shelf/runs/r-<日付>-zh-tutor-bot/`(全記録)、`rows/r-<日付>-zh-tutor-bot-*.json`(採択行)、`~/exsource-smoke/r-<日付>-zh-tutor-bot/<row-id>/`(transplant 昇格の隔離 cwd、行ごと)
- modify: `~/Projects/exsource-shelf/index.md`(reindex)
- 読むだけ: skill 一式

**Interfaces**:
- Consumes: Phase 3 の run.py 一式、Phase 4 で確定した send-shape(active 15 行が `revised | fleet-brief-kept`)、Phase 1 の棚(import 済み 304 行、Phase 1 実測)と Phase 4 の採択行。`send-shape.bind` 非 null の行はこの走行の初回 dispatch で `canary-filled` が `send-shape.canary` を埋める。
- Consumes: 実案件の質問(owner の言葉、逐語): `local でも動く中国語での対話 bot(ちゃんとリアルタイムで会話できるもの)を使い、私が初歩的な中国語をマスターできる`。`run.py new` の引数: `--question 'local でも動く中国語での対話 bot(ちゃんとリアルタイムで会話できるもの)を使い、私が初歩的な中国語をマスターできる' --target zh-tutor-bot --genre language-learning,chinese,local-llm,speech`。classes は active 15 全部。第1波の `queries.json` は main が question を en/zh/ja に書き直して書き、`run.py queries --wave 01 --file` で置く(例: en `local real-time spoken Chinese conversation tutor bot for beginners, open source`、zh `本地运行 实时 中文口语对话 练习 机器人 开源 初学者`)。
- Produces: done_criteria の観測物 ── 各波の記録(`waves/NN/` 一式)、質疑記録(`qa.md`)、棚に grade B 以上の採択 ≥1、swept しなかった class 全部の skip-reason(`skips.json`)、理由付き reject 台帳(`rejects.json`。件数は問わない、全件に理由)、各波の解説(`explain.md`)、停止記録(`stop.json`、owner か skill)。

**Acceptance**:
- owner が止めるか、skill が新規ゼロ2波連続で止めて owner が続行しなかった、のどちらかで `stop.json` がある。
- `gate.py all` が `GATE PASS`。
- 棚に `run == r-*-zh-tutor-bot` の行が ≥1 あり、全部 grade A|B。
- `rejects.json` があり全件に理由がある(0 件でもよい。owner が1件も落とさなかった場合はその旨を `run.py qa --note --said <owner の言葉>` で `qa.md` の末尾に残す。gate の `rejects_reasoned` は空配列を PASS とする)。
- 第1波の `richness.json` の key が active 15 の id と一致する(hole の source も行として)。
- 走行記録 `runs/<run-id>/` が commit 済みで棚 repo の working tree が clean。
- 観測不成立の形: owner が第1波の解説より前(第0波の直後)に止めた場合、`stop.json` はあるが done_criteria(採択 ≥1・skip-reason・解説)は観測できない。これは plan の穴ではなく `Phase 5: NOT-OBSERVED` として報告し、次の実案件の質問で Phase 5 を再走する。

**Validation**(bash):
```bash
S=~/harness/agent-harness/skills/exsource/scripts; D=~/Projects/exsource-shelf
R=$(ls -d $D/runs/r-*-zh-tutor-bot | tail -1)
if [ -d $R/waves/01 ]; then python3 $S/gate.py all --shelf $D --run $(basename $R) | grep -q -x 'GATE PASS' && echo GATE-OK || echo GATE-BLOCKED; else echo NOT-OBSERVED; fi   # expected: GATE-OK (NOT-OBSERVED = owner stopped after wave 00; adopt_min BLOCKs on zero rows by design)
jq -r '.by' $R/stop.json | grep -q -E -x 'owner|skill' && echo STOP-BY-OK   # expected: STOP-BY-OK
[ "$(ls $R/waves | wc -l)" -ge 2 ] && echo WAVES-OK || echo NOT-OBSERVED   # expected: WAVES-OK (NOT-OBSERVED = owner stopped after wave 00; report, rerun Phase 5 on the next question)
for w in $R/waves/*/; do [ -s $w/explain.md ] || echo EMPTY $w; done   # expected: no EMPTY lines
if [ -d $R/waves/01 ]; then diff <(jq -r 'keys[]' $R/waves/01/richness.json | sort) <(jq -r '.[]|select(.status=="active")|.id' ~/harness/agent-harness/skills/exsource/reference/sources.json | sort) && echo RICHNESS-KEYS-OK; else echo NOT-OBSERVED; fi   # expected: RICHNESS-KEYS-OK (NOT-OBSERVED only together with the WAVES line above)
if [ -d $R/waves/01 ]; then [ "$(jq -s '[.[]|select(.run==("'$(basename $R)'"))]|length' $D/rows/*.json)" -ge 1 ] && echo ADOPT-OK || echo NO-ADOPT; else echo NOT-OBSERVED; fi   # expected: ADOPT-OK
if [ -d $R/waves/01 ]; then jq -s -e '[.[]|select(.run==("'$(basename $R)'")) | .grade]|length>0 and all(.=="A" or .=="B")' $D/rows/*.json >/dev/null && echo GRADES-AB || echo GRADES-BAD; else echo NOT-OBSERVED; fi   # expected: GRADES-AB
[ "$(git -C $D status --porcelain -- index.md "rows/$(basename $R)-*" "runs/$(basename $R)" | wc -l | tr -d ' ')" = 0 ] && echo SHELF-CLEAN   # expected: SHELF-CLEAN (records committed by SKILL.md step 7; scoped to this run's paths because the shelf is shared and another session's untracked run is normal)
jq -e 'all(.[]; .reason|length>0)' $R/rejects.json >/dev/null && echo REJECTS-REASONED   # expected: REJECTS-REASONED
if [ -d $R/waves/01 ]; then [ "$(git -C $D log --oneline | grep -c "$(basename $R)")" -ge 1 ] && echo ADOPT-COMMITS-OK || echo NO-ADOPT-COMMIT; else echo NOT-OBSERVED; fi   # expected: ADOPT-COMMITS-OK (one commit per adopt)
```

**Escalation**: 外向き送信は検索クエリと fetch だけで、それは frame が認めた本務。transplant 昇格で clone した他人の code は隔離 cwd と `sandbox-exec -n no-network` の下でだけ動かし、network を要する install が必要なら network 有りの install を1回だけ(pip/npm の依存取得に限る)行って `smoke.log` に書く。それ以外に network を開く操作、`~/exsource-smoke` の外への書き込み、sandbox 外での実行が必要になったら止まって owner へ(git で戻せない)。owner との質疑は escalation ではなく constraint の運転そのもの。

**うまくいかない時**: 第1波で source の半分以上が hole(判定: `jq '[.[]|select(.hole!=null)]|length' <run dir>/waves/01/richness.json` が 8 以上)なら、その波の解説は出た分で行い、hole の source は `skips.json` に `hole: <文言>` で書いて次波で再 dispatch する(同じ brief を同じ runtime へ送り直すのは1回まで)。grok 枯渇(判定: dispatch の `hole` に quota/limit、または envelope `error`)なら有効 bind(`send-shape.bind`、null なら行の `bind`)が shell の source は `--substitute-runtime codex`(`gpt-5.6-sol`・`high`)で続けて `runtime: codex` を記録し、有効 bind が local の source は grok を呼ばないのでそのまま走り、有効 bind が web/x/mixed の source は `skips.json` に `grok exhausted; no substitute route for <bind>` を書いて次波で再 dispatch する。owner が波の途中で別の質問を出したら(判定: main がその発言を `run.py qa --stop --reason 'superseded by <new run id>'` で記録した `stop.json`)、新しい run を `run.py new` で切る(棚は共通なので第0波で今の run の採択行も拾える)。中国系 source で captcha/412/521(判定: `rejected[].reason`)が出たら send-shape どおり header 付き request・中国語 keyword・mirror/Wayback に落ち、それでも B に届かなければ skip-reason。

### Phase 6: 記録・引き渡し

frame の文では outcome「skill として書き換えて抽出する」の終端: agent-harness に skill が生まれた事実を decisions ledger に載せ、「harness に検索 skill が無い」と書いてある旧文を撤去する。repo 規約(doc governance: decisions は append-only、STATUS は毎 session 書き直し)が形を決める phase で、走行の機能は足さない。

**対象**:
- create: `~/harness/agent-harness/docs/decisions/units/d-ah-<実施日>-<NNN>.md`(exsource の決定 unit)
- create: `~/harness/agent-harness/docs/decisions/relations/r-ah-<実施日>-<NNN>.md`(`supersedes` → `d-ah-20260806-001`、範囲は「harness に検索 skill が無い」という unknown-then の解消に限る)
- modify: `~/harness/agent-harness/skills/seats/SKILL.md`(`grep -n 'carries no search skill'` で探す2行 ── 行番号は他 session の編集で動く。`- Finding material. Seats argue over material you already hold; the harness` / `  carries no search skill to fetch it.` を1行 `- Finding material. Seats argue over material you already hold; fetching it is exsource's job.` に。周囲の手折り改行はこの phase では触らない)
- modify: `~/harness/agent-harness/docs/STATUS.md`(exsource の行)、`docs/TODO.md`(v2 候補: 行追加の候補 source(棚で `genre` に `candidate-source` を持つ行を `candidate-api` 付きで列挙。0 行なら「候補なし」の1行)、chase-partner の一般化。加えて1行: `harness/global/CLAUDE.md` の grok 発射形が `--json-schema` + `structuredOutput` のままで grok-manual §0(`--output-format json`)と食い違う ── rika-chan の claude-md pass で直す。frame の文ではなく doc governance の役割分担 ── plan 作成中に見つけた別件の記録先は TODO ── による1行で、exsource の成果物ではない)
- modify: `~/Projects/harness-architecture/decisions.md`(追記1 entry: ex-source-fleet の凍結と exsource への抽出、本 plan への pointer)、`STATUS.md`、`TODO.md`
- modify: `~/.claude/settings.json` の `skillOverrides` ── 触らない(exsource は full description で載せる。description が router の判断材料そのものなので name-only にしない)
- test: `python3 scripts/check_decision_records.py`、`python3 -m unittest discover -s tests`

**Interfaces**:
- Consumes: Phase 1–5 の全成果と、各 Phase の Validation の実行結果(unit の `confirmation` に逐語で写す)。
- Produces: 決定 unit の7+1 field: `id`、`question`(exsource を fleet から抽出する skill として、どの形で生むか)、`choice`(本 plan の phase ごとの実施結果)、`rejected`(本 plan「採らなかった案」を1 bullet ずつ、基準付き)、`unknown-then`(send-shape が別ジャンルの質問で保つか、棚が育った時の第0波の粒度、X の chase-partner 以外の pointer 型 source の扱い)、`retrigger`(次の実案件走行で第0波が空振り or 誤爆した時、grok CLI が 1.0.5 から上がった時)、`confirmation`(各 Phase の Validation の終端 token)、`provenance`(`date=...; actor=...; model=<実行 model>; plan=_dev/plan/exsource.md; audit=_dev/plan/exsource.audit.md`)。
- Produces: relation `{id, subject: <新 unit>, type: supersedes, object: d-ah-20260806-001, provenance: 範囲限定の basis}`。
- Produces: harness-architecture `decisions.md` の entry(日本語、append-only): ex-source-fleet は素材置き場として凍結、手順は exsource skill に抽出、per-source 表と棚 repo の所在、c-04 ループと監視層は載せないという裁定への pointer。

**Acceptance**:
- `check_decision_records.py` exit 0。`skillctl validate --all` = `VALID <N> skills`(N = registry の block 数)。`unittest discover -s tests` OK。
- exsource-shelf(Phase 4・5 の runs/<run-id> も commit 済み)と harness-architecture の working tree が clean。agent-harness は exsource が触った path(`skills/exsource`、`_dev/plan/exsource.md`、`_dev/plan/exsource.audit.md`、`docs/decisions`、`docs/STATUS.md`、`docs/TODO.md`、`skills/seats/SKILL.md`、`registry.toml` の exsource hunk)が全部 commit 済みで、別 session の未 commit 変更は残っていてよい。`_dev/plan/` は tracked なので本 plan と audit sidecar も commit に入る。
- agent-harness の記録 commit は subject `exsource: record skill extraction` の1本(exsource が触った path を `git add <path>` で stage し、`registry.toml` だけは `git diff -U0 -- registry.toml` の出力から `diff --git`〜`+++` のヘッダと `skills.exsource` を含む hunk だけを file に写して `git apply --cached --unidiff-zero <file>` で stage し、`git commit -m` で打つ。`--only` と `-a` は使わない ── `--only` は名指した path の working tree をそのまま commit するので他 session の hunk が混ざる)。その file 一覧に unit 1 本と relation 1 本が入り、relation の `object` が `d-ah-20260806-001`。harness-architecture の commit は subject `exsource: freeze ex-source-fleet, extract to skill` の1本で `decisions.md`・`STATUS.md`・`TODO.md` を含む。
- `grep -rn "carries no search skill" ~/harness/agent-harness/skills` が 0 行。

**Validation**(bash):
```bash
H=~/harness/agent-harness; T=${T:-$(mktemp -d)}
cd $H && python3 scripts/check_decision_records.py && echo DECISIONS-OK   # expected: DECISIONS-OK (exit 0)
N=$(grep -c '^\[skills\.' $H/registry.toml); python3 scripts/skillctl.py validate --all | grep -q -x "VALID $N skills" && echo VALIDATE-OK   # expected: VALIDATE-OK
python3 -m unittest discover -s tests && echo TESTS-OK                    # expected: TESTS-OK
[ "$(grep -rn "carries no search skill" $H/skills | wc -l | tr -d ' ')" = 0 ] && echo OLD-SENTENCE-GONE   # expected: OLD-SENTENCE-GONE
C=$(git -C $H log -1 --format=%H --fixed-strings --grep='exsource: record skill extraction'); [ -n "$C" ] && git -C $H show --name-only --format= $C > $T/last.txt && echo RECORD-COMMIT-FOUND || echo RECORD-COMMIT-MISSING   # expected: RECORD-COMMIT-FOUND ── the Phase 6 commit, found by its subject ── HEAD may already be another session's
[ "$(grep -c '^docs/decisions/units/d-ah-' $T/last.txt)" = 1 ] && echo UNIT-1   # expected: UNIT-1
REL=$(grep '^docs/decisions/relations/r-ah-' $T/last.txt); [ "$(grep -c '^docs/decisions/relations/r-ah-' $T/last.txt)" = 1 ] && echo RELATION-1   # expected: RELATION-1
[ "$(grep -c '^- type: supersedes$' $H/$REL)" = 1 ] && echo SUPERSEDES-OK   # expected: SUPERSEDES-OK
[ "$(grep -c '^- object: d-ah-20260806-001$' $H/$REL)" = 1 ] && echo OBJECT-OK   # expected: OBJECT-OK
[ "$(git -C $H status --porcelain -- skills/exsource _dev/plan/exsource.md _dev/plan/exsource.audit.md docs/decisions docs/STATUS.md docs/TODO.md skills/seats/SKILL.md | wc -l | tr -d ' ')" = 0 ] && echo HARNESS-PATHS-CLEAN   # expected: HARNESS-PATHS-CLEAN
[ "$(git -C $H diff HEAD -U0 -- registry.toml | grep -c -E '^[+-].*skills\.exsource')" = 0 ] && echo REGISTRY-BLOCK-COMMITTED   # expected: REGISTRY-BLOCK-COMMITTED (the exsource block is committed; other sessions' hunks may remain ── -U0 と ^[+-] で context 行・hunk header の funcname 行を除く)
[ "$(git -C ~/Projects/exsource-shelf status --porcelain -- index.md 'rows/r-*' 'runs/r-*' | wc -l | tr -d ' ')" = 0 ] && echo "CLEAN ~/Projects/exsource-shelf" || echo "DIRTY ~/Projects/exsource-shelf"; [ "$(git -C ~/Projects/harness-architecture status --porcelain | wc -l | tr -d ' ')" = 0 ] && echo "CLEAN ~/Projects/harness-architecture" || echo "DIRTY ~/Projects/harness-architecture"   # expected: two CLEAN lines (the shelf check is scoped to this skill's paths: the shelf is shared)
C2=$(git -C ~/Projects/harness-architecture log -1 --format=%H --fixed-strings --grep='exsource: freeze ex-source-fleet'); [ -n "$C2" ] && [ "$(git -C ~/Projects/harness-architecture show --name-only --format= $C2 | grep -E -c '^(decisions.md|STATUS.md|TODO.md)$')" = 3 ] && echo HA-COMMIT-OK   # expected: HA-COMMIT-OK
[ $(grep -c exsource ~/Projects/harness-architecture/decisions.md) -ge 1 ] && echo HA-DECISION-OK   # expected: HA-DECISION-OK
```

**Escalation**: commit は git で戻せるので自走。外向き送信(push)は本 plan に無い ── push は owner が別に指示した時だけ。agent-harness の working tree に別 session の未 commit 変更(2026-09-02 時点で chatgpt-web / task-list / self-harness の削除と grok-manual・CLAUDE.md の編集、81 path)が残っていたら、exsource の path だけを `git add` で選んで commit し、他人の hunk は触らない。それらの hunk が exsource の file と同 file で衝突したら(判定: `git diff -U0 -- registry.toml` で `skills.exsource` を含む hunk に他 session の行が同居する)、止まって owner へ。

**うまくいかない時**: `check_decision_records.py` が `provenance` の `model=` 欠落を出したら実行 model 名を書く(判定: エラー文に `model=`)。relation の object が無い(判定: `d-ah-20260806-001.md` が無い)なら `find $H/docs -name 'd-ah-20260806-001*'` で所在を確かめ、無ければ relation を作らず unit の `rejected` に `supersedes target d-ah-20260806-001 not found` を書く(この時 Validation の relation 3行は `grep -c 'supersedes target d-ah-20260806-001 not found' $H/$(grep '^docs/decisions/units/' $T/last.txt)` = 1 に置き換える)。harness-architecture の pre-commit がある/ないは `git -C ~/Projects/harness-architecture config core.hooksPath` で読み、無ければそのまま commit。

# plan: harvest ファミリー(harvest-gh + harvest)+ graft 撤去

grill: `_dev/archive/grill/re-transplant-skill.md`(2026-07-19 決着・Q1-Q6)。移植前提のリバースエンジニアリング skill。owner の主戦場は「git clone を大量に行い、自分のハーネス/env に何を取り込めるか考える」。

## 目的(生まれる、目に見える変化)

名指しの donor を渡すと「自分の env に何を取り込めるか」を主題に固定した解析が、漏れなく・安く・提案の形で返る。owner が「解析して」としか打たずに起きていた3痛みを機構で消す:

- 漏れ = 現物の骨格から被覆を起こす(README でなく構造/test/schema/commit 履歴)。
- 毎回名言 = 「自分の env へ・実装でなく不変条件を採用・提案止まり」を skill の常設枠に焼く。
- コスト = 安い骨格分類 → donor 候補 surface だけ深読み。読まなかった surface は明示ログ。

媒体で2 skill に割る(owner 判断 Q5):

- `harvest-gh` = github 特化(主戦場)。clone・commit 履歴・test・issue/PR の深レーン。対象は clone できる VCS repo 全般(github が支配的・gitlab/tarball も同経路)。
- `harvest` = 汎用 RE。閉じたアプリ(seam-find)・web 系・binary。

## 決まったこと(grill 決着 + main 配置判断)

- graft は撤去(owner 未使用・Q6)。Phase 4 深解析 doctrine → harvest-gh。発見部は落とす。veins は単独 radar で残す。deep-strict / zeitgeist は不干渉。
- RE の芯は1つ(媒体は前段)。owner は「2箱」を選んだが、規律の二重化を避けるため芯 doctrine は共有 reference 1本に置き両 skill が指す(main 判断・戻せる)。分けるのは前段(媒体レーン)と trigger。
- 軽い台帳を持つ(非 commit・状態系・痕跡規約準拠)。graft の log.py を repurpose。
- 再利用: graft の fulltext.py を harvest-lib へ移送。DESIGN-OPINIONS.md は共有 taste rubric として存置。
- モデル明示(骨格分類=sonnet / 深読み・ブリーフ=opus・Fable 禁止)。SKILL.md は英語。
- naming 注意: `harvest` は trawl の paper 取得語と衝突。現名で進めるが汎用側の改名余地あり(owner 保留可)。

## 触ってはいけない線

- 提案止まり ── owner の skill/CLAUDE.md/設定を自動編集しない。
- 現物に接地。README(人向け宣伝面)や二次要約(codex 産の decision doc 等)で結論しない。被覆軸は固定チェックリストを写さず現物構造から起こし、starter 軸は実 source で裏取り。
- 閉じたアプリの seam-finding は owner が動かす系 / 権限のある系だけ。第三者サービスの保護を破らない。技術が同じでもこの線は緩めない。
- 台帳は状態系の痕跡(deposit/sense/decay)。恒久 append-only の decisions とは別レーン。混ぜない。
- 既定で vendoring/依存/runtime install を harness に足さない(採るのは不変条件・donor のコードではない)。
- 深読みは一次資料を読む。読まなかった surface は「意図的に読まず + 理由」を明示(no silent caps)。
- graft 撤去で veins を壊さない ── veins の「Core (inherited from graft)」を先に保全してから graft を消す。
- deep-strict / zeitgeist / cn-search は触らない(cn-search 掃除は別 decisions)。
- 散らす agent はモデル明示(判断=opus / 機械=sonnet)。session 継承・Fable 禁止。

## 受け入れ基準(目に見える形)

1. `/harvest-gh <repo-url>` が、owner が「自分の env へ」と言い足さずに、実コードに接地した3節ブリーフ(採用する不変条件 / 意図的に採らなかったもの / 検証案)を返す。
2. 安い骨格分類が sonnet で走り、README でなく構造/test/schema/commit 履歴を読み、「どの surface を深読みし・どれを意図的に飛ばしたか」を名指しする。
3. `/harvest <app>`(閉じた標的)が seam を最低1つ見つけ、回収した現物が同じ RE 芯に合流する。
4. 台帳が標的を記録し、同じ url の再実行が全再解析でなく差分を返す。
5. graft が撤去され、veins は依然動く(core 保全)、lag_sense が graft を参照しない、`render_harness.py --check` と probe が green。
6. モデル固定が効く(分類=sonnet・深読み=opus)、SKILL は英語、owner のファイルを自動編集しない。

## 段階

構築を先・graft 撤去を後にして能力の空白を作らない。

### Phase 1: 共有 RE 芯 + script 移送(harvest-lib)

すること:
- 共有 reference(芯 doctrine)を書く: 本質の在り処を突く → 現物に接地 → 不変条件を抽出 → 機構を名指し → 移植ブリーフ(採用 / 意図的に採らず / 検証)。提案止まり。両 skill がここを指す。
- graft の fulltext.py を `harvest-lib` へ移送。log.py を台帳(1標的1エントリ: url/commit・adopted[]・not_adopted[]・confidence・date + `recall`)へ repurpose。
- DESIGN-OPINIONS.md は共有 taste rubric として存置(移動しない)。
- 台帳は `~/.claude/harvest-lib/ledger.jsonl`(非 commit)。

確かめ方: 移送した fulltext.py が単体で URL→全文を返す。台帳 add/recall が空 vault で動く。共有 reference が両 skill から解決できるパスにある。

うまくいかない時の代替:
- log.py の radar 前提(初出日付保持等)が台帳形に合わなければ、必要分だけ抜いた最小 jsonl を新規に書く(graft の複雑さを持ち込まない)。
- 共有 reference の置き場が harness の render 対象外なら、各 skill の reference から相対 include でなく明示ポインタ1行で参照(render の解決規則を実物で確認)。

### Phase 2: harvest-gh(github 前段・骨格分類・深レーン)

すること:
- `reference/classify.md`: 骨格分類(sonnet)。README を読まない ── ディレクトリ構造・entry point・型/schema/protocol 定義・test 名(何を pin するか)・commit 履歴の粗い形から surface map + donor 候補フラグを出す。ここで merit 判定しない(一次資料前に殺さない)。飛ばす surface も列挙。
- `reference/lanes-gh.md`: github 深レーン(opus・/orchestrate で散らす)。commit 履歴(直された傷 = 不変条件の証拠)・test(pin された不変条件)・issue/PR(なぜその設計か)・実コード。候補 surface だけ深読み。
- 出力は共有 reference のブリーフ形へ。
- 検収: opencode を標的に end-to-end。mutation invariant(lock-dir・prepared+preimage・rollback 拒否・recovery)が実 TypeScript と commit/test 由来の根拠つきで「採用」に、非採用10件が「意図的に採らず」に出る。opencode decision doc(二次要約)を根拠に使わない ── 現物で裏取り。

確かめ方: 上の opencode 実走が3節ブリーフを返し、分類が README 非依存で surface を名指し、台帳に1件積む。

うまくいかない時の代替:
- commit 履歴が浅い/squash された repo なら、test + schema + 実コードに寄せる(履歴レーンを必須にしない)。
- issue/PR が非公開/無い repo なら「なぜ」を code comment と test 意図から起こす(欠測を明示)。
- 深読み候補が10超なら「owner の env に直に効くか」で絞り直してから深読み(分類へ戻す)。
- clone は通るが build 不能なら静的読解に落とし「動的観測は未実施」と明示。

### Phase 3: harvest(汎用 RE 前段・閉じた/ web / binary)

すること:
- `reference/seams.md`: 閉じた標的から現物を回収する前段。seam 台帳 ── CDP debug port(Electron)・macOS Accessibility API(CDP が塞がれた時)・on-disk store(SQLite/plist/JSON)・wire format(traffic)・bundle された JS chunk。塞がれた口があれば層を下げる、を手順化。既存 claude-desktop/antigravity skill の降り方を実物から写す(推測しない)。
- web 系・binary の前段も同 reference に。回収現物は Phase 2 と同じ骨格分類→芯へ合流(現物を source と同じに扱う)。
- 空振りした seam も報告に残す。前段の頭に「owner の系 / 権限のある系だけ」を再掲。

確かめ方: 手元の Electron アプリ(既存 skill が叩いている antigravity 等)を標的に、debug port か a11y から現物を1つ回収し、骨格分類に食える形で出る。

うまくいかない時の代替:
- CDP 塞がれ → a11y → on-disk の順で層を下げる(claude-desktop skill の降り順を写す)。
- どの seam も開かない → そこで止め「開かなかった seam 一覧」を返す(強行しない)。

### Phase 4: graft 撤去 + 波及再配線(veins を先に保全)

すること:
- 先に veins 保全: veins の「Core (inherited from graft)」を veins 内へ inline するか共有 RE 芯へ repoint。veins が graft なしで自足することを確認。
- graft 撤去: source(skills/graft)・registry エントリ・runtime symlink・生成物(candidates.json/graft-lib radar)。git 履歴には残す。
- lag_sense.py: `graft_status` を外す(stocktake_status は残す)。radar 鮮度 nudge は発見部と共に消える(harvest は名指し起動で不要)。
- superdeepresearch は不干渉を確認(既に trawl harvest 使用・graft 非依存)。
- fetch.py/watchlist.json/graft の video.py は発見部と共に drop(veins の video.py は別物・残す)。

確かめ方: graft 撤去後に `render_harness.py --check` と probe が green。veins を1回起動して graft 参照なしで動く。lag_sense が graft を出さない。全 test suite green。

うまくいかない時の代替:
- veins の inherited core が想定より graft と絡んでいたら、共有 RE 芯へ repoint に倒す(inline より依存が一本化)。
- 撤去で dangling 参照が render/registry/scripts に残れば、grep で洗い出し同じ変更で潰す(ivy 撤去 decision の手順に倣う)。

### Phase 5: 台帳 + ブリーフ確定 + end-to-end 検収

すること:
- 共有 reference の `brief` 形を確定(3節・DESIGN-OPINIONS.md を転用性の基準に)。
- 台帳の差分再実行を確定(同 url 再来で commit 差分だけ深読み)。
- end-to-end 2本: harvest-gh で opencode(ブリーフ + 台帳 + 再実行差分)、harvest で閉じた Electron アプリ1本。
- decisions へ日付つきで記録(2 skill 新設・graft 撤去・訂正の経緯)。

確かめ方: 受け入れ基準6点すべて green。

うまくいかない時の代替:
- DESIGN-OPINIONS.md が空/読めなければ taste rubric の一手を飛ばす(止まらない)。
- 閉じたアプリ検収が環境要因で不可なら、web 系 or binary の1本に替えて汎用前段を実証(Phase 3 の受け入れは「非 github 媒体1本が芯へ合流」で満たす)。

## 四役との関係

- 計画 `_dev/plan/harvest-family.md` は残り続ける役(archive しない)。TODO はここから切り出す(逆流させない)。
- 各 Phase の知見(骨格分類の実効・seam の降り順・graft 撤去の波及)は decisions へ。
- harvest-lib 台帳は状態系レーン(decisions/archive と別)。

# search-methods: 検索方法論の網羅的蒸留 (design)

日付: 2026-07-26
状態: 設計合意済み。実装 plan 未着手。この cycle の成果物は corpus + 統合一枚まで。

## 痛みと目的

```structure
┌ 痛み  静かに落としている情報がある
│ │ owner の言葉。落ちていること自体が観測されないのが問題であって、
│ │ 落ちる件数が多いことが問題なのではない。
│ │
│ ├ 裏付け1  窓の中にあり基準にも合う 39本が、そもそも pool に入らなかった
│ │          うち 33本は基準自身の default-in 境界クラス。原因は arm が
│ │          そのクラスの語彙を話していなかったこと
│ │          (skills/arxiv/_dev/decisions.md:1939-1944)
│ │          痛みの測定済みの実例。低い点数ではなく、見えないクラスがある状態
│ ├ 裏付け2  gh-seek の語彙鉱脈は検索標本から arm を引くので、検索がまだ届かない
│ │          話題では generic arm しか返らない
│ │          (~/harness/firstmate/data/backlog.md、この repo の外)
│ │          裏付け1 と同型。面が違うだけで、原因はどちらも語彙の出所
│ └ 裏付け3  x-seek は X 検索の劣化で日粒度が 7-20 件に頭打ちし、
│            網羅は窓の梯子でしか作れない (_dev/archive/decisions/2026-07-25-x-seek-skill.md)
│
└ 目的  既存3面を磨くことと、まだ知らない検索方法を見つけることの両方
  │ 前者だけなら既存 skill の改修で足りる。後者があるので採取が要る。
  └ この cycle は「何をすべきか」を確定させるところまで。実装は次 cycle。
```

## owner 裁定 (この設計の拘束条件)

```structure
┌ 成果物      方法論 corpus + 統合一枚まで。実装は次 cycle に別 spec
├ 情報源      世代制で拡張。第1世代は git / X / 論文。発見した source は次世代の入力へ
├ 器          agent-harness に走行体を作る。この session が第1世代を回す
├ 実行体      全部 grok。claude 実行体はゼロ
│             └ 例外1つ: 合議が全員一致した時の第2 vendor 枠だけ claude subagent
├ 採取範囲    取りに行く段と、反証の段の両方
│             └ 「捨てる」ではなく「反証」。反証は削除ではなく記録として残る
├ 反証掘り    世代の終わりにまとめて。窓の進行は単調に保つ
├ 台帳        agent-harness に tracked で置く
├ 検証        決定論で何かを取るたび、裏付け1体と反証1体の grok を必ず立てる
│             └ 理由: main (claude) の grep を証拠として扱わない
└ 硬い規則    理由はソースが持つ
              AI は束ね・分類・原因の仮説までで、出典の逐語に戻せない主張は載らない
```

## 走行の骨格

```structure
┌ 指揮  main (claude) が窓を発行し、合議の結果を読んで採否を決める
│ │ 探索も判定も自分ではやらない。最終意思決定だけが main の仕事。
│ └ grok worker には絶対パスで skill body と script を渡す
│   └ 相対 script パスは worker の cwd に解決される。skill ディレクトリではない
│
├ phase 0  実測1窓。K と schema を勘ではなく数字で決める
│ └ 測定は捨てない。第1世代の最初の窓としてそのまま台帳に残る
│
├ 世代 G1  入力 = git / X / 論文
│ │
│ │┌ 窓 W (1ヶ月)  新しい方から過去へ、単調に進む
│ ││
│ │├ 採取  grok × 面数 (並列) → sighting を JSONL に追記
│ ││       └ 逐語 span / URL / 日付 / 面 / 窓ID が欠けた行は台帳に入らない
│ ││
│ │├ 統合  grok × 1 → 既存 mechanism と同一か、新規か
│ ││       └ 立証責任は「同じだ」と言う側。疑わしければ分けたまま置く
│ ││
│ │├ 合議  grok × 3〜6 (別プロセス、context 非共有)
│ ││
│ │└ 記帳  driver が書く。model は台帳の書式を知らない
│ │
│ └ 新規 mechanism ゼロが K 窓連続するまで窓を進める
│
├ 世代末  争点掘り。未決 contradiction を1件ずつ
│ │ 原因を4型に判定: 時間軸 / 分野 / 前提条件 / 一方が誤り
│ │ 的を絞った再探索 (その手法が生まれた時期の窓、その分野の窓) を grok に投げる
│ └ 決着 = 文脈付きで2件に分ける / 片方が上書き / 未決のまま次世代へ持ち越す
│
├ 世代末  既存実装との照合。grok × 3、レンズで分ける
│ │ 対象は arxiv / gh-seek / gh-pulse / hn-pulse / hf / x-seek / right-research
│ ├ 実装済み  既にどこで実装されているか。file:line で示せなければ未実装扱い
│ ├ 欠落      実装が無い、または一部だけ。どの段が欠けているかを名指しする
│ └ 齟齬      既存実装が mechanism と矛盾している。実装が出典に反証されている状態
│
├ 世代 G2  入力 = G1 の corpus に載った source 群を追加。以降 G3, G4 ...
│
└ 成果物
  ├ 台帳
  ├ 統合一枚      各節が mechanism ID に戻る。未決は「未決」節として明示
  └ 実装 backlog  齟齬 → 欠落 → 実装済みの順。次 cycle の入力
```

齟齬を backlog の最上位に置くのは、それが「静かに落としている」の最も直接的な
証拠だからである。欠落は知らなかっただけだが、齟齬は動いているコードが出典に
反証されている状態を指す。

## 台帳

```structure
┌ 置き場  skills/search-methods/ledger/ に tracked で commit
│ └ leak-check の対象に入る。span に実データが混ざる面は fingerprint 側で弾かれる
│
├ sighting.jsonl  追記のみ。1行 = 1出典 × 1主張
│ ├ id / generation / window / surface / source_url / source_kind / source_date
│ ├ primary   一次か又聞きか。又聞きは捨てず、格を下げて残す
│ ├ span      逐語。原文の言語のまま。要約に置き換えたら台帳に入れない
│ ├ claim     その span が言っている手法を1文で
│ └ collector worker id / model / effort。誰が採ったかを追える
│
├ reject.jsonl  台帳に入れなかった行と、その理由
│ └ 黙って消える経路を作らないための受け皿
│
├ mechanism.yaml  意味の束。sighting を参照するだけで、本文を持たない
│ ├ what       何をする技か。ソースの言葉で書く
│ ├ prevents   どの取りこぼしを防ぐか。これが書けない技は起票しない
│ ├ applies_to 面 / 時期 / 前提条件。適用域が書けない間は candidate 止まり
│ ├ status     candidate / admitted / superseded
│ └ verdicts   合議の投票記録。誰が何を根拠に言ったか。数字だけにしない
│
├ contradiction.yaml
│ ├ between    何と何が食い違うか
│ ├ cause      time / domain / premise / error / undecided
│ ├ resolution split / supersede / undecided
│ └ dug_at     どの世代末に掘ったか
│              └ 掘っていない未決と、掘っても決まらない未決を区別する
│
└ window.jsonl  飽和判定の唯一の入力
  ├ 面ごとの query / hit 数 / 上限に当たったか
  └ その窓で出た新規 mechanism 数と新規 contradiction 数
```

## 台帳の完全性

飽和は台帳の数字だけで決まる。数字が嘘をつく経路を塞ぐことが、この設計で
最も守るべき一点である。

```structure
┌ 窓の状態は3値  complete / partial / failed
│ │ 「0件だった窓」と「途中で落ちた窓」を同じ 0 にしない。単一最大の障害点
│ ├ complete 以外は飽和カウンタに入らない。K 窓連続の K に数えない
│ └ 同型の前例: docs/TODO.md の harvest A6 (計器の不在を実測値として描画した donor)
│
├ 書き手は driver ただ1つ
│ ├ worker は --json-schema で構造化出力を返すだけ。ファイルに触らない
│ ├ 並列 worker の返りは driver が直列化して原子的に追記する
│ └ id は driver が採番。worker が id を作ると衝突と偽造の両方が起きる
│
├ 追記のみ、上書きなし
│ ├ mechanism の更新も新レコード。過去のレコードは書き換えない
│ ├ 過去を書き換えると、それを根拠にした過去の合議記録が黙って無効になる
│ └ supersede は削除ではなく関係。反証された技も本文ごと残り続ける
│
├ 逐語の機械照合  span が source_url の実体に存在するかを決定論で照合
│ ├ 結果も3値: verified / mismatch / unfetchable
│ ├ unfetchable を verified に丸めない。X の post のように取りに行けない面では正常値
│ └ mismatch も unfetchable も削除しない。格を下げて残す
│
├ 統合一枚は台帳から生成する。手書きしない
│ └ 生成器は、台帳に無い主張が本文に現れたら生成を拒否する
│
├ 再開は台帳が権威
│ ├ 最後の complete 窓から再開する。partial 窓は破棄して引き直す
│ └ session が切れても世代をまたいでも、同じ地点から続く
│
└ 監査コマンド  自己整合を検査し pass / fail / unevaluated を返す
  ├ 参照切れ / 孤児 sighting / cause 未記入の contradiction / prevents 空の admitted
  └ 何も検査できなかった場合は pass ではなく unevaluated
```

前例を1つ引く。blind-sweep は「promoted class が全部 present だった生産的な
走行が、閉包の記録を1つも残せない」という欠陥を持ち、いまも TODO に残っている。
原因は通った時しか記録が残らない設計だった。この台帳では「開いたまま残ったもの」
と「何も検査できなかったこと」を必ず書ける形にする。

## 合議

```structure
┌ 体数は対象で変える
│ ├ 新規 mechanism の採否       4体
│ ├ contradiction の原因判定     6体 (4型のどれかを決める。最も間違えやすい)
│ └ admitted の再確認 (世代末)  3体
│
├ レンズで割る。同じ prompt を配らない
│ ├ 裏取り  逐語が出典に実在するか。機械照合が unfetchable だった分をここが拾う
│ ├ 反証    その方法が効かない条件を探す。既定を「反証」に置く
│ ├ 一次性  出典が一次か又聞きか。又聞きの連鎖はどこまで遡れるか
│ └ 適用域  どの面・どの時期・どの前提でのみ成り立つか
│
├ 採否の規則  偽陰性を避け、偽陽性を許す側に倒す
│ ├ 採用に「反証が立たなかったこと」を要求しない
│ │  反証が立っても消さず、適用域を限定して残す
│ ├ 台帳から消える経路は存在しない。status が下がるだけ
│ ├ 2つを1つに統合するには全体の合意が要る
│ └ 分けたまま置くのは1体の異議で足りる。非対称に「分ける」側へ倒す
│
└ 既知の弱点  手元の grok は grok-4.7 単一。合議は全員が同じ model 家族
  │ 前例: teardown の maul-team 走行で同家族 reviewer が候補を 96% 追認し、
  │       その uphold 率自体が信用できないとして 247件が TODO に止まっている
  ├ 対策1  反証体の既定を「反証」に置く
  │        2026-07-26 の裏取りで実証済み。既定を refuted にした agent が
  │        main の主張3件を壊した (arxiv の sonnet 段数、user skill の由来、
  │        arxiv の recall 計器)。既定が「確認」なら全部通っていた
  └ 対策2  第2 vendor 枠を1つ残す
           合議が全員一致した mechanism にだけ claude subagent を1体当てる
           全員一致は独立性が最も疑わしい局面。ここが唯一 claude を使う場所
```

## 飽和と phase 0

```structure
┌ 窓を閉じる    全段 (採取・統合・合議・記帳) が終わり complete が立つ
├ 世代を閉じる  新規 mechanism ゼロが K 窓連続、かつ その世代の contradiction を全部掘った
│ ├ K に数えるのは complete 窓のみ
│ └ K の初期値は仮置き 3。phase 0 の実測で確定する
├ 全体を止める  新しい世代を回し切っても新規 mechanism ゼロ、かつ 未決 contradiction ゼロ
│ └ 「source を増やしたのに何も出なかった世代」が1つできた時点が停止点
├ 遡り        窓は新しい方から過去へ。どこまで遡るかは main が判断してよい
│ └ ただし遡ると決めた根拠は window.jsonl に残す。判断だけ台帳の外に置かない
└ 窓の単位    暦月。隙間なく敷き詰められ、葉の和が親に一致するかを機械で確かめられる
  │ ローリング窓は次の暦月と継ぎ目ができ、その照合ができなくなる
  ├ 最新の窓は「当月の今日まで」を必ず走らせる
  │ 直近の閉じた月から遡ると、今月1日から今日までが月末まで一度も掃かれない
  │ arxiv が記録した recency 端の恒久的取りこぼしと同じ形になる
  └ その窓は date_complete: false を立てる。state とは別の軸
    state = 走行の全工程が終わったか / date_complete = 窓の期間自体が閉じたか
    月が閉じたら同じ窓を walk し直す。飽和カウンタには通常どおり数える
```

```structure
┌ phase 0  直近1ヶ月 × 3面を1周だけ回して測る
├ 測るもの
│ ├ 面ごとの sighting 件数と mechanism 起票数
│ ├ 面間の重複率。同じ技が別の面から何割再出するか
│ ├ 合議の格下げ率。起票のうち何割が candidate 止まりになるか
│ ├ 機械照合の3値分布 (verified / mismatch / unfetchable)
│ └ 1窓あたりの grok 消費 (時間と token)
└ 確定するもの  K、合議の体数、窓幅 (面ごとに1ヶ月でよいか)
```

## 成果物と受け入れ条件

```structure
┌ 成果物
│ ├ 台帳        skills/search-methods/ledger/ に tracked
│ ├ 統合一枚    台帳から生成。各節が mechanism ID に戻る
│ ├ 実装 backlog 齟齬 / 欠落 / 実装済みの3区分
│ └ 走行体      skill + driver + 監査コマンド + tests
│
└ 受け入れ条件  全部その場で走らせて確かめられる形にする
  ├ 監査コマンドが pass を返す。検査できなければ pass ではなく unevaluated が返る
  ├ 統合一枚の生成器が、台帳に無い主張を含んだ時点で生成を拒否する
  │ └ 拒否側から1回テストして示す
  ├ 飽和が数字で示せる
  │ └ どの世代のどの窓で新規がゼロになり、K に数えなかった partial 窓が何本あったか
  ├ reject.jsonl に落ちた行が全部理由付きで残っている
  └ 実装 backlog の齟齬の各件が既存 skill の file:line を指している
```

## 却下した案

```structure
┌ 案B  SKILL.md 一枚で grok が自分で窓を回す (script ゼロ)
│ └ 却下理由: 台帳の一貫性が model 任せになり、飽和が測れない
│   飽和がこの cycle の成果物の定義そのものなので構造的に踏めない
│   x-seek がこの形で、梯子を script で固定するか worker に選ばせるかが未決のまま
│
├ 案C  firstmate の crew に長期委任する
│ └ 却下理由: 成果物の形が firstmate 側の作法に引かれ、agent-harness への
│   持ち帰りが別作業になる。x-seek は実際に置き直し専用タスクを1本使っている
│
├ 台帳を _dev/ 配下に置く
│ └ 却下理由: 履歴が無く、機を跨げず、消えても気づかない。記録の徹底と真逆
│
└ 台帳を repo 外の vault に置く
  └ 却下理由: harness の監査と同期の対象外になり、完全性を見るのが
    この skill 自身の監査コマンドだけになる
```

## 開いている問い

```structure
┌ Q1  STATUS.md の「arxiv に recall 計器なし」は古い。訂正するか、どう保つか
│ │ 0.914 / 0.727 は skills/arxiv/_dev/decisions.md:1930-1935 の A/B 実測で未撤回
│ │ ただし ground truth は vault 自身の in-set と判定済み pool 外で、
│ │ 外部の scope 検証済み参照集合ではない
│ └ 構造の方が問題: gitignored 側の証拠と tracked な STATUS が、
│   誰にも見られないまま乖離していた
│
├ Q2  窓幅は面ごとに変えるべきか
│ └ arxiv は月あたりの本数、GitHub は push 日付、X は日粒度で 7-20 件上限と
│   密度が桁違い。phase 0 の実測で決める
│
├ Q3  照合 agent が読む既存実装の範囲
│ └ SKILL.md 本文だけか、scripts まで読むか。scripts まで読むと齟齬の検出力は
│   上がるが1件あたりの費用が跳ねる。phase 0 では SKILL.md 本文のみで測る
│
└ Q4  第2 vendor 枠の発火条件
  └ 「合議が全員一致」を条件に置いたが、全員一致がどの程度出るかは未測定。
    出過ぎるなら条件を狭める。phase 0 で頻度を見る
```

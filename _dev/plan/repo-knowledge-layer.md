# 計画: 台帳の横断検索を動く状態にし、cold context の入口を揃える

問い木: `_dev/grill/repo-knowledge-layer.md`(決着済み。Q1〜Q4 すべて回答あり)。

## 目的(生む変化)

他プロジェクトを数日回ってから戻ってきた時、あるいは別 repo の判断を引きたい時に、「なぜそう決めたか」が実際に引ける状態になる。今は引けない ── 仕組みは作られているが、リンクが 0 本で、しかも空であることが検索結果から分からない。

## 前提(調べて確定済み)

- 実行の土台は「プロジェクトに cd して個別セッション」。firstmate 不採用(d-ah-20260730-008)。
- 台帳は git 上のファイル。SQLite に行った唯一の既製候補は、その一歩で grep 可能性・diff・commit による時刻証明を失っていた。
- 横断の仕組みは新規に作らない。recall の `corpus/ledger` が既に symlink ビューとして設計されており、写しを作らないので第二の真実源が生まれない。集約「点」ではなく「ビュー」であることが、firstmate が壊れた形(N プロジェクトが1つの口に集約される)を踏まない理由。

## 実測(この計画の根拠)

- `~/Projects/recall/corpus/ledger/` のリンク数: 0
- `link_ledgers.sh` の既定対象 repo: 1本(`lab_akatsuki_pipeline`)
- 統治ディレクトリの探索: `find "$repo" -type d -name "成果物"` の決め打ち
- fleet 内で統治記録を持つ repo: 12本。置き場所は6種類(`_dev/` `成果物/` `report/` `docs/` `repo 直下` `ネストした成果物`)
- したがって現在の実装が見つけるのは 12 本中 3 本。取りこぼし 9 本、75%
- 空 corpus への問い合わせ: `chunks=0` は出るが、助言は「語を変える/広げる」。原因が corpus 側にある時に読み手を query 側へ誘導する
- agent-harness 単体の台帳: 130ファイル / 約637KB(unit 47、散文ADR 60、relation 14、STATUS+TODO 2、archive 7)

## 決まったこと

- corpus に載せる repo の範囲: 明示リスト。
- 台帳の定義: unit 込み、relation は除く。relation は id しか持たず topic 検索で当たらないため。
- 張り替えの契機: クエリ時に気づかせる。自動実行はしない。今回の失敗は「忘れた」ではなく「忘れたことに気づけなかった」なので、直すのは気づきの側。
- cold context の入口: 台帳を持つ repo に `AGENTS.md` を実体で置き、`CLAUDE.md` はそれへの symlink。グローバル教義への参照行は書かない。

最後の点は問い木から更新された。`CLAUDE.md` と `AGENTS.md` は読み手が違うだけで同じ教義を運んでおり、fleet 内で扱いが3通りに割れている(agent-harness は散文ポインタ、requirements-agent は symlink、TDF は実体2つ)。TDF が2実体を持つのは「グローバル規則は `~/.claude/CLAUDE.md` に従う / `~/.Codex/AGENTS.md` に従う」の1行のためだけ。harness は既にグローバル教義を両方の install 先へ配っており、各ツールは自分の側を自動で読むので、この行は不要。落とせば byte 同一になり symlink が成立する。これは docs/TODO.md の P2「`CLAUDE.md` を symlink にして教義の第二の写しを構造的に不可能にする」の一部を同時に閉じる。

## 全体の形

```structure
┌─ repo 側(台帳を持つ repo)
│  ├ AGENTS.md ── 実体。台帳の場所と repo 固有の注意だけ
│  └ CLAUDE.md ── AGENTS.md への symlink
│     台帳の実体は各 repo が持ち続ける。ここは入口であって写しではない
│
├─ 部品1: 役割判定(recall 内の新しい Python モジュール)
│  │  入力 = repo のパス / 出力 = 台帳ファイルの一覧
│  │
│  │  段1 統治ディレクトリを特定する
│  │  │  STATUS.md か TODO.md か decisions ディレクトリを含む場所。名前は問わない
│  │  │  (実測で _dev / 成果物 / report / docs / repo 直下 / ネストの6種)
│  │  │
│  │  段2 その中だけを拾う
│  │  │  STATUS.md / TODO.md / decisions*.md
│  │  │  decisions・archive・units ディレクトリの直下1階層
│  │  └  統治ディレクトリの外にある archive は見ない
│  │
│  ├  relation は除外
│  └  0 本なら空リストを黙って返さず、評価不能として報告する
│
├─ 部品2: 張り替え(既存 link_ledgers.sh の書き直し)
│  │  明示リストの repo に部品1を当て、corpus/ledger へ symlink を張る
│  │  コピーしない。gitignore 済み。共有するのはスクリプトだけ
│  ├  repo ごとの寄与ファイル数を出力し、0 本の repo を名指しする
│  └  平坦化後のリンク名が衝突したら上書きせず落ちる
│
└─ 部品3: クエリ時のガード(recall の search 側)
   │  検索前に走査対象数を出す
   ├  0 なら corpus を原因として名指しし、張り替えコマンドを出す(自動実行しない)
   └  壊れた symlink を数えて報告する
```

境界: 部品1は「どのファイルが台帳か」だけを答え、symlink も検索も知らない。部品2は張るだけ、部品3は読むだけ。部品1を単体で試験できることが、この分割の目的。

## 対象 repo リスト(初回)

実測で統治記録を持つと判定された 12 本のうち、以下を載せる。

`ivy` `lab_akatsuki_pipeline` `MSprimary` `personal-recommender` `query-construction` `recall` `TDF` `agent-harness` `xlsx-jsf`

判断が要る3本は初回では外す。理由と、再び検討する条件を書く。

- `firstmate` ── 検出されたのは `data/arxiv2/STATUS.md` で、firstmate 自身の台帳ではなく成果物データ。かつ外部クローン。再検討の条件: firstmate 自身が統治記録を持った時。
- `requirements-agent`、`tabby-claude-status` ── ディレクトリのみ検出され、STATUS/TODO を持たない。再検討の条件: どちらかに STATUS.md か TODO.md が現れた時。

外した理由は記録に残す。黙って落とさない。

なお、この規則は「統治ディレクトリの外の archive は見ない」に依存している。agent-harness で実測すると `docs/archive/` は台帳の凍結分(7ファイル)、`_dev/archive/` は grill 木と計画書の保管庫(15ファイル)で、後者は台帳ではない。段1で統治ディレクトリを先に特定してから段2で中だけを拾う二段構えは、この区別のために要る。四役の定義でも archive は台帳の凍結履歴であって、作業文書の保管庫は別の役割。

## 失敗の扱い

今回の取りこぼしは、どの工程もエラーを出さずに起きた。黙る経路を塞ぐ。

- リストにある repo が disk に無い ── 名指しして集計に乗せる(現状は stderr に出るだけ)
- 寄与 0 本の repo ── 名指しする
- 張った後に元ファイルが消えた ── 壊れた symlink を数えて報告する
- corpus が空のまま検索 ── 原因を corpus 側と名指しする
- 役割判定の偽陽性 ── 張ったパスを repo ごとに出す
- 平坦化後のリンク名の衝突 ── 検出して落ちる。上書きは台帳を1本消す

## 試験

合成 fleet を fixture として置き、6種類の置き場所すべてを拾うことを固定する。

A/B で弁別を証明する。陽性の隣に、ほぼ同一の陰性(`data/arxiv2/STATUS.md` 相当)を置き、拾わないことを assert する。これが無いと「全部拾う」判定器も試験に通る。pass が「検出器が区別した」ことの証明になるように組む。

空を pass にしない床を最初から持たせる。これは `seams.registered_sources` が `registry.toml` に `[skills]` が無い時に `Unevaluated` を上げるのと同じ規則で、docs/TODO.md の P1「filesystem 側にこの床が無く、空の列挙が何も検査せず pass する」と同じ形の防止。

残り4つ: 衝突試験(平坦化後に同名になる2ファイルで落ちる)、relation 除外試験、統治ディレクトリ外の archive を拾わない試験(fixture に grill 木の保管庫を置き、リンクされないことを assert する)、クエリガード試験(空 corpus と非空 corpus の A/B で、メッセージが corpus を名指しし query を名指ししないこと)。

試験しないもの: symlink が常に最新であること。ファイルシステムの性質であって、このコードの性質ではない。

## 範囲外(黙って落とさず明記する)

relation を corpus から外した結果、「この判断は後で覆されている」という信号は検索では出ない。relation は id しか持たず、corpus に入れても topic 検索では当たらないので、これはどの案でも残る穴。直すなら hit の id で relation を引き直す別の仕組みが要るが、今回は入れない。

生成ツール(Graphify / agentmap 等)は入れない。出るのは派生物で、いつでも再導出できる。再導出できない側(なぜそう決めたか)が今のボトルネック。

## 工程(2本は独立。順序は推奨であって依存ではない)

第1工程 ── recall 側。部品1を fixture と試験ごと作り、部品2を書き直し、部品3のガードを足す。完了条件は、明示リストの 9 repo すべてから寄与ファイル数が出て、合計が 0 でないこと。この工程だけで「引ける」状態になる。

第2工程 ── repo 側。9 repo に `AGENTS.md` を実体で置き、`CLAUDE.md` を symlink にする。TDF は既存2実体から参照行を落として symlink 化。完了条件は、対象 repo すべてで `CLAUDE.md` が symlink であること。

第1工程が先なのは、第2工程の `AGENTS.md` に「うちの台帳はここ」と書く時、部品1が実際に何を拾うかが分かっている方が正確に書けるため。逆順でも壊れない。

## 影響する既存項目

- docs/TODO.md P2「教義の所有権の構造的な穴3つ」── `CLAUDE.md` の symlink 化の部分が閉じる。残り2つ(skill frontmatter のキー集合、won't-do リスト)は別。
- docs/TODO.md P1「`seams.tracked_files` に空でない床を置く」── 同じ規則を新しい判定器に最初から入れるが、既存の `seams.py` 側は別途。
- TDF の `~/.Codex/AGENTS.md` は大文字の C。実体は `~/.codex/`。macOS では大小同一視で動くが Linux では外れる。symlink 化の際に消える行なので、この計画の中で自然に解消する。

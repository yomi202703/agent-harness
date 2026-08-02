# rika-chan 見落とし面の実装

対の design は `rika-chan-unseen-surface-design.md`。

前提: この doc は Q1=B(5値)、Q2=A(finding 単位)、Q6=A のまま理由を一句、という
読みの上に書いてある。owner の裁定がこれと違う場合、該当する P だけ差し替えれば残りは立つ。
Q3 と Q5 は P1-P3 が入ってから。Q4・Q7・Q8 は design のまま保留。

## 全体

```structure
▶ P1 語彙 ── 未着手 ── ここから
  │
  │ パスの status を5値にする。返り block と各 reference の報告節が対象
  ↓
▶ P2 未観測の量 ── 未着手
  │
  │ パスごとに「見ようとして見られなかったもの」を定義し、返りに載せる
  │ └ 3c と blind-sweep は既に持っている。新設ではなく残り7パスへの拡張
  ↓
▶ P3 R6 の一句 ── 未着手
  │
  │ 小さい。P1 と同じ編集回で済む
  ↓
▶ P4 自走検証 ── 未着手
  │
  │ 新語彙で1回走らせ、返りが実際に埋まるかを見る
  │ └ Q8(seeded defect ベンチ)は保留なので、ここは「埋まるか」までしか見ない
  ↓
  done
```

## P1 語彙

現行の返り block は `skills/rika-chan/SKILL.md:46-61`。各行が
`<処置一行 or clean or 対象外>` の3値で、`対象外` に3つの別物が潰れている。

```structure
  status を5値にする
   │
   ├ RAN       走って処置した。処置一行はこれまでどおり後ろに続く
   ├ CLEAN     走って、見える範囲で処置不要
   ├ SKIPPED   条件が成立せず飛ばした(上流パスの結果・対象が scope に無い)
   ├ DISABLED  owner が省略を指示した
   └ UNKNOWN   走ろうとしたが走れなかった(道具が無い・対象が解決しない・落ちた)
   │
   │ SKIPPED と DISABLED と UNKNOWN が、いま全部「対象外」になっている3つ。
   │ macaron の CheckResultType がこの5つを持ち、SKIPPED を
   │ 「他の check の結果によるスキップ」と定義している。3c→3a 再走の条件不成立、
   │ doc-sync の self-skip はどちらもこれに当たる。
   ↓
  CLEAN には既存の一句規則が乗ったまま
   │
   │ SKILL.md:63 の「clean は見える範囲で clean」は残す。
   │ 構造的な盲点を持つパスは CLEAN に一句を添える(leak-check の「既知種のみ」)。
   │ P2 が入ると、この一句が散文から P2 の数へ移る
   ↓
  UNKNOWN は走行を止めない
   │
   │ ampel の版では評価不能の既定が FAIL で、SOFTFAIL は呼び出し側の明示 opt-in。
   │ rika-chan の総合走行で1パスが UNKNOWN でも他パスは続ける。
   │ ただし DONE 行には UNKNOWN の件数を出し、0 件でない DONE を名乗らせない
   ↓
  編集対象
   │
   ├ SKILL.md:46-61          返り block の各行
   ├ SKILL.md:63             clean の一句規則(文言はそのまま、位置だけ確認)
   └ reference/*.md の報告節  doc-sync.md:42、deadcode.md の status 行、ほか
```

deadcode は例外扱いにする。

```structure
  deadcode.md は独自の status を既に持つ
   │
   │ deadcode.md:116 の completed / aborted_no_tool / tests_red_before_start /
   │ no_tests_conservative / no_runtime_evidence。これは pass 内部の詳細で、
   │ 5値とは粒度が違う
   ↓
  対応表を1つ置く(deadcode.md 側に)
   │
   ├ completed                → RAN
   ├ no_runtime_evidence      → CLEAN + P2 の deferred 件数
   ├ no_tests_conservative    → RAN(gate が置換されたことは P2 の未観測へ)
   ├ aborted_no_tool          → UNKNOWN
   └ tests_red_before_start   → UNKNOWN
   │
   │ 既存の status を消さない。上位の返りへ写す時の対応だけを決める
```

## P2 未観測の量

Q1 が状態語彙なら、P2 が本体。fallow の `unresolved_imports` が findings と同格の
出力カテゴリになっているのと同じ形を、各パスに1つずつ置く。

```structure
  既に持っている2つ ── ここが手本
   │
   ├ deadcode      deferred_needs_runtime_evidence と、落ちた lens の記録
   │               deadcode.md:32 が「crash した lens を zero findings と扱うな」
   │               と明示している。これが既に未観測の枠
   └ blind-sweep   coverage(included / skipped / failed / unassigned)
                   blind-sweep.md:15
   ↓
  残り7パスに同じ枠を1つずつ
   │
   ├ doc-sync       現況にあるのに台帳へ書けなかった項目の数
   │                gitignored ledger で git oracle が空を返した場合を含む
   │                (doc-sync.md:17 が「silence であって freshness ではない」と既述)
   ├ ripple-check   intent を辿れずに handed surface だけで進んだか(既述、数にする)
   │                + 同名で残ったが追従対象と判定しなかった参照の数
   ├ supersession   新しい側を名指しできず判定を置いた候補の数
   │                supersession.md:26 の「名指しできなければ residue ではない」の残り
   ├ repo-shape     目標 tree に分類できなかったファイルの数
   ├ claude-md      5つの drift sweep のうち、解決しなかった参照の数
   │                claude-md.md:36-40 が sweep を列挙済み。結果の枠が無いだけ
   ├ skill-shape    detector が当てたが判定を保留した行の数
   └ leak-check     既知種のみという構造的盲点(現行は文言。件数化はしない)
   ↓
  返りへの出し方
   │
   │ 各行を `<status>: <処置一行> ── 未観測 N(<内訳>)` にする。
   │ N=0 なら未観測の節を出さない。0 と省略を区別しない(0 は主張、省略は無記録)
   │ ではなく、0 も明記する ── ここが今回の要点なので省略形は作らない
```

## P3 R6 の一句

```structure
  現行  deadcode.md:9 の R6
   │
   │ 動的ディスパッチの痕跡があるファイルの finding は全部 low_confidence になり、
   │ auto-delete から外れて Phase 2.5 へ回る。なぜ下げるかは書いていない
   ↓
  足す一句
   │
   │ 「この pass は削除を実行するので確信を下げる側に倒す。報告だけを返す道具は
   │   逆に、flag を advisory に留めて順位を下げないことがある(静かな降格を避けるため)。
   │   ここで下げているのは削除を実行するからであって、痕跡が誤りの証拠だからではない」
   │
   │ 一句の目的は挙動を変えないこと。現行 A のままで、選択したことを可視にする
   ↓
  skill-shape の WHY 規則との整合
   │
   │ skill-shape.md:27 が provenance WHY をゼロ、load-bearing WHY を一節までとする。
   │ 上の一句は「規則の適用範囲を固定する」側なので load-bearing に当たる。
   │ 出典(どの repo でそう書かれていたか)は書かない ── それは provenance
```

## P4 自走検証

```structure
  順序の罠を先に潰す
   │
   │ rika-chan 自身を対象に総合走行すると blind-sweep の snapshot guard が効く。
   │ init と finalize の間に SKILL.md を触れば dead run(blind-sweep.md:9)。
   │ P1-P3 の編集は走行の外で済ませ、走行はその後
   ↓
  1回目  agent-harness を対象に総合走行
   │
   │ 見るのは返りだけ。各行に status が入り、未観測 N が埋まるか
   │ ├ 全部 RAN/CLEAN で N=0 なら、枠が形骸化している疑い ── P2 の定義を疑う
   │ └ UNKNOWN が出たら、それが本当に走れなかったのか、定義が広すぎるのかを見る
   ↓
  2回目  別 repo(掃除の対象として実在するもの)
   │
   │ 1回目は自分自身なので、盲点が最も少ない条件。2回目で初めて
   │ 「知らない repo に対して未観測が出るか」が見える
   ↓
  ここで止める
   │
   │ 「未観測が正しい数か」は Q8(seeded defect ベンチ)の担当で、保留中。
   │ P4 は「枠が埋まるか」までしか主張しない
```

## 順序の外に置いたもの

```structure
  Q3 snapshot 併用       P1-P3 が入ってから。blind-sweep の骨に触るので後
  Q5 commit の宣言化     同上。SKILL.md:30 の検算規則をパスごとの宣言に落とす案
  Q4 layout データ化     保留。決め手は「同じ repo の2回目で plan を再利用したいか」
  Q7 rank の外部化       保留。P2 の数が出てから
  Q8 seeded ベンチ       保留。前例探しからやり直すなら走行1の floor なし再走が先
```

# rika-chan 見落とし面の設計

rika-chan は完全自作で上流を持たない。合成物としての上流は実際に無いが、構成要素ごとには
成熟した前例が在る。gh-seek を2本走らせて 20 repo を deep-read し、採れる機構を集めたのが
この doc の材料。

- 走行1 (削除の安全性 / 到達性): `~/research/gh/deadcode-detection/report.md`、カット記録 `cut.md`
- 走行2 (証拠ゲート型の観測): `~/research/gh/evidence-gated-observation/report.md`、カット記録 `cut.md`

20本を通しての共通点が1つある。観測できなかったものを、結果と同じ器に載せていること。
fallow の `unresolved_imports`、macaron の UNKNOWN、rebuilderd の UNKWN、in-toto の
終端 `DISALLOW *`、ampel の評価不能 FAIL。分野は別々だが同じ設計判断をしている。
rika-chan では10パス中 blind-sweep だけがこれを持ち、残り9パスは静かに `clean` を返す。

以下は決定待ちの Q。決めた後の手順は `rika-chan-unseen-surface-impl.md` に分ける。

## Q1 各パスの返りに「見えなかったもの」の枠を作るか

```structure
open
  Q1  返りの状態語彙をどうするか
      ├ A 3値   GOOD / BAD / UNKNOWN                       rebuilderd
      ├ B 5値   PASSED/FAILED/SKIPPED/DISABLED/UNKNOWN     macaron   ◀ 読み
      └ C 現行  処置一行 / clean / 対象外
      │
      │ 現行の返りは skills/rika-chan/SKILL.md:46-61 の block。
      │ 自己スキップが全部「対象外」に潰れ、3つの別物が同じ字面になる。
      │  ├ 上流パスが空振りしたので飛ばした
      │  ├ owner が省略を指示した
      │  └ パス自体が走れなかった
      │
      │ B を採ると SKIPPED / DISABLED / UNKNOWN がこの3つに1対1で当たる。
      │ macaron は SKIPPED を「他の check の結果によるスキップ」と定義していて、
      │ rika-chan の 3c→3a 再走や doc-sync の self-skip と同じ位置。
      │
      │ A は状態が足りない。UNKNOWN 1本に「走れなかった」と「走ったが決まらない」が
      │ 同居する。rebuilderd は再現ビルド1種の判定なのでそれで足りている。
      │
      │ C を残す理由は移行コストのみで、設計上の利点は見つからなかった。
      ↓
  影響範囲  SKILL.md:46-61 の返り block、各 reference の報告節
```

## Q2 確信ゲート(R3)を finding 単位のデータにするか

```structure
open
  Q2  「直す」と「提示する」の分岐をどこに持つか
      ├ A finding ごとに可否 boolean + その理由                fallow   ◀ 読み
      └ B パス単位の散文のまま
      │
      │ 現行は reference/ripple-check.md:9 の R3 が「一意に決まる時だけ直す」と
      │ 述べるだけで、判定は走行ごとに main の頭の中にある。
      │ 同じ規則が reference/supersession.md:24 の truth-oracle gate にも別の言葉で在り、
      │ reference/deadcode.md:46 の tier 付けにも3つ目の言い方で在る。
      │
      │ fallow は auto_fixable を action の型ではなく finding の個体ごとに評価し、
      │ false の理由を文字列で持たせる。同じ型でも状況で真偽が割れることを前提にしている。
      │ (config が既に在るか / monorepo の subpackage の中か、で割れる例が schema に在る)
      │
      │ A を採ると、3パスに散った同じ規則が1つのフィールドに集まる。
      │ 「clean だった」と「直せないので置いた」が数として分離するのはこの副作用。
      ↓
  影響範囲  ripple-check.md:9、supersession.md:24-30、deadcode.md:46-52
```

## Q3 blind-sweep の snapshot を凍結専用から前後2枚へ変えるか

```structure
open
  Q3  snapshot は改竄検出だけの道具か、差分の源か
      ├ A 前後2枚を取り、差分そのものを evidence に          tejolote
      ├ B 現行の凍結 + bootstrap 例外
      └ C 併用  凍結は残し、bootstrap を踏んだ時だけ2枚目     ◀ 読み
      │
      │ 現行は reference/blind-sweep.md:9。init と finalize の間に target を触ると
      │ snapshot guard が走行を殺す。触って直すしかない時の逃げ道が
      │ blind-sweep.md:27 の bootstrap 例外で、その回の verdict は諦める。
      │
      │ tejolote は build の前後で storage を snapshot し、その差分から
      │ attest する成果物を導く。変化が敵ではなく証拠。
      │
      │ ただし blind-sweep が凍結を選んだ理由は観測の独立性で、tejolote の
      │ 用途とは違う。単純な置き換えは「観測者が観測対象を直しながら観測する」を
      │ 許すことになる。C はそこを分けた案で、
      │  ├ 通常は現行どおり凍結し、触れば dead run
      │  └ bootstrap 例外を踏んだ時だけ2枚目を取り、直した内容を evidence に載せる
      │ これで「直したので今回は verdict なし」が「直した差分つきの verdict」になる。
      │
      │ MEMORY.md:100 の8回(promoted が全て present で finalize しない)は
      │ Q3 では解けない。あれは closure/vacuous-check の非対称で、別件。
      ↓
  影響範囲  blind-sweep.md:9・27、scripts/evidence_state.py の snapshot
```

## Q4 網羅の保証を main の導出から plan データへ移すか

```structure
open
  Q4  「どのファイルも取りこぼしていない」を何が保証するか
      ├ A layout を宣言し、rule 列の終端を DISALLOW * に      in-toto
      └ B 現行  main が plan を導出し、primitive が四分割を計算   ◀ 読み(保留)
      │
      │ 現行は scripts/observation_dag.py:116 の record_catalog が四分割を計算し、
      │ observation_dag.py:280 で unassigned が synthesis を止める。
      │ 狙いは in-toto と同じだが、plan は毎走行 main が頭の中で導出する。
      │
      │ in-toto の layout は step ごとに expectedMaterials / expectedProducts を
      │ 順序つき rule 列で宣言し、rule が artifact を queue から consume する。
      │ 列の最後が DISALLOW * なので、どの rule にも拾われなかったものは
      │ 構成上そのまま verification failure になる。
      │ 動詞は MATCH / ALLOW / CREATE / DELETE / MODIFY / REQUIRE / DISALLOW。
      │ 「主張が無い時それは pass か fail か」を AllowIfNoClaim で別に明示している。
      │
      │ A に寄せる利点は、plan が repo ごとに再利用できるデータになること。
      │ 保留にした理由は、rika-chan の対象が repo ごとに毎回違い、
      │ layout を書く手間が走行ごとに発生して導出と釣り合わない可能性があるため。
      │ 決め手は「同じ repo を2回目に掃除する時、前回の plan を再利用したいか」。
      ↓
  影響範囲  observation_dag.py:116-120・265-283、blind-sweep.md:10
```

## Q5 走行の固定順を宣言的な依存へ変えるか

```structure
open
  Q5  10 パスの順序と条件を、散文で持つか schema で持つか
      ├ A depends_on / manual node / step ごとの commit        codemod
      └ B 現行  固定順 + 3c→3a の1回再走だけ例外                ◀ 読み(段階導入)
      │
      │ 現行は SKILL.md:15-32 の走行。順序は本文の番号、再走条件は
      │ SKILL.md:25 の一文、批准が要る所は repo-shape の手順内にある。
      │
      │ codemod の workflow schema は同じ制御構造を宣言で持つ。
      │  ├ depends_on          node 間の順序
      │  ├ type: manual        人の批准を要する node を型で表す
      │  ├ step ごとの commit  C0 と締め commit を各 step が宣言
      │  ├ if                  自己スキップの条件
      │  └ strategy: matrix    探索結果に対する fan-out
      │
      │ 全面移行は rika-chan の実行体が main 自身であることと衝突する。
      │ schema を読んで自分で回すなら、schema は指示 doc の別表記でしかない。
      │ 段階導入として意味があるのは commit の宣言化で、
      │ 「削除・移動・改名を1件でもしたらテスト」(SKILL.md:30)を
      │ パスごとの宣言に落とすと、検算の抜けが構成上起きなくなる。
      ↓
  影響範囲  SKILL.md:15-32
```

## Q6 動的ディスパッチ痕跡(R6)は確信を下げるか注記に留めるか

```structure
open
  Q6  reflection の痕跡を見つけた時、finding をどう扱うか
      ├ A 現行  low_confidence に落として Phase 2.5 へ回す
      ├ B score を下げず advisory provenance としてだけ残す     fallow
      └ C repo 単位で切替                                      ◀ 読み
      │
      │ 現行は deadcode.md:9 の R6 と deadcode.md:46。ファイルの中に
      │ getattr / importlib / eval があれば、そのファイルの finding は全部
      │ low_confidence になり auto-delete から外れる。
      │
      │ fallow は逆を明記している。動的結線された unit には confidence flag を
      │ 付けるが、その flag は score を下げず advisory provenance に留める。
      │ 理由も書いてある(anti-silent-de-prioritization guard)。
      │ 静かに順位を落とすと、見えていないものが見えていないまま沈む。
      │
      │ どちらが正しいかは repo による。削除を実際に行う rika-chan は
      │ A が安全側で、報告だけの fallow は B が正しい。
      │ ここで拾うべきは「現行が A を選んでいる自覚が無かった」ことのほう。
      │ C は切替可能にする案だが、切替スイッチを増やすこと自体が負債。
      │ 最小の変更は、A のまま「なぜ下げるのか」を R6 に一句足すこと。
      ↓
  影響範囲  deadcode.md:9(R6)・46
```

## Q7 safety tier を lens 固定値から外部データへ出すか

```structure
open
  Q7  finding の危険度は誰が決めるか
      ├ A rank をファイルで重ねて組む                          spotbugs
      └ B 現行  lens ごとに 1-3 を決め打ち                      ◀ 読み(保留)
      │
      │ 現行は deadcode.md:49-52。safety 1-3 が lens 定義に埋まっていて、
      │ repo ごとに動かせない。
      │
      │ spotbugs は priority とは別に 1-20 の bug rank を持ち、rank は
      │ 本体の rank ファイル、plugin ごとのファイル、global 調整ファイルを
      │ 重ねて組み立てる。detector の中の定数ではない。
      │
      │ 保留の理由は、rika-chan の lens が今のところ2言語ぶんしかなく、
      │ 重ね合わせの機構を作るほど数が無いこと。Q1 と Q2 が入って
      │ 「どの tier がどれだけ外したか」が数で出てから決めるほうが順序として正しい。
      ↓
  影響範囲  deadcode.md:49-52、deadcode-js-ts.md、deadcode-python.md
```

## Q8 決めたものをどう検算するか

```structure
open
  Q8  この doc の変更が効いたかを何で測るか
      ├ A 過去 commit から復元した種で seeded defect ベンチ      ◀ 読み
      └ B 測らない(limitations の自己申告に留める)
      │
      │ 他の Q と性質が違う。A の前例は 20 repo のどれにも無かった。
      │ 全部が limitations 相当の自己申告で止まっている
      │ (rika-chan の deadcode.md も同じ形の limitations を持つ)。
      │
      │ 種は発明しない。rika-chan が過去に掃除した repo の git 履歴から、
      │ 実際に発生した stale 参照・孤児 module・古い TODO 行を復元して種にする。
      │ 閾値を調整した者が test set を持たない、という global の規則がそのまま守れる。
      │
      │ ただし母集団は floor で歪んでいる。走行1は owner 裁定の stars>=1000 で
      │ 走り、knip / vulture / ts-prune 系は一度も母集団に入っていない。
      │ 「前例が無い」は「この母集団には無い」までしか言えない。
      │ 前例探しをやり直すなら、走行1を floor なしで再走するのが先。
      ↓
  影響範囲  新規。既存 doc には無い層
```

## settled

```structure
settled
  through-line   → 観測できなかったものを結果と同じ器に載せる(C/E 20本に共通)
  upstream       → 構成要素ごとには在る。合成物としての rika-chan には無い
  未測定         → 自分の見落とし率を測る前例は、この母集団の20本ではゼロ
  append-only    → seal を書き込み経路で強制する前例あり(aiida-core)
                   sealed node へのリンク追加が ModificationNotAllowed になる。
                   decisions 台帳の append-only は現状 doc-sync の準拠判定が守っている。
                   Q 化せず参考として留置。
  Q3 と別件      → MEMORY.md:100 の8回は closure/vacuous-check の非対称であって
                   snapshot の設計ではない。恒久解は primitive 側(既に TODO)
```

## 決定の順序

```structure
  Q1 返りの状態語彙
   │
   │ 他の全部がここに乗る。先に決まらないと Q2 の理由文字列の置き場が無い
   ↓
  Q2 確信ゲートの finding 単位化
   │
   │ Q1 と対。ここまでで「見えなかったもの」が数で出るようになる
   ↓
  Q6 R6 の一句 ── 小さい。Q1/Q2 と同じ編集で済む
   │
   ↓
  Q3 snapshot 併用   Q5 commit の宣言化
   │
   │ 独立。どちらも blind-sweep と走行の骨に触るので Q1/Q2 の後
   ↓
  Q8 検算
   │
   │ Q1/Q2 が入って初めて測る対象が在る
   ↓
  Q4 layout データ化   Q7 rank の外部化 ── 保留。Q8 の数が出てから
```

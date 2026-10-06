# plan: doc 冒頭の ASCII 構造ブロックを規約にする

出自: superpowers:brainstorming セッション(2026-07-23)。`_dev/plan/ade-absorption.md` の「ブレスト予約(lavish HTML vs md/ascii)」と `docs/TODO.md` の P2 項目に対する決着。

## 地図

```structure
  ┌ P1 規約の家 ────────────┐ 未   ← 現在地
  │ reference 新設 + global  │      § 段階/P1
  └──┬──────────────────────┘
     ↓
  ┌ P2 skill 配線 ──────────┐ 未
  │ grill / grill-plan       │      § 段階/P2
  └──┬──────────────────────┘
     ↓
  ┌ P3 実物で dogfood ──────┐ 未
  │ plan 1本 + grill 1本     │      § 段階/P3
  └──┬──────────────────────┘
     ↓
  ┌ P4 記録と後始末 ────────┐ 未
  │ decisions + TODO 削除    │      § 段階/P4
  └─────────────────────────┘
```

## 目的(生まれる、目に見える変化)

owner が doc を開いた最初の 1 画面で全体の形が分かり、本文は必要な箇所だけ読めばよくなる。今は grill 出力も plan も、頭から線形に読まないと構造が分からない。

根拠は owner の認知プロファイル(WAIS-IV: PRI 130 / VCI 108 / PSI 98)。知覚推理が言語理解を 22 点上回り、処理速度は平均。空間配置から入る経路が最も効き、文字を逐次に追う経路が最も不利。したがって doc は「読ませてから理解させる」形でなく「配置を見せてから、必要な箇所だけ読ませる」形にする。

## 決まったこと(brainstorming 決着)

- 形式は md 継続。lavish HTML は採用しない。md 内の ASCII 構造ブロックで俯瞰を担保する。
- lavish を採らない決め手は「view と真実の分離が起きない」こと。ブロックが同じ md の中に居る限り、鮮度管理もサーバ起動も要らない。ivy 期に常設ループが回らなかった主因はこの分離コストだった。
- mermaid も採用しない。理由は表現力ではなく配置の決定権。mermaid は auto-layout(dagre / ELK)が座標を決めるため、ノードを 1 個足すと全体が並び替わり、空間配置そのものが意味を運ぶ使い方ができない。owner の読み方と正面から衝突する。mermaid が広く好まれている理由は流通(どこでも勝手にレンダリングされる)であって表現力ではない、と確認した。
- 主線は必ず縦。横に出るのは本線から外れて終わる枝(エラー、棄却、ログ)だけで、1 行に収める。本線が横に伸び始めたら縦へ組み直す合図。理由: 縦は無限にスクロールできるが、横は端末とチャットで 80 から 100 桁が実質上限で、そこが唯一のハードな壁。
- 構造ブロックは開き fence に `structure` の info string を付ける(```` ```structure ````)。幅 100 桁の規律が縛るのはこのブロックだけで、引用した markdown やコードのブロックは対象外。所在が grep で分かる副産物も付く。
- ブロック内の全ノードは本文の位置に解決できること(見出し名か `file:line`)。これが無いと俯瞰しても結局頭から読むことになる。
- ノードが 3 個以下なら書かない。散文の方が速い。意味のない儀式にすると回らなくなる(ivy の pull/strike が回らなかった直接の原因)。
- 密度対策は既定に入れず、退避動線として明文化だけしておく(owner 判断: 困った時だけでよい)。
- 「問い木」という呼び名は捨てる。grill の実出力は既に平坦な `## Q` の並びであり、木ではない。枝分かれしているのは問いでなく選択肢の方。

## 3 面の形

### 1. 実装 plan の「地図」

段階を縦に連ね、状態と現在地と本文の節を各段に添える。このファイル冒頭の `## 地図` が実例。

### 2. grill の「分岐盤 + 決着一覧」

未決は選択肢を展開し、決着は 1 行に畳む。両方とも縦にだけ伸びる。

```structure
未決
  Q1  cmux をいつ捨てるか                              § Q1
      ├ A 2週間安定で即引退    早い / 戻せない
      ├ B 検収6項目の全数合格  遅い / 安全          ◀ 見立て
      └ C 当面残す             判断の先送り
  Q2  crewmate のモデル固定をどこで担保するか          § Q2
      ├ A settings で強制          確実 / 粗い      ◀ 見立て
      └ B firstmate の spawn 規約  細かい / 未確認

決着
  端末基盤    → WezTerm                    § 決まったこと
  吸収戦略    → agent 管理層を先行
  Nix         → 後段判断(owner)
```

派生の問いが実際に発生した時だけ、その問いの下に 1 段だけぶら下げる。常設の階層にはしない。

### 3. logic 説明の「流れ」

主線は縦。凡例が `file:line` を持つので、図が真実源とずれたら参照が壊れて分かる。

```structure
      入力
       │
       ▼
  ┌──────────┐
  │  parse   │   src/reader.py:41
  └────┬─────┘
       ▼
  ┌──────────┐
  │  gate    │   src/gate.py:88    ← 判定はここに集約
  └──┬────┬──┘
     │    └──▶ reject    src/gate.py:140 ──▶ ログ
     ▼
  ┌──────────┐
  │  emit    │   src/emit.py:12
  └────┬─────┘
       ▼
      出力
```

## 退避動線(密度が上がった時)

既定は node-link の ASCII 一本。以下は困った時にだけ開く逃げ道で、先回りして使わない。

- ノード 12 以下 かつ 辺がノード数の 1.5 倍以下 かつ 幅 100 桁以内 → node-link のまま
- それを超える、または戻り辺(循環)がある → 隣接行列に切り替える。対角線が基準線になり、下三角にだけ印が溜まっていれば層化された構造、対角線より上に印があればそこが循環、と一目で判定できる。幅にも強く、1 ノード 4 桁として 30 ノードまで 100 桁に収まる
- それでも収まらない(50 ノード級) → 図を諦めて分割する。サブシステム単位の小さい図を複数枚 + 索引 1 枚
- 逃げ先は別の記法(mermaid、D2、HTML)ではなく別の表現形式。密度の問題は記法の問題ではなく node-link という形式そのものの限界なので、mermaid に逃げても同じ密度で崩れる

隣接行列の形:

```structure
                 依存先 →
             cfg  log  net  db  auth cache sess
  cfg         ·    ·    ·    ·    ·    ·    ·
  log         ●    ·    ·    ·    ·    ·    ·
  net         ●    ●    ·    ·    ·    ·    ·
  auth        ●    ●    ●    ●    ·    ·    ·
  session     ●    ●    ·    ●    ●    ●    ·
```

## 規約の家

- global `harness/global/CLAUDE.md` に数行の規律を常駐させる。内容は「plan / grill / logic 説明の doc は冒頭に構造ブロックを置く。主線は縦。ノードは本文位置に解決できること。3 ノード以下なら書かない」まで。
- 描き方、3 面それぞれの形、退避動線、CJK 幅の規律は `harness/global/reference/ascii-structure.md`(新規、英語)へ。global CLAUDE.md の「Conditional detail」一覧に 1 行足して指す。
- 前例は `visual-design.md`。同じ二層構造(常駐は数行、詳細は reference)を踏襲する。
- この置き方を選んだ理由: 第三者パッケージ(superpowers の writing-plans / brainstorming)は plugin cache 配下にあり直接編集すると更新で消えるが、global CLAUDE.md は user instruction として第三者 skill にも自動で効く。専用 skill 新設は「always-run は skill にしない」の既得の一般則と、ivy 退役の教訓(常設 skill は回らなかった)に反するため採らない。

## CJK 幅の規律

全角文字は 2 桁幅で、フォントによっては正確に 2 倍にならない。箱の中と行列のラベルは ASCII の短い識別子にし、日本語の説明は図の直下の凡例か本文側に置く。これで環境差で崩れない。

## 触ってはいけない線

- 第三者パッケージ(`~/.claude/plugins/cache/superpowers-dev/`)の中身を編集しない。効かせるのは global CLAUDE.md 経由のみ。
- 既存の日本語 doc を一括で書き換えない。言語方針の forward-only に従い、新規と実質的な書き直しにだけ適用する。
- ivy アプリ(`~/Projects/ivy`)には触らない。今回の決定は harness 側の doc 規約のみ。
- grill の既存の作法(`## Q` 見出し、決まったこと節の分離、精度優先)を変えない。構造ブロックは冒頭に足すだけで、本文の書き方には手を入れない。

## 受け入れ基準(目に見える形)

1. `harness/global/CLAUDE.md` に規律が入り、「Conditional detail」から `ascii-structure.md` を指す行が存在する。`python3 scripts/render_harness.py --check` が通り、注入面に dangling 参照が残らない。
2. `harness/global/reference/ascii-structure.md` が存在し、3 面の形と退避動線と CJK 規律を持つ(英語)。
3. `skills/grill/SKILL.md` と `skills/grill-plan/SKILL.md` が reference を参照する。あわせて grill の「人が答える面は ivy」の行が現況(md をそのまま読む)へ直っている。
4. 新規に書いた plan 1 本と grill 出力 1 本の冒頭に `structure` ブロックが載り、その中のどの行も表示幅 100 桁以内。
5. ノード 3 個以下の doc には構造ブロックが書かれていない(儀式化していない)。

## 段階

- P1: 規約の家 ── `harness/global/reference/ascii-structure.md` を新設(英語)。global CLAUDE.md に規律数行と Conditional detail の 1 行を追加。`python3 scripts/render_harness.py --check`。
- P2: skill 配線 ── `skills/grill` と `skills/grill-plan` の SKILL.md から reference を参照。grill の ivy 参照を修正。
- P3: 実物で dogfood ── 次に書く plan 1 本と grill 出力 1 本に載せ、幅と可読性を実測。
- P4: 記録と後始末 ── `docs/decisions/` に 1 本、`docs/TODO.md` の P2 項目(md/ascii vs lavish のブレスト)を削除。

名前付き代替と切替条件: P3 の dogfood で、owner が構造ブロックを実際には見ずに本文へ直行している、あるいは書く側の負担で省略が常態化した場合は、必須をやめて「ノード 8 個以上の doc だけ」に条件を狭める。それでも回らなければ規約を撤回し decisions に記録する。ivy と同じ失敗(誰も使わない常設物)を繰り返さないための出口。

## 一次情報

- `_dev/archive/decisions/2026-07-19-ivy-skill-retirement.md` ── 退役したのは方法論 skill でありアプリではない。使用実績監査で strikes ファイルは全 workspace の全履歴で中身ゼロ、view を開いた痕跡は 9 日 stale の 1 件のみ。唯一使われた能力は一発物のロジック図 HTML を焼くこと。
- `skills/grill/SKILL.md` ── 実出力は `## Q` 見出しの平坦な並びと「決まったこと」節。各問いに選択肢と帰結と見立てを添える。
- `_dev/plan/ade-absorption.md` ── ブレスト予約の発議元。
- owner の WAIS-IV 下位検査(PRI 130 / VCI 108 / PSI 98)。

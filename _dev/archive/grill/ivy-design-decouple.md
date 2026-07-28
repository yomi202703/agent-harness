# grill: ivy の baking 層を design/ unit へ decouple し、ivy を純 viewer にする

topic: ivy 内部の「view を焼く層」(view-style.css・view-editorial/deck テンプレ・rebake.py・view-rules.json・stream/selfmodel/attention の report-baker + gate テスト)が、canonical になった `design/` unit と二重の palette を持ち乖離している。この層を design/ に寄せる/畳むことで、ivy を純粋な viewer に戻す。

決着(2026-07-19): Q1=(b) 全部畳む。strike-layer.js / monaco-loader.js / ivy-serve.py / workbench.html は配信時 viewer 資産で残す(差しは無傷)。plan = `_dev/plan/ivy-design-decouple.md`。

## 経緯
- 今日 design/ unit を新設(tokens.css + editorial/deck/explainer テンプレ + contrast/svg check)。ivy から design を出す流れ。
- 「ivy のコピーを消して」の確認中に判明: view-style.css は死んでおらず、stream/selfmodel/attention の report-baker と rebake が今も参照(gate テストあり)。owner の読み=「これら baker が app 化前の skill 由来で乖離の元」。

## 読み合わせ(私の受け取り ── 違えば直して)
- ivy 本体(ivy-serve.py = 実行中の viewer)は baker も rebake も呼ばない。焼く層は viewer ランタイムの外の別レイヤ。
- baker(stream/selfmodel/attention_view.py)は「写し」型: 正本は `~/personal-ops`、それを ivy の view-style.css で装飾して HTML 化するもの。= personal-ops の report を ivy の design に結合させている。
- logic view は生成器なしの手焼き。今日作った design/templates/explainer.html(自己完結・rebake 不要)が既にその後継。
- 二重 palette(ivy view-style.css と design/tokens.css は同一内容のコピー)が「乖離」の実体。
- この認識で進める。違えば直して。

## 関門(そもそもやるべきか)
- 生む変化: design の正が1つ(design/tokens.css)になり、ivy は純 viewer に戻る。report view は design/ から自己完結で焼け、palette の二重管理が消える。
- 一番あやうい前提: 「この baking 層は畳んでよい(使われていない or 移せる)」。裏取り済み ── baked view は split(07-17)以降 再生成なし・開痕跡ゼロ。ただし gate テスト6段が維持されている。owner が今後 report を使う意図があるかだけが未確定。
- 安く試せるか: 済んでいる ── logic/explainer は既に design/ の自己完結テンプレで焼ける(今日の demo がその証明・ivy rebake を一切使っていない)。残るは personal-ops report を同じ形にできるか。

## 決まったこと(自分で決めた・調べて潰した)
- ivy-serve.py(viewer)は baking 層に依存しないので、層を畳んでも viewer は壊れない(検証済み)。
- logic/explainer の後継は design/templates/explainer.html(自己完結)。ivy の手焼き+rebake 経路は logic に関しては用済み。
- 保持する view は「自己完結(design/tokens をインライン)」で焼く ── ivy の rebake+view-style に結合し直さない。理由: 正を1つ(design/tokens.css)にするのが本 grill の目的。palette 変更時に各自己完結 view のコピーが古くなる件は、Artifact と同じ既知トレードオフとして受容(canonical から都度コピー)。

## Q1: personal-ops の report view(stream / selfmodel / attention)を今後も作るか
これが関門の本体。baked 出力は split 以降未使用だが、baker を消すと personal-ops データの唯一の描画経路が消える。

- (a) 作り続ける → baker を「ivy view-style 依存」から「design/ 自己完結」へ付け替える(rebake 不要化)。personal-ops データ → design/ テンプレで焼く。ivy の rebake/view-style はここでは不要になる。
- (b) もう作らない(未使用が実態)→ baker 3本 + gate テスト3段を畳む。personal-ops の report は必要になったら design/ テンプレで起こす。
- (c) 種類で分ける(例: attention だけ残す・stream/selfmodel は畳む)。
- おすすめ (b) 寄り(これは私の見立て): 07-17 以降 未使用・開痕跡ゼロが実態。使う時に design/ テンプレで起こせばよく、常設の baker + gate 維持コストに見合わない。ただし attention feed は 07-18 と新しいので、そこだけ (a) にする (c) もあり得る。判断は「実際にこれらの report を読むか」。

## Q2: baking 層のうち何を ivy から畳むか(Q1 が決まると機械的に従う)
Q1 の答えで対象が決まる。共通して畳める候補と、残る候補を分ける。

- Q1 の全 report を畳む/移すなら、ivy から用済みになるのは: `rebake.py`・`templates/view-style.css`・`view-editorial.html`・`view-deck.html`・`view-rules.json`、baker 3本、gate.sh の該当6段(rebake_lint/date + stream/attention/selfmodel repro)+ その test fake/repro。
- 残す判断があるものは ivy に残す。ivy 固有の viewer chrome(workbench.html の :root トークン)は baking 層と別なので対象外(触らない)。
- 削除は貴方の live repo なので、対象確定後に「1カテゴリずつ・gate を更新しながら」。blind 一括削除はしない。

## Q3: 削除でなく「派生」にする余地はあるか(palette の正を1つに、でも ivy にも置きたい時)
もし将来 ivy 側でも canonical palette が要るなら、二重コピーを避ける道。

- (i) design/tokens.css を正とし、ivy は必要時にコピーを vendor(sync 手順つき)── 正は1つ、コピーは派生と明示。
- (ii) per-repo で別々に持つ(07-18「各 surface は自分の値」)── 二重を意図的に許容。
- おすすめ: Q1=(b) なら ivy 側に palette は不要になるので Q3 は空振り(design/ だけ)。Q1=(a)/(c) で report を ivy 内に残すなら (i)。これは私の見立て。

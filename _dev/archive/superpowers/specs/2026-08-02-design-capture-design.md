# design/capture 設計

Web ページを宣言された多数の状態で撮り、測り、次の走行と比べる CLI を
`~/harness/agent-harness/design/capture/` に新設する。既存ファイルは1つも変更しない。

## 中央の主張

この文書が立つか倒れるかは、次の1文にかかる。

> capture は、視覚的反復のうち「見る」と「測る」の半分を1コマンドにし、
> 1つのプロジェクト内で意図しない視覚的変化を検出可能にする。

初稿はこれに加えて「後のプロジェクトで同じ水準に到達できない問題を解く」と書いていた。
これは4席の検証で棄却された。manifest はそのページの資産 sha256 に鍵付けられているので、
別プロジェクトに対しては情報量がゼロになる。この tree で品質が移送される経路は成果物の
記録ではなく規則台帳であり、それは `design/perception_gate.py:42-47` が自分で書いている。

> If a finding survives two revisions, stop revising: generalise it into
> the forbidden ledger and let the next view start better.
> Per-view iteration is the exact cost this whole unit exists to remove

よって再現不能の側は capture が扱わない。別 spec (吸収) の仕事として切り離す。

## 何がこれを要求したか

測って確かめた事実だけを前提に置く。対象は
`~/harness/x-webdesign-lab/report/index.html` で、GSAP ScrollTrigger と
Lenis と全画面 WebGL2 フラグメントシェーダを同時に持つ。

反復が遅かった経路は2つある。1つはシェーダが3回続けて特徴の無い靄になったことで、毎回
「書く → 見る」の1周を丸ごと使った。もう1つはコントラスト監査で、
`x-webdesign-lab/docs/decisions/0003-contrast-was-measured-off-rendered-pixels.md` が
その方法を記録している。文字の下の背景はシェーダがそのとき描いた色であり、スクロール位置と
時刻で変わるので、hex の対を突き合わせる検査は使えない。実際にやったのは13スクロール位置で
コンテンツ層を `opacity: 0` にし、テキスト矩形をページから読み出して実画素と突き合わせる
掃引で、292ボックスを検査している。同じ台帳が retrigger を「シェーダ・露出・スクリム・
文字色のいずれかを変えたら掃引全体が無効」と書いている。つまり視覚を変えるたびに全部やり直す。

この2つとも、状態を宣言して撮り測る器があれば1コマンドになる。ここが capture の射程である。

初稿はここで `design/` にレンダ層が無いと書いていた。誤りだった。`perception_gate.py:112` は
headless Chrome の `--screenshot=` で既にレンダリングし、`:153` が PIL でぼかしと縮小をかける。
無いのは多状態、コンタクトシート、そして測定の器である。

## 全体の形

```structure
design/capture ── 1コマンドで多状態を撮り、測り、次の走行と比べる。driver は Playwright

A 状態モデル ── states.json を読む層。ブラウザを知らない。不正なら browser 起動前に exit 2
│
├─ page / defaults / states[]     defaults は viewport · dpr · wait · settle · timeout
├─ scroll                         割合(0..1)か CSS セレクタ。offset は要素内の位置
├─ viewport / dpr / query         既定を状態ごとに上書きする
├─ mask[]                         比較から外すセレクタ。canvas はここに入る
├─ probes[]                       ページ内で走らせる測定の名前。結果は manifest へ
└─ 検証で落ちる ───────────────> 未知の probe 名 · 割合が範囲外 · 名前の重複 · 空の mask

B 走行 ── runner.py。既定は逐次。ファイル配置を知らない層
│
├─ 起動       chromium 1本。context は状態ごとに作り直す。並列は --parallel N のときだけ
├─ 読み込み   query を付けて goto。document.fonts.ready と networkidle を待つ
├─ 位置決め   目標 Y を計算 → scrollTo → scrollY を毎フレーム読む → ずれたら再適用(最大3)
│  └─ 3回でも収束しない ────────> warning。実測 scrollY を記録して撮影は続ける
├─ 静止待ち   mask を当てた連続スクリーンショットが閾値内で一致するまで。上限は timeout
│  └─ 上限で打ち切り ───────────> warning。not-settled として記録して撮影は続ける
├─ 測定       probes[] を evaluate。JSON 化できない戻り値はその probe だけ落とす
└─ 撮影       PNG 1枚。console error はその状態の間だけ集める

C 比較 ── compare.py。sha256 の完全一致はしない
│
├─ ベースライン baseline/<os>-<chromium major>/<state>.png
├─ 判定         画素ごと YIQ 閾値 0.2、差分画素率 0.002 を既定。状態ごとに上書きできる
├─ mask         比較の前に両方を塗り潰す。canvas の位相差で全状態が赤くなるのを防ぐ
├─ 差分画像     diff/<state>.png を書く。赤くなった理由が目で分かる
└─ 初回 ───────────────────────> ベースラインが無ければ書いて new と報告。合格にはしない

D 消費 ── PNG が人の目で終わらないための1本
│
├─ probes/text_boxes.js    可視テキストの矩形 · 算出色 · font-size · 要素パス
└─ contrast_pixels.py      PNG + text-boxes → 矩形ごとの実測コントラストと WCAG 判定

E 記録 ── manifest.py。replay と比較の唯一の根拠
│
├─ inputs       page と読み込んだ資産の sha256、states.json の sha256
├─ environment  playwright · chromium · OS · GL RENDERER · 使った並列数
└─ captured[]   name · file · sha256 · 実測 scrollY · 静止 ms · probe 結果 · console · warning

範囲外 ────────────────────────> 別プロジェクトへの品質の持ち越し。案の生成と選択
```

## A 状態モデル

`states.json` を読み、既定を解決し、検証する。ブラウザを知らない。

```json
{
  "page": "report/index.html",
  "defaults": {
    "viewport": [1440, 900], "dpr": 2,
    "wait": ["fonts", "networkidle"],
    "settle": { "timeout": 6000, "quiet_frames": 3 },
    "compare": { "threshold": 0.2, "max_diff_ratio": 0.002 }
  },
  "states": [
    { "name": "hero",        "scroll": 0.0, "mask": ["#stage"] },
    { "name": "findings",    "scroll": "#findings", "mask": ["#stage"],
      "probes": ["text-boxes"] },
    { "name": "stack-mid",   "scroll": "#method", "offset": 0.5, "mask": ["#stage"] },
    { "name": "hero-mobile", "scroll": 0.0, "viewport": [390, 844], "mask": ["#stage"] },
    { "name": "shader-lab",  "page": "report/lab.html", "query": "ch=0.4&t=3.0&px=2" }
  ]
}
```

- `scroll` は 0.0 から 1.0 の文書高に対する割合か、CSS セレクタ。`offset` はセレクタを
  指定したときだけ有効で、その要素の高さに対する割合で位置を動かす。
- `page` は状態ごとに上書きできる。1つの `states.json` から `index.html` と `lab.html` の
  両方を撮るためで、上の例の `shader-lab` がそれにあたる。上書きしたページも `inputs` の
  sha256 に入る。
- `mask` は比較から外すセレクタの配列。`volatile` フラグは持たない。状態ごと除外するのは
  粗すぎて、canvas 以外の変化まで見えなくなるため。
- `probes` は `probes/` に実在する名前の配列。名前とファイルの対応は kebab から snake への
  1対1の変換で、`"text-boxes"` は `probes/text_boxes.js` を指す。他の解決規則は持たない。
  存在しない名前は検証で落ちる。
- `settle` は固定 ms ではない。上限と静止の判定条件を持つ。理由は B に書く。

検証で落ちて `exit 2` になるもの、いずれもブラウザ起動前に判定する。

- `name` の重複、空文字、パスに使えない文字
- `scroll` が数値かつ 0.0 から 1.0 の外
- `probes` に `probes/` が持たない名前
- `mask` の要素が空文字列
- `page` が実在しない

## B 走行

`runner.py`。Playwright を使う。ファイル配置を知らない。

### 並列は既定でオフ

対象ページは自分で解像度を落とす。`assets/app.js:155-158` が最初の90フレームの平均間隔を
測り、30ms を超えたら `pixelStep = 4`、20ms を超えたら `pixelStep = 3` にして
`degraded = true` を立てる。これは一度きりで、戻らない。

```
if (frameCount === 90) {
  var avg = frameAcc / frameCount;
  if (avg > 30) { pixelStep = 4; resize(); }
  else if (avg > 20) { pixelStep = 3; resize(); }
  degraded = true;
}
```

つまり同時に何個の context が走っていたかで、撮れる絵の解像度が変わる。決定論のために
入れた並列が決定論を壊す。よって既定は逐次にし、`--parallel N` を明示したときだけ並列に
する。使った並列数は manifest に記録し、`--replay` は記録された値で走る。

### 位置決めはライブラリを検出しない

初稿は `window.lenis` を検出して `lenis.scrollTo` を呼ぶと書いていた。これは構造的に
動かない。`report/assets/lenis.min.js` はこの名前をバージョン情報として使う。

```
window.lenisVersion=e
window.lenis||(window.lenis={}
window.lenis.version=e
window.lenis.horizontal=!0
```

そしてページ側のインスタンスは `assets/app.js:240` のクロージャ変数で、`window` には
一度も代入されない (`grep -n "window.lenis" assets/app.js` は何も返さない)。よって
`if (window.lenis)` は常に真で `window.lenis.scrollTo` は常に undefined になり、
書いてあった fallback には到達しない。

代わりに観測で駆動する。

1. 目標 Y を計算する。割合なら `documentElement.scrollHeight` から、セレクタなら
   `getBoundingClientRect().top + scrollY` に `offset * height` を足して。
2. `window.scrollTo({ top: y, behavior: 'instant' })` を呼ぶ。
3. `requestAnimationFrame` ごとに `window.scrollY` を読む。滑らかスクロールが引き戻すなら、
   引き戻された値がそのまま見える。
4. 目標から2px 以上ずれたまま安定したら、再適用する。最大3回。
5. 3回でも収束しなければ warning を立て、実測 `scrollY` を記録して撮影は続ける。

Lenis でも ScrollTrigger の `normalizeScroll` でも Locomotive でも素のスクロールでも同じ
コードで動く。検出ではなく観測だからである。

### 静止は観測する。固定 ms にしない

初稿は `settle: 400` を既定にしていた。このページでは足りない。毎フレーム目標へ寄っていく
量が5つあり、係数は `assets/app.js` にこう書かれている。加えて止まらない量が1つある。

| 変数 | 行 | 収束のしかた |
|---|---|---|
| `chapter` | :136 | 係数 0.065 の指数収束 |
| `ptr.x` / `ptr.y` | :137-138 | 係数 0.055 の指数収束 |
| `exposure` | :145 | 係数 0.055 の指数収束 |
| `uIntro` | :144 | GSAP タイムライン。有限時間で終わる |
| `uTime` | :143 | 単調増加。収束しない |

係数 0.055 の指数収束が目標の1%以内に入るには約83フレーム、60fps で約1.4秒かかる。
400ms では確実に途中を撮る。

固定値を大きくするのではなく、静止を観測する。mask を当てたスクリーンショットを繰り返し
撮り、連続する2枚が比較閾値の内側に入る状態が `quiet_frames` 回続いたら静止とみなす。
これは Playwright の `toHaveScreenshot` が「2枚続けて同じ結果になるまで待つ」として
文書化している仕組みと同じで、そこに mask を足しただけである。

`uTime` は止まらないので、canvas を mask に入れないと永遠に静止しない。canvas を mask に
入れれば5つの積分器のうち残り4つの影響 (レイアウト・不透明度・変形として合成結果に出る分)
はまとめて面倒を見られる。

上限 `timeout` に達したら warning を立て `not-settled` として記録し、撮影は続ける。
黙って撮らない。

### ページ側の協力は任意の高速路

`report/lab.html` は `?ch=` `?t=` `?px=` で6入力のうち5つを固定できる。これは既に動いて
いる方式なので、`query` フィールドでそのまま表現できる。ページが協力するときはこちらが速く、
確実である。協力しないページでも観測だけで動く。

初稿は headless Chrome を「ページ側に撮影用の入口を実装させる」という理由で退けながら、
`window.__captureFreeze(t)` という入口を要求していた。この矛盾は解消する。撮影用の入口は
必須ではなく、あれば使う。

## C 比較

`compare.py`。sha256 の完全一致はしない。chromium が上がるだけで全状態が赤くなり、
1回赤くなった検査は次から読まれなくなる。

- ベースラインは `baseline/<os>-<chromium major>/<state>.png` に置く。プラットフォームが
  違えば別のベースラインになる。
- 判定は画素ごとの YIQ 距離が `threshold` を超えた画素を数え、その比率が `max_diff_ratio`
  を超えたら不一致とする。既定は 0.2 と 0.002 で、これは Playwright の既定に合わせている。
  状態ごとに上書きできる。
- `mask` のセレクタが覆う矩形は、比較の前に両方の画像を同じ色で塗り潰す。
- 不一致の状態は `diff/<state>.png` を書く。どこが変わったかが目で分かる形にする。
- ベースラインが無い状態は書き込んで `new` と報告する。合格にはしない。初回走行が全部緑に
  なると、緑が何も意味しなくなる。

sha256 は manifest に残すが、判定には使わない。来歴のためだけに持つ。

## D 消費

PNG が人の目で終わると、この unit は反復コストの安い側 (撮る) だけを解いて、高い側 (測る)
を残す。決定 0003 が掃引を「13枚のスクリーンショットと1本のスクリプト」と値付けしていて、
capture が置き換えるのは前半だけになる。よって消費側を1本だけ同梱する。

### probes/text_boxes.js

ページ内で走り、可視テキストの矩形を返す。返す形は各要素について
`{ rect: [x, y, w, h], color, font_size, weight, path }`。`path` は要素までの CSS パスで、
どの矩形がどこかを人が辿れるようにする。不可視 (`visibility: hidden`、幅か高さが 0、
`opacity: 0` の祖先を持つ) は落とす。

### contrast_pixels.py

`manifest.json` を受け取り、各状態の PNG と `text-boxes` の結果を突き合わせ、矩形ごとに
背景の実画素からコントラスト比を計算して WCAG AA と突き合わせる。dpr 倍の座標変換をここで
吸収する。不合格があれば非ゼロ終了し、状態名・要素パス・実測比・要求値を列挙する。

これで決定 0003 の掃引が、手で書くスクリプトではなく `states.json` に宣言する作業になる。

一般化 (この教訓を `design/` の規則台帳や禁止台帳に入れること) はこの spec の仕事ではない。
吸収の spec に送る。ここに入れるのは消費者がゼロだと「既存のどのゲートも PNG を食えない」
という指摘がそのまま生きるからで、それ以上の意図は持たない。

## E 記録と replay

```
runs/<run_id>/
  manifest.json
  contact-sheet.png
  <state>.png ...
  diff/<state>.png ...
```

```
manifest.json
  run_id        20260802T134512Z-a3f1
  inputs        page と読み込んだ資産の sha256、states.json の sha256
  environment   playwright · chromium · OS · GL の RENDERER 文字列 · 使った並列数
  captured[]    name · file · sha256 · 実測 scrollY · 静止までの ms · quiet に達したか ·
                probe 結果 · その状態の間の console error · warning
  compared[]    name · verdict (pass / fail / new) · 差分画素率 · diff 画像
  sheet         contact-sheet.png
```

GL の RENDERER を記録するのは、headless の WebGL がソフトウェアラスタライザに落ちたときに
絵が実機と違うからである。違いを消すことはできないが、違っていることが記録から読める。

```
python3 design/capture/cli.py --states states.json
python3 design/capture/cli.py --states states.json --compare
python3 design/capture/cli.py --replay runs/<id>/manifest.json
```

`--replay` は記録された states と並列数で撮り直し、記録された PNG と比較する。
`--compare` はベースライン (`baseline/<platform>/`) と比較する。この2つは別の質問である
── 前者は「同じ走行が再現するか」、後者は「意図しない変化が入ったか」。

`sheet.py` は Pillow で PNG をタイルにし、状態名を焼き込む。16枚を超えたら複数枚に割る。
Web を知らない層にする。

## 失敗の扱い

- 失敗した状態は走行を止めない。エラーとともに記録され、コンタクトシートには理由を書いた
  赤いタイルとして出る。死んだ状態は穴であり、不在に丸めない。
- どれか1つでもエラーがあればプロセスは非ゼロ終了する。`extract_palette.py` と同じ。
- ブラウザの起動失敗は `exit 2` で、何が足りないかを名指す。
- `states.json` の検証失敗も `exit 2` で、ブラウザを起動する前に落ちる。
- warning (収束せず・静止せず) はエラーではない。撮影は続き、記録に残り、コンタクトシートの
  タイルに印が付く。

## 依存と置き場所

`~/harness/agent-harness/design/capture/` に新設する。既存ファイルは1つも変更しない。

Playwright は `design/capture/.venv` に閉じる。`design/` の他のスクリプトは
`extract_palette.py` と `perception_gate.py` (どちらも Pillow) を除いて第三者依存を持たず、
その性質を壊さない。

`x-webdesign-lab` に先に作って後で昇格させる案は採らない。純粋な追加で既存を壊す経路が
無いので、後の移設は risk を避けずに二度手間だけを作る。

`runs/` と `baseline/` は git に載せない。`states.json` は載せる。

## 試験

`design/tests/test_capture.py` に置き、`python3 -m unittest discover -s tests` に載せる。
fixture は `design/tests/fixtures/capture/` に自前の HTML を置く。外部ページに依存しない。

| fixture | 何を持つ | 何を確かめる |
|---|---|---|
| `static.html` | 動かない文書 | 同じ入力が同じ状態名と同じ判定を返す |
| `lagged.html` | 800ms かけて色が収束する要素 | 固定 400ms では撮れず、静止観測なら撮れる |
| `ticking.html` | 止まらないアニメーション1つ | mask すれば静止し、mask しなければ timeout warning |
| `scrolled.html` | 滑らかスクロールを模した引き戻し | 実測 scrollY が目標に収束する |
| `missing.html` | 存在しないセレクタを指す状態 | 赤タイルと非ゼロ終了。crash しない |

`compare.py` と `sheet.py` と `contrast_pixels.py` は、ブラウザ無しで画像を直接与えて試験
する。`states.py` の検証は Playwright を起動せずに試験する。この3層が browser を要求しない
ことは、試験がそう書けることで示される。

## 範囲外

- 後のプロジェクトへの品質の持ち越し。これは吸収の spec の仕事で、機構が違う。
- 案の生成、案の間の選択、ブリーフからの制約の導出。owner が明示的に外した。
- 昨日の教訓 (箱距離の推定、線積分のグロー、実画素コントラスト、暗い register の扱い) を
  `design/` の検査と禁止台帳に一般化すること。同じく吸収の spec。
- `report/assets/shader.js:119` の accent (`#e35c3a`) と `assets/style.css:23` の
  `--accent` (`#ea6d4c`) の不一致。直すと掃引が無効になるので owner の判断待ち。

## 受け入れ条件

1. `states.json` の検証失敗 (未知の probe 名・重複した名前・範囲外の割合・実在しない page)
   が、ブラウザを起動せずに `exit 2` になる。起動していないことを試験で示す。
2. `lagged.html` を既定の設定で撮ると収束後の色になる。同じ fixture を、静止観測を使わず
   400ms 待って撮る比較用の関数 (試験の中にだけ置く) では途中の色になる。両者が違うことを
   画素で示す。固定待ちは製品の設定としては持たない。
3. `ticking.html` を canvas を mask して撮ると静止し、mask せずに撮ると timeout warning が
   立ち、それでも PNG が書かれ、プロセスは走り切る。
4. `scrolled.html` で実測 `scrollY` が目標の2px 以内に収束し、その値が manifest に入る。
   収束しない fixture で warning が立ち、実測値が記録される。
5. `--parallel` を指定しない走行の manifest が `parallel: 1` を記録し、`--replay` が
   その値で走る。
6. ベースラインが無い状態が `new` と報告され、走行が合格にならない。
7. 同じ PNG 同士の比較が pass、1画素だけ大きく変えた PNG が既定閾値では pass、
   `max_diff_ratio` を 0 にすると fail になる。閾値が効いていることを示す。
8. mask を指定した比較で、mask 内の大きな差が pass、mask 外の同じ大きさの差が fail になる。
9. 不一致のとき `diff/<state>.png` が書かれ、差のある領域が塗られている。
10. `probes/text_boxes.js` が `static.html` で可視テキストの矩形を返し、
    `visibility: hidden` の要素を返さない。
11. `contrast_pixels.py` が既知の低コントラスト fixture で非ゼロ終了し、状態名・要素パス・
    実測比・要求値を出す。既知の合格 fixture では緑になる。
12. `missing.html` の状態が赤タイルになり、他の状態は撮影され、プロセスが非ゼロ終了する。
13. コンタクトシートのタイル数が状態数と一致し、17状態で2枚に割れる。
14. manifest に GL の RENDERER 文字列、chromium バージョン、OS、並列数が入る。
15. `design/` にあった既存ファイルの変更が0本である。`git diff --stat` に出るのは追加だけで、
    追加先は `design/capture/` と `design/tests/` に限られる。
16. `python3 -m unittest discover -s tests` が緑。`compare.py` `sheet.py`
    `contrast_pixels.py` `states.py` の試験がブラウザを起動しない。
17. 実物 (`x-webdesign-lab/report/index.html`) に対して13状態の `states.json` を書き、
    走らせて13枚とコンタクトシートと manifest が出る。決定 0003 の掃引と同じ位置で
    `contrast_pixels.py` が判定を返す。

## 未知

- 静止の観測が指数収束を前提にしている。無限に動き続ける要素は mask する以外に手が無く、
  mask した領域の変化は検出されない。canvas がその第一の対象であり、シェーダの回帰は
  この unit では検出できない。
- headless の WebGL が実機と同じ絵を出すかは測っていない。RENDERER を記録して違いが読める
  ようにするだけで、違いを消す手段は持たない。ソフトウェアラスタライザに落ちたときに
  ベースラインが実機と乖離する。
- 既定の閾値 0.2 と 0.002 は Playwright の既定を借りたもので、この tree の面で測って
  決めた値ではない。走行が貯まってから見直す。閾値を調整する者が test set を持たないよう、
  調整は実走行の記録に対して行い、fixture では行わない。
- 反復コストが実際に下がるかは、この spec では測れない。測るには同じ種類の作業を capture
  有りと無しで通す必要があり、比較対象になる走行がまだ1本しかない。受け入れ条件は機構が
  動くことまでしか主張しない。
- `contrast_pixels.py` を `design/capture/` に置くか `design/` 直下に置くかは、消費者が
  2本目になったときに判断する。今は capture の probe 出力形式に依存しているので中に置く。
- コンタクトシートを人が見ることが、多状態の PNG を個別に見るより速いかは測っていない。
  16枚で割る根拠も、1画面に収まる枚数という以上のものは無い。

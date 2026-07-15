# pdf-to-md agent memory

慣行メモ（この skill で転写した文書群の癖）。走行前に読み、走行後に書き足す。

## Marx 講義スライド（Week_NN_HE_spring/autumn 系。HE=History of Economic thought 系の英語講義）

- 形式: PowerPoint 由来の born-digital 英語スライド。1スライド=1タイトル見出し（`##`）。1枚目のみポートレート付き cover で `#` doc title に。写真スライド（肖像・海辺の石積み・靴・ドミノ等）は装飾で文字ラベルなし＝テキスト層はタイトル＋本文引用のみ。図版は捏造せず簡潔なプレースホルダ（例 `[Portrait photograph of Karl Marx]`）1行に留める。
- 引用が主内容。Singer, Marx: A Very Short Introduction (Oxford, 2001) からの引用が多く、末尾に (Singer, 頁) 形式のページ参照。スマートクォート（" " ' '）と `[...]` 省略記号を verbatim 温存。ダッシュは原文 en-dash `–` をそのまま。
- 蛍光ハイライト（黄）は強調表現。markdown では通常本文として転写（マーカー化しない）で coverage 影響なし。
- タイトルなしの本文だけスライドがある（Week_11 では p17・p19）。先頭行を見出しに昇格させない＝本文段落のまま置く（見出し捏造・重複を避ける）。
- フロー図スライド（Feudalism / Feudalism to Capitalism の ①②③④ 箱＋矢印）は fenced code block に。①→② が横、②→③ が下向き折り返し、③→④ が横のレイアウト。丸数字 ①②③④ と箱内ラベルを verbatim。
- Week_11: 20p / 4 batch、hybrid、coverage 1.0 で通過。非 born-digital フラグは p1(cover 肖像) と p7(タイトルのみ空スライド) に付いたが gate 影響なし。

## 園田薫『産業関係論』講義スライド（産業関係論_第Nn回目）

- 形式: PowerPoint 由来の born-digital スライド。1スライド=1見出し（`##`）。同一スライドタイトルが連続する（例「変化を迫られる日本的経営」が数枚）ので、繰り返しでも各スライドを `##` として残す。assemble の running-header strip はこれを chrome 扱いしないので coverage には影響しない。
- 箇条書きマーカー: 本文テキスト層に ❑ ➢ ✓ ① ② – などが入る。coverage は kana/kanji/latin のみ判定でこれら記号は無視されるため、残しても落としても gate は通る。忠実性のため原文マーカーを温存する方針で転写した（chunk_00-02 と揃えて 03-04 も温存に統一）。
- 図表: 棒/折れ線グラフのスライドはテキスト層に「キャプション＋出典＋軸ラベル/年ラベル」しか入らない（グラフ本体のデータ値は画像のみ）。年ラベル列・軸目盛はテキスト層に入るので fenced code block 内に verbatim で入れると coverage を取りこぼさない。世界地図フロー図（外国人受け入れの歴史 戦前/戦後）はタイトル以外に文字ラベルなし＝タイトルのみ転写、地図の説明は捏造せず概要のみ。
- ページ番号のズレ: 表示スライド番号が PDF ページ index と +1 ずれる箇所がある（第13回では PDF p20 以降、表示が 21… とスキップ）。manifest は img/text をファイル名 index で対にしているので、表示番号は footer chrome として無視し index 対応を信頼してよい。
- 第13回目: 29p / 5 batch、coverage 1.0 で通過。非born-digital フラグは世界地図図版ページ（戦前/戦後）に付く。

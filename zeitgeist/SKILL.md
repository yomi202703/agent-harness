---
name: zeitgeist
description: 問いをまだ持たない「探索」のためのフィード生成 — fetch.py で多火元から数百件の firehose を集めて velocity で選抜した feed.html を焼き、指定があれば「目」（解釈の角度。トピック絞りではない）で同じプールを読み直す。拾った hit を登録した主要 repo の実装に当てる consult（適用相談）も持つ。トリガー: 「zeitgeist」「今の勢い」「最近何が起きてる」「いろんな目で見せて」「これを<repo>に当てて」「適用相談」。特定の問いに答える検索ではない（それは素の WebSearch/WebFetch）。嗜好の保存・学習・既読管理は一切しない。
---

## 分業 — 網羅はスクリプト、判断は LLM

網羅（数百件）は fetch.py が決定論的にやる。あなたを fetch パイプラインにしない — WebFetch 要約経由は量が context コストに比例し取りこぼす。非日本語題名の日本語グロス（title_ja）も網羅なので fetch.py が build 中に gtx で一括翻訳する（kana を持たない＝非日本語）。あなたの仕事は whats_new 注釈・レンズ読み・WebSearch 広さ撃ち・上位の title_ja 誤訳補正だけ（300件を訳し直さない）。server は立てない — 静的な feed.html を `open` で開くだけ。

反 SNS 線: クリック・既読・pick を一切記録しない。既読 dedup も入れない（古いホットは velocity で自然に沈む）。pickup は人間の目だけがやる。SNS の毒は量ではなく「あなた向け最適化」— 量を増やすのは可、挙動 state を持つのは不可。

## 実行手順

1. `python3 ~/.claude/skills/zeitgeist/fetch.py` — feed.json＋feed.html を上書きし、digest（源別件数・velocity top 40・fresh 上位）を stdout に出す。
2. digest の top 40 から上位 ~30 件に whats_new（一言で何が新しい）を書く。タイトルと自分の知識で足りるものはそのまま、不明瞭なものだけ WebFetch。明白なスパム（中転站プロモ・bot 臭 repo 等）は whats_new に ⚠ を付ける。非日本語題名の title_ja は fetch.py が既に打っている（digest に 〔…〕 で出る）— 上位で MT が明らかに誤訳・意味不明な項目だけ notes.json の annotations に title_ja を入れて上書きする。
3. レンズ指定があれば feed.json の title プール全体を Read し、各目で読み直して lens ブロックを作る（後述）。
4. scratchpad に notes.json を書き `python3 ~/.claude/skills/zeitgeist/fetch.py merge <path>` で合流する（feed.html も焼き直る）。
5. `open ~/.claude/skills/zeitgeist/feed.html` でブラウザに出す。
6. ターミナルには digest だけ返す: top 10 前後（題・一言・velocity 根拠）＋件数＋取得失敗＋feed.html を開いた旨。300件をターミナル表にしない — 本体はブラウザ。勢い記号（🔥/📈 等）は付けない — velocity 降順の並びと根拠の数字が既に序列を語る。

notes.json の形（title_ja は上位の誤訳補正のときだけ・任意）:
```json
{"annotations": [{"url": "...", "whats_new": "...", "title_ja": "..."}],
 "lenses": [{"name": "逆張りの目", "items": [{"title": "...", "url": "...", "source": "...", "reason": "..."}]}],
 "lenses_applied": ["逆張りの目"]}
```

## 源

- 鮮度バックボーン = fetch.py。エンドポイント・閾値・件数ノブはすべて fetch.py の SOURCES と定数にある。源の追加は fetcher 関数を1つ足す — 条件は score＋per-item timestamp が無認証の公開口で取れること。timestamp を出さない trending 口（Mastodon trends 等）は入れない＝単眼ランキングの混入。score を持たない口は fresh 軸にしかならないので原則見送り（例外はオーナー指名で個別採用、詳細は _dev/decisions）。地域を足す第一手は当地の Lemmy インスタンス — 同一 API で score+timestamp が揃う。
- CN 火元の対象リスト・作法は cn-search の reference/sources.md が所有（V2EX はそのうち per-item タイムスタンプ露出の1つ）。
- 広さ = WebSearch。固定 API の外、ロングテールのブログ・非定番ドメインへ目を増やす方向で、鮮度の土台にはしない。レンズの角度をクエリにして出し惜しみせず複数本撃つ — 広さは量で稼ぐ。拾ったものは lens ブロックの items に入れる。
- 広さ補助 = Antigravity（Gemini）。CN・動画系を撃つ機構（撃ち方・受け方・承認 grant・cache パス）は cn-search が所有。広さの一手としてそれを呼ぶ。

## consult（適用相談）— hit を登録 repo の実装に当てる

feed は「問いを持たない探索」だが、拾った hit を「自分の主要 repo に効くか」まで接地するのが consult。feed とは別レイヤ・後段の判断で、feed 本体には一切影響しない。登録 repo で feed を並べ替え・強調しない ── それは personalization ＝反 SNS 線に抵触する。consult は人が目で拾った hit にだけ後段でかける（pickup は人間の目、線は SKILL 冒頭のまま）。

対象 repo は登録制（config・fetch/velocity には無関係の宛先台帳）:
- `fetch.py repos add <name> <path> [note]` / `fetch.py repos list` / `fetch.py repos rm <name>`
- repos.json は gitignore（個人パス・per-machine の使い捨て config、嗜好モデルではない）。未登録なら consult 前に登録を促す。

トリガ: feed の hit 指定＋「これを <repo> に当てて」「consult」「適用相談」。

手順（判断＝LLM。fetch パイプラインにしない・「do it yourself」で一次情報を読む）:
1. `fetch.py item <番号 or url/題名>` で対象 hit を解決（正確な url/題名/why_now を掴む）。番号は digest の velocity プール順（1-index）。
2. hit の中身を一次情報まで読む ── WebFetch で README/論文/記事本体。タイトルだけで当てない。
3. 登録 repo を該当箇所まで読む ── grep で効きそうな場所を当て、ファイルを開いて実装を確認。CLAUDE.md/decisions があれば設計線も読む（repo の不変条件に反する提案をしない）。
4. 接地した判定をターミナルに返す:
   - 効く箇所（repo のどこ・file:line）
   - 変更の当たり（何がどう変わるか）
   - 入れる価値: yes / no / 条件付き ── 根拠込み
   - 見送るなら理由（既存実装で足りる・trade-off が合わない 等）

適用先が無ければ「この repo には適用先なし」と正直に返す ── 関連を捏造しない（feed の ⚠ スパム印と同じ、hype マシンにしない線）。複数 hit を1回で当ててよい。出力は HTML を焼かずターミナルに返す（consult は view を凍結しない ── feed 同様の使い捨て判断）。

## velocity

velocity = score / 経過h。絶対人気より velocity 優先 — 絶対 score トップは既に主流＝枠の中、velocity はまだ飽和前＝枠の外に残りやすい。正規化・減衰・fresh 振り分けの計算はすべて fetch.py が持ち、digest の why_now にそのまま出る（あなたは再計算しない）。score か timestamp を持たない源は順位付けせず fresh（新着・勢い未確定）へ。stateless — 履歴を持たず、古いホットは経過で自然に沈む。

## 目（レンズ）= 解釈の角度、トピックではない

1. 火元（fetch.py＋WebSearch）で広い勢いプールを1つ作る（生の勢い、レンズなし）。
2. 同じプールを複数の目で読み直す。各目は `reference/lenses.md` の解釈の角度。同じ項目が目によって違って見える。
3. 目ごとにブロックを分け、各目は拾った数件＋「なぜ差すか」一言。件数は揃わなくてよい。
4. 各目は自分の角度で WebSearch を積極的に撃ち、火元が拾えなかったものを補ってよい。目は多いほどよい。

レンズは揮発する: 起動引数でその場選択、保存も学習もしない。
- 引数なし … 目なし＝純 velocity feed をそのまま出す（注釈だけ付ける）。
- `zeitgeist 逆張りの目 二次効果の目` … 指定した目で読み直す。
- `zeitgeist 自分から最遠の目` … わざと外す。
- 「いろんな目で」 … `reference/lenses.md` から対照的な 3〜4 個。

## ターミナル digest の形

```
## 今の勢い <YYYY-MM-DD HH:MM>  目: <かけた目／なし>
raw 300件 + fresh 100件 → feed.html（開いた旨を一言）
（top 10 前後を1行ずつ: 題・一言・velocity根拠）
取得失敗: <あれば一行ずつ／なし>
```

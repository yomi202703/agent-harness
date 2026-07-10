# CLAUDE.md — zeitgeist(探索フィード skill)保守スコープ

ここは zeitgeist の開発/保守ホーム。運用仕様(実行手順・レンズ・velocity・源列挙)は SKILL.md が一次記述 ── ここには保守時に次の session が間違える「器の不変条件」だけ置く。四役ガバナンスは global CLAUDE.md の定義に従い、ここでは enact のみ。

## 器の不変条件(破ると skill の芯が死ぬ)
- 反 SNS 線: state/嗜好/クリック/既読/pick を一切持たない。stateless・毎走上書き。履歴も既読 dedup も personalization も足さない ── 「量を増やすのは可、挙動 state を持つのは不可」(SKILL 冒頭)。古いホットは velocity で自然に沈む。
- server を立てない: 静的 feed.html を `open` で開くだけ(2026-07-05 オーナー判断で廃止・完全削除)。ブラウザ側 JS が generated_at から古さを自己申告する ── サーバ前提の描画時計算を戻さない。
- 網羅=script / 判断=LLM: 数百件の fetch・velocity 計算・title_ja 日本語グロスは fetch.py が決定論的に持つ。LLM の仕事は whats_new 注釈・レンズ読み・WebSearch 広さ撃ち・上位の title_ja 誤訳補正だけ ── fetch パイプラインにしない(WebFetch 要約経由は context コストに比例し取りこぼす)。源の追加は fetcher を1関数足すだけ(条件 = score＋per-item timestamp が無認証の公開口で取れること)。
- 生成物は commit しない: feed.json / feed.html / .cache/ / __pycache__ は .gitignore 済み ── 走るたび上書きの使い捨て描画スナップショット。ivy の `.ivy/*.html` view(凍結して commit する人の面)とは別扱いで、zeitgeist は view を凍結しない。

## 外部口・依存
- 固定 API 源 = fetch.py の SOURCES(HN/GH/はてな/Zenn/Qiita/Lemmy 地域3/HF/dev.to/Ynet/Latent.Space/V2EX/arxiv/lobsters)。
- title_ja(非日本語題名の日本語グロス)= 無認証の gtx 公開口(translate.googleapis.com)。落ちても title_ja 無し=原題表示へ縮退し feed は焼ける。`--no-translate` で全停止。
- CN 火元の作法は cn-search、広さ補助の Antigravity 機構も cn-search が所有 ── zeitgeist からは実行時に呼ぶだけ。

## 四役の置き場
- decisions = _dev/decisions.md(追記のみ・ADR 台帳)/ レンズ作法 = reference/lenses.md / reddit 源メモ = _dev/reddit_subs.md。
- STATUS.md / TODO.md は持たない ── 小さく安定し pending queue の無い skill に空役を置かない。必要になった時に足す(その判断自体を decisions に残す)。

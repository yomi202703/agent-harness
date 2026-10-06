# B01 — プラグインが丸ごとロードされない

- 症状: どの workspace を開いても recall 固定、ツールバーの＋消失、⌘-D 無反応、glow 無し。すべて「プラグイン未ロード」一点の帰結。
- 原因(要約): Tabby の discovery が `author.name || author` を実行し、package.json に author が無いと `undefined.name` で例外→候補から除外。加えてローカル名が公開 npm と衝突。詳細は decisions。
- ガード: package.json に `name`(公開 npm と衝突しない一意名 `tabby-ivymee-claude-status`) / `author` / `keywords:["tabby-plugin"]` / `main` を必ず置く。
- 所在: package.json(本体・兄弟プラグイン全部)。live は `plugins/package.json` の file: 一意キー。
- 再発チェック: 自作プラグインを足す/名前変更するとき、4キーが揃っているか。名前が公開 npm と衝突しないか。`grep -L author */package.json` 相当で欠落検出。
- decisions: 2026-06-28「プラグインが丸ごとロードされない不整合の原因特定と修正」。

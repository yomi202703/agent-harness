---
name: recall
description: recall コーパスを引く。grep hit を素材別の意味境界へ展開して読む索引ゼロ・状態ゼロの read-primitive。
---

# recall

`~/Projects/recall` の read-primitive を CLI で叩く。クエリ語はユーザーでなく自分が自然文から選ぶ。

```
uv run --directory ~/Projects/recall \
  python -m recall_spike.search --query "空白区切りの語" --corpus corpus/manuals
```

- `--corpus`: `corpus/manuals` / `corpus/genten` / `corpus/transcript`(案件混在なら `corpus/<案件>/<種別>`)。資料は常に recall 配下に置き相対で渡す=recall root 基準で解決(絶対パス不要)。
- `--precise`: literal マッチで絞る(送り仮名変種を切る)
- `--coverage 広語`: 広語が当てたが query が落とした region を DROPPED 提示=取りこぼし点検
- `--before`/`--after`(既定 1/2): ターン窓幅、`--max-chars`(既定 1200): 表示上限

作法: 段1=広く当てる → FLOODING なら本文の弁別語を拾って `--precise` で絞る → 最終クエリ前に `--coverage` で被覆漏れを点検。
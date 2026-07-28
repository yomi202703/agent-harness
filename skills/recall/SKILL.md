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

- `--corpus`: `corpus/manuals`(原典) / `corpus/genten`(原典突合) / `corpus/transcript` / `corpus/ledger`(統治台帳) (案件混在なら `corpus/<案件>/<種別>`)。資料は常に recall 配下に置き相対で渡す=recall root 基準で解決(絶対パス不要)。
- `--precise`: literal マッチで絞る(送り仮名変種を切る)
- `--coverage 広語`: 広語が当てたが query が落とした region を DROPPED 提示=取りこぼし点検
- `--before`/`--after`(既定 1/2): ターン窓幅、`--max-chars`(既定 1200): 表示上限

作法: 段1=広く当てる → FLOODING なら本文の弁別語を拾って `--precise` で絞る → 最終クエリ前に `--coverage` で被覆漏れを点検。

## どの corpus を引くか

問いの種類で決まる。取り違えると「規則がそう定めている」と「我々がそう決めた」を混同する。

- 規則が何と定めているか → `corpus/manuals`。ここだけが原典。
- なぜその設計にしたか・いつ何を変えたか → `corpus/ledger`。decisions / STATUS / TODO / archive。
- 両方要るとき → manuals で規則を確かめてから ledger で経緯を引く。逆順にすると台帳の言い換えを原典と思い込む。

内部で採番した識別子(ルール台帳の S-/K-/C-/M- 等)は原典の符号ではなく自前の抽出物。根拠として引くときは原典の条文に当て直す。台帳側の要約が原典から少しずれていることがあり、実例がある(ある台帳エントリが archive の「主体性の誤りの58%が phase 誤分類」を「solicit 誤りの58%」と言い換えていた)。

## 台帳を corpus に載せる仕組み

`corpus/ledger/` は実体でなく symlink 群。`bash ~/Projects/recall/scripts/link_ledgers.sh` で再生成する。台帳が増えた・リポジトリを足したときだけ叩けばよい(引数にリポジトリのルートを渡せる)。

- symlink にしてあるのはコピーが必ず陳腐化するため。実際、旧 `corpus/repo_md/` のコピーは本体より2〜3週遅れ、aegis の台帳は6割が欠けていた。symlink なら書いた瞬間に検索対象へ入る。
- ファイル単位で張るのは Python 3.13+ の `Path.rglob` が symlink ディレクトリを辿らないため。ディレクトリを1本張ると中身が丸ごと検索から落ちる。
- 探し方は役割ベース(`成果物/` 配下の decisions / STATUS / TODO / archive)。パスを決め打ちしないので、リポジトリごとに置き場所が違っても拾える。
- ファイル名は `<repo>__<module>__<親>__<ファイル>` に展開してあり、ヒットの出所が名前だけで分かる。
- `corpus/ledger/` は gitignore 済み(機械ローカル)。共有するのはスクリプトの側。
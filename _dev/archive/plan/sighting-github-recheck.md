# sighting.jsonl GitHub 由来 span の再検証

対象台帳: `_dev/archive/skill-retirement-2026-07/search-methods/ledger/sighting.jsonl` (146 件)。
凍結アーカイブにつき読み取りのみ。台帳側は一切変更していない。

## Job 1: source_kind x span_check の再集計

台帳ファイルから独立に数え直した結果、提示された 7 セルは全て一致した。総件数も 146 で一致。

| source_kind | span_check | 提示値 | 再集計 | 判定 |
|---|---|---|---|---|
| arxiv-abstract | mismatch | 4 | 4 | 一致 |
| arxiv-abstract | verified | 57 | 57 | 一致 |
| issue | mismatch | 23 | 23 | 一致 |
| issue | verified | 8 | 8 | 一致 |
| pull_request | mismatch | 7 | 7 | 一致 |
| pull_request | verified | 3 | 3 | 一致 |
| x | unfetchable | 44 | 44 | 一致 |

上記以外の組み合わせは 0 件。issue + pull_request = 41 件で、Job 2 の対象と一致する。

## Job 2: 取得方法

`gh api` のみ使用 (HTML スクレイピングと WebFetch は不使用)。
各レコードについて `repos/{owner}/{repo}/issues/{n}` の body を取得し、
加えて `repos/{owner}/{repo}/issues/{n}/comments` を `--paginate` で全件取得。
PR は `repos/{owner}/{repo}/pulls/{n}/comments` (レビューコメント) も併せて取得した。
41 件すべて HTTP 200。404 や削除リポジトリは 1 件も無し。

正規化は指示どおり空白と引用符/ダッシュ類のみ。
バッククォート除去や記号の読み替えといった追加の緩和は適用していない。

## バケット別件数 (41 件)

| バケット | 件数 |
|---|---|
| verified | 39 |
| verified-normalized | 1 |
| paraphrase | 1 |
| absent | 0 |
| gone | 0 |

verified-normalized が必要だったのは 1 件のみ (s-000138)。
差分は数値直前の 1 文字が no-break space (U+00A0) か通常の空白かだけで、
それ以外は完全に同一だった。

verified 39 件はすべて issue/PR の本文中に逐語で存在した。
コメント側でしか一致しなかったレコードは 0 件。

## claim の裏付け (span の一致とは独立に判定)

| 判定 | 件数 |
|---|---|
| supported | 40 |
| unsupported | 1 |
| cannot-tell | 0 |

## paraphrase / absent のレコード

| id | url | バケット | claim 判定 |
|---|---|---|---|
| s-000118 | https://github.com/HagaSpa/bons8i/issues/149 | paraphrase | unsupported |

このレコードが今回もっとも重要な発見である。
span は出典に逐語では存在せず、出典が「かつて自分が書いた理由」として要約引用している内容を
書き起こしたものになっている。実質は出典中に存在するので absent ではなく paraphrase とした。
さらに出典本文は、その理由づけ自体を明示的に否定している。
claim が根拠として挙げている前提について、出典は現状では成り立たないと述べ、
実測表と別コマンドの結果を添えて、当該の理由は移行の動機にならないと結論している。
出典が実際に挙げている移行理由は別の 2 点であり、claim が述べている理由ではない。
したがって span が paraphrase であるだけでなく、claim 自体が出典に否定されている。

なお台帳ではこのレコードの `span_check` は `verified` になっている。

## 台帳の span_check と再検証結果の対照

| 台帳の span_check | 件数 | 再検証で verified | verified-normalized | paraphrase |
|---|---|---|---|---|
| mismatch | 30 | 30 | 0 | 0 |
| verified | 11 | 9 | 1 | 1 |

台帳が `mismatch` と記録した 30 件は、30 件すべてが出典本文に逐語で存在した。
一方で逐語一致しなかった唯一の 1 件は、台帳では `verified` と記録されていた。
GitHub 由来の部分集合に関する限り、`span_check` フィールドは実態を表していない。
30 件が一つの例外もなく反転していることから、
個々の判定ミスの集積というより、フィールドの付与処理そのものの欠陥を疑うべき挙動である。

## 判定できなかったこと

- arxiv-abstract 61 件の span は今回の検証範囲外である。GitHub 部分集合で `span_check` が
  信用できないと判明した以上、arxiv 側の 4 mismatch / 57 verified も同じ理由で疑わしいが、
  今回は取得も照合もしていないため成否は不明である。
- x 由来 44 件は台帳の時点で `unfetchable` であり、今回も取得を試みていない。
- s-000111 の claim は Search API のレート枠を具体的な数量で述べており、出典本文もそう述べている
  ので supported とした。ただし出典自身が「現行のクォータを GitHub のドキュメントで検証すること
  (推測しないこと)」を未消化の作業項目として挙げている。出典が主張しているという意味では
  supported だが、その数値が事実として検証済みかどうかは出典からは判定できない。
- s-000124 の claim のうち「最良の一致が返らない」部分は、出典では報告者の主観的な観測として
  ぼかした言い方で書かれている。出典がそう述べている以上 supported としたが、
  客観的な裏付けは出典中に無い。
- 各レコードの `primary` / `rev` フィールドは今回の判定に使っていない。

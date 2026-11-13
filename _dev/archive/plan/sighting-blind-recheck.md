# sighting.jsonl 独立再検証 (blind recheck)

- 対象台帳: `_dev/archive/skill-retirement-2026-07/search-methods/ledger/sighting.jsonl` (146 件、凍結アーカイブ、読み取りのみ)
- 実施日: 2026-08-05
- 方針: `span_check` を信用せず、一次情報を取り直して自力で判定し、その後に突き合わせた
- 取得手段: Job A は `gh api repos/{owner}/{repo}/issues/{n}` および `.../comments`、PR は `pulls/{n}/comments` も併用。Job B は `http://export.arxiv.org/api/query?id_list=<id>` を 3.2 秒間隔で叩き、Atom の `<summary>` を権威テキストとした
- 正規化の範囲: 空白の畳み込みと、引用符・ダッシュ・ノーブレークスペースの文字正規化のみ。それ以外の一致は取らなかった

## Job A: issue / pull_request かつ `span_check == "mismatch"` (30 件)

対象 URL は重複を除くと 25 件。すべて HTTP 200 で取得できた。

| バケット | 件数 |
| --- | --- |
| verbatim | 30 |
| normalized | 0 |
| paraphrase | 0 |
| absent | 0 |
| gone | 0 |

- 正規化を要したものは 0 件。30 件すべて、取得した issue 本文・PR 本文・コメントのいずれかに `span` がバイト単位でそのまま含まれていた
- 台帳の `mismatch` と一致した件数: 0 / 30 (一致率 0%)

つまり Job A では `span_check` は 30 件すべてで誤っている。個別の判定ミスが散発したのではなく、この区画全体が誤っている形になっている。

## Job B: `source_kind == "arxiv-abstract"` (61 件)

参照する arXiv ID は重複を除くと 31 件。すべて HTTP 200 で `<entry>` を取得でき、`gone` は 0 件。

`span_check` の内訳ごとに分けて示す。

| span_check | 件数 | verbatim | normalized | paraphrase | absent | gone | 自力判定と一致 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| verified | 57 | 55 | 0 | 2 | 0 | 0 | 55 / 57 |
| mismatch | 4 | 0 | 0 | 4 | 0 | 0 | 4 / 4 |
| 合計 | 61 | 55 | 0 | 6 | 0 | 0 | 59 / 61 (96.7%) |

- 正規化を要したものは 0 件。55 件は API が返した抄録テキストにそのまま含まれていた
- `mismatch` とされた 4 件は、いずれも「逐語引用ではない」という点で台帳と一致した。ただし後述のとおり差分の中身は言い換えではなく LaTeX 記法である
- `verified` とされた 2 件 (s-000056, s-000104) は逐語一致しなかった。台帳が過大評価している側の食い違い

## paraphrase / absent と判定した各件

`claim` が出典から支持されるかどうかを別に判定した結果を併記する。span 本文と出典本文は載せない。

- s-000056 | https://arxiv.org/abs/2607.17142 | paraphrase | claim: supported
  - 台帳は verified。最新版 (v3) に対しては冒頭一節の語法が異なる。ただし v2 の抄録に対しては完全一致することを別途確認した。収集時点では逐語であり、その後の著者改訂で乖離した可能性が高い
- s-000065 | https://arxiv.org/abs/2607.18039 | paraphrase | claim: supported
  - 差分は `\textbf{}` の有無のみ。語順・語彙は完全に同一。v1 しか存在しない
- s-000088 | https://arxiv.org/abs/2607.00004 | paraphrase | claim: supported
  - 差分は `\textit{}` の有無のみ。v1 しか存在しない
- s-000089 | https://arxiv.org/abs/2607.00004 | paraphrase | claim: supported
  - 差分は `\textbf{}` の有無のみ。v1 しか存在しない
- s-000090 | https://arxiv.org/abs/2607.00508 | paraphrase | claim: supported
  - 差分は `\emph{}` と `\textbf{}` の有無のみ。v1 の抄録にも同じ記法が入っていることを確認済みで、版差ではない
- s-000104 | https://arxiv.org/abs/2607.18606 | paraphrase | claim: supported
  - 差分は数式中の `\Omega` (span 側) と Unicode の Ω (API 側) の一箇所のみ。台帳は verified。v1 しか存在しない
- absent と判定したものは Job A / Job B ともに 0 件

補足: 上記 6 件のうち 5 件 (s-000065, s-000088, s-000089, s-000090, s-000104) は、LaTeX の装飾コマンドや数式記号の表現差だけで語句そのものは一致している。与えられた正規化の裁量に LaTeX 除去は含まれないため verbatim / normalized にはせず paraphrase に落としたが、実質は「言い換え」ではない。真の言い換えは s-000056 の一件のみで、それも版差に由来する。

そしてこの記法差クラスに対する台帳の扱いは一貫していない。同じ「記法だけの差」でありながら 4 件が mismatch、1 件 (s-000104) が verified になっている。

## 判定できなかったこと

- Job A の 30 件が一次情報に逐語で存在するのに `mismatch` と記録された理由。台帳は `span_check` の値しか持たず、何と比較したか、いつ比較したか、どの取得経路を使ったかを残していないため、原因を台帳側から特定できない。単発の判定ミスか、取得の失敗を mismatch に丸めたのか、区画単位の記録事故かを区別できない
- GitHub の issue / PR 本文とコメントは編集可能で、API が返すのは現在の文面である。今回は 30 件すべてが一致したため実害は出ていないが、「収集時点の文面」と「今の文面」を突き合わせる術がないため、編集を経たかどうかは原理的に判定できない
- arXiv API は素の ID に対して最新版のみを返す。s-000056 で実際に版差が効いていたため、これは無視できない要因である。今回は不一致だった 6 件についてのみ版を遡って確認しており、逐語一致した 55 件について収集時点の版でも一致したかは確認していない (現行版で一致している以上バケットは変わらないが、「一致の理由が版差でないこと」は未検証)
- s-000104 について、収集側が `\Omega` という表記をどこから得たのか。今日の API は Unicode の Ω を返す。レンダリング済みページや別経路の可能性はあるが、台帳に取得経路の記録がないため確定できない
- 今回の対象外: `source_kind == "x"` の 44 件 (すべて `span_check == "unfetchable"`)、および issue / pull_request で `span_check == "verified"` の 11 件。したがって「`span_check` が verified としている issue / PR」の正しさは本検証では測っていない

## `span_check` の信頼性についての結論

- arXiv 区画 (61 件) では 59 / 61 が自分の判定と一致しており、実用的な精度がある。食い違った 2 件も、片方は版差、もう片方は記法差で、内容の誤りではない
- issue / PR の mismatch 区画 (30 件) では 0 / 30。この区画に関して `span_check` は信頼できず、値をそのまま使うと 30 件すべてを誤って捨てることになる
- したがって `span_check` は台帳全体で一様に信頼できる / できないのどちらでもなく、区画によって信頼度が断絶している。少なくとも `source_kind` が issue / pull_request かつ `mismatch` の値は再取得なしに使ってはならない

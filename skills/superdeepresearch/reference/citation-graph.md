# citation-graph

fact-edge 層。source の引用/参照/系譜という一次データから機械的にエッジを起こす。手書き wikilink(LLM 判断の interpretive edge)とは別系統で、解釈を待たず vault の topology を立てる。Zettelkasten で言えば、リンクそのものが知識で、その半分は自動で得られる。

## 2つの edge 種と2つの用途
- citation edge(source→source): 論文の references。`scripts/cite_graph.py` が Semantic Scholar batch(1req で最大500・`references.externalIds`)で辿る。OpenAlex は arxiv preprint の referenced_works が空になりがちで citation graph には不適(DOI 解決の補助には可)。
- lineage edge(entity→base): 論文でない source(model hub のモデル・package・dataset)の「これを参考にこうした」相関。model hub の `base_model`、package manager の依存、dataset の derived-from。取得 API は種ごとに違う(script 化は topic 側)。
- 用途1 relationship map: corpus 内部エッジ。内部被引用の高いノード = corpus の基盤(精読優先度)。family/クラスタが手書き分類と一致するか監査でき、引用があるのに wikilink が無い対は gleaning 漏れ。
- 用途2 gap frontier: external in-degree(corpus が引くが未収録の資料)= 欠けている基盤文献。上位が frontier 生成源になる(下記)。

## 5番目の frontier 生成源: citation-frontier
`cite_graph.py --vault <v> analyze` の `missing_refs_frontier`(corpus の複数資料が引くのに未収録)が gap-fuel より地に足のついた候補列。上位を ingest する(P3 一次精読)。ただし substrate(その分野の土台インフラで、topic のレバーそのものではない汎用基盤)は corpus 対象外なので人/main が選別する。relatedness-mining の shared-baseline lineage の機械版でもある(共有 baseline を引用データが直接与える)。

## 既存サーフェスに注入する(別レンダラを作らない)
vault は Obsidian/ivy で開く前提で、それらの graph view が wikilink をネイティブに描く。だから fact-edge は wikilink として vault に注入し、可視化は既存サーフェスに委ねる。HTML の force-directed 等を新造しない(車輪の再発明・二重メンテ)。
- `cite_graph.py --vault <v> inject` が各 source ページの marked block(`<!-- AUTO:CITES:START/END -->`)に、その資料の参照を2群で書く。marked なので再生成/除去が可逆で、手書き `## 関連` と混ざらない。
  - corpus 内(参照先が wiki ページとして在る): `[[sources/<id>]]` wikilink。graph に出る。title は対象ページの frontmatter 由来(S2 非依存で確実)。
  - 未収録・調査候補(参照先が wiki ページに無い): external in-degree 上位 `--max-unresolved`(既定6・0で無効)を plain text で列挙。= owner 想定「被リンク先が無いなら一応調べさせる」。調べて ingest すると次回 inject で自動的に corpus 内(link)へ移る(未収録→調査→リンクの自走)。
- lineage edge も同じく marked block で model/entity ページに注入。上流親(corpus 外の base)はグラフに辺を出すため軽い stub ノード(type: *-upstream)にする。
- 一般則: 人間サーフェスが既にあるなら、そこにデータを流し込む。表示専用の成果物を別に作らない。データ層(fetch した JSON)と注入 script は残し、描画は既存ツール。
- 未収録候補の注意2点: (1) 候補の title は `references.title` を fetch していないと空になり substrate 判別ができない。fetch fields に references.title を足す。(2) 成熟した corpus ほど external in-degree 上位の未収録は substrate(eval セット・基盤インフラ)に偏る。若い vault では候補が topic-relevant で有効だが、成熟 vault では substrate が多いので `--max-unresolved 0` にして global missing_refs frontier(substrate を人が外した ranked queue)を投資対象にするのが実務的。候補は「一応の可視化」で、系統的 ingest は global frontier が担う。

## 同質は1 vault、異質は別レイヤ
論文と model hub のモデルは「学術-成果物の連続体」で、citation と lineage を1つの vault に融合できる(model→論文の橋 = model card の論文 tag)。GitHub 等コードエコシステムの「参考」(fork/依存/README 引用/based-on)は単一構造フィールドが無く異種混在(コード依存 ≠ 学術引用 ≠ 実装移植)で粒度が違うので、別 vault/別レイヤにする。融合するのは endpoint が同種の連続体を成すときだけ。

## 運用
- P0 で `cite_graph.py analyze` を通し、missing_refs_frontier を frontier に足す(gap/relatedness/freshness/donor に並ぶ第5源)。
- ingest で新ノードが増えたら再 analyze すると、前は external だった被引用が internal 化してハブが更新される(「引用を辿る→漏れ発見→充填→再編」の一周)。
- rate limit(S2 は無認証で 429 出やすい)は batch で回数を潰し、腐らせず次サイクルへ持ち越す。API key があれば --mailto に添えて上限を上げる。

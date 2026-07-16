# vault-schema

新規 topic の vault 直下に置く CLAUDE.md(vault schema)のテンプレ。Karpathy LLM-Wiki の3層をこの skill 用に固定する。

## 3層
- raw(不変の一次): 取得した PDF/HTML の精読記録。上書きしない。source が `source:` frontmatter で参照する。
- wiki(生成): vault の markdown 全部。source/concept/method/idea/donor/query と index と log。
- schema: この CLAUDE.md。

## ノード型とディレクトリ
- `sources/<id>.md`: 1資料=1ページ。raw を蒸留し wikilink を張る。
- `concepts/<slug>.md`: 横断合成ハブ(系統・原理・採用線)。
- `methods/<slug>.md`: 名前付き手法の entity。反証エッジ(supersedes/superseded_by)の担い手。status に baseline を含む。
- `ideas/<slug>.md`: 我々発の構想。種資料へ張る。projection と query の executor には読ませない(答案漏洩防止)。
- `donors/<slug>.md`: 他分野の着想源機構。projection の入力。
- `queries/<date-slug>.md`: 綴じ戻した回答。
- `index.md`(gen_index.py 生成)と `log.md`(追記式 `## [YYYY-MM-DD] <op> | <title>`)。

## frontmatter
共通は type / title / updated / tags。source は id / verdict / family / source / localization / grounding / refute / via / seeds / last_searched / refresh_ttl を足す。localization は原典のローカル化状態(`pdf-saved:<path>` / `cloned:<path>` / `unavailable:<理由>`)で、ingest 時点の無条件不変条件(一次取得の規律): arxiv=PDF をローカル保存、HF/GitHub=clone してから source ノードを作る。未ローカルの source ノードは作らない(到達不能時のみ `unavailable:` の例外・load-bearing 不可)。grounding(読みの厚み)とは別軸で、localization=原典が手元にあるか、grounding=それをどこまで読んだか。refute は反証パスの結果(survived / weakened / refuted・未記録=未実施)で、load-bearing 昇格ゲート(promotion-gate.md)を gaps.py の `unrefuted_load_bearing` が機械で測る前提。via は入手の provenance で `<生成源> | <query や種>` 形式(生成源 = gap / relatedness / freshness / donor / citation / implementation / adversarial / seed)。gaps.py が via を集計して生成源別の収率(yield-aware 配分の入力)を出し、「この案はどこから来たか」を構造で答えられる。grounding は一次の裏の厚み(code-read / pdf-full / pdf_read / abstract / assumption 等)で、assumption-audit(gaps.py)が load-bearing×弱 grounding を光らせる前提。load-bearing な source は abstract 止まりにせず一次へ上げる。method は aliases / status / supersedes / superseded_by。idea は seeds。donor は field / mechanism。

## wikilink 規約
所属は source/method → `[[concepts/<family>]]`。反証は method → `[[methods/<x>]]`。種は idea → `[[sources/<id>]]`。donor 由来 idea は `[[donors/<slug>]]`。未解決 `[[slug]]` は Obsidian で unresolved 表示になるが正常。
- interpretive edge(手書き)と fact-edge(引用/系譜・機械)を分ける。fact-edge は marked block(`<!-- AUTO:CITES:START/END -->`)に注入し、手書き `## 関連` と混ざらないようにする(可逆・再生成可能)。詳細 reference/citation-graph.md。
- 論文でない source(model hub のモデル・実装 repo)も一次資料。type に model / entity 等を足し、lineage(base/derived-from)を fact-edge で持つ。corpus 外の上流親はグラフに辺を出すため軽い stub ノード(type: *-upstream)にする。
- 可視化は Obsidian graph view / ivy に委ねる。表示専用の成果物(HTML 等)を新造しない。

## 品質線
topic 固有の verdict 語彙と採用線を CLAUDE.md に明記する。verdict の真実源は一次で、自動抽出に品質判定を委ねない。

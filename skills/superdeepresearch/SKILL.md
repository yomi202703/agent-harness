---
name: superdeepresearch
description: 一つのテーマを継続的に深掘りし続ける研究ループ。検索と永続知識グラフ(Karpathy LLM-Wiki)を1サイクルに統合し、frontier をグラフの不完全性と他分野 donor から機械生成するので「用語がもう無い/回しても意味がない」で止まらない。owner が「このテーマを深く網羅的に継続で追いたい」と投げた時に発火。単発の問いは対象外(素の deep-strict / WebSearch を使う)。成果物 = topic ごとの永続 vault(sources/concepts/methods/ideas/donors/queries)と綴じ戻す query 回答と各サイクルの state report。
---

# superdeepresearch

固定ループ P0 orient → P1 query → P2 sweep → P3 verify → P4 ingest → P5 lint+critic。P5 の completeness critic が次サイクル P0 の frontier になる。

## スコープ(決定空間・1点に固定しない)
topic の探索対象は「ある固定選択肢の深掘り」でなく決定空間全体。owner が固定を明言していない変数(対象モデル・手法・データ等)は自由変数として開いておき、勝手に1点へ固定しない(固定は framing error になりやすい)。結論はその変数の関数=曲線として持つ(例: レバーの損得を規模×構造の関数に)。決定空間が複数の選択層から成るとき(候補×作り方×運用など)、loop は全層を網羅対象にし、1層のスライスに狭めない。owner が向きを絞ったらそこへ寄せる。

## 実行体と compose
実行体は main。judgment(synthesis / projection / per-claim verify / completeness critic)は main か opus subagent が持つ。breadth 探索と抽出/gleaning は sonnet subagent に配る。agent は opus/sonnet を明示 pin する(Fable 継承は使わない)。

既存 skill を compose し、所有はループ制御と donor/projection 層と vault スキーマだけに絞る。deep-strict が P2 sweep と P3 verify の作法(鮮度軸+canonical 軸+adversarial+per-claim 裏取り)を持つ。Karpathy LLM-Wiki が vault の3層と ingest/query/lint を持つ。zeitgeist が donor 発見の firehose、cn-search が CN 火元。

## 構成(機構と vault を分離)
機構はこの skill: SKILL.md と reference/(手順)と scripts/(lint・gap レポート・index 再生成)。

vault は topic ごとのデータで `--vault PATH` で切り替える(既定 `$SDR_ROOT` or `~/superdeepresearch/<topic>/`)。vault 内は sources/ concepts/ methods/ ideas/ donors/ queries/ と CLAUDE.md(vault schema)と index.md と log.md。vault は skill 配下に置かない(~/.claude は共有 git tree で topic vault を抱えると肥大する)。既存 vault を持つ repo は `--vault <path>` で操作する。

## 2種のエッジと既存サーフェス
vault のリンクは2系統。interpretive edge = 手書き wikilink(LLM の判断・意味の関連)。fact-edge = 引用/系譜など一次データから機械で起こすエッジ(reference/citation-graph.md)。fact-edge を wikilink として注入すると、解釈を待たず topology が立ち、interpretive 層を独立に監査/補強する(引用があるのに wikilink が無い=gleaning 漏れ)。

可視化は既存の人間サーフェス(Obsidian graph view / ivy)に委ねる。それらは wikilink をネイティブに描くので、表示専用の成果物(HTML force-directed 等)を新造しない。車輪の再発明で二重メンテになる。データ層(fetch した JSON)と注入 script は残し、描画は既存ツール。一般則: 人間サーフェスが既にあるなら、そこにデータを流し込む。

## 止まらない doctrine
frontier(次に検索する物)は AI の想像でなく wiki と他分野から機械生成する。生成源が5つ、停止規則が1つ。

frontier 生成源:
- gap-fuel は欠けている物。孤立ノード・単発言及 entity・未検証 verdict・欠けた concept ページ・未解決 wikilink がそのまま検索クエリになる。open edge がある限り「用語切れ」は起きない。`scripts/gaps.py` が機械抽出する。
- relatedness-mining は既にある物の繋がりから起こす生成的な燃料。wiki を読み、既存エッジ/クラスタから新クエリを起こす。wiki は結果を落とす sink であると同時にクエリ着想の source になる。bridge/analogy(別 family が同じ機構を共有→他に移せる donor は)・dense-cluster 隣接・shared-baseline 系譜・concept-pair 組合せ。P0 で毎回通す。
- freshness-decay は腐った物。収束は常に「日付 X 時点」でしかない。各ノードに `last_searched` と `refresh_ttl` を持たせ、超過で frontier へ再投入する。snapshot は腐る(モデル cutoff の staleness はその個人版)。
- donor-frontier は外の物。in-domain は有界で収束するが他分野 donor は無限で、donor projection が検索方向を生み続ける。
- citation-frontier は引用が指す物。source の references/被引用を citation API で辿り、corpus の複数資料が引くのに未収録の資料(external in-degree 上位)を候補にする。gap-fuel より地に足がついた基盤文献の欠けを露出し、ingest で埋めると内部化してハブが再編される。`scripts/cite_graph.py` と reference/citation-graph.md。substrate(topic のレバーでない汎用基盤)は人が選別。

停止規則 escalation-as-report: 停止は dead-end でなく state report にする(open gap / relatedness で見えた未探索連結 / 新 donor / 腐ったノード / 昇格した idea 候補)。人は「続けるか」でなく「向き」だけ変える。自走継続もできる。「用語がもう無い」は出力しない。それは frontier 生成源のどれかが動いていない兆候。

## yield-aware 配分(生成源は等収率でない・echo chamber を破る側に寄せる)
5つの生成源は等価でない。収率は corpus の状態に依存する: 若い/疎な topic では in-domain(gap・relatedness)が高収率、成熟した密なクラスタでは飽和し、価値は縁(donor・citation-gap・実装 clone・反証)へ移る。これは overfit しやすい観測なので固定順位に焼かず、loop が自分の収率を測って再配分する:
- 測る: 各 source に `via:`(どの生成源・どの query で入手したか)を記録し、生き残り(verdict 確定・非 orphan・load-bearing 化)を生成源別に集計する。「この案はどこから来たか」が構造で答えられ、収率が見える。
- 寄せる: 高収率の生成源へ検索予算を寄せる。ただし全生成源に floor を置き、どれもゼロにしない(freshness と donor を切ると false convergence・echo chamber 化する)。
- 飽和信号: [[reference/citation-graph]] の内部自己引用密度が高い(支配クラスタが自分を引き合う)= in-domain 検索が飽和し確認バイアスが増している合図。そこでは exogenous(外因: donor・実装・別分野)かつ disconfirming(反証: freshness×adversarial・citation が指す未収録)な生成源へ寄せる。密な知識グラフは放置すると自己確認的になるので、外因と反証を構造的に厚くする。
- topic ごとに測り直す。ある topic の配分を別 topic に持ち込まない。

## assumption-audit(framing risk を機械+判断で光らせる)
最大の失敗モードは framing error = 誰も固定していない前提を1点に固定し、load-bearing にしてしまう事。これは「多くが依存(fanout 大)× grounding が薄い」の交点で起きる。2層で防ぐ:
- 機械: `scripts/gaps.py` の `assumption_risk`(明示的に弱い grounding〔abstract/assumption/relaxed/lossy〕× inbound≥2 を risk 順)と `missing_grounding`(inbound 高いのに grounding 未設定)。前者は一次昇格の対象、後者は grounding 明記の backfill。
- 判断: node に現れない暗黙の前提は機械では拾えない(過去の固定はそもそも node ですらなかった)。だから P5 critic とスコープ節に従い、収束や大きな結論を出す前に「今の framing の load-bearing な前提を列挙し、各々の grounding は何か」を明示的に書く。grounding ゼロの load-bearing 前提は framing risk として反証 sweep に回す。

## 一次取得の規律(ingest = ローカル化・無条件必須・abstract で判定しない)
wiki に source を ingest する = その原典をローカルに取得する事とセットにする。ローカル化は無条件必須で、load-bearing かどうかで条件分岐しない(後で load-bearing に上げる時に原典が手元に無い、を構造で作らない)。取得したものをどこまで読んだかは別軸で、grounding フィールドへ記録する。種別ごと:
- arxiv/論文: 原典 PDF を必ずローカル保存してから ingest する(raw 層へ・不変)。本文を読めば grounding: pdf-full。abstract だけで verdict を付けない・load-bearing 化しない。
- HuggingFace: 絶対に clone する。model card + repo(config・実装コード)を clone して読む(grounding: code-read)。web の要約や README 断片で判定しない。
- GitHub: 絶対に clone する。repo を clone して実カーネル・実速度・config を読む(grounding: code-read)。論文が抽象化する具体・実測がここにある(実装は論文主張の裏取り/反証面)。
- clone/DL 先は scratchpad、読むだけ(build / 実行 / pip install / weights DL はしない)。巨大 repo は code/config/card だけ。
- 例外は「原典に到達できない時だけ」(paywall・repo 消滅・取得失敗)。その時だけ abstract 下限で catalog に置くが、ingest 時に frontmatter へ理由を明記し(`localization: unavailable:<理由>`)、load-bearing にはできない。「面倒だから abstract」は不可。
- ローカル化の記録: source frontmatter の `localization`(`pdf-saved:<path>` / `cloned:<path>` / `unavailable:<理由>`)に書く。未ローカルの source ノードは作らない。
- assumption-audit(gaps.py)が abstract/未ローカル止まりの load-bearing source を光らせる。それは必ず一次へ上げる。grounding に pdf-full / code-read / abstract を正しく書き、この規律を測れるようにする。

## 昇格ゲート(load-bearing にする前に必ず通す・doctrine でなく enforcement)
doctrine(スコープ・assumption-audit・一次取得・deep-strict 反証)は本文に揃うが、prose の手順は勢いで飛ぶ。だから通さないと先へ進めない gate + 機械信号にする。claim/source を load-bearing にする・収束や大結論を出すのは、次を全部満たした時だけ:
- grounding ≥ pdf-full / code-read。abstract 止まりの load-bearing は不可(「一次取得の規律」)。
- 反証パスを1回通し生き残った(refute-before-trust。deep-strict adversarial + per-claim 裏取り。楽観も悲観も abstract 由来だと両方盛れる。原文だけが頑健な結論と脆い数字を分ける)。
- framing 前提が register に surface 済。未 commit 仮定に load-bearing を積まない。反転は書き換えでなく superseded_by で残す。
機械 gate: 大結論・収束宣言の前に `scripts/gaps.py` を回し、`assumption_risk`(弱 grounding×依存)・`missing_grounding`・`unrefuted_load_bearing`(依存されるのに反証記録が無い source)が空 or 明示 disposition 済であること。反証パスを通した source は frontmatter に `refute: survived|weakened|refuted` を記録し、この gate を機械で測れるようにする。空でないまま収束を宣言しない。執行体の裁量でなく必須チェック。手順 = reference/promotion-gate.md。

## 1サイクルの手順
- P0 orient: vault を2通り読む。`scripts/gaps.py --vault <v>` で欠けを機械抽出し、relatedness-mining(reference)で既存エッジ/クラスタから新クエリを起こし、`scripts/cite_graph.py --vault <v> analyze` の missing_refs で引用が指す未収録の基盤を拾う。frontier 空かつ donor キュー空かつ全ノード fresh のときだけ「本日時点で収束」として refresh を schedule し escalation-as-report を出す。
- P1 query: frontier の各項を検索標的にする。軸は in-domain 鮮度と relatedness の連結検証と cross-domain donor。
- P2 sweep: deep-strict Phase 1a(並列 Explore subagent・sonnet)。donor は zeitgeist firehose を流用する。
- P3 verify: source を種別ごとに一次取得してローカル保存し、deep-strict Phase 3 で per-claim 裏取りする(下の「一次取得の規律」)。verdict は一次で確定し、自動抽出や abstract に品質判定を委ねない。
- P4 ingest: source ノード化の前に原典をローカル化する(一次取得の規律・無条件必須): arxiv=PDF を raw 層へ保存 / HF・GitHub=clone。未ローカルの source ノードは作らない(到達不能時のみ frontmatter に理由明記の例外)。そのうえで source ページを蒸留し gleaning で取りこぼしを再抽出、entity resolution で統制語彙に寄せて重複ノードを避ける(reference/gleaning-resolution.md)。donor 機構は donors/ にノード化し projection lens で制約射影する(reference/donor-projection.md)。source は論文に限らない(model hub・code repo・実装も一次資料)。各 source に `via:`(どの生成源・どの query で入手したか)を付け、yield-aware 配分の測定を成立させる。取得した fact-edge(引用/系譜)は `cite_graph.py inject` で marked block の wikilink として注入する(reference/citation-graph.md)。この更新でエッジが増え、次サイクル P0 の relatedness の新しい着想面になる。
- P5 lint+critic: `scripts/lint.py` と `scripts/gen_index.py` で index 再生成と dead-link/orphan/dup 点検。completeness critic が「未カバーの modality/領域/未検証 claim は何か」を問い、その出力を次サイクル P0 の frontier にする。assumption-audit も回す: gaps.py の assumption_risk を frontier(一次昇格)に入れ、大きな結論を出すサイクルでは framing の load-bearing 前提とその grounding を列挙する。

## projection lens
donor 機構 M を opus に渡し、「この topic の制約集合は M の版を許すか、どこで壊れるか、この分野での版は何か」を concept 層へ射影する。survive なら idea 候補へ昇格し ideas/ に書く。die なら killed-donor として decisions 台帳へ回す(再提案防止)。手順は reference/donor-projection.md。

## eval 汚染防止
query や projection で証拠から独立に答えを組む時、executor に ideas/(我々の結論)を読ませない。読ませると自分の答案に寄せて循環する。証拠層(concepts+methods+sources+donors)だけで組み、我々の答案との突き合わせは main が後段でやる。

## scripts
`python3 scripts/<cmd>.py --vault <vault>` で呼ぶ。lint.py が dead-link と orphan を検査。gaps.py が frontier の gap レポート(孤立・単発言及 entity・未検証 verdict・TTL 超過・assumption_risk〔弱 grounding×load-bearing〕・missing_grounding・unrefuted_load_bearing〔依存×反証記録なし〕・unlocalized〔原典未ローカルの source・一次取得の規律違反〕・yield_by_via〔生成源別収率〕)を JSON で吐く。gen_index.py が index.md を frontmatter から再生成する。cite_graph.py が引用グラフの analyze(内部ハブ + missing_refs frontier を JSON)と inject(fact-edge を wikilink 注入)をする。

## 四役 governance との接続
TODO は次サイクルの frontier から切り出す単一ソース。plan(vault の外・repo 側)は durable。decisions は killed-donor と projection 判断と収束宣言の台帳。STATUS は現サイクルのスナップショット。
assumption-audit の repo 側 durable な置き場 = assumptions register(4列: 仮定 / owner が commit したか / grounding / 何が起きたら false になるか)。loop の assumption-audit(P5)はここへ書き出し、次サイクル P0 で読む。owner が commit していない仮定に load-bearing を積まない・load-bearing は abstract で止めない・反証前に load-bearing にしない、を register で repo に常設する(vault 内の機械信号 assumption_risk/missing_grounding の、人が読む durable な相方)。register は surface する装置で、反証カウントで自動消去する採点機ではない(ACH 式消去は base-rate neglect を誘発する既知の失敗)。

## 返り
```
DONE superdeepresearch cycle N (--vault <v>)
- frontier(P0): gap <n> / relatedness <n> / stale <n> / donor <queued> / citation-missing <n> / assumption-risk <n> / unrefuted-lb <n> / unlocalized <n>
- yield 配分: 生成源別 yield_by_via と今サイクルの寄せ先(高収率へ・floor 維持・飽和なら exogenous/反証へ)
- sweep+verify: 新規 source <n>・clone <repos>・裏取り <confirmed/contested>
- ingest: +nodes <n> / +edges <n> / gleaning 補充 <n> / donor→idea 候補 <n> / killed-donor <n>
- lint: pages <n> / edges <n> / unresolved <n> / orphan <n>
- state report: open gap / 新 donor / stale / idea 候補
- next P0 frontier: <critic 出力>
```
詰まったら BLOCKED として何にどこで詰まったか・選択肢・見立てを返す。

## reference/
- promotion-gate.md: load-bearing / 収束の昇格ゲート(grounding + 反証生存 + 仮定 surface)と `refute` フィールド・機械チェックの手順。
- loop-controller.md: サイクルの回し方・停止規則・escalation-as-report の書式。
- frontier-derivation.md: gaps.py の gap 種別と gap→クエリ変換。
- relatedness-mining.md: 4パターン(bridge/analogy・dense-cluster 隣接・shared-baseline 系譜・concept-pair)。
- citation-graph.md: fact-edge(引用/系譜)の取得・第5 frontier 源・既存サーフェスへの wikilink 注入・同質1 vault/異質別レイヤ。
- donor-projection.md: donor ノード化と projection lens。
- gleaning-resolution.md: gleaning と entity resolution の手順。
- freshness-ledger.md: last_searched / refresh_ttl の持ち方と TTL 判定。
- vault-schema.md: vault の CLAUDE.md テンプレ。

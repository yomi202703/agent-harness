# grill: grill/ を governance の durable な役として立てるか

対象: 「grill/ フォルダを four-role governance の durable な役(plan 台帳)として立てる」大改修。owner 弁「global claude.md や rika-chan の repo-shape まで波及する大改修」「使えるようになったら dogfooding したい」(ivy _dev/decisions.md 2026-07-13)。

この木は forge(4体 opus × main 統合)の出力。すべて open な問い ── owner が答えると答えを引用して残し、畳んで消さない(履歴が次の問いを読める化する)。推し無し。答えは ivy で刺すか、この md を直接編集して各問いの下に追記。

## 根 gate ── この役は存在すべきか(先にここを決着)
- G1 これは何を観測可能な変化として生むか。plan の md は既に `<repo>/plan/<topic>.md` に置ける(SKILL.md)。「役に昇格」は、単に plan/ に md を置くのと比べて何を変えるか ── 1文で。
- G2 今ほんとうに必要か。drop / defer / もっと小さく の具体的代替: (a) 役宣言なしで ivy の grill/ md を1本書くだけ、(b) plan は decisions か narrative のエントリに寄せる、(c) plan/ フォルダだけ足して「役」とは呼ばない ── どれで足りないか、足りないのはどこか。
- G3 「役が足りない」は症状か原因か。SKILL.md は現状を「今の grill は TODO の投影」と診断。役を増やすと投影の原因は消えるか、別の場所へ移るだけか(真因が TODO の投影化なら、役追加は症状治療では)。
- G4 この判断自体を grill の gate 作法に通したか。skill は「正直な答えが drop/defer/もっと小さくならそこで止める」と定める(SKILL.md)。自分の doctrine 改修を自分の gate に掛けた記録があるか。
- G5 可逆性。dogfooding が「plain plan/ md で足りる」と出た時、既に global doctrine と全 repo repo-shape に焼いた「grill/=役」を巻き戻す費用はいくらか。導入順は「焼いてから測る」構図(骨子→実装→dogfood→doctrine 改訂)── 最小形は「役宣言なしに ivy の grill/ md 1本」で先に測ることではないか。

## 枝A 役の境界 ── blur せずに引けるか(← G1/G2)
- A1 「四役の5個目」の前提が既存の役数と食い違う。narrative は既に repo-local 5th role、bugs は第6の役(global CLAUDE.md)。grill/ は少なくとも7個目。番号の建て付けをどうするか。
- A2 global は「give them four roles and do not blur them」。grill/ が narrative/ と decisions/ とにじまない境界を1文で引けるか。引けないなら「役」でなく既存役のエントリに落ちるのでは。
- A3 grill/ vs decisions。decisions=「なぜ決めたか+何が起きたか」の append-only 台帳。grill/ を「未来日付の decisions エントリ」と区別する実質は何か。過去の設計判断の真値は grill 木か decisions か(SKILL.md は「決着した問い木の知見は decisions へ」送るとする ── 二重記録にならないか)。
- A4 grill/ vs narrative/。narrative は durable・append-only・凍結 flow(settle 時に decision briefing を凍結)。durable な grill 木/plan と narrative の凍結の違いは何か、どちらに置くか。
- A5 grill/(問い木)と plan/(実装計画)は SKILL.md で別2フォルダ。なのに役の framing は「grill/ に plan を溜める」。役の物理ディレクトリは grill/ 単一か plan/ と2つか ── 台帳の実体はどちらか。

## 枝B plan と TODO ── 二重ソースにならないか(← G1)
- B1 TODO=「次にやることの単一ソース」(global)。plan が「次にやる実行断片」を保持すると、未来の作業が TODO と plan の2箇所になるのでは。
- B2 global は「rationale は decisions に、TODO には決して書かない」。plan の phase+失敗分岐はまさに rationale。plan が「第二の queue」にならない境界はどこか。
- B3 真値の重心。plan は phase+失敗分岐で構造リッチ、TODO は「切り出した断片」。重心が上流 plan へ引かれる力が働く中、TODO を単一ソースに保つ観測可能な仕掛けは何か。
- B4 追従機構。plan が更新された時、既に切り出した TODO はどう追従し二重更新を避けるか(逆参照/差分検出は未記述)。切り出し済みかの印はどこに付くか。誰のどの動作で切り出すか(手転記か機構か)。

## 枝C 陳腐化と teardown ── 誰がいつ畳むか(← G2)
- C1 「plan をどんどん書き足す」運用の腐敗。global は Deferred に concrete unblock trigger を必須とするが、grill/ は畳み時期・trigger・畳む主体を未定義。誰がいつ腐った plan を落とすか。
- C2 完了物の扱い。global「Completed work moves TODO→decisions, not left checked-off / Delete when done」。plan.md は「完了 phase の知見は decisions へ・plan は将来参照として残す」。完了した plan は残すのか消すのか ── どちらの原則に従うか。知見が抜けた後 grill/ に残るのは腐った殻では。
- C3 reachability 衝突。rika-chan の残骸判定(2b)は「もう存在しない世界を指す stale doc」を掃く。TODO 切り出しが全完了した grill/<topic>.md は「完了世界を指す残骸」として掃かれるか、durable として保護されるか。reachability 判定に何の印が要るか。
- C4 freshness flag。Session start は「completed work left in TODO」「STATUS older than latest decision」を surface する。plan の freshness(TODO 全完了なのに plan が残る等)は flag 対象か、尺度は何か。

## 枝D repo-shape 波及 ── universal か judgment-specific か(← owner「repo-shape まで波及」)
- D1 repo-shape の universal layer は列挙スロット制で grill/ は未収載。grill/ は全 repo 一律の unit-independent スロットか、「Do not place these(judgment-specific)」側か。
- D2 空役の意味。repo-shape は「empty docs/ や tests/ は correct end state」。grill を一度も使わない repo の空 grill/ は correct end state か dead slot か。claude-md パスは空役をどう書くか。
- D3 firewall クラス。repo-shape は decisions/narrative を「append-only evidence(never gitignore / never overwrite)」に分類。grill/ はどのクラスか。plan.md「畳んで消さない」は append-only evidence を意味するか。
- D4 safe-move の該当段。既存 repo への後付けは branch→git mv→ripple→test の safe-move を通るか。移動対象の無い「空スロット新設」は safe-move のどの段に該当するか。
- D5 名前の結晶化。repo-shape は「名前は n=1・実 repo で走らせて結晶化・紙上で決めない」。役名 grill/ は ivy dogfood 1周をその n=1 走行と数えてよいか、repo-shape 側の実走が別に要るか。
- D6 批准者。repo-shape は「owner が審級」。役の増設を批准するのは誰か・どのタイミングか。

## 枝E 順序・移行・受入基準 ── いつ済んだと分かるか(← G5)
- E1 段の境界。骨子→実装→dogfooding→doctrine 改訂の各段が「済んだ」と言える単一の観測は何か。実装済み=forge の N体配線と plan compiler の両方が動いた時か、片方でも数えるか。
- E2 dogfooding の前提。forge/plan compiler は共に「骨子・実配線は次段」(SKILL.md/reference)。手続きだけの skill を1周して何が実測されるか。手書き1周でも dogfood に数えるか、自動 compile まで開始不可か。
- E3 dogfooding の終端。1周が「終わった」= plan.md が1本吐かれた事か、その plan から TODO 断片が切り出され実行され decisions に落ちた事か。
- E4 受入基準。役が「機能している」と観測できる形は何か(plan.md が存在する/TODO 断片が実行された/どちら)。ivy dogfood で何が出れば成功と言えるか。
- E5 doctrine 改訂の分割。global CLAUDE.md の役定義と rika-chan repo-shape は同一 commit で入れるか段階可か。各々を gate する観測は別々か。

## 枝F ivy 固有の整理 ── dogfood repo の二重面(← E3)
- F1 live 木 vs md。ivy の live decision 木は decision-ivy-dogfooding.html 1枚に TODO 同期(「決めごとを別ページに乱立させない」)。plan md を grill/ に置くと同じ前向き作業に2面ができる。乖離時どちらが真か。dogfood 中の問いの source は live 木か新 grill/ md か。
- F2 html 決定 view の去就。ivy の grill genre(decision-*.html)は今回撤去せず残置と決めた。md の grill/ が真値になると、この html view は superseded な残骸として reachability で掃かれる対象か。
- F3 ivy の「四役の置き場」列挙(TODO/STATUS/decisions/architecture/narrative/archive/bugs)に grill/ は無い。dogfood repo の governance doc とディレクトリはこの turn で変えるか、骨子だけで据え置くか。

## 枝G 失敗分岐の前提 ── yolo 価値は実測か(← G3)
- G_a plan の yolo 価値を「各 phase に失敗時代替を先に書く」に全賭けしている(plan.md「この skill の肝」)。事前に書いた失敗分岐が実際に採られた実測が一件でもあるか、それとも「厳密 plan があれば yolo で走れる」の推定か。
- G_b 「厳密 plan が無いと AI は yolo で走れずエスカレーション常態」を blocker と当然視。gate 自身が「blocker は症状か原因か」を問う。エスカレーション過多の原因は plan 不在か、上流(gate の曖昧さ・モデル)か。durable grill/ は症状治療でないか。

## 派生元メモ(履歴)
- 発端: ivy _dev/decisions.md 2026-07-13「grill を独立 skill へ戻す」ADR + 同日 mid-turn「grill/ を四役の5個目の役に」上方修正。
- この木は forge 4レンズ(gate / 危うい前提 / 壊れるもの / 順序と受入)の統合。重複は畳んだ。
- settle 条件: 根 gate(G1-G5)が決着し、owner が終端の判断(役を立てる build / 当面 plan/ md だけ defer / drop)を下した時。知見は decisions へ、決めた進め方は plan/ へ。

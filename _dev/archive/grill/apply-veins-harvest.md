# veins の収穫を自分の環境に適用 (grill・決着 2026-07-18)

決裁(3問とも推奨案): Q1=progressive disclosure 再構成 / Q2=原則の明文化のみ / Q3=(2)は別grillに分離。(4)worktreeは明文化一行で決定済み。計画: `_dev/plan/apply-veins-harvest.md`。


入口の要望 (2026-07-18): veins が拾った4つの設計機構を自分の環境に入れたい。(1) model-arbitrated-permissions (2) context の前払い (3) CLAUDE.md は薄いほど良いの実測 (4) worktree 使い捨て sandbox。global CLAUDE.md や skill 群の修正を含みうる。

## 関門: 4件それぞれ、そもそもやる価値があるか(実測で仕分け)

先にコード/docを読んで4件の現状を確かめた。生まれる目に見える変化と、既にあるか否か:

- (3) CLAUDE.md 薄く = 一番実がある。global CLAUDE.md は 1950 words/74行で、全 repo・全セッションに毎回注入される。project の agent-harness/CLAUDE.md は25 words、AGENTS.md は321 words と薄い。bloat の本体はこの global 1ファイル。ETH Zurich の的はここ。→ やる。
- (4) worktree 使い捨て = ほぼ済み。orchestrate は既に「衝突する writer だけ native worktree 分離」を持ち、native worktree は未変更なら自動回収。「駄目筋は branch でなく worktree を捨てる」の使い捨て規律だけ未明文。→ 明文化の一行で足りる小物。計画に畳む(問いにしない)。
- (1) model-arbitrated-permissions = 大半が既にある。orchestrate は fresh reviewer が APPROVED/REJECTED/NEEDS_DECISION を返す(=モデル裁定の承認)。yolo は「git で戻せる=訊かない」。Claude Code の auto mode 自体は組み込み設定で、自作対象でない。→ 「何を適用するのか」に本物の曖昧さ。Q2。
- (2) context の前払い = 新しい習慣/skill。今の環境に該当機構は無い。→ 範囲と形に迷い。Q3。

## 決まったこと

- 置き場は agent-harness(全 runtime surface の source)。global CLAUDE.md は ~/.claude への symlink なので source(harness/global/CLAUDE.md)を直せば即反映・再レンダー不要。
- (4) worktree 使い捨て規律: orchestrate SKILL.md の worktree 節に「approach が外れたら branch でなく worktree を捨てる。native worktree は未変更なら自動回収」を一行足す。これは戻せる小変更なので問いにしない。
- 動かさない線: 削るのは「モデルが自力で推論できる/毎回は要らない」ものだけ。ガバナンス doctrine の本体(四役・do-it-yourself・言語方針の芯)は落とさない。過去 decisions は書き換えない。

## Q1: global CLAUDE.md をどう薄くするか(方法と強度)

ETH の含意は「短くしろ」でなく「agent が自力で推論できる指示・毎回は要らない詳細を消せ、機械的強制は hook へ、条件付き詳細は progressive disclosure で skill/参照へ」。今の global は ivy view 層・LLM executor 向け prompt 作法・~/.claude 並行編集など、特定状況専用の doctrine を毎回注入している。

- 案A: 保守的トリム。明らかな重複・言い換え・「言わなくてもやること」だけ削り、節構成は保つ。安全だが効果は限定的(1950→1500 words 程度)。
- 案B: progressive disclosure 再構成(推奨)。常時要る芯(出力様式・言語方針・四役ガバナンス・do-it-yourself・session start)だけ global に残し、特定状況専用の節(ivy 詳細・LLM executor 向け prompt 作法・並行編集の作法)は参照 doc か既存 skill へ移し、global からは1行ポインタで指す。doctrine は失わず、常時注入だけ薄くなる。1950→800 words 台を狙う。
- 案C: やらない。owner の「足場は repo docs に投資」信条を ETH の実測より優先する。
- 私の見立て: 案B。ETH の的は「常時注入される条件付き詳細」で、progressive disclosure はまさにそれを外す一方 doctrine を失わない。ただし何が「芯」で何が「条件付き」かは owner の判断が要る(次段で節ごとに読み合わせる)ので、あくまで見立て。

## Q2: model-arbitrated-permissions は何を「適用」するのか

既に orchestrate の fresh reviewer 裁定と yolo の git-revertable ルールがある。その上で何を足すか。

- 案A: 原則の明文化のみ(推奨)。「承認判断は、静的な人へのプロンプトでなく、文脈を読むモデル裁定に寄せる」を orchestrate/yolo の既存挙動の背後原則として一行記す。新機構は作らない(既にあるため)。
- 案B: Claude Code の auto permission mode を既定運用にする(settings 変更 + 運用 doc)。無人の長時間 agent を解放するが、これは harness 設定の話で veins の設計機構の移植とは別軸。
- 案C: orchestrate に、reviewer とは別の「実行中のツール呼び出し」をモデル裁定する gate を新設。今の設計に無い機構を足すことになり、重い。
- 私の見立て: 案A。実質は既にあるので、足すべきは機構でなく「なぜこう設計したか」の原則。case B は別途 owner が settings で選べばよい話で、この適用の範囲外。あくまで見立て。

## Q3: context の前払いは、今この範囲でやるか・やるなら何の形か

PR/作業単位で一度 mermaid 等の圧縮 context を作り、次回以降それを先に食わせて探索を飛ばす習慣。今の環境に該当機構は無い。

- 案A: 今回の範囲から外して別 grill に切る(推奨)。(1)(3)(4) は doc/原則の修正で完結するが、(2) は「図を生成して注入する」新機構で、どの単位で・誰が生成し・どこに置くかの設計がまるごと要る。混ぜると今回の doc 修正が重くなる。
- 案B: 軽い習慣として global か AGENTS に一行だけ書く(「作業前に対象の構造図を先に用意して食わせてよい」)。機構は作らず心得だけ。
- 案C: 今回まとめて skill 化まで踏む。範囲が大きく膨らむ。
- 私の見立て: 案A。(2) は他の3件と粒度が違う(新機構)。今回は doc/原則3件で締め、(2) は独立 grill にする方が両方きれいに片づく。あくまで見立て。

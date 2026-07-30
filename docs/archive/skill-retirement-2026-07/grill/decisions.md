# decisions — grill(追記のみ)

過去の判断と何が起きたか。書き換えない。ivy _dev/decisions.md にあった grill 関連の判断を、grill 独立に伴い grill 側の一次台帳としてここへ移す(ivy 側の当該エントリは ivy 面の記録として残置)。

## 2026-07-13 grill を独立 skill として新設(問い鍛造 → plan)
- owner「grill は独立 skill に戻す方が良い。複数 opus agent に問いを考えさせ + main も網羅的に考えて束ねて質問として投げる。md で十分・html にしない(わかりづらい表現を避ける前提)。詰めきった問いから plan を立てる。今の grill は TODO の投影になっているが、本来 plan は grill を実装計画+phase まで落としたもので、TODO はその plan の断片。厳密な plan がないと AI は yolo で動けない。plan は失敗ケース(衝突を避けて実装できる代替行動があればそちら)まで含むべき」。
- 境界(2026-07-07 の ivy への fold と矛盾しない): あの fold は grill-me の機構(briefing.html/serve.py)が ivy decision view の strict subset だから捨て、方法論だけ ivy の grill genre に残す、だった。今回分離するのは当時無かった新機構(N体 opus の問い鍛造 + plan compiler)込みの思想 ── fold の巻き戻しでなく新規 skill の新設。
- 構造: SKILL.md(入口)+ reference/forge.md(N体 opus の問い生成 + main 統合)+ reference/plan.md(問い木 → 実装計画+phase+失敗代替)。出力は md。gate 先行・推し禁止・履歴つきは現行 grill 作法を継承。
- この turn の scope(owner 選択): ADR + 骨子まで。多 agent 配線・plan compiler の実装は次段。

## 2026-07-13 plan/todo ── grill/ を durable な役へ立てる方向(段階導入)
- owner 当初「plan は五役に昇格しない・四役維持・保守的」→ 同日 mid-turn 上方修正「使えるようになったら dogfooding したい。四役の5個目として grill/ フォルダを設ける価値はある。そこに plan をどんどん書いていく。これは global claude.md や rika-chan の repo-shape まで波及する大改修だ」。
- 決定: grill/ を durable な役として立てる方向。TODO は「次にやること」の単一ソースのまま(反転しない)。plan は grill/ に溜まる上流の durable 資料で、TODO はそこから切り出す実行断片。
- 段階導入(一度に入れない): 骨子 → 実装 → ivy 自身で dogfooding 1周 → その実測を踏まえて global doctrine(役の定義)+ rika-chan repo-shape(repo ツリー整形)を改訂。
- 未決(dogfood で炙り出す・問い木 grill/governance-5th-role.md に集約): 「5個目」の番号衝突(narrative=5th/bugs=6th)・役の物理 dir(grill か plan か)・plan↔TODO の追従機構・repo-shape の universal/judgment 分類・受入基準。

## 2026-07-13 dogfood 第1本 ── governance「grill/ を役に」の問い木を焼く
- /grill の初 dogfood。forge = 4体 opus(gate / 危うい前提 / 壊れるもの / 順序と受入)を視点を散らして独立に走らせ、各々に一次資料(global CLAUDE.md 役定義・rika-chan repo-shape・grill/ivy docs)を読ませて「最も危うい問い」を生成 → main が重複を畳み gate を根に置いて1本の md 問い木に統合。
- 出力: grill/governance-5th-role.md(根 gate G1-G5 + 7枝)。owner が根から答える。
- 実測(forge の手回しでも成立した): N体配線は未実装だが Agent fan-out で代替でき、視点を散らした独立生成 → main 統合の型は機能した。骨子の穴も具体的に炙り出た(TODO P2 参照)。

## 2026-07-13 grill/plan の置き場を _dev 配下へ(governance/planning の working doc を集約)
- owner「grill フォルダって dev 配下にしてなかったっけ?」── root 直下に置いたのは誤り。governance/planning の working doc(STATUS/TODO/decisions/architecture)は _dev に集約する方針に沿い、問い木は <repo>/_dev/grill/、plan は <repo>/_dev/plan/ へ。ivy 側の第1本 next-work.md・grill skill 側の governance-5th-role.md を _dev/grill/ へ移動。
- 帰結: これらは _dev(gitignore)配下なので on-disk 運用(decisions と同じ)。人は ivy の全 repo 対応で _dev の md を直接開いて刺す/編集できる。SKILL.md/reference/forge.md/plan.md・ivy CLAUDE.md 四役の置き場・ivy STATUS の出力先記述を _dev/grill・_dev/plan へ更新。
- global CLAUDE.md の役定義改訂は未実施のまま(2026-07-13 の段階導入方針どおり ── 実装+dogfooding の実測後)。今回の移動は ivy repo-local + grill skill 内の置き場規約の修正に留める。

## 2026-07-13 plan↔TODO 追従の enact 側を rika-chan doc-sync が持つ(骨子の穴 (c) の一部が埋まる)
- 経緯: rika-chan に doc-sync パスを新設(rika-chan _dev/decisions 2026-07-13)── 四役台帳の現況化に加え、決着した `_dev/grill/<topic>.md` を plan へ畳み TODO 断片を切り出す fold を enact する。fold の方法自体は grill skill(reference/plan.md)が所有し、doc-sync は保守走行で enact するだけ(複製しない)。
- 帰結: dogfood 第1本(governance-5th-role.md)で開いていた「(c) plan↔TODO の追従機構が未記述」の enact 側はこれで存在する ── 決着問い木は rika-chan 総合走行の doc-sync で自動的に plan/TODO へ落ちる。残るのは grill 側の追従契約(plan と TODO の役の関係)の governance で、これは governance-5th-role.md の開いた問いとして owner-gated のまま。
- この判断は doc-sync dogfood(rika-chan を main で回す初回)で surface した ── まだ開いた grill 木(next-work.md / governance-5th-role.md)は畳まず据え置き、現況更新だけ行った。

## 2026-07-13 dogfood 第3本 ── 「yolo で止まる」を grill、plan 化 + 自己適用で実装
- owner 提案「完了条件を聞く/選択肢を複数提示。yolo で動き続けてほしいが途中で止まる課題の解決」を /grill(subagent 無し・main 手回し forge)。
- 地固めで判明: reference/plan.md が既に同じ問題を名指し手当て済み(失敗代替を先に書く・人待ちは最後の手段)。よって提案は新機構でなく grill→plan 出力構造の明確化 + 1新規則。
- owner 回答で決着: scope=grill skill のみ(素の session は触らない)/ 選択肢提示は「止まるなら開いた問いでなく grill 様式=選択肢+完了条件で止まれ」の再定義(C1.a・runtime protocol は新設せず grill が鍛造し plan に焼く)/ (c)許可待ちは「git commit 済で revert 可なら可逆=問わず自決」で手当て。
- main の C1 の立て方(grill を「作る前の1回の儀式」と切り出した)が owner を混乱させた ── SKILL.md の順序(grill 先/plan 後)は正しく、doc は無傷。的は2枚(必要な stop を grill 品質に=a / 無駄な stop を消す=c)と自覚し混ぜない。
- 出力: _dev/grill/yolo-stall.md(決着済み問い木)+ _dev/plan/yolo-stall.md(phase1-4)。
- 実装: phase1-3(forge.md/plan.md/SKILL.md の作法追記)は可逆(git)ゆえ自己適用の実演として即実行。phase4(dogfood 実測)は次の実 plan で。

## 2026-07-14 forge を main 一本へ ── N体 opus fan-out を廃止・網羅より精度・trigger を intent 不確かさへ再定義
- owner 観察: 現行 forge の問い集は質が低い。「ドキュメントが更新されていない」のような、資料を読めば誰でも言える衛生ネタが出て的を外す。「そうじゃないんだよな」。
- 診断: 質の低さは頭数でなく文脈の問題。N体の opus agent は cold context で起動し一次資料から網羅的に問いを起こすが、grill が本当に発火すべき状態 ── 人間の要望を今受けている main が「なぜこれをやりたいのか腑に落ちない」と得た生の intent 不確かさ ── を持っていない。だから的外れの網羅ノイズになる。この劣化は owner 自身の doctrine と同型(rika-chan を main で回すのは判断が subagent 要約で劣化するから・global CLAUDE.md「一次資料に根ざす判断は委譲しない」)。grill の問いは最も delegable でない(生の会話文脈が種)。
- owner 決定(AskUserQuestion): (1)問い生成は main 一本 ── N体 fan-out を廃止(1体 agent も cold context 問題が残るので不採用)。(2)網羅より精度 ── 全枝を一度にでなく、特に聞きたい数問に絞る。(3)trigger 再定義 ── grill は「人間側の要望があり、その why/真意について main 自身が本物の不確かさを得た時」に発火し、その少数の鋭い問いを外部化する。1体 agent は「main の盲点を広げる」opt-in として将来足す余地は残すが既定は main。
- 波及(全て doc ── grill はコードを持たない骨子): SKILL.md description/パイプライン/作法(「全枝を一度に・網羅」→精度)・reference/forge.md(N体 opus・散らして起こす・prompt 作法/agent モデル方針は main 一本で不要に)。plan compile 段は不変。TODO の「forge の N体 opus 配線」項目は廃止方向へ。
- 反映は /rika-chan(grill・main で)の skill-shape で最終形に一括整形 ── owner「SKILL.md が長すぎる」も同 pass で短縮。設計方向はこの ADR で確定済みなので、消す予定の N体記述を磨かず main 一本の最終形へ寄せる。

## 2026-07-14 grill 作法の転換 ── grill md は「plan を磨く土台」・履歴アーカイブをやめる
- owner 決定:「grill 作法をそもそも更新する。以前は意思決定の背景も残していたが、今は plan を磨くための土台。土台が汚いと良い plan は作れない。関係ないものは消し、決定したものは残す。棄却したことのコメントは grill md でなく別の decisions などに追加する」。
- 転換の内容: 現行 doctrine「答えた問いは引用して残す(畳んで消さない)・履歴つき」を廃す。新ルール = grill md は plan を磨くのに今要るものだけを持つ。決着した問いは決定だけ簡潔に残す(plan がそこに乗る)。関係なくなった問い・棄却した枝・審議の途中経過は消す。棄却/drop の判断と理由は decisions 台帳へ dated で送る(grill md に「なぜ捨てたか」を溜めない)。
- 根拠と整合: これは global 四役則(TODO は Delete when done・完了は TODO→decisions・won't-do は decisions のみ)と grill を揃える方向。旧「畳んで消さない」が四役則からの逸脱だった。grill 自身の governance 木 governance-5th-role.md が抱えていた open 問い C2「完了物の扱い ── 知見が抜けた後 grill に残るのは腐った殻では」・A3「grill vs decisions で二重記録では」・D3「plan.md の畳んで消さないは append-only evidence か」を、この owner call が決着させる(答え: grill md は clean な土台・棄却理由は decisions・append-only evidence は decisions/narrative 側の役割)。
- 波及(全て doc): grill SKILL.md(description・パイプライン step2・作法・出力の置き場)+ reference/forge.md(統合 step の「引用して残す・畳んで消さない」)を新ルールへ。ivy reference/grill-genre.md は review 継承分に「review は settle→narrative 凍結が archival なので live 間は引用保持・grill md は逆に clean 保持」と分岐を明記(混同防止)。plan compile 段(reference/plan.md)は不変(完了 phase 知見→decisions は既に整合)。
- 適用(dogfood 実践): ivy _dev/grill/next-work.md を新ルールで clean 化 ── 決着(根 gate/幽霊ゲート)は簡潔な「決着済み(土台)」1ブロックに畳み、〈履歴〉行・派生元メモ・陳腐化した問い(E2「stage4a で止まり stage4 が残」は完全統合が landed 済みで前提消滅)を削除、open な戦略問い(B/C/D/E3/E4)は terse に保持。削除した内容の要旨は本 ADR と ivy decisions 2026-07-14 に残す。
- 保留中 ADR(直前・N体→main 一本/網羅→精度)とは直交(keep-delete 軸 vs 問い生成の主体軸)── skill-shape の一括整形で両方を同時に最終形へ寄せる。

## 2026-07-14 決着した問い木は archive へ ── grill の lifecycle を repo 構成に設計
- owner「決着したやつは archive にする。そういうように repo 構成を設計したい。grill skill でも明示して欲しい」。screenshot = grill 自身の _dev/grill/ に governance-5th-role.md(open)と yolo-stall.md(決着・plan 化済み)が同居、どちらが live か紛らわしいのが発端。
- 設計(lifecycle): live = `_dev/grill/<topic>.md`(clean 土台)→ 全問決着 + plan 化で settle → 問い木を `_dev/archive/grill/<topic>.md` へ移す(frozen history 役・global CLAUDE.md「archive = frozen history」・ivy が既に `_dev/archive/` を持つ慣例に乗せる)。plan は `_dev/plan/` に durable のまま残す(archive しない・TODO はここから切り出す)。これで `_dev/grill/` は「今 plan を磨くのに要る live な木」だけになる ── clean 土台 doctrine(2026-07-14)の物理的帰結。
- enact の所在: 契約は grill skill(SKILL.md 出力の置き場 + reference/plan.md「settle」節)。自動 enact は rika-chan doc-sync ── 既に決着問い木を plan/TODO へ畳む役なので、そこに archive 移動を足す(fold と同じ場所・複製しない)。手で settle した時はその場で移してよい。
- 適用: grill 自身の yolo-stall.md(決着・plan あり)を `_dev/archive/grill/` へ移動。governance-5th-role.md(全問 open)は live のまま。_dev は gitignore ゆえ on-disk 運用(commit に乗らない)。
- 波及: grill SKILL.md「出力の置き場」+ reference/plan.md「settle」節 + rika-chan reference/doc-sync.md に archive 移動を追記。global CLAUDE.md の役定義への昇格(grill lifecycle を全 repo doctrine に)は段階導入方針どおり Deferred(dogfooding 実測後)。

## 2026-07-14 plan.md の構成を built-in /plan と揃える(独自スキーマを持たない)
- owner「plan は自分自身にある /plan の出力する構成と完全に揃えて問題ない」。plan 出力は「実装 plan」という /plan と同種の生成物なので、grill が独自スキーマを維持する理由がない ── 目的/禁止線/受入基準/順序つき phase(すること・検証)は /plan がそのまま持つ形。
- 揃えるのは構成(format)で、過程の思想は依然 /plan と別(gate 先行・grill⇄plan 反復・durable な役 ── SKILL.md line 10 の2軸を明記)。grill が /plan に足すのは各 phase の「失敗時の代替」を先に書く点 + 「可逆なら止まらない」規則だけ ── これが yolo で走れる plan にする肝で、/plan には無い付加。
- 反映: reference/plan.md「plan.md の構造」節を「built-in /plan と同じ・独自スキーマなし」に書き換え、失敗代替は grill の付加として分離。SKILL.md line 10 に「過程の思想は違うが出力構成は /plan と同じ」を明記。

## 2026-07-14 grill の文章を平易化 + 問い木は「質問を見出し(Q)」に
- owner「grill の文章は全て、実装を完全に把握していない人でも理解できる粒度に(内部の造語を使わない)。あと今の grill md は見づらい ── 質問がどこにあるか分かりづらいので、見出し部分を Q にして欲しい」。
- 決定2つ:
  - (1) 出力の書式: 開いている問いは1つずつ `## Q<n>: <問い>` の見出しで立てる(バレットに埋めない)。見出しの下に選択肢・帰結・推奨を短く。決まったことは別節「決まったこと」へ分離。一目で質問の在り処が分かる形。
  - (2) 平易さ: grill が出す文章(問い木・chat)は中の作りを知らない人でも読める粒度。造語/内輪用語をそのまま使わず、要る時は初出でかみ砕く。
- 適用範囲(owner 裁定・AskUserQuestion): 出力は常に平易 + skill 本体も今回平易化。SKILL.md / reference(forge.md / plan.md)を書き直し ── gate→関門、forge→問いを鍛える、fan-out/cold context/durable/observable/settle 等の造語を平易語へ、または初出でかみ砕く形へ。AI が依拠する短い用語は初出のかみ砕きを付けて残す(精度を失わない範囲)。frontmatter description も平易化。
- 非適用: decisions(この記録簿)は past の記録なので書き換えない。過去 ADR 内の造語はそのまま(append-only)。
- 波及: SKILL.md 全面・reference/forge.md 全面・reference/plan.md 全面を平易版へ差し替え済み。dogfood 中の _dev/grill/ai-craft-skill.md を新書式(Q 見出し + 決まったこと節 + 平易)で書き直し、見づらさの実演修正とした。

## 2026-07-14 推し禁止 → 「推奨を添える(人が決める形で)」へ転換
- owner「grill って提案なしだっけ。なんか思っているのと違う。暗黙的なものや疑問点を私に聞くのが grill の本文だが、あと提案もして欲しい」。ズレの本丸は作法の「推し禁止」(推奨を出さない)で、owner はこれが要望と逆と感じた。
- 診断: grill の質問機能(AskUserQuestion で人に訊く)は今回も稼働していた。違和感は (1)推し禁止の doctrine と (2)全問決着後に一気に plan.md まで書き切った体感、の2点。owner 裁定(AskUserQuestion)で (1)=推奨を添える形へ緩和、(2)=現状維持(決着したら plan まで行く)。
- 決定: 「推し禁止・推奨を出さない・見解は明示的に問われた時だけ」を廃し、「推奨は添える(人が決める形で)」へ。各問いに選択肢+帰結を出した上で推奨1つ+理由を明示添付してよい(AskUserQuestion 先頭に "(Recommended)")。ただし推奨は問い・事実と分離し最終決定は常に人・「これは私の見立て」を毎回残す ── 遅い同意(中身を吟味せず"はい"で流す)の毒だけを避ける。事実と推奨を混ぜない規律は残す。
- global CLAUDE.md「Writing prompts for LLM executors」rule1(No prompt-induced bias)とは非抵触 ── あれは LLM 実行体へ渡す prompt の中立性の話。grill が人へ推奨を添えるのは対象が別(人の裁定を潰さない限り可)。
- 波及(doc のみ): grill SKILL.md パイプライン step1 + 作法節を新ルールへ更新済み。reference/forge.md は「推し」記述を持たないので無改修(絞る手順は不変)。durable plan yolo-stall.md の「推し禁止を壊さない」制約行は過去の実装記録として残置(本 ADR が supersede)。

## 2026-07-14 grill/ を durable な役に昇格しない ── 最小形(plan/ md のみ)で先に測る(governance-5th-role.md settle)
- P1-b dogfooding で governance-5th-role.md の根 gate(G1/G2/G5)を owner に通した。分岐は「今 doctrine を焼くか / 焼かずに最小形で先に測るか」。
- owner 決定(AskUserQuestion): 最小形で先に測る(defer)。grill/ を four-role governance の durable な役へ昇格させず、現行の `_dev/plan/<topic>.md` を置くだけの形で dogfooding を続け、「plain plan/ md で足りない」と実測で出た時に初めて役へ昇格を検討する。
- gate 作法との整合: 「正直な答えが drop/defer/もっと小さくならそこで止める」に従い、根 gate 決着で枝A-G(役の境界/plan↔TODO 二重ソース/陳腐化/repo-shape 波及/受入基準/ivy 固有/失敗分岐)は短絡 ── いずれも「役へ昇格する」前提の問いで、defer では発火しない。将来 build に転じた時に再度開く。
- 帰結: global CLAUDE.md 役定義と rika-chan repo-shape への焼き込み(P2 governance 大改修)は Deferred のまま、unblock trigger を「dogfooding で plain plan/ md が足りないと実測で出た時」に確定。巻き戻し費用ゼロの状態を保つ。
- lifecycle: 決着ゆえ問い木 governance-5th-role.md は `_dev/archive/grill/` へ。plan の実体は「最小形を維持し dogfooding で測る」で、独立した plan.md は起こさない(build 判断が出た時に初めて実装 plan を compile)。
- これは grill dogfood 第4本 ── 初めて owner が根 gate から答え main が畳んだ1周(P1-b の狙い)。産物が「defer で短絡」なので plan compiler の入力になる「詰めきった実装 plan 木」は生まれず、P1-a compiler のテスト入力は別途 build 系の木が要る。

## 2026-07-18 質問回数の不安を4点セットで実装(superdeepresearch 5サイクルの成果を forge へ)
- 発端: owner「grill の上位互換はないか。質問回数が少なくて不安」。上位互換は無い(外部の SDD ツール/brainstorming は spec パイプラインで、生の会話の迷いを種にする発火・関門・台帳接続を持たない)と確認。代わりに superdeepresearch の永続 vault(~/superdeepresearch/question-forging/、一次20本+実装2本、反証パス+kill-review 済み)で移植機構を継続探索し、最小4点セットに収束。
- 実装(reference/forge.md 全面 + SKILL.md 作法2行、doc のみ・git 可逆):
  (1) 検出ゲート(forge step 3): 問いにするかは確信でなく「帰結が変わる読みが2つ以上残るか」で決める。解釈を3-5個書き、ふるいで削り、別物だけ数える。根拠: 現行モデルは曖昧を検出しても既定では訊かない(2605.25284 ほか実測)ので引き金を外から立てる。確信という内観は当てにならない(2607.11881)。
  (2) 具体実例化(step 3 末): 分かれ目は抽象でなく各読みの一行実例を対称に並べて選ばせる。捏造が要るなら抽象に戻す。根拠: GATE 388人実測(2310.11589)+「バイアス注入禁止」則。generative-active-labeling donor を interpretation-count-gate へ merge。
  (3) 無条件の見落とし点検(step 2): 4軸(そもそも要るか/意図取り違え/触ってはいけない線/戻せない行動)は要望が単純でも毎回内部で当てる・表は見せない。clinical history-taking donor の miss-screen を silent-coverage-scan へ吸収。
  (4) 読み合わせ(新 step 4): 確信して問いにしなかった高影響の芯を数点だけ「こう受け取った、違えば直して」と戻す。問いでなく訂正窓。航空管制の復唱+TO-GATE の summarizer(2506.02827、ablation +2.12pt)。殺した publish-the-stop の再来を防ぐ guard 付き(今から乗る芯だけ・履歴なし・境界あり)。
  (5) 完了条件の出力としての問い数(step 5 + SKILL): 水増しも打ち切りもしない。訊きすぎは精度を下げる(2606.03135 の context pollution / PSER の over-asking harm)。
- kill-review で捨てた案: publish-the-stop(近傍から借用・記録簿化)KILLED / miss-screen 独立案は silent-coverage-scan へ MERGE / count-as-doneness は借用実測を hedge しドクトリン1行に DEMOTE。5案全採用は 2026-07-14 に殺したノイズ病の再輸入になるため。
- 見送り(整合): plan の節ごと承認(brainstorming 由来)は今回対象外(2026-07-14 裁定済み・質問回数と独立に測るため)。SKILL は2行だけ足し「長すぎる」懸念に配慮、詳細は forge へ。
- 監視(falsifier・次の実走で測る): 読み合わせが一度も訂正されないなら rubber-stamp = publish-the-stop の再来として外す。検出ゲートで質問数が逆に増える/実例化後も選択の後戻りが減らないなら、その手当てを外す。

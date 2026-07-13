# grill: ivy の次の作業 ── 非 grill backlog をどう畳むか

対象: 「次に何を、どの順で畳むか」。ivy の grill 役フォルダの第1本(dogfood)。forge = 3体 opus(gate/価値・ゲートの実状・順序と最小の一手)× main 統合。すべて open な問い ── owner が答えると答えを引用して残す(畳んで消さない)。推し無し。

## 根 gate ── そもそも「backlog から1項目選ぶ」が今の正しい問いか
- G1 STATUS.md は 2026-07-11 現在地で止まり、07-13 の大量決定(ADE 統合4段・IDE 全面改修・汎用刺し・grill 独立・全 repo 化・poll 自 origin)を一切反映していない(根拠: _dev/STATUS.md 冒頭「現在地(2026-07-11)」vs _dev/decisions.md 末尾が全て 07-13)。backlog を進める前に、先に STATUS を今へ焼き直すべきではないか。
- G2 TODO の各 blocker は 07-11 時点の地形に紐づく。07-13 の統合後もその gate は同じ形で残っているか、それとも幽霊(指す面が消えた)か(根拠: 3レンズ横断の指摘)。
- G3 この session の主要変更(ADE 統合・汎用刺し・grill skill・全 repo 化)が TODO Active に1項目も載っていない(根拠: _dev/TODO.md L7-16 に 07-13 系ゼロ)。「次に何を」の単一ソースが崩れていないか。

## 枝A 幽霊ゲート ── 撤去済みの面を磨いていないか(← G2)
- A1 ADE 残在庫の「タブ DnD ゴースト・floating panel 移動」は、ADE 画面分割が完全廃止・screen 概念が撤去途上の今、対象 UI がまだ存在するか(根拠: TODO / decisions「splitPane/moveTabToSplit 撤去」「screen 概念を最終的に撤去」)。
- A2 ADE 残在庫の「ports 検出・agent 設定」は撤去済みの右サイドバー(Ports/Agents)の在庫では(根拠: STATUS「右サイドバー撤去」)。
- A3 dogfooding-2「既定で ADE 経由に」の「ADE 経由」が指す面は、worker 起動が IDE の Workers 節/spawn へ移った今も同じか(根拠: decisions stage2/stage3)。
- A4 editorial 移行(旧様式3枚)は、ADE 統合で view の見せ方が Files ツリー経由へ変わった後も同じ移行対象か(根拠: decisions「Views 節撤去・Files ツリーから開く」)。

## 枝B owner 依存 vs 並行できる手(← G1)
- B1 review genre(P0)は「owner の刺し待ちのみ」。だが判定対象の1号 review 木は ivy でなく akatsuki repo 側(別ポート)にある ── 刺しが返らない真因は「どこで刺すか」自体が未決だからではないか(根拠: .ivy に review view ゼロ・TODO「akatsuki 判定の review 木」)。
- B2 本丸4問の凍結先 reference/review-genre.md がまだ存在しない ── 「答えても置き場が無い」症状ではないか(根拠: reference/ に grill-genre.md のみ)。
- B3 owner 依存の P0 を待って手が止まっていないか。owner 非依存で今すぐ動ける P1(test-forge live / 専用シェル ゼロ実装)と並行できるはず(根拠: 3レンズ)。

## 枝C 束ねられる gate(← G2/順序)
- C1 logic+mermaid・#fff token 化・editorial 移行 の3項目は全て同一 gate「次に logic view を焼き直す時」を共有 ── 1回の焼き直しで3つ同時に外せるのでは(根拠: TODO L9/L18/L22)。
- C2 その「焼き直し」を起こす動機は今あるか。logic-ade view は既に stale(旧 ADE を図示したまま)── 07-13 の ADE 統合を反映して焼き直す必要が現に生じている(根拠: decisions「logic-ade は stale」)。
- C3 #fff の COLOR_NO_LITERAL(warn)は毎 rebake で4 live view を surface し続ける ── 焼き直し待ちにせず今 token 化する方が「観測を鈍らせる恒常ノイズ」を消せる、安く外せる gate では(根拠: TODO L22)。

## 枝D 最小の一手・価値の再評価(← G1)
- D1 test-forge live 全周(P1)は機械オラクル4判定が実射検収済みで残りは「実 ADE 1本」だけ ── bug-hunt が未明に完走したのと同型なら、統合したての ADE を live 検証する最小の一手として即畳めるのでは(根拠: TODO L12)。
- D2 token 削減 lever 分析(P2)の一次データ token-ledger.jsonl は 2026-07-08 の1晩11行で以後追記ゼロ・既に「cache 読取が支配項」と数字が出ている ── データ欠如と既知で、分析の観測成果は既知を超えるか(根拠: decisions「cache 読取が支配項」・ledger の ts 分布)。
- D3 専用シェル(P1)はゼロ実装(コマンド1行は既記載)── 他作業と完全並行できる最小の一手なのに、なぜ Active 中位に留まるか(根拠: TODO L14)。
- D4 behavior-lock(P2)の真の gate は「test-forge 完了」か「実移行在庫が出た時」か ── 現に ivy に実移行在庫が無いなら Deferred では(根拠: TODO L13 の二重 trigger)。

## 枝E この session を settle する(← G3)
- E1 07-13 の大量 workbench 変更は decisions には積まれたが STATUS/narrative に畳まれていない ── 動いたままの面(全 repo 化・poll 自 origin・md レンダ既定・ADE 統合)を settle する必要はないか(根拠: decisions 末尾 vs STATUS 07-11)。
- E2 ADE 統合は stage4a で止まり stage4(screen 概念撤去・1シェル化)が「残」 ── 次に畳むのは stage4 完了か、半端な併存のまま他を進めるか(根拠: decisions「stage4a」残 stage4)。
- E3 全 repo 化・poll 自 origin で運用モデルが「ivymee=1 workspace・宛先=セッション=server」に変わった ── reference/aggregation.md のポート台帳・onboarding の追従が残っていないか(根拠: decisions 07-13 vs STATUS ポート台帳)。
- E4 汎用刺しの残り(view iframe を範囲選択ベースに載せ替え → Views 枠+strike-layer node 刺しを畳む)は段階順で保留 ── これを先にやると一括で畳める順序依存が backlog に明示されているか(根拠: decisions「汎用刺し第一段」残)。

## 派生元メモ(履歴)
- 発端: owner「grill 以外の todo をやろう。まずは /grill してからでは」→ 私が「どの非 grill todo か」で止まっていた決定を grill にかけた(grill→plan→todo の設計どおり)。
- forge 3レンズ(gate/価値・ゲートの実状・順序と最小の一手)の統合。重複は畳んだ。
- 強い共通発見: STATUS/TODO が 07-11 で止まり、多くの gate が 07-13 の統合で消えた面を指す幽霊。だから「backlog から1項目選ぶ」前に、ドキュメント追従(STATUS 焼き直し・TODO 再整合)が先、というのが根 gate の含意。
- settle 条件: 根 gate(G1-G3)が決着し、owner が「まず何を」の終端判断を下した時。決めた進め方は plan/ へ、知見は decisions へ。

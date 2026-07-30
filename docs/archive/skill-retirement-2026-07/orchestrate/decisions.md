# orchestrate — decisions

## 2026-07-15 ADE廃止後の再設計: delegate-first Claude subagent loop
- 現在の前提: ADEは廃止済み。ClaudeのAgent toolとnative worktree isolationだけを使う。Codex版との同期はこの変更のscope外。
- mainの役割を要件・分解・owner割当・判断・検算・受入へ限定し、製品コード・テスト・成果物の実装と修正を禁止した。並列化できない単独taskもworkerへ渡す。
- 全write taskを `implementer -> fresh reviewer -> owner/fixer -> fresh re-review` に通す。workerのDONEは完了条件でなく、diff・artifact・validationの受入をもってdoneとする。
- task stateを `pending|in_progress|review|done|blocked` とし、BLOCKEDはcontext追加、再分解、replacement、main判断後の再委譲へrouteする。mainが救済実装する経路は持たない。
- 旧ADRは当時の経緯として以下に保持するが、ADE・4-15体固定・main引取エスカレーションは現在ルールではない。

## 2026-07-11 創設: ivy ADE 基盤の起動 skill + /implement 完全統合
- 経緯: ivy に ADE worker 基盤(daemon/worktree/preamble/guard/idle-trigger 回収)はあるが、それを起動する skill が無く「任意ゴールを分解して worker に配り倒す前口上」が欠けていた(owner 観察「基盤はあるが skill がない」)。
- 構成: 新 skill 1つ(/orchestrate)。分解(4-15体)→ タスクごとに git worktree を立てるか否かを判断 → 2枝(立てる=ADE worktree worker / 立てない=会話内 subagent)→ 回収 → 統合。機構は複製せず ivy を一次記述として辿る(ivy 単体完結を崩さない)。
- /implement を完全統合し廃止(owner 決定): worktree の有無が /implement(会話内)と ADE(worktree worker)を分ける唯一の軸だったので、実行委譲を単一入口に。旧 /implement の worktree なし枝を 3b/4 に吸収。実行体 implementer agent(sonnet 固定)は存置し呼び出し元表記を orchestrate へ更新。global CLAUDE.md「Execution delegation goes through /orchestrate」がこの入口を指す。
- model 方針: どちらの枝でも agent は opus(judgment)/ sonnet(機械実行)固定・session 継承禁止・Fable 不可。
- 隣接手段との境界: Workflow tool = 決定論 in-context fan-out(worktree なし・揮発)。hone/teardown = 名指し typed 保守。orchestrate = ゴールから分解する一般 dispatch。

---
以下は旧 /implement 創設時の ADR を継承(過去の判断は書き換えない・機構は orchestrate の worktree なし枝として存続)。

## 2026-07-06 創設: skill 駆動の実行委譲(自動ルーティング不採用)
- 経緯: /agents ウィザード廃止を機に「skill の一部作業を agents に置換できるか」を検討。zeitgeist で探索(公式 docs / Anthropic 3分離ハーネス / dotfiles 実物 / 運用体験談)した上で設計。
- 構成: skill 1つ(/implement) + agent 1枚(~/.claude/agents/implementer.md, sonnet 固定)。5役割スターターパックは不採用 — planner/explorer は組み込み Plan/Explore、reviewer/verifier は /code-review・/verify skill と重複するため。
- 配線は skill 駆動、description 自動発火は不採用: 自動委譲は確率的で「plan 承認後に必ず executor に渡る」を保証できない。決定論にできる部分(いつ・何を・検算)は skill の手順に、実行体の仕様(tools 制限・model・返り値形式)は agent .md に置く。zeitgeist の「網羅はスクリプト、判断はLLM」と同型。
- model は frontmatter で sonnet 固定、main に選ばせない: implementer に渡るタスクは定義上 judgment を絞り切った写経で、モデル階層は役割の性質。エスカレーションは「賢いモデルに上げる」ではなく「委譲をやめて main が引き取る」— 中間段を作ると main がそこに判断を捨てる。
- test-runner agent は見送り(won't do ではなく未採択): authoring 主体の作業に常設の意味が薄い。テストは skill 手順 4 で Bash 直叩き+要点抽出で足りる。反復して重くなったら再検討。
- 検算は main: agent の要約は cross-file の設計判断を落とす(context loss)。書く=agent、検算=main が diff を現物で読む。

## 2026-07-06 初運用(throughline poll 化、2ステップ委譲): 成功。仕様書きの学び1点
- 2ステップとも BLOCKED なしで DONE、仕様逸脱なし。検算(diff 現物・逐語一致・E2E)で問題なし。
- 学び: 仕様に書く確認コマンドは、編集で挿入する文言自身に誤マッチする grep を避ける(例: `<script>` を数える grep がコメント内の同語を拾った)。アンカー付き(`^<script>`)か構造ベースの確認を書く。

## 2026-07-06 手順3の緩和: 移植・コピー主体のステップは byte 比較で検算してよい
- 初運用の振り返りから。Step A の検算で 130 行の diff を目で全文読んだが、中身は main が直前に移植元で読んだコードのコピーで、機械突き合わせの方が確実かつ安い。手順3に「移植・コピー主体は移植元との byte 比較でよい(それも現物照合)。判断を許した書き換え部分だけ目で読む」を追記。
- 委譲の損益も記録: 今回の2ステップ委譲は総トークンでは非節約(sonnet 約96k は main 直編集なら不発生)。得たのは main 文脈の清潔さと単価差。/implement が総量でも得になるのはステップ数が多い・出力がうるさい・並列が効く時。繰り返す機械作業は agent でなくスクリプト化が正解(throughline/scripts/rebake.py が実例)。

## 2026-07-17 yolo split off; Iron Law aligned to delegation-is-for-breadth
- Owner observation: saying "yolo / run it end-to-end nicely" fired this skill's 5-agent pipeline (implementer, fresh reviewer, fixer, re-reviewer, final reviewer), which is structurally slow for sequential work: cold-context arrival tax times agent count, serial review chain, and the ban on main making small fixes. The 2026-07-06 entry had already measured token non-savings on a 2-step delegation.
- yolo moved to a thin standalone /yolo skill: run an agreed goal to completion without confirmation, main implements directly, stop only on irreversible actions or plan holes, finish with an e2e check and a faithful report. The yolo trigger sentence was removed from this skill's description.
- Iron Law loosened to match DESIGN-OPINIONS "delegation is for breadth": the forced delegation of sequential/single tasks was deleted; delegation criteria are now breadth, parallel-effective independent implementation, and noisy-output work. Review weight is now proportional: fully-specified mechanical tasks accept on main's diff check alone, without a fresh reviewer.
- Grilled 2026-07-17: tree frozen at _dev/archive/grill/reshape.md, plan at _dev/plan/reshape.md.

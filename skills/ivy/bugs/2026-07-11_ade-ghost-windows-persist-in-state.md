# ADE: 過去セッションのゴースト窓が消えず残り続ける

- 症状: 過去セッションで作った worktree worker の窓(sidebar 行+タブ)が、その worktree を adopt/cleanup した後も ADE に出続け、消せない。owner screenshot 2026-07-11 で6窓のうち5つが死んだ残骸(worktree dir 消失・tmux だけ生存)、1つだけ別 repo の生きた worker。
- 機構: stateSnapshot が `terminals: termList` を無条件で返していた。has-session の亡霊掃除は agentStates(watch_idle の偽起床対策)にしか効かず、terminals 一覧そのものは生死を問わず全部返す。tmux が生きていても worktree dir が消えていれば worker は隔離を失っており、もう働けない残骸だが、それも窓として描かれ続けた。
- 修正: stateSnapshot で terminal ごとに生死を判定して filter。生 = tmux has-session が通る AND (worktree 隔離でない OR worktree dir が実在する)。worktree は台帳 set より前に必ず git worktree add されるので(runtime.ts)、「dir 無し=隔離解除=残骸」と断定でき、生きた worker(dir 在り)を誤落とししない。agentStates の prune も同じ生死表に一本化。
- 検証: CDP で :8090/ivy を実駆動。daemon 再起動後 terminals が 6→1(worktree 実在の生 worker だけ残り、worktree 消失の5残骸は消えた)。ブラウザ再読込で sidebar のゴースト worker 行が消え、生 worker 1行だけ残ることを実測。
- 教訓: 一覧を返す read は「台帳に在る」と「今も生きている」を必ず分ける。台帳(terminals.json)は spawn 時の記録で、生死は OS の観測(tmux has-session・worktree dir 実在)でしか分からない。filter を state の入口に置き、UI 側の各描画に散らさない。
- 残: filter は state 応答から隠すだけ ── 残骸の tmux/ttyd プロセスは生き続ける(窓には出ない)。実プロセスの reap は破壊的操作なので別途 owner 承認で。

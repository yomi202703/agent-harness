# ADE: /state が死んだ tmux の亡霊 handle を「生きた permission 待ち」として残し続ける

- 症状(main の実測): GET /api/ade/state が返す agents に、対応する tmux セッションが既に死んでいる handle が残り続ける。実測時、state は w4・w6〜w15 を state="permission"・event="Notification" として列挙したが、`tmux has-session -t ivy-ade-w4`(および w6〜w15)は全て失敗=セッション消滅済み。実 tmux があったのは w1/w2/w3/w5 のみ。10体前後の「死んだ worker」が承認待ちの生きた agent として state に居座っていた。
- 機構:
  - agentStates は hook イベントでのみ更新される揮発 Map(`ade/server.ts:161`)。EVENT_STATE(`ade/server.ts:162`)が Notification→'permission'・Stop→'waiting' を対応づけ、/hook 受信時に `agentStates.set(handle, {...at: Date.now(), event})` する(`ade/server.ts:746`-`747`)。
  - GET /state の組み立て(`ade/server.ts:412` の `agents: [...agentStates.values()]`)は Map をそのまま吐くだけ ── tmux 生存(has-session)との突合=reconciliation が一切無い。terminals の state 注記も同じ Map を素で引く(`ade/server.ts:542` の `agentStates.get(handle)?.state ?? 'idle'`)。
  - agentStates は `.set` されるだけで `.delete` される箇所が server.ts のどこにも無い(grep 済み ── set は 747 の1箇所のみ)。よって clean な cleanup を経ず(別 session の kill・crash・PC 再起動等で)tmux が死ぬと、最後に届いたイベント状態が Map に永久残留する。
  - 生存判定の道具自体は既に在る(`ade/runtime.ts:29` `tmuxAlive` = `tmux has-session`)が、/state の agents 組み立てには使われていない。
- 影響:
  - sidebar が死んだ worker を「生きた permission 待ち」として見せ続ける。
  - 回収ループ(idle-trigger)の前提「daemon 上の agent は triage 対象」が、二度と idle('waiting')遷移も通常 cleanup もされない orphan によって崩れる ── 亡霊は永遠に permission のまま triage キューを汚す。
  - watch_idle の baseline も亡霊分ぶん膨らむ。
- 根因: /state 組み立て時に agent handle の liveness reconciliation が欠如している。agentStates は「event 到着=生存の実測」という揮発前提で設計されているが(`ade/server.ts:158` 付近のコメント)、tmux が非 clean に死ぬと最後のイベント状態が真実として残り続け、揮発前提が破れる。
- 修正の方向性(候補・未実装 ── 妥当性は要検討): (a) /state の agents 組み立て時に各 handle を `tmux has-session` と突合し、死んだ handle を落とす(runtime.ts の tmuxAlive を流用)。(b) last-event(at)からの経過時間で stale を落とす。(a) は正確だが N 回の tmux 呼び出しコスト、(b) は安いが長考 worker を誤って落とす risk ── どちらが妥当かは要検討。
- 修正(2026-07-10 昼): stateSnapshot(ade/server.ts)に liveness reconciliation を実装 ── terminals.json に無い handle は即 drop、あるものは `tmux has-session -t =<sess>`(=で完全一致)突合で死んだ handle を agentStates から delete。候補 (b) stale-drop は長考 worker 誤 drop の risk で不採用。実射: 台帳無しの亡霊(ghost-test)を /hook 注入→/state から消える・実在 w4→残る。この修正の直前、実運用でも本 bug が watch_idle を w4〜w15 の12 handle で偽起床させ(実在は w4 のみ)、影響欄の記述が実測で裏付けられた。

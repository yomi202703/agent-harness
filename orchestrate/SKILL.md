---
name: orchestrate
description: 任意のゴールを渡すと、main が指揮者になって subagent(下限4・上限15体)に分解配布し、回収して統合する駆動ループ。タスクごとに git worktree を立てるか否かを判断し、立てる=ADE worker(隔離 worktree・覗き窓・idle-trigger 回収)、立てない=会話内 subagent(判断を絞り切ったタスクを in-context 実行)へ振り分ける router。ivy の ADE 基盤(daemon/worktree/preamble/guard/回収)を、workbench 全体を積まず・plan 不要で起動する前口上。owner が「worker に分解して配って進めて」「ADE で回して」等、実装ゴールをまるごと投げた時に発火。
---

これは ivy の ADE 基盤の起動 skill。機構(daemon・worktree・preamble・guard・口)は ivy が一次記述で持つ ── ここでは複製せず、「ゴール → 分解 → 配る → 回収 → 統合」の駆動ループだけを担い、機構詳細は ivy のパスへ送る。

## いつ使う(隣接手段との境界)
- この skill = 任意の分解可能なゴールを subagent に配り倒す一般 dispatch の前口上。第一の判断は「worktree を立てるか否か」で、それが下の2枝へ振り分ける。owner が言った「subagent に作業させまくる」はこれ。
- worktree を立てる枝 = ADE worktree worker。過程が覗き窓に出る durable な実行。
- worktree を立てない枝 = 会話内 subagent(Agent tool)。互いに素で判断を絞り切ったタスク全般をここへ配る(書く仕事も読む仕事も)── plan の事前承認は要らない。承認済み plan step の実行委譲はその一例で、その時は implementer に投げる。global CLAUDE.md「Execution delegation goes through /orchestrate」がこの入口を指す。
- Workflow tool = 決定論的な in-context fan-out(pipeline/parallel・揮発 subagent・worktree なし)。research/review/migrate の型。ループ/条件分岐を決定論で回したい時。
- `rika-chan`/`teardown` 等 = 名指しで typed 保守 agent を配る。保守目的はそちら。
- 迷ったら global CLAUDE.md の既定に従う: 分解可能な実装は配る(=この skill)。main 直に残すのは3つだけ ── 生きたサービスの操作・owner の枠に近い判定(PII 等)・adopt/統合。

## 前提を立てる(worktree 枝を使う時・なければ立てる・立っていれば触らない)
- ADE daemon(:8123): `GET http://localhost:8090/api/ade/state` を叩けば proxy が detached spawn で自動常駐化する。:8090 が落ちていれば先に `sh ~/.claude/skills/ivy/.ivy/serve.sh`。
- 回収の起床: `sh ~/.claude/skills/ivy/scripts/watch_idle.sh` を harness 追跡の background task で張る(nohup 切り離しは exit が沈黙する)。これが無いと worktree 枝のループが回らない ── worker がターンを終えても main が起きない。main が2 session 以上並走するなら spawn に `owner` tag を付け `OWNER=<tag> sh .../watch_idle.sh` で張る。
- worktree なし枝(会話内 subagent)だけなら daemon/watcher は不要 ── Agent tool の返りで直接起きる。
- 資材が untracked なら先に commit してから配る(worktree は現 HEAD が base)。「untracked だから main 直」は理由にしない。

## 駆動ループ
1. 分解 ── ゴールを worker タスクに割る。下限は4体で固定(3以下は分解して配る割に合わない ── その粒度なら配らず main 直で足りる)、上限は15体(Agent/ADE の同時実行上限 min(16, cores-2) に収める)。4体に届かないなら分解の粒度を見直す(もっと細かく割れないか)か、割れないなら main が直接やる。割り方は3つ(ivy「並列の使い分け」): ①互いに素な別作業 ②A/B 検証(変数だけ変えて並走) ③観点分担の調査。同一課題の競争は例外。同じファイルに触る/依存があるタスクは並列化せず順に。
2. worktree 判断(タスクごと)── 各タスクで「git worktree を立てるか否か」を判断し、下の2枝へ振り分ける。
   - 立てる → ADE worktree worker。条件: ①複数 worker が同時にファイルを書き換える(隔離しないと衝突) ②owner の覗き窓で過程を見せたい durable な実行 ③長めの自律走行・実イテレーション。
   - 立てない → 会話内 subagent(Agent tool)。条件: ①書かない仕事(観点分担の調査・read/探索) ②互いに素で短く・判断を絞り切った編集/実行(plan step に限らず・判断が済んでいれば足りる)。衝突しないなら worktree の設営コストを払わない。
   - agent のモデルはどちらの枝でも opus か sonnet に固定(judgment=opus / 機械実行=sonnet)── session モデルを継承させない・Fable agent は不可。
3a. 配る(worktree 枝)── `POST /api/ade/spawn {repoRoot, prompt, permissionMode, model?, worktreePath?, spec?, owner?}`。prompt に書くのは タスク固有の目的・対象・固有の縛り・受入条件 だけ(worktree 規約と生きたサービス禁止線は canonical preamble を daemon が自動前置する)。実装計画は書かない(worker が立てる)。既定モデルは opus。収束型タスク(総数不明の探索: bug hunt・doc-drift 突合・sweep)は完了の上限句を per-task spec に必ず書く(「2連続で新規ゼロ、または N ラウンドで打ち切り」)── 無いと枯渇と諦めを差分から見分けられず stall 誤検知される。
3b. 配る(worktree なし枝)── Agent tool で subagent(subagent_type は implementer〔仕様を絞り切った実装〕/ Explore〔調査〕/ general-purpose)に投げる。model は opus/sonnet を明示。互いに素なら1メッセージに複数 tool use で同時起動する。渡す prompt は仕様を全文入れる(agent は会話文脈を見られない)── 判断を絞り切ったタスクだけを渡す(plan step でも単発の仕様でもよい)。
4. 回収 ── 枝で異なる。
   - worktree 枝(idle-trigger の三択): watch_idle が新たに 'waiting' へ落ちた worker で main を起こす。(a) `sh ~/.claude/skills/ivy/scripts/triage_gate.sh <worktree>` で repo の green gate を流し、(b) `/api/ade/transcript`(会話)と `/api/ade/agentdiff`(worktree 差分)を現物で読む ── agent の要約を検算の根拠にしない ── (c) 三択で捌く: 成果を採る(統合へ)/ 追加指示(`/api/ade/steer` で working へ戻す)/ 出力末尾の詰まり・質問に答える。真に owner 枠の判断なら ivy の decision 木に問いを育て(grill 作法)、owner の刺しを watch_strikes で受けて畳んでから worker へ返す。stall(working のまま既定30分無イベント)でも watch_idle は別文面で起こす。
   - worktree なし枝: subagent の返りごとに触ったファイルの diff を現物で読む(要約を根拠にしない)。BLOCKED なら仕様を更新して再委譲、答えが設計判断ならそのステップを main が引き取る。
5. 統合 ── worktree 枝は diff を現物で読んでから `POST /api/ade/adopt {handle|worktreePath|taskId}`(parent へ no-ff merge)→ `POST /api/ade/cleanup {handle}`。採用時の統合テストは main の仕事(worker に生きたサービスを触らせない)。spawn/adopt/cleanup は ~/.ivy-ade/worker-ledger.jsonl に自動記録。全枝の完了後、repo にテスト/build/lint があれば回して要点だけ拾う。

## 収束型の特殊関所(該当時だけ足す)
- bug-hunt を配る: 発見に「未改変 base で走る PoC」を必須化し、回収前に `sh .../scripts/repro_gate.sh` を triage_gate と AND。加えて反証専任 verifier(別 opus worker・`templates/verifier-prompt.md`)を立て、upheld かつ PoC pass の時だけ adopt。詳細は ivy SKILL.md「bug-hunt を配る時」。
- test-forge を配る: 提出テストに変異オラクルを課し `sh .../scripts/mutate_gate.sh` を AND。反証専任 mutant-adversary(`templates/mutant-adversary-prompt.md`)を立て、upheld かつ変異 kill≥閾値の時だけ adopt。詳細は ivy SKILL.md「test-forge を配る時」。

## 一次記述(複製しない・辿る)
- ADE 口の一次記述 = ivy `templates/ivy-serve.py` 冒頭(/api/ade/* proxy)+ `ade/README.md`(daemon 二階建て)。
- 運用作法の一次記述 = ivy `SKILL.md`「ADE 画面」節(配り方・回収・並列の使い分け・harness 運用規約)。
- ade/ を編集したら daemon を kill(`kill $(cat ~/.ivy-ade/daemon.pid)`)── 常駐が古いコードを握る。

## 記録
- 重要な判断は配布先 repo の decisions に記録する(model×harness の効果測定は worker-ledger が持つ)。ゴール完了は STATUS に一言。号令を待たず、doc 更新と commit を同一化する。

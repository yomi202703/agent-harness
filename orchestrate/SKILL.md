---
name: orchestrate
description: 任意のゴールを渡すと、main が指揮者になって ADE worker(git worktree に隔離した並列 subagent)に分解配布し、idle-trigger で回収して統合する駆動ループ。ivy の ADE 基盤(daemon/worktree/preamble/guard/回収)を、workbench 全体を積まず・plan の事前承認も要らずに起動する前口上。owner が「分解して worker に配って進めて」「ADE で回して」等、任意の分解可能な実装をゴールごと投げた時に起動する。
---

これは ivy の ADE 基盤の起動 skill。機構(daemon・worktree・preamble・guard・口)は ivy が一次記述で持つ ── ここでは複製せず、「ゴール → 分解 → 配る → 回収 → 統合」の駆動ループだけを担い、機構詳細は ivy のパスへ送る。

## いつ使う(隣接手段との境界)
- この skill = 任意の分解可能なゴールを ADE worktree worker に配り倒す。過程が覗き窓に出る durable な実行。owner が言った「subagent に作業させまくる」はこれ。
- `/implement` = 承認済み plan の1ステップを in-context の implementer に投げる(worktree なし)。先に plan が要る時はそちら。
- Workflow tool = 決定論的な in-context fan-out(pipeline/parallel・揮発 subagent・worktree なし)。research/review/migrate の型。書かない調査や検証だけならこちら。
- `hone`/`teardown` 等 = 名指しで typed 保守 agent を配る。保守目的はそちら。
- 迷ったら global CLAUDE.md の既定に従う: 分解可能な実装は ADE(=この skill)。main 直に残すのは3つだけ ── 生きたサービスの操作・owner の枠に近い判定(PII 等)・adopt/統合。

## 前提を立てる(なければ立てる・立っていれば触らない)
- ADE daemon(:8123): `GET http://localhost:8090/api/ade/state` を叩けば proxy が detached spawn で自動常駐化する。:8090 が落ちていれば先に `sh ~/.claude/skills/ivy/.ivy/serve.sh`。
- 回収の起床: `sh ~/.claude/skills/ivy/scripts/watch_idle.sh` を harness 追跡の background task で張る(nohup 切り離しは exit が沈黙する)。これが無いとループが回らない ── worker がターンを終えても main が起きない。main が2 session 以上並走するなら spawn に `owner` tag を付け `OWNER=<tag> sh .../watch_idle.sh` で張る。
- 資材が untracked なら先に commit してから配る(worktree は現 HEAD が base)。「untracked だから main 直」は理由にしない。

## 駆動ループ
1. 分解 ── ゴールを worker タスクに割る。割り方は3つ(ivy「並列の使い分け」): ①互いに素な別作業 ②A/B 検証(変数だけ変えて並走) ③観点分担の調査(書かない仕事は worktree 不要・会話内 subagent で足りる)。同一課題の競争は例外。同じファイルに触る/依存があるタスクは順に。
2. 配る ── タスクごとに `POST /api/ade/spawn {repoRoot, prompt, permissionMode, model?, worktreePath?, spec?, owner?}`。prompt に書くのは タスク固有の目的・対象・固有の縛り・受入条件 だけ(worktree 規約と生きたサービス禁止線は canonical preamble を daemon が自動前置する)。実装計画は書かない(worker が立てる)。既定モデルは opus ── agent に session モデルを継承させない(Fable agent は不可・judgment=opus / 機械実行=sonnet)。収束型タスク(総数不明の探索: bug hunt・doc-drift 突合・sweep)は完了の上限句を per-task spec に必ず書く(「2連続で新規ゼロ、または N ラウンドで打ち切り」)── 無いと枯渇と諦めを差分から見分けられず、stall 誤検知される。
3. 回収(idle-trigger の三択)── watch_idle が新たに 'waiting' へ落ちた worker で main を起こす。起きたら: (a) `sh ~/.claude/skills/ivy/scripts/triage_gate.sh <worktree>` で repo の green gate を流し、(b) `/api/ade/transcript`(会話)と `/api/ade/agentdiff`(worktree 差分)を現物で読む ── agent の要約を検算の根拠にしない ── (c) 三択で捌く: 成果を採る(統合へ)/ 追加指示(`/api/ade/steer` で working へ戻す)/ 出力末尾の詰まり・質問に答える。真に owner 枠の判断なら ivy の decision 木に問いを育て(grill 作法)、owner の刺しを watch_strikes で受けて畳んでから worker へ返す。stall(working のまま既定30分無イベント)でも watch_idle は別文面で起こす。
4. 統合 ── diff を現物で読んでから `POST /api/ade/adopt {handle|worktreePath|taskId}`(parent へ no-ff merge)→ `POST /api/ade/cleanup {handle}`。採用時の統合テストは main の仕事(worker に生きたサービスを触らせない)。spawn/adopt/cleanup は ~/.ivy-ade/worker-ledger.jsonl に自動記録。

## 収束型の特殊関所(該当時だけ足す)
- bug-hunt を配る: 発見に「未改変 base で走る PoC」を必須化し、回収前に `sh .../scripts/repro_gate.sh` を triage_gate と AND。加えて反証専任 verifier(別 opus worker・`templates/verifier-prompt.md`)を立て、upheld かつ PoC pass の時だけ adopt。詳細は ivy SKILL.md「bug-hunt を配る時」。
- test-forge を配る: 提出テストに変異オラクルを課し `sh .../scripts/mutate_gate.sh` を AND。反証専任 mutant-adversary(`templates/mutant-adversary-prompt.md`)を立て、upheld かつ変異 kill≥閾値の時だけ adopt。詳細は ivy SKILL.md「test-forge を配る時」。

## 一次記述(複製しない・辿る)
- ADE 口の一次記述 = ivy `templates/ivy-serve.py` 冒頭(/api/ade/* proxy)+ `ade/README.md`(daemon 二階建て)。
- 運用作法の一次記述 = ivy `SKILL.md`「ADE 画面」節(配り方・回収・並列の使い分け・harness 運用規約)。
- ade/ を編集したら daemon を kill(`kill $(cat ~/.ivy-ade/daemon.pid)`)── 常駐が古いコードを握る。

## 記録
- 重要な判断は配布先 repo の decisions に記録する(model×harness の効果測定は worker-ledger が持つ)。ゴール完了は STATUS に一言。号令を待たず、doc 更新と commit を同一化する。

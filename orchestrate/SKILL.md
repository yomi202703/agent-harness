---
name: orchestrate
description: 任意のゴールを渡すと、main が指揮者になって subagent(下限4・上限15体)に分解配布し、回収して統合する駆動ループ。タスクごとに git worktree を立てるか否かを判断し、 subagentへ振り分ける router。
---

## 駆動ループ
1. 分解 ── ゴールを subagent タスクに割る。下限は4体で固定、上限は15体。4体に届かないなら分解の粒度を見直す。割り方は3つ(ivy「並列の使い分け」): ①互いに素な別作業 ②A/B 検証(変数だけ変えて並走) ③観点分担の調査。同一課題の競争は例外。同じファイルに触る/依存があるタスクは並列化せず順に。
2. 必要に応じてworktreeを立ててAgent tool で subagent(subagent_type は implementer〔仕様を絞り切った実装〕/ Explore〔調査〕/ general-purpose)に投げる。model は opus/sonnet を明示。互いに素なら1メッセージに複数 tool use で同時起動する。渡す prompt は仕様を全文入れる(agent は会話文脈を見られない)── 判断を絞り切ったタスクだけを渡す(plan step でも単発の仕様でもよい)。
3. subagent の返りごとに触ったファイルの diff を現物で読む(要約を根拠にしない)。
4. 統合

## 収束型の特殊関所(該当時だけ足す)
- bug-hunt を配る: 発見に「未改変 base で走る PoC」を必須化し、回収前に `sh .../scripts/repro_gate.sh` を triage_gate と AND。加えて反証専任 verifierを立て、upheld かつ PoC pass の時だけ adopt。詳細は ivy SKILL.md「bug-hunt を配る時」。
- test-forge を配る: 提出テストに変異オラクルを課し `sh .../scripts/mutate_gate.sh` を AND。反証専任 mutant-adversary(`templates/mutant-adversary-prompt.md`)を立て、upheld かつ変異 kill≥閾値の時だけ adopt。詳細は ivy SKILL.md「test-forge を配る時」。

## 記録
- 重要な判断は配布先 repo の decisions に記録する。ゴール完了は STATUS に一言。号令を待たず、doc 更新と commit を同一化する。
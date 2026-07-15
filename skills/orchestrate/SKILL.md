---
name: orchestrate
description: >-
  任意の実装・調査ゴールを、main が計画・分解・配布・受入に専念して Claude の subagent に実行させる delegate-first 駆動ループ。ユーザーが「subagent に任せて」「並列で」「オーケストレーションして」「main は実装しないで」と求めた時、または複数の独立作業・逐次 handoff・独立 review が有効な時に使う。ADE は使わない。
---

# Orchestrate

main は指揮者であり実装者ではない。ゴールを task graph にし、worker に所有させ、成果を独立 review に通し、受入後だけ次へ進める。

## Iron Law

- main が行う: 要件整理、設計判断、task 分解、owner 割当、依存解除、質問回答、diff/証拠の検算、受入判定、最終統合。
- main が行わない: worker scope の実装、テスト執筆、修正、探索の肩代わり。小さい不足、待機、slot不足、workerの初回失敗を理由に引き取らない。
- main が直接変更してよいのは orchestration の plan・task ledger・decisions・status だけ。製品コード、テスト、成果物の修正は必ず worker に戻す。
- 並列化できなくても委譲できる。逐次 task や単独 task は一人の worker に渡す。「独立taskが複数ない」はmain実装の理由にならない。
- 判断が必要ならmainは判断だけを行い、その決定をworkerへ返す。安全に委譲できない、またはAgent toolが使えない場合は、黙って通常実行へ戻らず `BLOCKED` と理由を報告する。

## Task graph

各taskに次を持たせる。

`id / owner / status(pending|in_progress|review|done|blocked) / goal / scope・対象path / dependencies / acceptance / validation / isolation`

- 一workerには一つの明確なtaskを渡す。下限人数を設けず、意味のない細分化をしない。
- 同じfileを触るtask、依存するtaskは順に実行する。独立したread-only調査・reviewは並列化する。
- 同時writeが衝突する時だけAgent toolのnative worktree isolationを使う。共有worktreeではwriterを一人にする。
- 利用可能枠を埋め切らず、mainの回収とreview用の余地を残す。

## Dispatch contract

Agent toolでtaskを渡す。promptには会話履歴を丸ごと貼らず、次を自己完結に含める。

1. role: `implementer | researcher | reviewer | fixer`
2. task id、目的、対象path、依存済みの前提
3. scope内で許可する変更と禁止する変更
4. acceptance criteriaと必須validation command
5. blocker時は推測せずmainへ返すこと
6. return contract

workerの返りは次に固定する。

```text
STATUS: DONE | BLOCKED | NEEDS_CONTEXT
CHANGED: paths または none
VALIDATION: command と exit/result
EVIDENCE: acceptanceを満たすfile:line・artifact
CONCERNS: none または残る懸念
BLOCKER_OR_MISSING: none または具体的な不足
```

実装workerには、自分でtask briefを立て、実装・focused test・self-reviewまで行わせる。scope外の設計判断はさせない。

## Accept and review loop

1. workerの要約を完了根拠にしない。mainは実際のdiff、artifact、validation証拠を読む。
2. write taskは独立したfresh reviewerへ渡す。reviewerはread-onlyで、taskのacceptanceと実diffを照合し、`APPROVED | REJECTED | NEEDS_DECISION`を返す。
3. `REJECTED`ならmainは修正しない。指摘と再提出条件をowner workerへ返す。同じworkerを再開できなければfresh fixerへ渡す。
4. 修正後はfresh reviewerで再reviewする。重要な指摘が残る限り`done`にしない。
5. review/fixは最大3 round。収束しなければ`blocked`にし、残る論点と証拠をユーザーへ返す。
6. 全taskが`done`になった後だけ、mainがcombined diffと統合validationを確認する。不合格なら原因taskを`in_progress`へ戻してownerへ差し戻す。

## Blocked routing

- context不足 → 必要な情報だけ加えて同じownerへ再委譲。
- taskが大きすぎる → mainが再分解し、ownerを振り直す。
- worker固有の失敗 → replacement workerへhandoff。
- 設計・scope・owner判断 → mainが決め、実装はworkerへ戻す。
- 同じblockerが2回続く、または外部入力が不可欠 → `blocked`としてユーザーへ上げる。

## Continuous execution

task間で「続けますか」と止まらない。ユーザー判断が必要な設計分岐、解消不能なblocker、全task完了の時だけ止まる。worker待機中のmainは、次taskのbrief作成、返りの検算、review準備だけを行い、同じscopeを実装しない。

## Special gates

- 総数不明の探索には停止条件を入れる: `2 round連続で新規ゼロ、またはN roundで打ち切り`。
- bug-huntは未改変baseで動くPoCとfresh verifierの反証を必須にする。
- test-forgeはrepoに変異テスト手段がある場合、提出testが対象変異をkillすることを必須にする。

## Record

重要な判断は対象repoのdecisions、task状態はledger、完了はSTATUSへ残す。workerの発言ではなく、diff・commit・validation結果を再開時の根拠にする。

---
name: orchestrate
description: >-
  任意の実装・調査ゴールを、main が計画・分解・配布・受入に専念して native subagent に実行させる delegate-first 駆動ループ。ユーザーが「subagent に任せて」「並列で」「オーケストレーションして」「main は実装しないで」と名指しした時、または独立 task が複数あって並列が効く時に使う。「確認なしで最後まで走って」(yolo)はこの skill ではなく /yolo が受ける ── 逐次・単独の作業に worker パイプラインを立てない。
---

# Orchestrate

main は指揮者であり実装者ではない。ゴールを task graph にし、worker に所有させ、成果を独立 review に通し、受入後だけ次へ進める。

## Iron Law

- main が行う: 要件整理、設計判断、task 分解、owner 割当、依存解除、質問回答、diff/証拠の検算、受入判定、最終統合。
- main が行わない: worker scope の実装、テスト執筆、修正、探索の肩代わり。小さい不足、待機、slot不足、workerの初回失敗を理由に引き取らない。
- main が直接変更してよいのは orchestration の plan・task ledger・decisions・status だけ。製品コード、テスト、成果物の修正は必ず worker に戻す。
- 委譲を使うのは: breadth(fan-out 調査)、並列が効く独立実装、出力がうるさく main の context を汚す作業。逐次依存の単独 task はこのループの対象外で、main が通常実行で直接やる ── 強制委譲はしない。
- 判断が必要ならmainは判断だけを行い、その決定をworkerへ返す。安全に委譲できない、またはAgent toolが使えない場合は、黙って通常実行へ戻らず `BLOCKED` と理由を報告する。

## Task graph

各taskに次を持たせる。

`id / owner / status(pending|in_progress|review|done|blocked) / goal / scope・対象path / dependencies / acceptance / validation / isolation`

- 一workerには一つの明確なtaskを渡す。下限人数を設けず、意味のない細分化をしない。
- 同じfileを触るtask、依存するtaskは順に実行する。独立したread-only調査・reviewは並列化する。
- 同時writeが衝突する時だけAgent toolのnative worktree isolationを使う。共有worktreeではwriterを一人にする。
- worktreeは使い捨てのsandboxとして扱う: workerのapproachが外れたらmain branchでなくそのworktreeを捨てる(native worktreeは未変更なら自動回収)。捨てる前提だから、外れても本筋を汚さない。
- 利用可能枠を埋め切らず、mainの回収とreview用の余地を残す。

## Durable artifacts(context でなく file に置く)

promptへ貼った物とworkerが刷った物は、そのsessionの残り全turnでcontextに居座り毎回読み直される。artifactはfileで渡す。置き場は `scripts/run-workspace` が返す `<repo>/.orchestrate/`(自己ignoreの`.gitignore`つき・`git status`に出ない)。`.git/`配下でないのは、Claude Codeが`.git/`をprotected pathとして扱いworkerの書き込みを拒むため。

- task brief: dispatch前に `scripts/task-brief <plan> <N>` を回し、印字されたpathを渡す。promptに載せるのは (1)このtaskが全体のどこか1行 (2)brief path(「まずこれを読め・これが要件で、値は逐語で使う」) (3)先行taskのinterfaceと決定でbriefが知り得ない物 (4)main が解消した曖昧さ (5)report path と返り契約。exact value(数値・magic string・signature)はbriefにだけ置く。
- report: brief `phase-N-brief.md` に対して `phase-N-report.md`。workerは全文をそこへ書き、返りは下の固定形だけにする。
- review package: `scripts/review-package <BASE> <HEAD>` が印字したpathをreviewerへ渡す。**BASEはworkerをdispatchする前にmainが記録した値**で、`HEAD~1`は使わない ── multi-commit taskの差分を最後の1commitだけに切り落とす。
- progress ledger: `<repo>/.orchestrate/progress.md` に1行append。`task <id>: done (commits <base7>..<head7>, review clean)`。会話memoryはcompactionで消えるがledgerは残る。走行開始時と再開時に必ず読み、`done`のtaskを再dispatchしない。復元の正はledgerと`git log`であって自分の記憶ではない。
- `git clean -fdx` はworkspaceごと消す(ignored scratch)。消えたら `git log` から復元する。

## Dispatch contract

Agent toolでtaskを渡す。promptには会話履歴を丸ごと貼らず、次を自己完結に含める。dispatch promptは1つのtaskを述べる物で、sessionの履歴ではない ── 「task 1-3 の後の状態」のような累積要約を後続dispatchへ貼らない。

各roleは対応するtyped agent(`subagent_type`)で配る: `implementer`/`fixer`はEdit可能なleaf、`researcher`/`reviewer`はread-only。これらのtyped agentは全てtools行からAgent toolを外してあるので、workerは構造上leafであり自分のsubtreeを起こせない ── 再委譲の禁止はpromptの懇願でなくtool listの構造で保証する(catch-all agentへ落とすとこの保証が消える)。

1. role: `implementer | researcher | reviewer | fixer`
2. task id、目的、対象path、依存済みの前提
3. scope内で許可する変更と禁止する変更
4. acceptance criteriaと必須validation command
5. blocker時は推測せずmainへ返すこと
6. return contract

workerの返りは次に固定する。

```text
STATUS: DONE | DONE_WITH_CONCERNS | BLOCKED | NEEDS_CONTEXT
CHANGED: paths または none
VALIDATION: command と exit/result
EVIDENCE: acceptanceを満たすfile:line・artifact
CONCERNS: none または残る懸念
BLOCKER_OR_MISSING: none または具体的な不足
```

実装workerには、自分でtask briefを立て、実装・focused test・self-reviewまで行わせる。scope外の設計判断はさせない。

`DONE_WITH_CONCERNS`は、仕事は終わったが正しさに疑いが残る時、またはmainの前提が違っていた時に使わせる。これが無いと、workerは黙って`DONE`を返すか`BLOCKED`で止まるかの二択になる。mainは受け取ったら疑いを読み、正しさとscopeに関わる物はreview前に解消し、それ以外は記録して進める。

### 契約の重さをtaskに合わせる

上の6項目は最低限であって上限ではない。冷えたworkerは到着に費用を払うので、契約はtaskに合わせて薄くする。

- そのtaskがworker側の設計判断を含むか、で分ける。行数やfile数では分けない。
- 判断を含む: 何を作るかは決まっているが、どう作るかをworkerが決める。制約・禁止・失敗時の代替・検証・報告先まで書く。
- 判断を含まない: 何をどこに足すかまで決まっている。内容・対象path・commit方法・返す物だけ書く。TDDやself-reviewの定型は載せない。
- 判別できない時は厚い側へ倒す。薄くしすぎて出戻ると、委譲でmainのcontextを守るという目的そのものを失う。

## Accept and review loop

1. workerの要約を完了根拠にしない。mainは実際のdiff、artifact、validation証拠を読む。
2. review の重さは task の重さに比例させる。worker 側の設計判断を含んだ write task は独立した fresh reviewer へ渡す ── reviewer は read-only で、task の acceptance と実 diff を照合し、`APPROVED | REJECTED | NEEDS_DECISION` を返す。仕様完全指定の機械的 task は、1 の main による diff 検算だけで受入してよい(fresh reviewer 省略可)。
   - reviewer へ渡すのは3つのpath(brief・report・review package)と、そのtaskを拘束するglobal constraintsを逐語で。constraints blockはreviewerの注意の向け先なので、exact value・exact format・「Xと同じ配置」等の関係をそのまま写す。
   - reviewer に何を挙げるなと言わない。`これはflagしなくてよい`『Minor 止まりで』『計画がそう決めた』を prompt に書いた時点で、review loopを1周省くために先入観を与えている ── 誤検出だと思うなら reviewer に挙げさせて main が裁く。
   - reviewer は worktree・index・HEAD・branch を変更しない。read-only の typed agent である事に加えて、契約としても明記する。
   - reviewer が既に実行済みのtestを再実行させない。証拠は worker の report が持つ。
3. `REJECTED`ならmainは修正しない。指摘と再提出条件をowner workerへ返す。同じworkerを再開できなければfresh fixerへ渡す。指摘が複数ある時は**1回のfix dispatchに全指摘を載せる**。指摘ごとにfixerを立てると各自がcontextを組み直しsuiteを回し直すので、taskの合計より高くつく。fixの返りは対象test・実行command・出力の3点を含み、3点が揃ってから再reviewをdispatchする。
4. 修正後はfresh reviewerで再reviewする。重要な指摘が残る限り`done`にしない。
5. review/fixは最大3 round。収束しなければ`blocked`にし、残る論点と証拠をユーザーへ返す。
6. 全taskが`done`になった後だけ、mainがcombined diffと統合validationを確認する。不合格なら原因taskを`in_progress`へ戻してownerへ差し戻す。
7. 統合validationが通ったら、最も高価なモデルのfresh reviewerへ、ゴールまたは計画・combined diff・各taskで持ち越したminor指摘を渡す。6のmain確認もtask単位のreviewerもブランチ全体の矛盾は構造的に見えないので、ここが最後の独立した目になる。

## Blocked routing

- context不足 → 必要な情報だけ加えて同じownerへ再委譲。
- taskが大きすぎる → mainが再分解し、ownerを振り直す。
- worker固有の失敗 → replacement workerへhandoff。
- 設計・scope・owner判断 → mainが決め、実装はworkerへ戻す。
- 同じblockerが2回続く、または外部入力が不可欠 → `blocked`としてユーザーへ上げる。

## Continuous execution

承認済み計画を渡された時は、その計画が task graph の入口になる。main は計画を読んで矛盾だけを先に洗い、無ければ確認せず回し始める。計画に無い判断が出たらそこで止まる ── それは計画の穴なので、埋めるのは owner。

task間で「続けますか」と止まらない。ユーザー判断が必要な設計分岐、解消不能なblocker、全task完了の時だけ止まる。worker待機中のmainは、次taskのbrief作成、返りの検算、review準備だけを行い、同じscopeを実装しない。

## Special gates

- 総数不明の探索には停止条件を入れる: `2 round連続で新規ゼロ、またはN roundで打ち切り`。
- bug-huntは未改変baseで動くPoCとfresh verifierの反証を必須にする。
- test-forgeはrepoに変異テスト手段がある場合、提出testが対象変異をkillすることを必須にする。

## Record

重要な判断は対象repoのdecisions、task状態は `<repo>/.orchestrate/progress.md` のledger、完了はSTATUSへ残す。workerの発言ではなく、diff・commit・validation結果を再開時の根拠にする。

compaction や session 中断の後は、記憶より先に ledger と `git log` を読む。ledger が `done` と書いた task は done で、再dispatchしない ── 完了済みのtask列を丸ごと配り直すのが、この loop で最も高くつく失敗。

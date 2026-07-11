---
name: implement
description: 情報探索において、implementer agentに委譲して実行し、main は検算に回る配線。
---

Agent tool で implementer (subagent_type: implementer) に投げる。prompt にはステップ仕様を全文入れる — implementer は会話の文脈を見られないので、仕様外の前提を参照させない。

- 触るファイルが互いに素なステップは並列に(subagent3~10体)投げる。同じファイルに触る・依存があるステップは順番に(worktree 隔離で無理に並列化しない)。
- model は継承させない: implementer は定義で opus 固定。
— セッションが Fable でも Fable agent は不可。

各 implementer の返りごとに:

- DONE → 触ったファイルの diff を現物で読む(git diff / Read)。agent の要約を検算の根拠にしない。
- BLOCKED → 質問に答えられるなら仕様を更新して再委譲。答えが設計判断になるならそのステップは main が引き取る。

完了後、repo にテスト/ビルド/lint があれば Bash で回し、結果の要点だけ拾う(ログ全文を会話に貼らない)。
# stream は要るか (4役があるのに、という提起) ── 決着

owner の提起: 各 repo が既に TODO / STATUS / decisions / archive の4役を持っている。
personal-ops はその劣化した影になっているのではないか。

開いた問いは無い。grill-plan へ渡す段階。

結論: personal-ops (stream) を畳む。収集も止める。将来 lifecycle の観測が要る時は
openclaw 側で作る。

置き場について: grill の規約では問い木は `<repo>/_dev/grill/` だが、この package は
`_dev/` を持たず `docs/` に STATUS/TODO/decisions を置いている。既存の並びに合わせた。

## 決まったこと

### 4つの機能それぞれに、別々の重複先がいた

| 機能 | 重複先 | 根拠 |
|---|---|---|
| daily review | 各 repo の decisions と TODO | 下記の照合表 |
| attention feed | owner の端末 UI (spaces / agents サイドバー) | owner の実機画面 |
| capture | 無し。下流に一度も繋がらなかった | idea ID 参照 0 件 |
| investigate | 無し。1件が期限切れ未評価で自己封鎖 | `Q-20260713-203313-1a82a0` |

重複先が別々だったので、一つの理由で全部を説明することはできない。順に潰した結果、
全機能が落ちた。

### daily review は repo の4役と二重帳簿だった

2026-07-23 に HANDOFF が挙げた open loop を5本の agent で一次情報に当てた。

| 出所 | 主張 | 実際に開いていた |
|---|---|---|
| ivy | 7 | 2 |
| rika-chan grill | 2 | 0 |
| arxiv A/B | 3 | 1 |
| hf | 2 | 0 |
| Actuarial レポート | 2 | 0 |
| personal-ops 機構 | 1 | 0 |

HANDOFF はその日の transcript から見た未決の凍結写真で、翌日 commit で閉じても更新されない。
一方、当の repo 側の decisions と TODO は全件正しく現状を映していた。

### attention feed は端末 UI と二重だった

検討の途中では「どのセッションが今 owner の許可待ちで止まっているかは、どの repo も
構造上持てない」を feed の存在理由にしていた。これは誤りだった。持っていたのは repo ではなく
owner の端末 UI で、spaces ごとの agent 状態 (走行中・停止・完了) が常時見えている。
owner の言葉: 「今ここで作業しているので把握自体は容易」。

### capture は下流に一度も繋がらなかった

- idea 総数 35 (active 19 / dropped 14 / promoted 2)。2026-07-20 時点は 24。
- 捕捉の日別: 07-19 に 15、07-20 に 8、07-21 に 5、07-22 に 0、07-23 に 0。
- idea ID (`I-2026...`) を repo 側から参照している md は agent-harness 全体で 0 件、ivy でも 0 件。
- promoted 2 件は例外だが、2 件とも personal-ops 自身を作る仕事だった。

self-harness が独立に同じ結論に達していた。人間の発話 1102 turn に対し capture の明示語彙は
2 回しか現れず、それより広い語彙は全部「アイデアについて話しているだけの turn」を拾った
(`MEASURE_STREAM_AUTOROUTE`、2026-07-19 の決定)。

### 収集器に読み手が残らない

`00-inbox` を参照しているコードは stream 自身の5本だけ (`daily_review.py` 18箇所、
`personal_ops.py` 12、`prepare_evidence.py` 6、`attention_events.py` 6、`hook_collect.py` 3)。
self-model も self-harness も `00-inbox` を1箇所も参照していない。

上の4機能を落とすと読み手がゼロになる。消費者ゼロの収集器を回し続けるのは、capture を
落とした基準と正面から矛盾する。よって収集も止める。

### self-model との「完全統合」は、統合する接点が無い

self-model は `~/.claude/history.jsonl` と ChatGPT 拡張から独立に読んでいる。
personal-ops の中に置いているのは出力 (`30-reviews/self-model/`) だけで、inbox は読まない。
だから統合ではなく、personal-ops 側が消えて self-model が単独で立つ形になる。

### openclaw との関係

owner の意向は「実装を openclaw 側へ移す」。ただし openclaw 側に受け皿はまだ無い。
畳むことと移すことは順序が独立なので、先に畳み、openclaw 側で lifecycle 観測が必要になった
時点でそこに作る。dropped capsule (`I-20260720-130033-9b9364`) が harvest 済みとして記録した
狙いは、型付き review artifact / reviewer を対象から隔離 / 動けなかった guard は拒む /
write path の単一所有 の4つ。

### 2026-07-20 の決定との関係

この決着は `docs/decisions/2026-07-20-stream-scope-to-capture-and-telemetry.md` の上書きではなく、
その文書が自分で書いた再検討条件の発火である。あちらは「daemon を残し会話ルートを落とす」と
決め、capture と investigate に猶予を与えた。今回その猶予が切れ、さらに daemon 側の
存在理由 (review と attention feed) も両方とも重複先が見つかった。

## grill-plan への申し送り

- self-model の書き込み先が `~/personal-ops/30-reviews/self-model/` にある。personal-ops を
  凍結すると self-model が書けなくなる。移転先を決めるか、凍結範囲からそこを外すか、
  計画で先に決めること。これは畳む作業の前提条件。
- 凍結は削除ではない。`~/personal-ops` は読み取り専用で残す。2026-07-20 が legacy root に
  取った扱いと同じで、削除は戻せないため。
- 止める物: lifecycle hook (SessionStart / UserPromptSubmit / Stop / SessionEnd / Notification /
  SubagentStart / SubagentStop)、03:00 の LaunchAgent、SessionStart の通知。
  `install_automation.py` に uninstall 経路があるかを確認すること。
- SessionStart hook が出している personal-ops 由来の通知 (pending shard の件数) も止める。
  今日のセッション開始時にも出ていた。
- self-harness は transcript の正規化を独立に持っており、personal-ops に依存していない。
  畳んでも影響しないことを確認済みだが、計画側で再確認すること。
- package 名 `personal-ops-skill` の中に self-model と self-harness が同居している。
  stream と personal-ops skill が消えた後、package 名をどうするか。

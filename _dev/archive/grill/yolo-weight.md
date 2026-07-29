# yolo の重さを、仕事の大きさに合わせる

## 目に見える変化

承認済み計画を走らせた時、10行の doc 修正に2時間かからない。かつ、今日 blocked を出した「ブランチ全体を見ないと出ない判断」は失わない。

## 決まったこと

### 探していたものは、既に自分の repo にあった

owner の元の要求は「orchestrate を yolo mode で使いたい」だった。`skills/orchestrate/SKILL.md:71-73` に `## Continuous execution` が既にある: 「task間で『続けますか』と止まらない。ユーザー判断が必要な設計分岐、解消不能なblocker、全task完了の時だけ止まる」。

さらに orchestrate は yolo が持たない物を持っている。`:26` 独立した task と review は並列化する。`:27` 同時 write が衝突する時だけ worktree。`:52` worker が自分で brief を立てる。

superpowers を探しに行った時点で、要求はほぼ満たされていた。

### yolo が orchestrate に足しているのは3つだけ

- 成果物の受け渡し儀式 (brief / report / review-package をファイルで往復し、`scripts/` の3本が生成する)。SDD の輸入部分で、overhead。
- writer の直列化 (`Keep one writer at a time`)。overhead。今日 Task 1・2・3 は互いに別ファイルで、並列可能だった。
- **最終の全ブランチレビュー**。今日一番値を出した段で、orchestrate には無い。

orchestrate の `:61` は「全 task 完了後に main が combined diff を見る」。main は全部を配った当事者で文脈を溜めているので、これは独立レビューではない。今日 blocked を出したのは独立した opus であって、main には見えていなかった。

### yolo は契約を守った。苦情は別の軸にある

誕生時の記録 (`~/.codex/memories/rollout_summaries/2026-07-15T06-10-47-fZ0h-yolo_skill_baseline_from_superpowers_sdd.md`) と `docs/decisions/2026-07-15-delegated-execution.md` が揃って「without routine owner check-ins」と言っている。今日 owner への質問はゼロ。契約は完全に守られた。苦情は**遅延**であって割り込みではない。

### 儀式は継承物であって、追加した装飾ではない

`skills/yolo/references/upstream.md`: `obra/superpowers` の Subagent-Driven Development (以下 SDD。「subagent が開発を駆動する」= main は一切実装せず、1タスクごとに冷えた実装者と冷えたレビュアーを立てる方法論。前提は「書いた者は自分の書いた物を裁けない」) から派生、pinned commit `d884ae04`、「The initial local version preserves the upstream execution and review loop」。ローカル変更5点はループに触れていない。

### 今日の実測と、並列化しても残る費用

- yolo 部分だけで11体、agent の実時間 約112分。成果は doctrine と ADR 約10行、harnessctl の機能1つ、テスト5本、commit 10本
- 内訳: 実装者4体で43分、単体レビュアー3体で30分、fixer 24分、最終レビュー11分、再レビュー10分、小 fixer 4分
- orchestrate の並列化を当てると 112分 → **約62分**。半分になるが劇的ではない
- 残る費用の正体は、**冷えた agent の到着に毎回6〜16分かかること**。1行足すタスクでも同じ。Task 1 は doctrine 1行に 72K トークンを使った

### 値が出た場所

- Important 3件は全て最終の全ブランチレビュアーが出した。単体レビュアーは2件を先に見つけたが Minor と誤評価し、さらにノイズ2件 (arity 批判・README:54) を出して最終レビュアーが掃除した
- 単体レビューが値を出したのは Task 3 (多ファイル + 機構変更) だけ。Task 1 (doctrine 1行) と Task 2 (ヘッダ2行 + 散文) では実質ゼロ
- SDD の前提 (書いた者は裁けない) が値を出したのは2回。fixer が main の指示に混ざっていた偽の根拠をコードで検証して捨てた時と、最終レビュアーが上の判断を出した時。どちらも**裁き**であって、**打鍵**で分離が値を出した場面はゼロだった

### 副産物として分かった欠陥

`.yolo/sdd/.gitignore` が `*` なので brief・報告・review package が全部消える。今日そこで設計理由が消えかけ、fixer が報告を書く直前に API エラーで死んで実証された。救ったのは commit 側の記録だけ。yolo の成果物方針は、yolo が今日守らせた doctrine と矛盾している。

### 決着(2026-07-15)

- Iron Law は維持する。owner の理由は SDD の前提 (書いた者は裁けない) とは別で、**context の経済**にある: main が実装すると context が実装の細部で埋まり、検算役としての寿命が縮み、出戻りが増える。委譲は速さの手段であって、品質のためだけの儀式ではない。よって「小さい仕事は main が書く」案は却下。
- 速さは dispatch の重さから取る。今日の実測が言っている: Task 1 は**2行の変更に13.6分**。agent が仕事をしていた時間はほぼゼロで、到着と証明に使った。原因は仕事の大きさではなく契約の大きさ ── main の指示が約800語、その上に yolo の `implementer-prompt.md` が約140行の固定テンプレを重ね、軽い版が存在しない。orchestrate の dispatch 契約は6項目 + 6行の return 形式で、既に軽い。
- **orchestrate を変え、yolo を retire する。** 数え上げの結果: orchestrate は継続実行・並列化・衝突時のみ worktree・Iron Law・worker 自身の brief・軽い dispatch 契約を既に持つ。yolo が足す3つのうち2つ (テンプレ・直列化) が遅さの原因そのもので、値を出したのは最終の全ブランチレビュー1つだけ。yolo を直すと orchestrate になる。
- 最終の全ブランチレビューは orchestrate へ移す。orchestrate `:61` は「main が combined diff を見る」だが、main は全部を配った当事者で文脈を溜めているので独立レビューではない。今日 blocked を出したのは独立した opus で、main には見えていなかった。

計画は `_dev/plan/yolo-weight.md`。

---

## 旧: Q1 orchestrate の Iron Law は、1行の仕事にも当てるのか(決着済み)

ここが残る費用の本体なので、ここだけが本当の問い。orchestrate `:13-17` は「main が行わない: worker scope の実装、テスト執筆、修正」「小さい不足を理由に引き取らない」と書いている。今日の 62分 (並列化後) のうち、小さい3タスクの到着費用が大半を占める。

- **Iron Law を維持する**: 1行でも worker が書く。今日の 62分がその値段で、それが正しい値段だという立場。SDD の前提を全面的に信じる形。
- **不変条件を「自分の仕事を自分でレビューしない」へ移す**: main が文脈を持っている小さい仕事は main が書き、独立レビュアーだけ立てる。今日の実測 (打鍵で分離が値を出した場面ゼロ) が根拠。ただし main が実装を始めると文脈が溜まり、後段で main の判断が濁る危険がある ── そこが Iron Law の本当の狙いなら、この案はそれを捨てることになる。
- **大きさで分岐する**: 目に見える条件で決める。案としては「計画のそのタスクが実行されるコード (script/test) に触るなら worker、散文だけなら main」。今日で言えば Task 1・2 が main、Task 3・4 が worker。

これはあくまで私の見立てだが、3番目を推す。1番目は今日の苦情を却下することになり、2番目は Iron Law が守っている物 (main の文脈汚染) を測らずに捨てることになる。3番目は条件が目に見えるので、実行中に迷わない。ただし「散文だけ」の境界が本当に効くかは実測していない。

## Q2: yolo を orchestrate に畳むか

Q1 と独立に決められる。yolo が足している3つのうち、overhead 2つは捨て、最終レビュー1つは orchestrate に無い。

- **yolo を retire し、最終レビューを orchestrate に足す**: `yolo` は「承認済み計画 + orchestrate」の起動語になる。skill が1つ減り、ドクトリンが1箇所になる。`upstream.md` の pinned commit 追従は意味を失う (SDD の輸入部分を捨てるので)。
- **yolo を残し、儀式だけ削る**: skill は2つのまま。orchestrate と重複するドクトリンが2箇所に住み続け、今日のような「どちらの作法に従うか」の判断が毎回要る (今日は worktree の件で orchestrate 側が正しかった)。
- **今は触らない**: 苦情は記録されたので、次に困った時に決める。

これはあくまで私の見立てだが、1番目を推す。ただし orchestrate の重さを**私はまだ実測していない**ので、根拠は今日の yolo の実測と SKILL.md の読みだけであることは断っておく。orchestrate を1回回してから決める手もある。

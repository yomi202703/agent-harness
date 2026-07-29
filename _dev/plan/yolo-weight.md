# orchestrate に yolo の値を移し、yolo を retire する

現況: 完了。Task 1-4 は `f4cd854` に畳んだ(orchestrate へ step 7 と契約の重さ規則、registry と両 surface から yolo 撤去、sources へ見送り記録、decisions へ追記)。Deferred の orchestrate 実測は 2026-07-17 に実走の体感で決着 ── 遅く、yolo を薄い許可 skill として再分割し loop を breadth に絞った(decisions/2026-07-15-delegated-execution.md の 07-17 節・superpowers 版の再輸入ではない)。

## 目的

承認済み計画を委譲で走らせた時、2行の変更に13分かからない。かつ、今日 blocked を出した「ブランチ全体を見ないと出ない判断」は失わない。

委譲そのものは削らない。main が orchestra に留まるのは context の経済であって儀式ではない ── main が実装すると context が実装の細部で埋まり、検算役としての寿命が縮み、出戻りが増える。削るのは dispatch の重さだけ。

## 触ってはいけない線

- orchestrate の Iron Law (`skills/orchestrate/SKILL.md:13-17`)。main は worker scope を実装しない。ここは owner が明示的に維持を決めた。
- orchestrate の既存の値: 継続実行 (`:71-73`)、並列化 (`:26`)、衝突時のみ worktree (`:27`)、worker が自分で brief を立てる (`:52`)。これらは今日 yolo より正しかった (worktree の件で、yolo の preflight どおりに切っていたら harnessctl が `~/.claude` の symlink を消えるパスへ向けていた)。
- 他セッションの未 commit を commit に巻き込まない。pathspec で自分のパスだけ切る。
- `harness/global/CLAUDE.md` を触るなら 16384 バイトのゲートが効く。上限ではなく追記を短くする。
- `harnessctl probe` = ok、`audit` = drift 無し、既存テスト緑を維持。

## 受け入れ基準

- orchestrate の SKILL.md に、最終の全ブランチレビューと dispatch の重さ規則が載っている。
- `yolo` と打つと orchestrate が承認済み計画モードで起動する。skill としての yolo は registry と両 surface から消え、`~/.claude/skills/yolo` と `~/.agents/skills/yolo` が残骸として残っていない。
- `_dev/sources.md` に superpowers が「見送り」として1行ある。再採用を防ぐため。
- decisions に、なぜ retire したかと、何を移したかが残っている。
- `harnessctl probe` ok、`audit` drift 無し、テスト緑。

## Task 1: orchestrate に、yolo から移す2つを足す

すること:
- 最終の全ブランチレビュー。orchestrate `:61` は今「全 task done 後に main が combined diff と統合 validation を確認する」。main は全部を配った当事者なので、これは独立レビューではない。最も高価なモデルの fresh reviewer に、計画・全 diff・各 task で持ち越した Minor を渡す段を足す。今日の実測ではここだけが Important 3件を出した。
- `DONE_WITH_CONCERNS` を return 契約 (`:43-50`) に足す。今 `DONE | BLOCKED | NEEDS_CONTEXT` の3つしかない。今日 Task 1 の worker がこれを使って、私の brief が古いスナップショットで書かれていたことを報告した。この経路が無いと、worker は黙って DONE を返すか BLOCKED で止まるかの二択になる。

確かめ方: SKILL.md を読んで、この2つが既存の節と同じ粒度で書かれていること。散文なので機械的な検証は無い。

うまくいかない時の代替:
- 最終レビューの節が Accept and review loop (`:54-61`) と重複して読める場合、既存の `:61` を書き換えるのではなく、その直後に独立した段として足す。orchestrate の既存節は今日 yolo より正しかったので、削る方向に倒さない。

## Task 2: dispatch の重さ規則を書く

すること:
- orchestrate の Dispatch contract (`:30-52`) に、契約の重さを仕事に合わせる規則を足す。今の6項目は「最低限含める物」であって「これ以上書くな」ではないので、main は毎回最大値を書ける。今日それをやった。
- 目に見える条件で分岐させる。**これは私の見立てだが**、条件は「そのタスクが設計判断を含むか」が良いと思う。行数でもファイル数でもなく。今日で言えば Task 3 は「seize か merge か」を worker が決める必要があり (計画を覆した)、800語が要った。Task 1 は「この行をここに足す」で、判断がゼロなので40語で足りた。
- 軽い側の形を明示する。何を足すかが決まっているタスクは、その内容・対象・commit 方法・返す物だけを書く。TDD reference も self-review チェックリストも要らない。

確かめ方: 規則を読んだ別の agent が、今日の Task 1 と Task 3 を正しく振り分けられるか。1回試す。

うまくいかない時の代替:
- 「設計判断を含むか」が実行中に判別しにくいと分かったら、行数の見積り (計画がタスクごとに書ける) に落とす。境界が曖昧なら重い側に倒す ── 軽くしすぎて出戻ると、context の節約という目的そのものを失う。
- 条件を1つに絞れない場合、この Task だけ grill へ戻す。計画の穴なので、無理に落とさない。

## Task 3: yolo を retire する

すること:
- `skills/yolo/` を削除する。`registry.toml` から外す。両 surface (`~/.claude/skills/` と `~/.agents/skills/`) から消えることを確認する。
- `yolo` を orchestrate の起動語にする。owner は `OK/go/yolo` を「合意した計画を走らせ続けてよい」の許可として使う (誕生時の記録より)。この語が死ぬと owner の運用が壊れる。
- MIT の帰属は、派生物を消すので不要になる。ただし `LICENSE.superpowers` と `references/upstream.md` が持っていた情報 (pinned commit `d884ae04`、upstream skill 名) は消す前に sources へ移す。

確かめ方: `harnessctl audit` に yolo の行が無い。`~/.claude/skills/yolo` と `~/.agents/skills/yolo` が存在しない。`harnessctl probe` が ok。

うまくいかない時の代替:
- `yolo` の起動語を orchestrate に繋ぐ手が skill の description だけで足りなければ、`.claude/commands/yolo.md` のような2行のポインタを置く (upstream の5 skill が全部その形を採っていた)。skill を1つ増やすのではなく、ポインタ1枚で済ませる。
- 削除中に harnessctl が yolo を管理対象として掴んで audit が赤くなったら、registry から先に外してから削除する。順序の問題なので、削除を諦めない。

## Task 4: 記録する

すること:
- `_dev/sources.md` に superpowers を「見送り」として足す。`obra/superpowers` の Subagent-Driven Development、MIT、pinned commit `d884ae04`、`skills/subagent-driven-development/`。採用して回した結果、儀式が過剰と判明して retire した、まで書く。再採用を防ぐのが目的。
- ついでに `skills/yolo/LICENSE.superpowers` と `references/upstream.md` が既に持っていた出自情報は、今日作った sources の役が要求する物を完璧に満たしていた。索引に yolo の行が無かったのは索引側の漏れなので、retire と同時に「見送り」として埋まる。
- decisions に追記する。`2026-07-15-delegated-execution.md` が今の分担 (orchestrate = 一般ループ、yolo = 承認済み計画の連続実行) を定めているので、そこへ。append-only なので既存を書き換えない。内容: 今日の実測 (2行に13.6分、Important 3件は全て最終レビュー発)、Iron Law を維持した理由 (context の経済)、遅さの正体が契約の重さだったこと、orchestrate が既に要求を満たしていたこと。

確かめ方: `_dev/sources.md` に「見送り」の行がある。decisions に追記があり、既存 entry が無傷 (`git diff --numstat` の削除が 0)。

うまくいかない時の代替:
- decisions の routing が delegated-execution で合わない (yolo の retire は skill 構成の話であって委譲の話ではない、と読める) 場合、新しい topic file を立てる。routing は書き手の判断なので owner に訊かない。

## Deferred

- orchestrate の重さを実測する [次に orchestrate を実務で回した時]。今回の判断は yolo の実測と orchestrate の SKILL.md の読みだけを根拠にしている。orchestrate 自体は測っていない。

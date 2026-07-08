# worktree 再作成でブランチ名が衝突する

## 症状
実 run で `fatal: a branch named 'ade/ade-w1' already exists` が2秒ごとに繰り返された。

## 原因
makeWorktree は採番を「worktree ディレクトリの existsSync」だけで見ていた。隔離検証に失敗した
中止パスは `git worktree remove --force` でディレクトリは戻すが、`git worktree add -b` が作った
ブランチ `ade/ade-w1` は残していた。次の createTerminal は dir が無いので wtName=ade-w1 のまま
採番 → 残存ブランチと衝突。coordinator が毎 tick 再試行するので無限に出続けた。

## 是正(同 commit)
- 採番条件に「ブランチも存在しないこと」を追加(branchExists で refs/heads/ を検証)。
- 中止パスで自分が作ったブランチも `git branch -D` で戻す(dir とブランチを対で戻す)。

## 教訓
「作った物は対で戻す」── worktree とブランチは1つの作成単位。片方だけ戻すと次の採番が壊れる。
2026-07-08 の隔離喪失事故と同じ「後始末の非対称」系。

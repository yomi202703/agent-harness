# /transcript が repo 名に `_` を含む worktree で空を返す(handle→project dir 解決の encode 不一致)

日付: 2026-07-12
症状: 完走してコミット済みの worker w8 の `/transcript?handle=w8` が `{"events":[], "note":"session がまだ無い(agent が起動中か)"}` を返した。idle watcher は正しく WAKE したのに transcript が空 ── 「起動途中の空振り起床」に見え、実際は worker が7家族41シナリオの台帳を作り3コミット済みだった。worktree を直接 `git log`/`ls` して初めて完走が判った。

根因: daemon が handle→Claude session JSONL を引くとき、worktree パスを project dir 名へ encode する規則が Claude Code と不一致。
- worktree パス: `~/ivy-worktrees/lab_akatsuki_pipeline/ade-w8-2`(repo 名は `lab_akatsuki_pipeline`=アンダースコア)
- daemon が探したと思われる dir: `-<home>-...-lab_akatsuki_pipeline-ade-w8-2`(`/`→`-` だけ)
- Claude Code が実際に作る dir: `-<home>-...-lab-akatsuki-pipeline-ade-w8-2`(`/`→`-` に加え パス内の `_`→`-` も変換)
= repo/パスにアンダースコアがあると transcript 解決が外れ、常に「session まだ無い」を返す。

回避(今回やったこと): transcript が空でも worker を死んだと決めない ── worktree を一次情報として直接読む(`git -C <wt> log`・`ls <wt>`・`git -C <wt> diff main`)。ADE の回収は元々「diff を現物で読む」規約なので実害は出なかったが、transcript 依存だけだと完走を見逃す。

直し(未実施・要 ade/server.ts): project dir の解決を Claude Code と同じ encode(`/`と`_`をともに`-`へ)に合わせる。または handle→worktreePath→`~/.claude/projects/` の glob 突合(prefix でなく basename の worktree セグメント一致)に変える。cli.ts/paths.ts の encode があるならそこと共有。

教訓(harness): idle watcher の WAKE と transcript の空は独立事象。回収 triage は transcript を主に読むが、空/不整合なら必ず worktree の diff+log へフォールバックする(要約でなく現物、の規約がそのまま安全弁になった)。

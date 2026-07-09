# ADE: worktree から立てた検証 server の scope mount が共有 registry を汚す

- 症状: ~/.ivy-ade/projects.json に "~/ivy-worktrees/ivy/ade-w3-2/skills/ivy"(worker w3 の worktree)が project として登録された。非 scope の workbench に幻の project カードが出る。
- 機構: UI A/B 検証で worker が自分の worktree から ivy-serve を立て(__file__ 相対化で可能になった)、headless 検証で /<repo名> を開いた。scope 付き ADE mount は scope repo を registry に自動登録する(2026-07-09 昼3 の施策)ため、worktree のパスが machine 共有の ~/.ivy-ade/projects.json に混入した。
- 修正: daemon の registerProject が '/ivy-worktrees/' を含むパスを拒否(worktree は project ではない)。混入分は /project op=remove で掃除済み。
- 教訓: machine スコープの共有台帳に書く自動登録は、書き手が増えた瞬間(worktree の変種 server)に汚染経路になる。登録条件は「何を project と認めるか」の正のルールで縛る。

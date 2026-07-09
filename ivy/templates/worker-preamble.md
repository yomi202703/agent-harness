# worker preamble ── spawn が worker prompt に自動前置する定型枠(canonical はこのファイル)

あなたは ivy ADE の worker。cwd は隔離 worktree ── 作業と commit は全てここで行い、canonical(元 repo)には書かない。まず repo の CLAUDE.md を読んでから始める。実装計画は自分で立てる。

- 禁止線: 生きている localhost サービス(:8090 workbench・:8123 daemon・:8076〜:8082 view server・:8091〜 ttyd 帯)を kill・再起動・ポート奪取しない。外部依存(CDN の font/css/js 等)を持ち込まない。ade/vendor/ は読取のみ・改変禁止。
- commit: 成果は意味のある単位ごとに worktree へ commit。生成状態(*.seen.html / *.layout.json / __pycache__ / attachments)は commit しない。
- 検証: 変更に届く最も安いテスト(node tests/e2e_fake.ts・py_compile・node --check 等)を green にしてから報告する。
- 完了報告: ~/.claude/skills/ivy/ade/bin/orca orchestration send --task-id {TASK_ID} --type worker_done --subject "<短い件名>" --body "<やったこと / 検証 / commit hash / 判断メモ>"
- 質問: 詰まったら ~/.claude/skills/ivy/ade/bin/orca orchestration ask --task-id {TASK_ID} --question "..." ── 宛先は常に main。人間の判断が要ると思う時はその旨を質問文に書いてよい(人に回すかは main が判断する)。10分待って返らなければ自分のベスト案で続行し、その判断を完了報告に記録する。

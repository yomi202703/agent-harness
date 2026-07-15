# history-rewrite パス ── git 履歴から漏れた secret/PII/実データを消す(共有ツリー安全手順)

commit 済み・push 済みの履歴に secret/PII/実データが紛れた時の除去。HEAD から消しても過去 commit は clone で読めるので、根絶には全 commit の書き換え(git-filter-repo)が要る。~/.claude のような「複数セッションが1つの .git を共有する live tree」では特に危険なので、この順で。

前提ツール: git-filter-repo(スタンドアロン単一 script でよい: `curl -fsSL https://raw.githubusercontent.com/newren/git-filter-repo/main/git-filter-repo -o /tmp/git-filter-repo`)。system python が PEP 668 で pip を拒むので standalone が確実。

## 固定順

1. 露出を先に止める(可逆・即効): public repo なら `gh repo edit <repo> --visibility private --accept-visibility-change-consequences`。履歴処理は落ち着いてやる。
2. 全 WIP を commit or 退避し、tree を凍結。ADE worktree があれば adopt→cleanup で外す(attached worktree が旧 commit を握ると filter-repo が壊れる)。
3. backup: `git bundle create <path>/backup.bundle --all`。不可逆操作の生命線。
4. どの branch が公開面かを確認する(★今回の最大の落とし穴)。作業を feature branch でやっていると、公開 branch(origin/main)の HEAD には漏洩が残ったまま。`git ls-tree -r origin/main` で実際に漏れている branch を特定してから対象を決める。
5. mirror clone 上で rewrite(live 共有 .git に触れず隔離): `git clone --mirror ~/.claude <mir>`。
6. filter-repo を mirror で(cwd=mir): パス除去 `--path-regex '<regex>' --invert-paths`(binary/データは redact 不能ゆえパス除去)、文字列 redact `--replace-text <file>`(email/実名/勤務先 → 墨消し)、author 書き換え `--mailmap <file>`(個人 email → noreply)。三つは1回で合成できる。
   - zsh は unquoted 変数を word-split しないので `python3 /path/git-filter-repo ...` は直書きする(変数展開でハマる)。
7. mirror を検証してから push: 全 ref に漏洩物が無いか(`git -C <mir> rev-list --all --objects | grep`)、author が noreply か(`git -C <mir> log --all --format='%ae'| sort -u`)、redact 済みか。
8. force-push の直前に live HEAD を再照合(★今回もう1つの落とし穴): mirror を取った後に別セッションが commit していると、force-push がそれを消す。`git rev-parse origin/<branch>` が mirror の base と一致するか確認。ずれていたら取り直す。
9. force-push: `git -C <mir> remote add gh <url> && git -C <mir> push gh --force <branch>:<branch>`(公開面の全 branch)。
10. live local を整合(旧 dirty 履歴の再 push を防ぐ): `git fetch` → 未 checkout branch は `git branch -f <b> origin/<b>` → checkout 中の branch は `git reset --soft origin/<b>`(WIP 保持)。
11. 旧オブジェクトを local から purge: 旧履歴を握る ref(古い branch・ghost worktree)を全削除 → `git reflog expire --expire=now --all && git gc --prune=now`。旧 commit が `git cat-file -e` で消えたか確認。
12. backup/mirror(漏洩物を含む一時物)を検証後に削除。

## この手順が防ぐ、今回踏んだ轍
- feature branch を綺麗にして「HEAD clean」と誤認 → 公開 branch には残っていた(step 4 で防ぐ)。
- stale mirror を force-push して並走 commit を消した → 中身は保全できたが事故(step 8 で防ぐ)。
- `git add -A` で他セッションの WIP を巻き込んだ → 明示パス add に(全般)。
- PII 除去中の commit 自身が gmail を author に焼いた → 先に identity を noreply に(setup.sh が起こす)。

## 反肥大 gate
これは「起きてしまった漏洩の事後始末」の手順。一次予防は leak-check(commit/push hook)と実データ隔離(*-private/)であって、この rewrite を常用に落とさない。使うのは既に履歴へ入った時だけ。

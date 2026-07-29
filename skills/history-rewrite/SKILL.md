---
name: history-rewrite
description: >-
  git 履歴に既に入ってしまった secret・PII・実データを、共有ツリーを壊さずに除去する事後始末の手順。rotate してから mirror clone 上で git-filter-repo をかけ、公開 branch を特定し、force-push の直前に live HEAD の drift を機械照合する。
---

# history-rewrite

commit 済み・push 済みの履歴に secret/PII/実データが紛れた時の除去。HEAD から消しても過去 commit は clone で読めるので、根絶には全 commit の書き換え(git-filter-repo)が要る。~/.claude のような「複数セッションが1つの .git を共有する live tree」では特に危険なので、この順で。

前提ツール: git-filter-repo(スタンドアロン単一 script でよい: `curl -fsSL https://raw.githubusercontent.com/newren/git-filter-repo/main/git-filter-repo -o /tmp/git-filter-repo`)。system python が PEP 668 で pip を拒むので standalone が確実。

## 固定順

1. rotate してから露出を止める: まず漏れた credential を provider 側で失効・再発行する(API key・ghp_/AKIA・PEM いずれも owner の手動操作)。private 化は scrape 済みの secret を殺さず、履歴書換の間も secret は生きている ── 攻撃側から不可逆なのは rotation だけ。次に public repo なら `gh repo edit <repo> --visibility private --accept-visibility-change-consequences`。履歴処理は落ち着いてやる。
2. 全 WIP を commit or 退避し、tree を凍結。attached worktree を外すか更新する(旧 commit を握ると filter-repo が壊れる)。
3. backup: `git bundle create <path>/backup.bundle --all`。不可逆操作の生命線。`<path>` はどのツリーの外にも置く(repo 内に backup を置くと purge した secret がそこに残り続ける)。
4. どの branch が公開面かを確認する。作業を feature branch でやっていると、公開 branch(origin/main)の HEAD には漏洩が残ったまま。`git ls-tree -r origin/main` で実際に漏れている branch を特定してから対象を決める。
5. mirror clone 上で rewrite(live 共有 .git に触れず隔離): `git clone --mirror --no-local ~/.claude <mir>`。ローカル path の clone は既定で object を hardlink 共有するので、`--no-local` 無しでは隔離が偽装になる。取得直後に base を記録: `git -C <mir> rev-parse <branch> > <mir>/.base`。
6. filter-repo を mirror で(cwd=mir): パス除去 `--path-regex '<regex>' --invert-paths`(binary/データは redact 不能ゆえパス除去)、文字列 redact `--replace-text <file>`、commit message の redact `--replace-message <file>`(同じ形式でよい)、author 書き換え `--mailmap <file>`(個人 email → noreply)。四つは1回で合成できる。
   - `--replace-text` は blob にしか効かない。commit message には `--replace-message` が別に要る。PII を除去した時の commit が、除去した物の一覧として message に実名を書く形が実在する ── 消した本人の commit が最後の残存になる。
   - 置換規則には語の全ての形を並べる。長い形だけ書くと短い形が残る(`<社名>生命` だけ書くと `<社名>` 単体が残る)。英字表記・略称・ローマ字も別の語。長い形を先に置く。
   - zsh は unquoted 変数を word-split しないので `python3 /path/git-filter-repo ...` は直書きする(変数展開でハマる)。
7. mirror を検証してから push。4 つを別々に見る。
   - 全 object の中身: `git -C <mir> rev-list --all --objects | awk '{print $1}' | git -C <mir> cat-file --batch > <dump>` の後に dump を `LC_ALL=C grep -a` する。`rev-list --all --objects | grep` は object の一覧(oid と path)を見るだけで中身を読まない ── path に出ない語は素通りする。
   - grep には `-a` と `LC_ALL=C` を両方付ける。dump には tree object の生バイトが混ざるので、grep はこれをバイナリ file と見なす。実測(語が確かに在る dump に対して): BSD grep は UTF-8 locale だと `-a` を付けても見逃し、`LC_ALL=C` で見つける。agent の shell の `grep` は ugrep へ差し替えられていて `-I`(バイナリ file を読まない)が既定で付くため、`-a` が無いと file ごと走査から外れる。どちらも「一致なし」を返すので、無検査と clean が区別できない。片方だけでは足りない。
   - しかも外れるかどうかは並びで決まる。ugrep はバイナリ判定を先頭ブロックで下すので、先頭が commit object(text)の大きな dump は走査され、NUL が早く来る小さな dump は丸ごと外れる。小さな repo で試すと通り、本番で黙って外れる。
   - 陽性対照を必ず1つ通す。その dump に確実に在る語(`git-filter-repo` でも repo 名でもよい)を同じコマンド・同じ flag で引き、件数が 0 でないことを見てから、消したい語の 0 を信じる。flag も locale も grep の実装も環境で変わるので、「この形なら大丈夫」と覚えるのではなく、その場の instrument が生きていることを毎回1行で示す。
   - 走査量の下限を必ず確かめる(`wc -c < <dump>`)。`cat-file --batch` は object 名を stdin から読む。`xargs` で引数として渡すと引数を無視して EOF を受け取り、0 バイト読んで正常終了する。grep は空入力に 0 を返すので、「0 件見つかった」と「0 バイト検査した」が同じ 0 に見える。書き換え前の同じ走査と bytes を比べ、桁が合わない時は検査できていない。
   - commit message: `git -C <mir> log --all --format='%B' | grep`。
   - author と committer: `git -C <mir> log --all --format='%ae%n%ce' | sort -u`。author だけ見ると committer 側が残る。
   - 検証が 0 でも、それは検査した語についてだけの 0。語の別の形(短縮・英字表記)を思いつくたびに足して測り直す。
8. force-push の直前に live HEAD を再照合(★今回もう1つの落とし穴): mirror を取った後に別セッションが commit していると、force-push がそれを消す。照合は目視でなく機械で止める: `git fetch && [ "$(git rev-parse origin/<branch>)" = "$(cat <mir>/.base)" ] || echo DRIFT` ── DRIFT が出たら push せず mirror を取り直す(step 5 から)。
9. force-push: `git -C <mir> remote add gh <url> && git -C <mir> push gh --force <branch>:<branch>`(公開面の全 branch)。
10. live local を整合(旧 dirty 履歴の再 push を防ぐ): `git fetch` → 未 checkout branch は `git branch -f <b> origin/<b>` → checkout 中の branch は `git reset --soft origin/<b>`(WIP 保持)。
11. 旧オブジェクトを local から purge: 旧履歴を握る ref(古い branch・ghost worktree)を全削除 → `git reflog expire --expire=now --all && git gc --prune=now`。旧 commit が `git cat-file -e` で消えたか確認。
12. backup/mirror(漏洩物を含む一時物)を検証後に削除。

## 対照試験

`tests/ab_dumpgrep.sh`。語が確かに在る dump に対して、grep の実装 x locale x `-a` の全組合せを引き、どの形が見逃すかを並べる。step 7 の grep の形を変えたら走らせる。

## この手順が防ぐ、今回踏んだ轍
- feature branch を綺麗にして「HEAD clean」と誤認 → 公開 branch には残っていた(step 4 で防ぐ)。
- stale mirror を force-push して並走 commit を消した → 中身は保全できたが事故(step 8 で防ぐ)。
- `git add -A` で他セッションの WIP を巻き込んだ → 明示パス add に(全般)。
- PII 除去中の commit 自身が gmail を author に焼いた → 先に identity を noreply に(setup.sh が起こす)。

## 反肥大 gate
これは「起きてしまった漏洩の事後始末」の手順。一次予防は leak-check(commit/push hook)と実データ隔離(*-private/)であって、この rewrite を常用に落とさない。使うのは既に履歴へ入った時だけ。

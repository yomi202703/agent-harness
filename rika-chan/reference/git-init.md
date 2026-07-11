# git-init パス ── git 未導入の repo を「漏らさない形」で git 管理に載せる

rika-chan が repo に入って `.git` が無い時、または owner が「git 入れて」と言った時の bootstrap。素の `git init && git add -A` は secrets・状態・PII を巻き込むので使わない。allow-list の gitignore と leak-check を最初から噛ませる。

## 手順(固定順)

1. 現状確認: `git rev-parse --git-dir 2>/dev/null` で既存 git を確認。あれば init しない。
2. `git init` と identity: 
   - `git init`
   - `git config user.name '<handle>'`
   - `git config user.email '<handle>@users.noreply.github.com'` ── 個人 email を commit author に焼かない(GitHub noreply)。
3. allow-list の .gitignore を置く(下のテンプレ)。「全部無視 → 意図した物だけ復活」── 追跡は明示した物だけになり、secrets/状態/PII の事故混入を構造的に防ぐ。
4. leak-check を噛ませる:
   - denylist: `cp <rika-chan>/reference/.leak-denylist.example ./.leak-denylist`(または repo 直下の任意箇所)に実名・勤務先・顧客名を書く。.leak-denylist は gitignore 必須。
   - hook 2枚(commit と push): `cp <rika-chan>/reference/hooks/pre-commit .git/hooks/pre-commit && cp <rika-chan>/reference/hooks/pre-push .git/hooks/pre-push && chmod +x .git/hooks/pre-commit .git/hooks/pre-push`。pre-commit は staged を、pre-push は push 差分全体を検査(feature branch 経由の漏洩の最後の砦)。
5. 初回 commit の前に全数監査: `sh <rika-chan>/reference/leak_scan.sh --tracked`。fail なら redact/gitignore してから。
6. `git add -A && git commit`(hook が最終ゲート)。remote を付けるなら private を既定にし、public 化は leak_scan --tracked が pass してから。

## allow-list .gitignore テンプレ(全部無視 → 意図した物だけ復活)

```gitignore
# Allow-list: 全部無視してから、公開/追跡してよい物だけ復活させる。
/*
!/.gitignore
!/README.md
# 追跡したいトップレベルの物をここに1行ずつ足す(例):
# !/src/
# !/skills/

# 復活させたディレクトリ内でも、状態・秘密・PII は落とす。
**/.DS_Store
**/__pycache__/
**/node_modules/
**/.venv/
**/.env
!**/.env.example
# 開発履歴・実データ・個人設定はローカル保持(公開しない)。
**/*-private/          # 実データ・機密の退避先(顧客ファイル等)
**/local_defaults.json
.leak-denylist
```

## なぜ allow-list か
deny-list(「これは無視」)は「足し忘れた物が漏れる」失敗モードを持つ ── 実際に ~/.claude の公開 repo は allow-list だったから transcripts/credentials は漏れず、逆に allow-list 内に紛れた実データ・PII だけが漏れた。allow-list は「意図しない物は既定で出ない」を構造で保証し、leak-check が「意図した物に紛れた PII」を二段目で殺す。

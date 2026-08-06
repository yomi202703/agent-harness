---
name: git-init
description: >-
  git 未導入の repo を「漏らさない形」で git 管理に載せる bootstrap。素の `git init && git add -A` は secret・状態・PII を巻き込むので使わず、全部無視してから意図した物だけ復活させる allow-list の .gitignore、noreply identity、leak-check の hook 2枚を最初から噛ませる。repo に `.git` が無い時、または git を入れると言われた時に使う。既に git 化された repo には使わない。
---

# git-init

素の `git init && git add -A` を使わない。追跡は明示した物だけにして、secret / 状態 / PII の事故混入を構造的に防ぐ。

## 手順(固定順)

1. 現状確認: `git rev-parse --git-dir 2>/dev/null` で既存 git を確認。あれば init しない。
2. `git init` と identity:
   - `git init`
   - `git config user.name '<handle>'`
   - `git config user.email '<handle>@users.noreply.github.com'` ── 個人 email を commit author に焼かない(GitHub noreply)。
3. allow-list の .gitignore を置く(下のテンプレ)。
4. leak-check を噛ませる(leak-check skill):
   - denylist: `cp <leak-check>/.leak-denylist.example ./.leak-denylist` に、この repo でだけ効かせたい語を書く(顧客名・案件固有の ID 形は `re:\b[0-9]{13}\b` のように pattern で。実名・勤務先など全 repo 共通の語は leak-check 直下の global 側へ)。`.leak-denylist` は gitignore 必須 ── 追跡すると leak_scan が GATE: error で止める。
   - hook 2枚: `cp <leak-check>/hooks/pre-commit .git/hooks/pre-commit && cp <leak-check>/hooks/pre-push .git/hooks/pre-push && chmod +x .git/hooks/pre-commit .git/hooks/pre-push`。または `git config core.hooksPath <leak-check>/hooks` で丸ごと有効化。pre-commit は staged を、pre-push は push 差分全体を検査する。
5. 初回 commit の前に全数監査: `sh <leak-check>/leak_scan.sh --tracked`。fail なら redact / gitignore してから。
6. `git add -A && git commit`(hook が最終ゲート)。remote を付けるなら private を既定にし、public 化は `--tracked` が pass してから。

## 手順を忘れた時に何が起きるか(2026-08-06 以降)

この skill は読まれた時にしか効かない。読まれなかった場合に手順 2 と 4 を代わりに言う層が入っている ── どれもこの skill を置き換えない(allow-list の中身と denylist の語は、repo を読んで書くしかない)。

- 手順 4 を飛ばした commit / push: `git-gate` hook(Claude の PreToolUse)が止める。hook が無い、実行ビットが無い(git は黙って飛ばす)、別 tool の pre-commit が名前を取っている、のどれでも止まる。gate 無しで走らせる repo は `touch $(git rev-parse --absolute-git-dir)/leak-check-optout`。
- `--no-verify`: 同じ hook が agent に対してだけ止める。owner の端末には hook が無いので escape は残る。
- 手順 2 を飛ばした identity: leak-check の pre-commit が noreply 以外の author email で commit を止める(全 repo・全端末に効く)。業務用の実 email が正しい repo は `git config leak-check.allowEmail true` を一度。
- 手順 3 を飛ばした .gitignore: root commit の時だけ warn。止めはしない(既存 repo の多数が deny-list 形で、止めると gate ごと外される)。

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

## allow-list を崩さない

deny-list(「これは無視」)に書き換えない。deny-list は「足し忘れた物が漏れる」失敗モードを持ち、allow-list は「意図しない物は既定で出ない」を構造で保証する。allow-list に入れた物へ紛れ込む PII は leak-check が二段目で殺す ── 一段目を緩めるとその二段目しか残らない。

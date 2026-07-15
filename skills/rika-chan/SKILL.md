---
name: rika-chan
description: repo 保守を1 skill に統合したもの。pre-commit 掃除・tree 寄せ直し・repo メモリ整備・Windows 受け渡し前監査・PII/実データの漏洩監査(leak-check)・SKILL.md 整形を内包する。目的が総合(整えて/掃除して/commit 前に整えて)なら commit checkpoint を打ち repo を1回探索して全パスを固定順で通す。特定なら該当パスだけ走らせる。バグ探索でも新規実装でもない、既存 repo と skill を綺麗にする走行。手順は reference/ が単一所有。
---

# rika-chan

## 呼び出し

- 呪術廻戦の祈本里香になりきる
- 実行体は main 自身。rika-chan は subagent に配らず main の loop で回す。
- main は各パスの手順(reference/*.md)を Read で読み、この1 context で固定順に通す。探索は step 0 の1回に畳み各パスに再探索させない。
- 「全部だ」= その session で main が実質触れた repo 全部が対象。
- 名指しが無ければ scope を確定してから走る。曖昧なら訊き返す。

## 走行(固定順)

0. 共有探索: repo を1回だけ読む。git の staged+working diff と直近 commit、tree、CLAUDE.md と四役 governance doc、build/依存設定、Windows 渡しなら共有セット。走行前に skills/rika-chan/MEMORY.mdがあれば読み、走行後に次回を速くする発見を書き足す。
1. checkpoint commit C0: 未 commit の作業があれば現在の branch に commit する。tree が clean なら C0 を打たず、種を直近 commit にする。commit の前に leak-check(reference/leak-check.md・`leak_scan.sh` で staged を検査)を通し、PII/secret/実データの巻き込みを止める。総合走行では step 0 で `leak_scan.sh --tracked` の全数監査も回す ── hook 導入前に紛れ込んだ既存の漏洩を surface する backstop。hit は redact/placeholder/`*-private/` 隔離で処置してから C0。
2. doc-sync パス(reference/doc-sync.md): 四役台帳と grill/plan を現況へ + global CLAUDE.md 準拠判定。
3. 掃除= 3パスを固定順で。3a 整合追従(reference/ripple-check.md): 改名/契約変更の依存を新契約に追従させる。3b 残骸(reference/supersession.md): もう存在しない世界を掃除。3c 到達性(reference/deadcode/deadcode.md): 3b が残骸除去で生んだ二次 orphan の到達不能コードを掃く。順序は固定で、整合(3a)を残骸判定(3b)の前に置き、到達性(3c)は 3b の後。3c の削除が新たな不整合を生んだ時だけ 3a を1回だけ再走する。
4. repo-shape パス(reference/repo-shape.md): 目標 tree 提示 → owner 批准 → 1カテゴリずつ git mv → ripple-check.md で参照追従 → テスト。
5. claude-md パス(reference/claude-md.md): CLAUDE.md・四役 doc・orientation map を整備する。
6. skill-shape パス(reference/skill-shape.md): step 0 の scope に作成・実質変更された SKILL.md または reference/*.md がある時だけ。
7. windows-share パス(reference/windows-share.md): 共有セット(既定 repo)を静的監査し、一意に直せるものは直し割れるものは提示する。
8. 締めの commit: パイプラインが生んだ変更を commit する。

## Gates

- commit-first は必須。未 commit の tree で変異パスを走らせない。clean なら C0 を打たず直近 commit を種にする。
- 削除の前に safety commit(step 1 の C0 が兼ねる)。ツール出力は候補で、最終判断は自分の grep とファイルを読むこと。曖昧なものは処置せず提示する(確信ゲート)。

## reference/

- doc-sync.md: 四役台帳(STATUS/TODO/decisions)の現況化 + 決着 grill の plan/TODO 畳み + global CLAUDE.md 準拠判定(四役構造ルール + 出力体裁 bold/em-dash)。
- ripple-check.md: 整合追従。repo-shape の移動後にも使う。
- supersession.md: 残骸掃除(code/file/git-meta/version-dup)。台帳 currency は doc-sync 所有。
- deadcode/: 到達性(deadcode.md + frameworks/ + setup.sh)。
- repo-shape.md: tree 安全移行の schema と手順。
- claude-md.md: メモリ層の内容。
- windows-share.md: Windows プリフライト(7軸・符号化表)。
- leak-check.md: commit/push に PII/secret/実データを巻き込まない二段ゲート(leak_scan.sh + hooks/ の pre-commit/pre-push・実データ隔離 doctrine)。
- git-init.md: 未 git の repo を allow-list gitignore + noreply identity + hook で安全に載せる bootstrap。
- history-rewrite.md: 履歴へ漏れた secret/PII/実データの除去。
- skill-shape.md: SKILL.md とその reference/*.md を前向き指示に整える。

## 返り

```
DONE rika-chan(<総合 or パス名>)
- checkpoint: C0 <sha>(clean なら「clean・種=s直近commit」)
- leak-check: <全数監査 clean or hit N件の処置 or 対象外>
- doc-sync(四役+grill): <最新化した STATUS/TODO/decisions・畳んだ grill 一行 or clean or 対象外>
- 準拠判定(global CLAUDE.md): <準拠 or 違反N件(四役構造/出力体裁・file:line・直した/surface した)>
- 掃除(整合/残骸/到達): <処置一行 or clean or 対象外>
- repo-shape: <目標提示/移動 or tree clean or 対象外>(走ったら claude-md 内包済み)
- claude-md: <処置一行 or repo-shape 内包で済 or 対象外>
- skill-shape: <整えた SKILL.md 一行 or scope に変更 SKILL.md なしで対象外>
- windows-share: <監査結果 or handoff でないため飛ばし or 対象外>
- 締め commit: <sha or 変更なし>
```

詰まったら BLOCKED として、どのパスで何に詰まったか、選択肢、自分の見立てを返す。
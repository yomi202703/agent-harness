---
name: tidy
description: repo 保守を1 skill に統合したもの。pre-commit 掃除・tree 寄せ直し・repo メモリ整備・Windows 受け渡し前監査を内包する。目的が総合(整えて/掃除して/commit 前に整えて)なら commit checkpoint を打ち repo を1回探索して全パスを固定順で通す。特定(整合性を精査して/残骸を片付けて/ツリーを寄せ直して/CLAUDE.md を整備/Windows に渡す前に)なら該当パスだけ走らせる。バグ探索でも新規実装でもない、既存 repo を綺麗にする走行。手順は reference/ が単一所有。Triggers — 整えて, 掃除して, まとめて整えて, commit 前に整えて, Windows に渡す前に整えて, 残骸を片付けて, 整合性を精査して, ツリーを寄せ直して, CLAUDE.md を整備して
---

# tidy

repo 保守の統合走行。目的が総合(整えて/掃除して/commit 前に整えて)なら全パスを固定順で1 context で通す。目的が特定なら該当パスだけ走らせる: 整合性を精査して/残骸を片付けて → aftercare パス、ツリーを寄せ直して → repo-shape パス、CLAUDE.md を整備して → claude-md パス、Windows に渡す前に → windows-share パス。commit-first と単一探索の gate はどちらでも同じ。

## 走行(固定順)

0. 共有探索: repo を1回だけ読む。git の staged+working diff と直近 commit、tree、CLAUDE.md と四役 governance doc、build/依存設定、Windows 渡しなら共有セット。以降のパスにこの理解を渡し、パスに再探索させない。
1. checkpoint commit C0: 未 commit の作業があれば現在の branch に commit する。tree が clean なら C0 を打たず、種を直近 commit にする。
2. aftercare パス(reference/aftercare.md): 整合追従(ripple-check.md)/残骸(supersession.md)/到達性(deadcode/)の3パスを回す。種は step 0。commit-first なので pre-commit 形の種を C0 の diff に読み替える。
3. repo-shape パス(reference/repo-shape.md): tree が散らかっている時だけ。目標 tree 提示 → owner 批准 → 1カテゴリずつ git mv → ripple-check.md で参照追従 → テスト。末尾で claude-md パスを内包するので、走ったら step 4 は済む。tree が AI-native なら素通り。
4. claude-md パス(reference/claude-md.md): repo-shape が走らなかった時だけ。CLAUDE.md・四役 doc・orientation map を整備する。
5. windows-share パス(reference/windows-share.md): 実際の Windows 受け渡しの時だけ。共有セット(既定 repo)を静的監査し、一意に直せるものは直し割れるものは提示する。
6. 締めの commit: パイプラインが生んだ変更を commit する。

## Gates

- commit-first は必須。未 commit の tree で変異パスを走らせない。clean なら C0 を打たず直近 commit を種にする。
- 探索は1回。step 0 の理解を全パスに渡し、パスに repo を再読させない。読むのは reference/ のパス手順だけ。
- claude-md は1回。repo-shape の末尾内包か単独のどちらか。
- windows-share が mutate するのは Windows 受け渡しの時だけ。POSIX に留まる repo に Windows 正規化(改行反転・予約名回避リネーム)を自動適用しない。
- 各パスは work が無ければ自己スキップする。変更ゼロは正常な結果として明記する。
- 開始時にどのパスを走らせるか owner に聞かない。対話は repo-shape の目標 tree 批准と、各パスが surface した割れだけ。破壊的 mv は提示で一拍置く。パス手順が owner 批准を要求する箇所は自己承認せず提案に載せる。

## reference/

- aftercare.md: 3パス router(整合追従/残骸/到達性)。
- ripple-check.md: 参照追従。repo-shape の移動後にも使う。
- supersession.md: 残骸掃除。四役 governance mask を含む。
- deadcode/: 到達性(deadcode.md + frameworks/ + setup.sh)。
- repo-shape.md: tree 安全移行の schema と手順。
- claude-md.md: メモリ層の内容。
- windows-share.md: Windows プリフライト(7軸・符号化表)。

## 返り

```
DONE tidy(<総合 or パス名>)
- 探索: 1回
- checkpoint: C0 <sha>(clean なら「clean・種=直近commit」)
- aftercare: <処置一行 or clean or 対象外>
- repo-shape: <目標提示/移動 or tree clean or 対象外>(走ったら claude-md 内包済み)
- claude-md: <処置一行 or repo-shape 内包で済 or 対象外>
- windows-share: <監査結果 or handoff でないため飛ばし or 対象外>
- 締め commit: <sha or 変更なし>
- owner 批准待ち: <repo-shape 目標/各パスの割れ、なければ「なし」>
```

詰まったら BLOCKED として、どのパスで何に詰まったか、選択肢、自分の見立てを返す。

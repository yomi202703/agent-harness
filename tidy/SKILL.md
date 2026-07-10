---
name: tidy
description: repo 保守を1つに統合した skill。pre-commit 掃除・tree 寄せ直し・repo メモリ整備・Windows 受け渡し前監査を内包し、名指しする skill を選ばず目的を言うだけで走る。「整えて」なら commit を打って repo を1回だけ探索し、その共有理解の上で全パスを固定順で通す(パスごとに別 agent を配ると同じ repo を何度も読み直す冗長探索が出るので、1 context・1探索に畳む)。特定の目的(整合性を精査して/ツリーを寄せ直して/CLAUDE.md を整備/Windows に渡す前に)を言えば、そのパスだけを走らせる。手順の真実は reference/ に単一所有。Triggers — 整えて, 掃除して, まとめて整えて, commit 前に整えて, Windows に渡す前に整えて, 残骸を片付けて, 整合性を精査して, ツリーを寄せ直して, CLAUDE.md を整備して
---

# tidy — repo 保守の統合 skill

repo 保守の4仕事(pre-commit 掃除 / tree 寄せ直し / repo メモリ整備 / Windows 受け渡し前監査)を1つに内包する。owner が skill 名を選ぶ負荷と、パスを別々に配った時の冗長探索の両方を消す。手順の本体(doctrine)は reference/ に単一所有する ── 旧 aftercare / repo-shape / claude-md / windows-share は tidy に統合され、それぞれ reference/ の1パス手順になった。

## 全走行(「整えて」)か、特定パスか

- 目的が総合(「整えて」「掃除して」「commit 前に整えて」)なら、下の全パスを固定順で1 context で通す(要らないパスは自己スキップ)。
- 目的が特定(「整合性を精査して」「残骸を片付けて」→ aftercare パス / 「ツリーを寄せ直して」→ repo-shape パス / 「CLAUDE.md を整備して」→ claude-md パス / 「Windows に渡す前に」→ windows-share パス)なら、そのパスだけを走らせる。commit-first と単一探索の gate は特定パスでも同じ。

## なぜ1 context か(この skill の存在理由)

パスを別々の agent に配ると、各 agent が同じ repo を1から探索し直す ── aftercare は tree+diff、repo-shape は tree+CLAUDE.md+docs+build、claude-md は docs、windows-share は共有セットを、それぞれ再読する冗長。tidy は探索を1回だけ行い(step 0)、その結果を全パスに手渡す。パスは自前で種を再導出せず、渡された共有理解を使う。

## 走行(1 context・固定順)

0. 共有探索 ── repo を1回だけ読む: git の staged+working diff と直近 commit、tree、CLAUDE.md と四役 governance doc、build/依存設定、(Windows 渡しなら)共有セット。これが全パスの種。以後パスは再探索しない。
1. checkpoint commit C0 ── 未 commit の作業があれば、まず現在の branch に commit(整える機械が触る前の綺麗な戻り点)。tree が既に clean なら C0 は打たず、種を直近 commit にする。
2. aftercare パス ── 手順 = reference/aftercare.md(整合追従=reference/ripple-check.md / 残骸=reference/supersession.md / 到達性=reference/deadcode/deadcode.md の3パスを回す router)。種は step 0 で導出済み(本来 pre-commit の未 commit diff が種だが、commit-first なので C0 の diff に読み替える ── 中身は同じ)。
3. repo-shape パス ── 手順 = reference/repo-shape.md。tree が散らかっている時だけ: 目標 tree 提示 → owner 批准 → 1カテゴリずつ git mv → reference/ripple-check.md で参照追従 → テスト。tree が既に AI-native なら何も提案せず素通り。repo-shape パスは末尾で claude-md パスを内包する(memory 層を書く)ので、この段が走ったら step 4 は済む。
4. claude-md パス ── 手順 = reference/claude-md.md。repo-shape が走らなかった時だけ(走ったなら step 3 の末尾で済んでいる)。CLAUDE.md・四役 doc・orientation map を著述/整備。
5. windows-share パス ── 手順 = reference/windows-share.md。この走行が実際の Windows 受け渡しの時だけ。共有セット(既定 = repo・部分だけ渡すなら owner がそう言う)を静的監査し、一意に直せるものは直し割れるものは提示。
6. 締めの commit ── パイプラインが生んだ変更を commit。

## Gates(常時)

- commit-first は必須。未 commit の tree の上で変異パスを走らせない(綺麗な戻り点が無いと危険)。clean なら C0 を打たず直近 commit を種に。特定パス走行でも同じ。
- 探索は1回。step 0 の共有理解を全パスに渡し、パスに再探索させない ── これがこの skill の主目的。読み込むのは reference/ のパス手順だけで、repo の再読ではない。
- claude-md は正確に1回。repo-shape の末尾内包で済むか、単独で走るかのどちらか一方 ── 二重に走らせない。
- windows-share が mutate するのは実際の Windows 受け渡しの時だけ。POSIX に留まる repo に Windows 正規化(改行反転・予約名回避リネーム等)を自動適用すると壊すので、handoff でなければこの段を飛ばす。他と違うのは種類でなく安全のため ── 相手が Windows なだけの同じ「整える」段。
- 各パスは work が無ければ自己スキップ。変更ゼロは正常 ── ゼロと明記し水増ししない。
- 開始時に「どのパスを走らせるか」を owner に聞かない(総合か特定かは目的語から tidy が判定)。唯一の対話は repo-shape の目標 tree 批准と、各パスが surface した割れだけ。破壊的 mv は勝手に走らせず提示で一拍置く。
- 各パス手順が owner 批准・提案止まりを要求する箇所は自己承認しない ── 提案として報告に載せる。

## reference/ の構成(手順の単一所有)

- reference/aftercare.md ── 3パス router(整合追従/残骸/到達性)。
- reference/ripple-check.md ── 参照追従(repo-shape の移動後にも使う)。
- reference/supersession.md ── 残骸掃除(四役 governance mask を含む)。
- reference/deadcode/ ── 到達性(deadcode.md + frameworks/ + setup.sh)。
- reference/repo-shape.md ── tree 安全移行の schema と手順。
- reference/claude-md.md ── メモリ層の内容。
- reference/windows-share.md ── Windows プリフライト(7軸・符号化表)。

## 返り(最終報告 = これだけ)

```
DONE tidy(<総合 or パス名>)
- 探索: 1回(共有・パス再探索なし)
- checkpoint: C0 <sha>(clean で未実施なら「clean・種=直近commit」)
- aftercare: <処置一行 or clean or 対象外>
- repo-shape: <目標提示/移動 or tree clean・素通り or 対象外>(走ったら claude-md 内包済みと明記)
- claude-md: <処置一行 or repo-shape 内包で済 or 変更なし or 対象外>
- windows-share: <監査結果 or handoff でないため飛ばし or 対象外>
- 締め commit: <sha or 変更なし>
- owner 批准待ち(あれば一行ずつ): <repo-shape 目標/各パスの割れ>
```

詰まった時: BLOCKED として、どのパスで・何に詰まったか・選択肢・自分の見立てを返す。

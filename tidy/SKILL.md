---
name: tidy
description: 保守を1つの実行体に内包した入口。名指しする skill を選ばず「整えて」と言うだけで、commit を打ってから repo を1回だけ探索し、その共有理解の上で保守パス(aftercare / repo-shape / claude-md / windows-share)を固定順で通す。狙いは冗長探索の排除 ── パスごとに別 agent を配ると同じ repo を4回読み直す「変な探索コスト」が出るので、tidy は1 context・1探索で全パスを回す。各パスの手順(doctrine)は元の skill が単一所有し、tidy は実行時に読み込んで複製しない。あなたが決めるのは目的だけ。Triggers — 整えて, 掃除して, まとめて整えて, commit 前に整えて, Windows に渡す前に整えて
---

# tidy — 保守を1実行体に内包する

これは保守 skill 家族を1つの実行体に内包した入口。owner が skill 名を選ぶ負荷と、パスを別々に配った時の冗長探索の両方を消す。目的(「整えて」「Windows に渡す前に整えて」)を言えば、tidy が repo を1回だけ探索し、その1つの理解の上で要るパスだけを固定順で通す。

内包の作り方は「1 context 実行 + doctrine は DRY」: パスの手順本体は元の skill(aftercare / repo-shape / claude-md / windows-share)が単一所有したままで、tidy は実行時にそれらを読み込んで、この1つの context で通す。手順を tidy に複写しない ── だから4 skill は単体でも呼べるし、doctrine の真実は1箇所に残る。tidy が所有するのは3つだけ: 走行前の commit checkpoint・共有探索・パスの順序と統合判断。

## なぜ1 context か(この skill の存在理由)

パスごとに別 agent を dispatch すると、aftercare は tree+diff、repo-shape は tree+CLAUDE.md+docs+build、claude-md は docs、windows-share は共有セットを、それぞれ1から読み直す ── 同じ repo の4重探索。tidy はこれを排除する: 探索を1回だけ行い(下記 step 0)、その結果を全パスに手渡す。パスは自前で種を再導出せず、渡された共有理解を使う。

## 走行(1 context・固定順)

0. 共有探索 ── repo を1回だけ読む: git の staged+working diff と直近 commit、tree、CLAUDE.md と四役 governance doc、build/依存設定、(Windows 渡しなら)共有セット。これが全パスの種。以後パスは再探索しない。
1. checkpoint commit C0 ── 未 commit の作業があれば、まず現在の branch に commit(整える機械が触る前の綺麗な戻り点)。tree が既に clean なら C0 は打たず、種を直近 commit にする。
2. aftercare パス ── 手順 = ~/.claude/skills/aftercare/SKILL.md と reference/(ripple-check.md=整合追従 / supersession.md=残骸 / deadcode/=到達性)。種は step 0 で導出済み(本来 pre-commit の未 commit diff が種だが、commit-first なので C0 の diff に読み替える ── 中身は同じ)。3パスをこの context で通す。
3. repo-shape パス ── 手順 = ~/.claude/skills/repo-shape/SKILL.md。tree が散らかっている時だけ: 目標 tree 提示 → owner 批准 → 1カテゴリずつ git mv → 参照追従 → テスト。tree が既に AI-native なら何も提案せず素通り。repo-shape は末尾で claude-md を内包する(memory 層を書く)ので、この段が走ったら step 4 は済む。
4. claude-md パス ── 手順 = ~/.claude/skills/claude-md/SKILL.md。repo-shape が走らなかった時だけ(走ったなら step 3 の末尾で済んでいる)。CLAUDE.md・四役 doc・orientation map を著述/整備。
5. windows-share パス ── 手順 = ~/.claude/skills/windows-share/SKILL.md。この走行が実際の Windows 受け渡しの時だけ。共有セット(既定 = repo・部分だけ渡すなら owner がそう言う)を静的監査(必須配布物欠落・ホーム依存パス・mac 専用コマンド・符号化/改行・漏洩・Windows 名の不正・手順欠落)、一意に直せるものは直し割れるものは提示。
6. 締めの commit ── パイプラインが生んだ変更を commit。

## Gates(常時)

- commit-first は必須。未 commit の tree の上で変異パスを走らせない(綺麗な戻り点が無いと危険)。clean なら C0 を打たず直近 commit を種に。
- 探索は1回。step 0 の共有理解を全パスに渡し、パスに再探索させない ── これがこの skill の主目的。読み込むのは各パスの手順(doctrine)だけで、repo の再読ではない。
- claude-md は正確に1回。repo-shape の末尾内包で済むか、単独で走るかのどちらか一方 ── 二重に走らせない。
- windows-share が mutate するのは実際の Windows 受け渡しの時だけ。POSIX に留まる repo に Windows 正規化(改行反転・予約名回避リネーム等)を自動適用すると壊すので、handoff でなければこの段を飛ばす。他と違うのは種類でなく安全のため ── 相手が Windows なだけの同じ「整える」段。
- 各パスは work が無ければ自己スキップ。変更ゼロは正常 ── ゼロと明記し水増ししない。
- 開始時に「どのパスを走らせるか」を owner に聞かない(選ぶのが tidy の仕事)。唯一の対話は repo-shape の目標 tree 批准と、各パスが surface した割れだけ。破壊的 mv は勝手に走らせず提示で一拍置く。
- 各パスの doctrine が owner 批准・提案止まりを要求する箇所は自己承認しない ── 提案として報告に載せる。

## 返り(最終報告 = これだけ)

```
DONE tidy
- 探索: 1回(共有・パス再探索なし)
- checkpoint: C0 <sha>(clean で未実施なら「clean・種=直近commit」)
- aftercare: <処置一行 or clean>
- repo-shape: <目標提示/移動 or tree clean・素通り>(走ったら claude-md 内包済みと明記)
- claude-md: <処置一行 or repo-shape 内包で済 or 変更なし>
- windows-share: <監査結果 or handoff でないため飛ばし>
- 締め commit: <sha or 変更なし>
- owner 批准待ち(あれば一行ずつ): <repo-shape 目標/各パスの割れ>
```

詰まった時: BLOCKED として、どのパスで・何に詰まったか・選択肢・自分の見立てを返す。

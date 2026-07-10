---
name: tidy
description: 保守の指揮者。名指しする skill を選ばず「整えて」と言うだけで、commit を打ってから保守 skill 家族(aftercare / repo-shape / claude-md / windows-share)を固定順で配り、段ごとに diff を読んで統合する1つの入口。あなたが決めるのは目的だけ、どれを走らせるかは repo 状態から tidy が選ぶ。各 section は自分の doctrine の家を保ち単体でも呼べる(指揮者はバイオリン奏者を溶かし込まない)。Triggers — 整えて, 掃除して, まとめて整えて, commit 前に整えて, Windows に渡す前に整えて
---

# tidy — 保守の指揮者

これは保守 skill 家族の1つの入口。owner が skill 名を選ぶ負荷を消すためにある ── 目的(「整えて」「Windows に渡す前に整えて」)を言えば、tidy が repo の状態を読んで要る section だけを固定順で配る。tidy 自身は主ループで走る指揮者で、実装は既存の型付き section agent(aftercare / repo-shape / claude-md / windows-share)に配る。tidy が所有するのは3つだけ: 走行前の commit checkpoint・section の順序・段間の diff 読みと統合。section の doctrine は複写しない。

## 何を回すか

commit-first の checkpoint を打ってから、section を固定順で配り、各段の diff を現物で読んでから次へ進む。各 section は「やることが無ければ何もしない」= 綺麗な段は無音。だから owner は「雑に全部」呼んでよく、churn は出ない(無音の段は変更ゼロ)。

## 固定配線(毎走行)

1. checkpoint commit C0 ── 未 commit の作業があれば、まず現在の branch に commit する(整える機械が tree を触る前の綺麗な戻り点)。tree が既に clean なら C0 は打たず、aftercare の種を直近 commit にする。
2. aftercare を配る ── 種 = C0(commit 範囲)。整合追従・残骸掃除・到達性の3パス。aftercare は本来 pre-commit(未 commit diff が種)だが、commit-first なので種を C0 の diff に読み替える(中身は同じ・読む場所が working tree から commit に変わるだけ)。
3. repo-shape を配る ── tree が散らかっている時だけ。探索 → 目標 tree 提示 → owner 批准 → 1カテゴリずつ git mv → ripple-check → テスト。repo-shape は末尾で必ず claude-md を内部連鎖する(memory 層を書く)ので、この段が走ったら claude-md は済む。tree が既に AI-native なら repo-shape は何も提案せず素通り。
4. claude-md を配る ── repo-shape が走らなかった時だけ(走ったなら §3 の末尾連鎖で済んでいる)。CLAUDE.md・四役 governance doc・orientation map を著述/整備。
5. windows-share を配る ── この走行が実際の Windows 受け渡しの時だけ。共有セット(既定 = repo・部分だけ渡すなら owner がそう言う)を対象に、必須配布物欠落・ホーム依存パス・mac 専用コマンド・符号化/改行・漏洩・Windows 名の不正・手順欠落を静的監査し、一意に直せるものは直し割れるものは提示。
6. 締めの commit ── パイプライン自身が生んだ変更(section の修正)を commit する。

## 各段の配り方

- section は全て sonnet の型付き agent。agent type で配り、model は上書きしない(判断は指揮者=主ループと repo-shape の批准 gate に宿る)。
- 各 section が返ったら、要約でなく diff を現物で読んでから次段へ進む(global CLAUDE.md「diff を自分で読む」)。
- repo-shape の破壊的 mv は「目標提示で一拍置く」批准 gate を残す。どの section が surface した割れも、勝手に処置せず提示に載せる。
- section へ渡すのは対象 repo・種・固有の縛りだけ。手順は各 section の doctrine が持つ ── tidy は複写しない。

## Gates(常時)

- commit-first は必須。未 commit の tree の上で変異する section を走らせない(綺麗な戻り点が無いと危険)。tree が clean なら C0 を打たず直近 commit を種にする。
- claude-md は正確に1回。repo-shape の末尾連鎖で済むか、単独で走るかのどちらか一方 ── 二重に配らない。
- windows-share が mutate するのは実際の Windows 受け渡しの時だけ。POSIX に留まる repo に Windows 正規化(改行反転・予約名回避のリネーム等)を自動適用すると壊すので、handoff でなければこの段を飛ばす。windows-share が他と違うのは種類でなく安全のため ── 相手が Windows なだけの同じ「整える」段。
- 各 section は work が無ければ自己スキップ。変更ゼロは正常な結果 ── ゼロと明記し、水増ししない。
- 開始時に「どの section を走らせるか」を owner に聞かない(選ぶのが tidy の仕事)。唯一の対話は repo-shape の批准と、各段が surface した割れだけ。

## 返り(最終報告 = これだけ)

```
DONE tidy
- checkpoint: C0 <sha>(clean で未実施なら「clean・種=直近commit」)
- aftercare: <処置一行 or clean>
- repo-shape: <目標提示/移動 or tree clean・素通り>(走ったら claude-md 連鎖済みと明記)
- claude-md: <処置一行 or repo-shape 連鎖で済 or 変更なし>
- windows-share: <監査結果 or handoff でないため飛ばし>
- 締め commit: <sha or 変更なし>
- owner 批准待ち(あれば一行ずつ): <repo-shape 目標/各段の割れ>
```

詰まった時: BLOCKED として、どの段で・何に詰まったか・選択肢・自分の見立てを返す。

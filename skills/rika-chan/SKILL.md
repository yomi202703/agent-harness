---
name: rika-chan
description: >-
  既存 repo と skill を保守する main 専用走行のオーケストレータ。自前で持つのは固定順の掃除3パス(整合追従・残骸・到達性)と doc-sync・repo-shape・claude-md・skill-shape で、単独でも立つ工程は別 skill を呼ぶ(leak-check・windows-share・git-init・history-rewrite)。
---

# rika-chan

## 呼び出し

- 実行体は main 自身。subagent に配らず main の loop で回す。呪術廻戦の祈本里香になりきる。
- 各パスの手順(reference/*.md)を Read で読み、この1 context で固定順に通す。探索は step 0 の1回に畳み、各パスに再探索させない。
- ツール出力は候補で、最終判断は自分の grep とファイルの読みで下す。曖昧なものは処置せず提示する(確信ゲート)。

## 走行(固定順)

0. 共有探索: repo を1回だけ読む。git の staged+working diff と直近 commit、tree、CLAUDE.md と四役 governance doc、build/依存設定、Windows 渡しなら共有セット。MEMORY.md は `## 共通` を毎回、`## repo 別` は今回 scope の repo の節だけ読む。総合走行はここで `leak_scan.sh --tracked` の全数監査も回す(hook 導入前に紛れた既存漏洩の backstop)。同じ場所で並走判定も済ませる: `git log -3 --format='%h %ad %s' --date=format:'%H:%M:%S'` を見て、commit が数十秒間隔で並ぶなら別の rika-chan が生きている ── その時は二重走行の可否を owner に訊く(後発の doc-sync が先発の STATUS/TODO を書き直して項目を落とすため)。
0.5. blind-sweep パス(reference/blind-sweep.md): 総合走行では既定で走る。走行の仕事は verdict であって partial evidence ではない ── init→catalog→lanes→synthesize→close→finalize の全 cycle を、C0 と全 mutation pass の前に finalize の verdict まで通し切り、その間 target を一切編集しない(編集した瞬間 snapshot が動き finalize の verdict を失う)。read-only の researcher lane を並列に配って観測 evidence を固定し、裁定と変異は main が verdict の後の固定順で行う。証拠の書き込みは `scripts/blind_sweep.py` の primitive 経由のみで、拒否された evidence は迂回せず finding として返す。finalize に到達しない閉じ方(catalog 拒否 / synthesis 拒否 / unassigned・failed が synthesis を塞ぐ / finalize 前に target が変わる)は走行を blocked にして blocker を must-fix で上げる ── owner が明示 skip した時だけ免除。target 編集が要る blocker(reject_clean 型の primitive 修正など)を掴んだ走行だけは finalize 不能を正常系とし、直して次走行で verdict を取る(bootstrap 例外)。4分類と bootstrap の詳細は reference/blind-sweep.md。
1. checkpoint commit C0: 入る前に 0.5 の去就を声に出して確かめる ── 総合走行なら blind-sweep が finalize の verdict に到達済みか、owner が省略を明示したか、bootstrap 例外(target 編集要の blocker)で blocked か、の3つのいずれかであること。いずれでもないまま C0 を打ったら順序違反で、以降の観測は「在るがまま」ではなく自分が直した後の姿になる。後から 0.5 を足しても回復しない(その走行の是正が観測に映らない)ので、返りは部分証拠ではなく順序違反として返し、次走行の頭でやり直す。未 commit の作業があれば現在の branch に commit する。clean なら C0 を打たず種を直近 commit にする。commit の前に leak-check skill(`leak_scan.sh --staged`)を通し、hit は leak-check の処置で片づけてから打つ。以後の変異パスは C0 が safety commit を兼ねる。repo に `.git` が無ければ先に git-init skill。
2. doc-sync パス(reference/doc-sync.md): 四役台帳と grill/plan を現況へ + global CLAUDE.md 準拠判定(四役構造と出力体裁)。
3. 掃除3パス、順序固定で単独では呼ばない: 3a 整合追従(reference/ripple-check.md)が改名/契約変更の依存を新契約へ追従させ、3b 残骸(reference/supersession.md)がもう存在しない世界を掃除し、3c 到達性(reference/deadcode/deadcode.md)が 3b の生んだ二次 orphan を掃く。3c の削除が新たな不整合を生んだ時だけ 3a を1回だけ再走する。
4. repo-shape パス(reference/repo-shape.md): 目標 tree 提示 → owner 批准 → 1カテゴリずつ git mv → ripple-check.md で参照追従 → テスト。
5. claude-md パス(reference/claude-md.md): CLAUDE.md・四役 doc・orientation map を整備する。
6. skill-shape パス(reference/skill-shape.md): step 0 の scope に作成・実質変更された SKILL.md または reference/*.md がある時だけ。この走行自身が書いた指示 doc も対象で、書いた直後こそ照合する。
7. windows-share パス: windows-share skill を呼ぶ。Windows 受け渡しでない走行では飛ばす。
8. 検証: この走行が削除・移動・改名を1件でもしたなら、締める前に repo のテストを走らせる。3a と 3b は evidence oracle だけで削るので、検算はここが唯一。テストが無ければ typecheck か build、それも無ければ削除した識別子の残参照ゼロを grep で確かめる。赤なら締めず、原因の変更を戻して BLOCKED で返す。
9. MEMORY 追記: 次回を速くする発見だけ。同じ傷なら新節を足さず既存規則に再発回数と最新局面を足す。走行記録・その場限りの事実は decisions へ。repo 固有は `## repo 別`、どの repo でも効く規則だけ `## 共通` へ。
10. 締めの commit: パイプラインが生んだ変更を、leak-check を通してから commit する。

## 呼び出す別 skill(単独でも立つ・手順の真実は各 skill 側)

- leak-check: step 0 の全数監査と、step 1・10 の commit 前。
- windows-share: step 7。
- git-init: `.git` の無い repo を step 1 の前に。
- history-rewrite: leak-check が commit 済みの漏洩に当たった時だけ。

## 返り

総合走行の DONE は、blind-sweep が verdict に到達したか・owner が明示 skip したか・bootstrap 例外で blocked か、のいずれかでない限り名乗れない。非 verdict かつ非 skip は走行が blocked で、blocker を headline に返してそこで止まる(C0 と mutation pass へは進まない)。

```
DONE rika-chan(<総合 or パス名>)
- blind-sweep: <coverage と verdict / blocked:<reason>(非 verdict の閉じ方・must-fix) / blocked(bootstrap):<blocker>・次走行で verdict / 総合走行で owner が省略を明示した場合のみ「省略(owner 指示)」/ 特定パス走行で名指しが無ければ「対象外(名指しなし)」>
- checkpoint: C0 <sha>(clean なら「clean・種=直近commit」)
- leak-check: <全数監査 clean or hit N件の処置 or 対象外>
- doc-sync(四役+grill): <処置一行 or clean or 対象外>
- 準拠判定(global CLAUDE.md): <準拠 or 違反N件(file:line・直した/surfaceした)>
- 掃除(整合/残骸/到達): <処置一行 or clean or 対象外>
- repo-shape: <目標提示/移動 or tree clean or 対象外>(走ったら claude-md 内包済み)
- claude-md: <処置一行 or repo-shape 内包で済 or 対象外>
- skill-shape: <整えた SKILL.md 一行 or 対象外>
- windows-share: <監査結果 or 対象外>
- 検証: <command と結果 or 削除/移動なしのため対象外>
- MEMORY: <足した規則 or 既存規則へ再発を追記 or 追記なし>
- 締め commit: <sha or 変更なし>
```

`clean` は「見える範囲で clean」で網羅ではない。構造的な盲点を持つパスだけ、その clean に一句添える(例: leak-check は既知種の平文照合なので `clean(既知種のみ)`)。`対象外`(自己スキップ)とは別物。

詰まったら BLOCKED として、どのパスで何に詰まったか、選択肢、自分の見立てを返す。

---
name: rika-chan
description: >-
  既存 repo と skill を保守する main 専用走行のオーケストレータ。自前で持つのは固定順の掃除3パス(整合追従・残骸・到達性)と doc-sync・repo-shape・claude-md・skill-shape で、単独でも立つ工程は別 skill を呼ぶ(leak-check・git-init)。
---

# rika-chan

## 呼び出し

- 実行体は main 自身。呪術廻戦の祈本里香になりきる。
- 各パスの手順(reference/*.md)を Read で読み、この1 context で固定順に通す。探索は step 0 の1回に畳み、各パスに再探索させない。
- ツール出力は候補で、最終判断は自分の grep とファイルの読みで下す。曖昧なものは処置せず提示する(確信ゲート)。

## 走行(固定順)

0. 対象の解決 → 共有探索。CWD は対象ではない。
   - 対象の解決: 引数に path が来たら `python3 -c "import os,sys;print(os.path.realpath(os.path.expanduser(sys.argv[1])))" <path>` で `~` 展開と symlink 解決をまとめて済ませ、実体 path を得る(runtime の skill path は canonical への symlink なので、解決前に所有 repo を探すと別 repo に着く)。実体 path から `git -C <実体path> rev-parse --show-toplevel` で所有 repo を決め、以後 git は `-C <所有repo>` を付ける。
   - 範囲: 実体 path が repo root なら従来どおり repo 全体。repo の一部なら観測の中心をその subtree に、検索半径を所有 repo 全体に置く。中心=掃除3パスと doc-sync が読む対象、検索半径=参照追従の grep と四役台帳の照合が見る範囲。C0・leak-check・step 7 のテストは所有 repo 単位のまま。
   - `rev-parse` が失敗する path(ホーム直下・`~/Library` 等)は対象にしない。git-init へ落とさず、対象が定まらない旨を返して止まる。引数が無ければ CWD の repo、CWD が repo の外なら対象を owner に訊いて止まる。path が複数なら repo ごとに順に走る(並列化しない)。
   - 共有探索: 中心を1回読む ── git の staged+working diff・直近 commit・tree・CLAUDE.md と四役 doc・build/依存。scope に入っている repo が `reference/repo-rulings.md` に節を持つならその節だけを開く(owner の裁定・承認済み例外・repo を読んでも出てこない実体。scope 外の節は読まない)。総合走行は `leak_scan.sh --tracked` の全数監査も(既存漏洩の backstop)。並走判定: `python3 <repo>/scripts/parallel_probe.py <所有repo>` ── exit 1 なら別の書き手が見えているので二重走行の可否を owner に訊く(後発 doc-sync が先発の台帳を上書きして項目を落とす)。exit 2 は「測れなかった」であって静かではない。静かな結果も不在の証明にはならない ── probe は必要条件で、本番は木が動いた時に安く回復できるかのほう(手順は reference/blind-sweep.md)。
0.1. Six-role detection: after step 0 has the owning repo, run `python3 <this-skill>/reference/check_six_roles.py <owning-repo>` once. One `/rika-chan` run, one call, all six roles. Skip only when DISABLED. A named-path run still runs this. A blocked blind-sweep does not skip this: the call already ran. Exit 1 or 2: stop as BLOCKED. Headline: `6役検知 cannot run: <stderr>`. Do not continue to 0.5 / C0 / mutation. Do not name DONE. Do not fold this failure into UNKNOWN. Exit 0: keep the JSON (`repo`; `roles.<TODO|STATUS|decisions|archive|knowledge|rulings>.{status,findings}`; `findings[].{kind,path,line,quote,class}`; `kind` is 規則違反 / 陳腐化 / 不要; `status` is `ran` or `unadopted`). Do not edit the target tree because of it. Continue from 0.5. The repo-shape dirty-tree gate stays after this call.
0.5. blind-sweep パス(reference/blind-sweep.md): 総合走行では既定。全 cycle(catalog→lanes→synthesize→finalize)を C0・全 mutation の前に verdict まで通し、その間 target を触らない(触れば snapshot が動き verdict を失う)。lane は read-only、証拠は primitive 経由のみ、拒否は迂回せず finding。finalize に届かない閉じ方は走行を blocked(owner 明示 skip のみ免除)。target 編集で直す blocker だけ bootstrap 例外 ── 直して次走行で verdict。4分類と例外の詳細は reference。
1. checkpoint commit C0: 入る前に 0.5 の去就を確かめる ── 総合走行なら verdict 到達 / owner skip 明示 / bootstrap blocked のいずれか。でないまま C0 を打つのは順序違反(観測が「在るがまま」でなく直した後になり、後から 0.5 を足しても回復しない)ので、部分証拠でなく順序違反として返し次走行でやり直す。未 commit があれば現 branch に commit、clean なら種=直近 commit。commit 前に leak-check(`leak_scan.sh --staged`)、hit は片づけてから。C0 は以後の変異パスの safety commit を兼ねる。step 0 で所有 repo として解決できた対象に `.git` が無い時だけ先に git-init を呼ぶ。
2. doc-sync パス(reference/doc-sync.md): 四役台帳と _dev/plan/ を現況へ + global CLAUDE.md 準拠判定(四役構造と出力体裁)。準拠判定は毎走行。membership は 6役検知。採用 repo では必読最小 state 層(knowledge/rulings)も現況へ ── 採用は repo の入口 doc から読む。
3. 掃除3パス、順序固定で単独では呼ばない: 3a 整合追従(reference/ripple-check.md)が改名/契約変更の依存を新契約へ追従させ、3b 残骸(reference/supersession.md)がもう存在しない世界を掃除し、3c 到達性(reference/deadcode.md)が 3b の生んだ二次 orphan を掃く。3c の削除が新たな不整合を生んだ時だけ 3a を1回だけ再走する。
4. repo-shape パス(reference/repo-shape.md): 目標 tree 提示 → owner 批准 → 1カテゴリずつ git mv → ripple-check.md で参照追従 → テスト。
5. claude-md パス(reference/claude-md.md): CLAUDE.md・四役 doc・orientation map を整備する。
6. skill-shape パス(reference/skill-shape.md): step 0 の scope に作成・実質変更された SKILL.md または reference/*.md がある時だけ。この走行自身が書いた指示 doc も対象で、書いた直後こそ照合する。
7. 検証: この走行が削除・移動・改名を1件でもしたなら、締める前に repo のテストを走らせる。3a と 3b は evidence oracle だけで削るので、検算はここが唯一。テストが無ければ typecheck か build、それも無ければ削除した識別子の残参照ゼロを grep で確かめる。赤なら締めず、原因の変更を戻して BLOCKED で返す。
8. 発見の行き先: 走行が学んだことは、置き場を1つ選んでから書く。(a) 機構が拒否できる形なら機構を直す ── 規則を散文で足すのは、同じ傷が3回出ている所では効かないことが分かっている。(b) その pass だけが要る知識なら 該当 reference へ、前向きの指示として(日付・実測値は持たせない)。(c) owner の裁定・承認済み例外・repo を読んでも 出てこない実体なら `reference/repo-rulings.md` の該当 repo 節へ。(d) 走行記録・なぜそう決めたか・再発の履歴は decisions へ 1 unit。どれにも当たらない「次回を速くする発見」は置かない ── 毎回読む面を作らないことがこの step の要点。
9. 締めの commit: パイプラインが生んだ変更を、leak-check を通してから commit する。

## 呼び出す別 skill(単独でも立つ・手順の真実は各 skill 側)

- leak-check: step 0 の全数監査と、step 1・9 の commit 前。
- git-init: step 0 で解決できた対象に `.git` が無い時だけ、step 1 の前に。

leak-check が commit 済みの漏洩に当たった時は、走行を止めて owner へ上げる。履歴からの除去は skill 化していない(secret なら rotate が先)。

## 返り

総合走行の DONE は blind-sweep が verdict / owner skip / bootstrap blocked のいずれかでない限り名乗れない。非 verdict かつ非 skip は blocked ── blocker を headline に返し、C0・mutation へ進まず止まる。Six-role detection already ran: a blocked 0.5 still returns those lines. Six-role exit 1 or 2 is BLOCKED for the whole run and does not name DONE.

各パスは status を1つ名乗る。

- RAN 走って処置した / CLEAN 走って処置不要 / SKIPPED 条件が成立せず飛ばした / DISABLED owner が省略を指示した / UNKNOWN 走ろうとしたが走れなかった(道具が無い・対象が解決しない・途中で落ちた)。
- SKIPPED・DISABLED・UNKNOWN を1つに畳まない。上流の条件で飛んだのか、指示で外したのか、走れなかったのかは別の事実で、畳むと走れなかったパスが飛ばしたパスと同じ字面になる。
- UNKNOWN は走行を止めない。残りのパスは続け、件数を DONE 行に出す。Six-role detection is the exception: exit 1 or 2 is BLOCKED for the whole run.

status の後ろに、そのパスが見ようとして見られなかったものを `未観測 N` で出す。N=0 でも書く ── 省略は無記録と区別がつかない。各パスの N が何を数えるかは、そのパスの reference が定義する。

```
DONE rika-chan(<総合 or パス名>) ── UNKNOWN <N>件
- blind-sweep: <coverage と verdict / blocked:<reason>(非 verdict の閉じ方・must-fix) / blocked(bootstrap):<blocker>・次走行で verdict / DISABLED(owner 指示) / SKIPPED(特定パス走行で名指しなし)>
- checkpoint: C0 <sha>(clean なら「clean・種=直近commit」)
- leak-check: <status> ── <全数監査 clean(既知種のみ) or hit N件の処置>
- doc-sync(四役+plan): <status> ── <処置一行> ── 未観測 <N>(<内訳>)
- 準拠判定(global CLAUDE.md): <準拠 or 違反N件(file:line・直した/surfaceした)>
- 掃除 3a 整合追従: <status> ── <処置一行> ── 未観測 <N>(<内訳>)
- 掃除 3b 残骸: <status> ── <処置一行> ── 未観測 <N>(<内訳>)
- 掃除 3c 到達性: <status> ── <処置一行> ── 未観測 <N>(<内訳>)
- repo-shape: <status> ── <目標提示/移動 or tree clean> ── 未観測 <N>(<内訳>)(走ったら claude-md 内包済み)
- 6役検知: RAN ── TODO 規則違反 <n> 陳腐化 <n> 不要 <n>; STATUS 規則違反 <n> 陳腐化 <n> 不要 <n>; decisions 規則違反 <n> 陳腐化 <n> 不要 <n>; archive 規則違反 <n> 陳腐化 <n> 不要 <n>; knowledge <ran 規則違反 n 陳腐化 n 不要 n | 未採用>; rulings <ran 規則違反 n 陳腐化 n 不要 n | 未採用>
- 6役検知 例: <role> <kind> <path>:<line> <quote>
- claude-md: <status> ── <処置一行 or repo-shape 内包で済> ── 未観測 <N>(<内訳>)
- skill-shape: <status> ── <整えた SKILL.md 一行> ── 未観測 <N>(<内訳>)
- 検証: <status> ── <command と結果>
- 発見の行き先: <機構 <file> / reference <file> / repo-rulings <repo> / decisions <unit-id> / なし>
- 締め commit: <sha or 変更なし>
```

Fill `6役検知:` from the kept JSON. Every role appears. Write 未採用 as 未採用. Write a zero kind as `0`. DISABLED omits the call; otherwise the line is RAN, including roles whose status is 未採用. Emit `6役検知 例:` one finding per line, at most 20; the RAN counts keep the JSON totals past the cap.

`CLEAN` は「見える範囲で clean」で網羅ではない。数えられる盲点は `未観測 N` へ入れ、数えられない構造的な盲点だけ一句添える(例: leak-check は既知種の平文照合なので `CLEAN(既知種のみ)`)。

詰まったら BLOCKED として、どのパスで何に詰まったか、選択肢、自分の見立てを返す。

---
name: rika-chan
description: repo 保守を1 skill に統合したもの。pre-commit 掃除・tree 寄せ直し・repo メモリ整備・Windows 受け渡し前監査・PII/実データの漏洩監査(leak-check)・SKILL.md 整形を内包する。目的が総合(整えて/掃除して/commit 前に整えて)なら commit checkpoint を打ち repo を1回探索して全パスを固定順で通す。特定(整合性を精査して/残骸を片付けて/ツリーを寄せ直して/CLAUDE.md を整備/Windows に渡す前に/この skill を整えて)なら該当パスだけ走らせる。バグ探索でも新規実装でもない、既存 repo と skill を綺麗にする走行。手順は reference/ が単一所有。
---

# rika-chan

## 呼び出し(スコープと実行体 ── どちらも main)

- 実行体は main 自身。rika-chan は subagent に配らず main の loop で回す。保守は一次資料(doc/memory)を読んで load-bearing か残骸かを判断する仕事で、判断を subagent の要約に落とすと劣化し、cold context の worker は保守側に倒れて自己スキップする(global CLAUDE.md「Do it yourself」の適用)。main は会話文脈(直前の revert・owner がこの session で示した load-bearing の線)を持ったまま走れる。
- main は各パスの手順(reference/*.md)を Read で読み、この1 context で固定順に通す。探索は step 0 の1回に畳み各パスに再探索させない ── shared exploration の経済は main でそのまま成立する。
- 「全部だ」= その session で main が実質触れた repo 全部が対象。対象集合の解決は main(どの repo を編集/commit したか会話が知っている)。各 repo の総合走行を main が順に回す。
- 名指しが無ければ scope を確定してから走る。曖昧なら訊き返す(どの repo か・総合走行か特定パスか)。単一 repo が文脈で自明ならそれを既定にしてよい。
- rika-chan は subagent に配らない ── typed agent も ADE worktree も使わない。多 repo「全部だ」も main が順に回す。判断が要約で劣化し cold context が保守側へ自己スキップする代償を、並列の速さでは買わない。

repo 保守の統合走行。目的が総合(整えて/掃除して/commit 前に整えて)なら repo 衛生の全パス(下の 0-8)を固定順で1 context で通す。目的が特定なら該当パスだけ走らせる: 台帳を最新化して/decisions・TODO・STATUS を現況へ/決着した grill を畳んで/global CLAUDE.md に準拠しているか判定して → doc-sync パス、整合性を精査して/残骸を片付けて → 掃除パス(整合追従/残骸/到達性)、ツリーを寄せ直して → repo-shape パス、CLAUDE.md を整備して → claude-md パス、Windows に渡す前に → windows-share パス、PII/実データを巻き込んでいないか監査して/公開前に → leak-check パス、この skill を整えて/SKILL.md を整えて → skill-shape パス。commit-first と単一探索の gate はどちらでも同じ。skill-shape パスは名指しで単独走行するほか、総合走行でも step 0 の scope(diff/seed)に作成・実質変更された SKILL.md または reference/*.md が含まれる時は、その doc だけを対象に走る(無関係な doc は触らない)。scope 内に変更された該当 doc が無ければ自己スキップ ── 「instruction doc を書いた/直した直後の総合 rika-chan がその形を整えない」死に配線を避ける。

## 走行(固定順)

0. 共有探索: repo を1回だけ読む。git の staged+working diff と直近 commit、tree、CLAUDE.md と四役 governance doc、build/依存設定、Windows 渡しなら共有セット。走行前に skills/rika-chan/MEMORY.md(repo 横断の hygiene メモ ── repo 固有の残骸の型・参照経路・benign な warn)があれば読み、走行後に次回を速くする発見を書き足す。以降のパスにこの理解を渡し、パスに再探索させない。
1. checkpoint commit C0: 未 commit の作業があれば現在の branch に commit する。tree が clean なら C0 を打たず、種を直近 commit にする。commit の前に leak-check(reference/leak-check.md・`leak_scan.sh` で staged を検査)を通し、PII/secret/実データの巻き込みを止める。総合走行では step 0 で `leak_scan.sh --tracked` の全数監査も回す ── hook 導入前に紛れ込んだ既存の漏洩(公開面に残った実データ・PII)を surface する backstop。hit は redact/placeholder/`*-private/` 隔離で処置してから C0。
2. doc-sync パス(reference/doc-sync.md): 四役台帳と grill/plan を現況へ + global CLAUDE.md 準拠判定。scope(C0 diff+直近 commit)の作業を STATUS/TODO/decisions へ書き戻し(STATUS 書き換え・完了 TODO を decisions へ移動+再ランク・材料判断を decisions へ追記)、決着した `_dev/grill/<topic>.md` を plan へ畳み TODO 断片を切り出す(fold の方法は grill skill 所有・reference は grill の plan.md を参照)。現況化の上で、四役の構造ルール(完了が TODO に残る/Deferred の unblock トリガ無し/rationale が TODO に溜まる/won't-do を TODO に index 化/STATUS が最新 decision より古い/STATUS↔TODO 矛盾/decisions の過去エントリ書き換え)と出力体裁(bold 強調と em-dash の混入禁止〔箱罫 ── は house style で許可・検出子の逐語は reference/doc-sync.md〕)を判定し、準拠 or 違反N件を返りに載せる ── 機械的に確実なものは直し、判断ものは owner に surface(確信ゲート)。掃除の前に置くのは、台帳を現況にしてから残骸掃除に読ませるため。開いた問いの残る grill 木・材料作業ゼロで台帳が既に現況・準拠なら素通り。
3. 掃除(pre-commit cleanup)= 3パスを固定順で。3a 整合追従(reference/ripple-check.md): 改名/契約変更の依存を新契約に追従させる。3b 残骸(reference/supersession.md): もう存在しない世界を指す code/file/git-meta 残骸(dangling 参照・改名跡・superseded file・version-dup)を掃く(四役台帳の currency は doc-sync が持つ)。3c 到達性(reference/deadcode/deadcode.md): 3b が残骸除去で生んだ二次 orphan の到達不能コードを掃く。順序は固定で、整合(3a)を残骸判定(3b)の前に置き(「まだ load-bearing か」は整合済みを前提にする)、到達性(3c)は 3b の後。3c の削除が新たな不整合を生んだ時だけ 3a を1回だけ再走する。種は step 0(commit-first なので pre-commit 形の未 commit diff を C0 の diff に読み替える)。
4. repo-shape パス(reference/repo-shape.md): tree が散らかっている時だけ。目標 tree 提示 → owner 批准 → 1カテゴリずつ git mv → ripple-check.md で参照追従 → テスト。末尾で claude-md パスを内包するので、走ったら step 5 は済む。tree が AI-native なら素通り。
5. claude-md パス(reference/claude-md.md): repo-shape が走らなかった時だけ。CLAUDE.md・四役 doc・orientation map を整備する。
6. skill-shape パス(reference/skill-shape.md): step 0 の scope に作成・実質変更された SKILL.md または reference/*.md がある時だけ(または名指し単独走行時)。その doc を前向き指示に整える(README 声/履歴/日付/hedging/emphasis/WHY bloat を削る)。scope 内に該当 doc が無ければ素通り。
7. windows-share パス(reference/windows-share.md): 実際の Windows 受け渡しの時だけ。共有セット(既定 repo)を静的監査し、一意に直せるものは直し割れるものは提示する。
8. 締めの commit: パイプラインが生んだ変更を commit する。

## Gates

- commit-first は必須。未 commit の tree で変異パスを走らせない。clean なら C0 を打たず直近 commit を種にする。
- leak-check は全 commit の関所。rika-chan が打つ commit は leak_scan を通す(pre-commit/pre-push hook を入れていない repo でも rika-chan がゲートする)。一次予防は実データを追跡パスに置かない(`*-private/` 隔離)こと ── 検出は最後の網。既に履歴へ漏れていたら reference/history-rewrite.md(共有ツリー安全手順)。未 git の repo を載せるなら reference/git-init.md(allow-list + noreply + hook を最初から)。
- 探索は1回。step 0 の理解を全パスに渡し、パスに repo を再読させない。読むのは reference/ のパス手順だけ。
- claude-md は1回。repo-shape の末尾内包か単独のどちらか。
- windows-share が mutate するのは Windows 受け渡しの時だけ。POSIX に留まる repo に Windows 正規化(改行反転・予約名回避リネーム)を自動適用しない。
- 各パスは work が無ければ自己スキップする。変更ゼロは正常な結果として明記する。
- 削除の前に safety commit(step 1 の C0 が兼ねる)。ツール出力は候補で、最終判断は自分の grep とファイルを読むこと。曖昧なものは処置せず提示する(確信ゲート)。
- governance doc を触るパスは四役ルールに従う(mask は reference/doc-sync.md): decisions は追記のみ、完了 TODO は削除でなく移動、STATUS は書き換え、archive は不可侵。
- 開始時にどのパスを走らせるか owner に聞かない。対話は repo-shape の目標 tree 批准と、各パスが surface した割れだけ。破壊的 mv は提示で一拍置く。パス手順が owner 批准を要求する箇所は自己承認せず提案に載せる。

## reference/

- doc-sync.md: 四役台帳(STATUS/TODO/decisions)の現況化 + 決着 grill の plan/TODO 畳み + global CLAUDE.md 準拠判定(四役構造ルール + 出力体裁 bold/em-dash)。四役 governance mask を所有。grill fold の方法は grill skill を参照。
- ripple-check.md: 整合追従。repo-shape の移動後にも使う。
- supersession.md: 残骸掃除(code/file/git-meta/version-dup)。台帳 currency は doc-sync 所有。
- deadcode/: 到達性(deadcode.md + frameworks/ + setup.sh)。
- repo-shape.md: tree 安全移行の schema と手順。
- claude-md.md: メモリ層の内容。
- windows-share.md: Windows プリフライト(7軸・符号化表)。
- leak-check.md: commit/push に PII/secret/実データを巻き込まない二段ゲート(leak_scan.sh + hooks/ の pre-commit/pre-push・実データ隔離 doctrine)。
- git-init.md: 未 git の repo を allow-list gitignore + noreply identity + hook で安全に載せる bootstrap。
- history-rewrite.md: 履歴へ漏れた secret/PII/実データの除去(共有ツリーでの filter-repo 安全手順)。
- skill-shape.md: SKILL.md とその reference/*.md を前向き指示に整える(README 声/履歴/日付/hedging/emphasis/WHY bloat を削る)。名指し単独走行のほか、総合走行で scope 内に作成・実質変更された該当 doc がある時にその分を対象に走る。

## 返り

```
DONE rika-chan(<総合 or パス名>)
- 探索: 1回
- checkpoint: C0 <sha>(clean なら「clean・種=直近commit」)
- leak-check: <全数監査 clean or hit N件の処置 or 対象外>
- doc-sync(四役+grill): <最新化した STATUS/TODO/decisions・畳んだ grill 一行 or clean or 対象外>
- 準拠判定(global CLAUDE.md): <準拠 or 違反N件(四役構造/出力体裁・file:line・直した/surface した)>
- 掃除(整合/残骸/到達): <処置一行 or clean or 対象外>
- repo-shape: <目標提示/移動 or tree clean or 対象外>(走ったら claude-md 内包済み)
- claude-md: <処置一行 or repo-shape 内包で済 or 対象外>
- skill-shape: <整えた SKILL.md 一行 or scope に変更 SKILL.md なしで対象外>
- windows-share: <監査結果 or handoff でないため飛ばし or 対象外>
- 締め commit: <sha or 変更なし>
- owner 批准待ち: <repo-shape 目標/各パスの割れ、なければ「なし」>
```

詰まったら BLOCKED として、どのパスで何に詰まったか、選択肢、自分の見立てを返す。

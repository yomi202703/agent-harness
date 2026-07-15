# rika-chan memory ── ~/.claude (skills/*)

main が走行前に読み、走行後に repo 固有の発見を書き足す横断メモ(この skill の実行体は main ── SKILL.md 呼び出し節)。

## repo の癖
- ~/.claude は worktree 禁止(runtime が固定パス読む)。in-context で直接編集・commit。
- 各 skill の _dev/ は **gitignore**(STATUS/TODO/decisions/architecture/grill/plan は on-disk 運用)。_dev 内の doc を直しても git status に出ない ── 掃除は必要だが commit には乗らない。bugs/・narrative/ は tracked。
- 四役の置き場: ivy は _dev/ 配下(STATUS/TODO/decisions/architecture)+ grill(役)= _dev/grill/・plan = _dev/plan/。grill skill も同型(_dev/grill・_dev/plan)。root 直下 grill/ を指す残骸に注意(2026-07-13 に _dev 配下へ移設済み)。
- leak_scan --tracked は毎回 skills/work-report/template.xlsx を [DATAFILE] warn で出す ── テンプレ(実データでない)。benign・放置でよい。
- pdf-to-md/MEMORY.md は別 session WIP(未追跡)── 触らない・commit に含めない。

## よく残る残骸の型(ivy)
- 撤回した routing/UI の「理由コメント」が本体撤去後も残る。例: per-file routing(4f74a9a→699f68e で自 origin に撤回)の justification が workbench.html の刺しコメントに残った。実配線(base()=location.origin)は撤回済みなのでコメントだけ直す。
- UI 素子撤去(☰→⌘B/Finder)後、empty-center の ide-hint・SKILL.md・architecture.md line 12 に旧素子descriptor が残る。STATUS(その session が書いた現況)を ground truth にして追従。
- session 途中で「実装→撤去」した機能は STATUS の achievement 行と削除済みテスト参照が stale で残る(例 2026-07-14 Phase4 検索拡張:トグル/glob/置換を実装後に owner「全文検索だけで十分」で撤去)。doc-sync は STATUS の該当行を「実装→撤去(commit)」へ書き換え+削除テスト参照を消す。code 側の dangling シンボル/orphan CSS/id は撤去 id と CSS クラスをまとめて grep すると 0 件確認が速い。
- Files ツリーは 2026-07-14 に VS Code 化(move/copy/delete/rename移動/gitstatus/filelog/import/outline/lint + クリップボード/preview タブ/Outline/Timeline/問題)。API 契約は ivy-serve.py 冒頭・client は workbench.html ツリー節が canonical。e2e = tests/e2e_tree.mjs(gate 外・実 Chrome CDP)。

## ivy の現行 touchpoint
- file watcher: ivy-serve /api/treeevents(_api_viewevents の dir 版・scandir 1s poll)+ workbench watchTreeDir(SSE 常に1本=最深 dir 追従・HTTP/1.1 接続上限対策)。
- 実 server 依存の e2e は gate 外で Chrome CDP を使う。
- agent-harness は単一 git tree。並走 session の WIP を rika-chan の commit に混ぜず、自分の hunk だけを扱う。

## 参照経路
- workbench.html: 刺し送信 = 自 origin の base()/ 刺しカード生成 = __ivyOpenStrikeCard。
- 器の不変条件・API 契約・四役置き場は skills/ivy/CLAUDE.md が一次。
- leak_scan.sh = ~/.claude/skills/rika-chan/reference/leak_scan.sh(--tracked で全数）。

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

## 参照経路
- workbench.html: 刺し送信 = 自 origin(line ~1957-2002 base())/ 刺しカード生成 = __ivyOpenStrikeCard / keybind handler ~1641 / empty-hint ~1154。
- 器の不変条件・API 契約・四役置き場は skills/ivy/CLAUDE.md が一次。
- leak_scan.sh = ~/.claude/skills/rika-chan/reference/leak_scan.sh(--tracked で全数）。

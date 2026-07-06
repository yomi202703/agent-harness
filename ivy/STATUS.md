# STATUS — Ivy(2026-07-06)

現在地: Ivy を作業ホームとして配線完了。今後この workbench の作業は ivy/ 配下で回せる。コードの器と物理移行はまだ(P1)。

- 作業ホーム化(配線): ivy/CLAUDE.md がセッション開始の読み順・四役の置き場・外部関連ドキュメントへのポインタ・P1 移行の未了理由を持つ。逆向きにも throughline/_dev/decisions.md 続5、grill-me/_dev/decisions.md、handoffs の STATUS から ivy への前向きポインタを足した。
- 四役: SKILL.md / CLAUDE.md / STATUS.md / TODO.md / _dev/decisions.md(founding)/ _dev/architecture.md(器の確定設計)/ narrative/(命名 grill を凍結)。
- settle 済み: 命名 grill → narrative/2026-07-06_decision-workbench-name.html に凍結、throughline/.lavish のライブページ+strikes は撤去、watcher 停止。命名=Ivy 決着。
- 配線のまま(物理移動せず): P0 の詳細(throughline decisions 続4)、workbench 構想の30問決着(throughline decisions 続3 + narrative)、P0 handoff、poll/serve 機構の実体。append-only 参照が多く、clean tree も未のため。ivy/CLAUDE.md から辿れる。
- serve: :8079 稼働中(throughline/.lavish)。ivy 専用配信は P1 移行で。
- 号令待ち: (1)既存の未コミット変更を commit して clean tree に(P1 の git mv 移行の前提)/ (2)P1 thin-slice app 着手。

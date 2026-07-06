# STATUS — Ivy(2026-07-06)

現在地: Ivy を作業ホームとして配線完了、main に反映済み。wiring(ivy が既存 skill を compose する傘)が確定アーキテクチャ。今後この workbench の作業は ivy/ 配下で回す。

- 作業ホーム化(配線): ivy/CLAUDE.md がセッション開始の読み順・四役の置き場・外部関連ドキュメントへのポインタ・P1 移行の未了理由を持つ。逆向きにも throughline/_dev/decisions.md 続5、grill-me/_dev/decisions.md、handoffs の STATUS から ivy への前向きポインタを足した。
- 四役: SKILL.md / CLAUDE.md / STATUS.md / TODO.md / _dev/decisions.md(founding)/ _dev/architecture.md(器の確定設計)/ narrative/(命名 grill を凍結)。
- settle 済み: 命名 grill → narrative/2026-07-06_decision-workbench-name.html に凍結、throughline/.lavish のライブページ+strikes は撤去、watcher 停止。命名=Ivy 決着。
- 配線のまま(物理移動せず): P0 の詳細(throughline decisions 続4)、workbench 構想の30問決着(throughline decisions 続3 + narrative)、P0 handoff、poll/serve 機構の実体。append-only 参照が多く、clean tree も未のため。ivy/CLAUDE.md から辿れる。
- serve: :8079 稼働中(throughline/.lavish)。ivy 専用配信は P1 移行で。
- main 反映済み: branch ivy-consolidation を main に merge(P0 堅牢化 + ivy scaffold + 配線 + wiring 決定)。
- 物理 fold は当面見送り: 3 skill を ivy 配下へ移すと名指し合成が広範に壊れる(grill-me を fire する6 skill、review-server を compose する4 skill、global doctrine)。review-server は対象外(owner「完全に後回し」+ judge-loop の背骨)。詳細 = _dev/decisions.md 2026-07-06「配線を採用」。
- 号令待ち: P1 thin-slice app(IDE 3領域)。wiring が合成下地を与えるので物理移行は app の前提ではない。物理移行(コード移設 + `.lavish→.ivy`)をやるなら合成モデルの再設計を伴う大規模 refactor で、着手時に専用 grill を切る。

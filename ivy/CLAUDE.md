# CLAUDE.md — Ivy(統合ワークベンチ)作業スコープ

ここは Ivy stream の作業ホーム。今後この workbench の作業は ivy/ 配下で回す。四役ガバナンスは global CLAUDE.md の定義に従い、ここでは enact のみ。

## commit 規約(owner 決定 2026-07-07)
- 成果物更新のたびに commit ── ドキュメント更新と commit を同一化する。号令を待たない。

## セッション開始の読み順
- STATUS.md(現在地)→ TODO.md(次と blocker)→ _dev/decisions.md(なぜ)→ _dev/architecture.md(器の確定設計)→ SKILL.md(器の前向き命令)。

## 四役の置き場
- TODO = TODO.md
- STATUS = STATUS.md
- decisions = _dev/decisions.md(追記のみ・過去を書き換えない)
- 設計(保守)= _dev/architecture.md
- 凍結 narrative = narrative/
- bugs = bugs/(症状台帳 ── 不整合・欠陥を1件1md で格納: 症状/原因/修正/再発ガード。teardown の scar 燃料。修正しても消さない)

## 配線 — まだ ivy に物理移動していない関連ドキュメント
以下は append-only の決定エントリから参照されているため物理移動せず(移動すると参照が壊れる)、ここから辿る:
- P0(poll/server 堅牢化)の詳細決定と E2E 検算 → throughline/_dev/decisions.md 2026-07-06(続4)
- 統合ワークベンチ構想の発散〜決着(30問)→ throughline/_dev/decisions.md 2026-07-06(続3)+ 凍結 throughline/narrative/2026-07-06_decision-poll-conversation.html
- P0 の handoff(完了)→ handoffs/2026-07-06_poll-server-hardening/
- poll/serve 機構の実体(P1 で ivy へ移設予定)→ throughline/templates/{serve.py,serve.sh,logic.html}、grill-me/templates/briefing.html、throughline/scripts/rebake.py
- 命名決定の grill(settle 済み)→ narrative/2026-07-06_decision-workbench-name.html

## まだやっていない(触らない理由)
- throughline/grill-me のコード移設と `.lavish→.ivy` 改名 = 物理 fold。配線採用の決定(_dev/decisions.md)で当面見送り ── 名指し合成が広範に壊れ、合成モデルの再設計を伴う。owner が号令し専用 grill を切ったら。
- global CLAUDE.md の lavish→Ivy・file:// 廃止 doctrine = P2・owner ratify 案件。

## serve(view を localhost で見る)
- Ivy workbench: `sh .ivy/serve.sh` → :8090(templates/ivy-serve.py)。稼働中の各 repo view server(:8077〜、throughline/templates/serve.py + 各 .lavish/serve.sh)を lsof スキャンで集約して開く。server プロセスは session を跨いで生きる。

## セッション開始時に必ず(watcher 再起動)
- 横断 strikes watcher は session と共に死ぬ。開始時に再起動する:
  空の *.strikes.md(.lavish/.ivy 配下・HOME depth<=5)を列挙して .ivy/.watch-list に書き、
  `while true; do for f in $(cat .ivy/.watch-list); do [ -s "$f" ] && exit 0; done; sleep 3; done` を必ず harness 追跡の background task(Bash の run_in_background)で起動する。nohup 等で切り離すと exit が session に通知されず poll が沈黙する(bugs/2026-07-07_watcher-wake-silent.md)。
  開始時点で非空のものは他 stream の queue なので見張らない(横取り禁止)。起きたら該当 strikes を読んで畳み、0 バイトに戻し、watcher を再起動する。

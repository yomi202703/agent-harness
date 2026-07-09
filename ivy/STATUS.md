# STATUS — Ivy

## 現在地(2026-07-09 昼 ── 3層モデルが実戦で1周+並走1周・整理パス4本完了)
役割の3層が器・配線・実戦すべて揃った: owner=枠と好み(ivy の view に刺すだけ)/ main=発注・統合・回収(API 直)/
worker=隔離 worktree で実装・詰まったら gate。実戦: ports 検出を w2 が実装→採用、DnD ゴースト+float 移動を
2体並走(prompt A/B 兼用)→両方採用。整理: skill-shape / repo-shape / claude-md / aftercare を通した。

## 何が動くか
- ADE 画面(orca renderer 写し・操作者は AI): sidebar(repo→worktree→agent)・タブ+ペイン分割(移動/分割/DnD
  ゴースト)・native chat(permission カード)・Explorer/検索・Source Control・diff(行注記→steer)・⌘J・
  Ports(statusbar 🔌+右バー)・floating terminal(ドラッグ移動)。deep-link #ade=<worktreePath>。
- gate-bridge v3: worker ask → watch_gates が main を起こす → triage(枠だけ escalate で木へ)→ owner の刺しは
  /save が逐語・即時で worker に返す。worker 既定モデル = opus。
- 注記画面(lavish 代替): 刺し層 gen=12・木(decision-ivy-dogfooding)・チャット面。旧 fan-out 比較面は撤去。
- daemon 口: state/spawn/steer/gates(escalate/resolve)/gitops(diff/stage 系)/search/file/ports/adopt(3経路)/cleanup。

## 次(TODO 参照)
- P0 review genre の凍結(owner の刺し待ち・経路 gate は木の A-review-impl)。
- dogfooding-2 の常用化(分解できる在庫は既定で ADE 経由)。
- 専用シェル(app モード試行の gate が木に)・複数 repo 並行の残り。

## 器の実装
templates/(canonical 単一ソース群・契約は ivy-serve.py 冒頭)+ ade/(daemon・vendor は改変禁止)+
scripts/(watcher 2本・rebake・vendoring)+ tests/(e2e)+ reference/(genre doctrine)。
運用注意 = CLAUDE.md「器の不変条件」。

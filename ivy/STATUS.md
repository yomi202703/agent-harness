# STATUS — Ivy

## 現在地(2026-07-09 昼 ── URL scope 化+注記画面の自由度/見た目パス完了)
3層モデル(owner=枠と好み/main=発注・統合・回収/worker=隔離実装)は実戦済み。URL が repo を固定する形
(/ = 索引・/<repo名> = 固定 workbench)に移行。注記画面は中タブ二分木化+Conversation overlay 化+
pill 添付全廃+見た目刷新まで済み(owner 刺し 2026-07-09 昼)。

## 何が動くか
- ADE 画面(orca renderer 写し・操作者は AI): sidebar(repo→worktree→agent・agent 行は中央ペイン木へ
  ドラッグ可=chat タブが開く/分割で 2体並置・⌘クリックで複製新タブ)・タブ+ペイン分割(移動/分割/DnD
  ゴースト)・native chat(permission カード)・Explorer/検索・Source Control・diff(行注記→steer)・⌘J・
  Ports(statusbar 🔌+右バー)・floating terminal(ドラッグ移動)。deep-link #ade=<worktreePath>。
- gate-bridge v3: worker ask → watch_gates が main を起こす → triage(枠だけ escalate で木へ)→ owner の刺しは
  /save が逐語・即時で worker に返す。worker 既定モデル = opus。
- 注記画面(lavish 代替): 刺し層 gen=13(Conversation=overlay・pill 添付全廃)・中:右 1:1 既定・
  中タブは ADE 同型の二分木(タブ DnD 5ゾーンで合流/分割)・木(decision-ivy-dogfooding)・チャット面。
- daemon 口: state/spawn/steer/gates(escalate/resolve)/gitops(diff/stage 系)/search/file/ports/adopt(3経路)/cleanup。

## 次(TODO 参照)
- P0 review genre の凍結(owner の刺し待ち・経路 gate は木の A-review-impl)。
- dogfooding-2 の常用化(分解できる在庫は既定で ADE 経由)。
- 専用シェル(app モード試行の gate が木に)・複数 repo 並行の残り。

## 器の実装
templates/(canonical 単一ソース群・契約は ivy-serve.py 冒頭)+ ade/(daemon・vendor は改変禁止)+
scripts/(watcher 2本・rebake・vendoring)+ tests/(e2e)+ reference/(genre doctrine)。
運用注意 = CLAUDE.md「器の不変条件」。

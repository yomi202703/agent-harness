# STATUS — Ivy

## 現在地(2026-07-08 夜4 ── 第7波: orca renderer 全面写し=丸パクリ本丸を完了)
owner「まだ全然まるパクリができていない。やって欲しい」→ renderer を6面に割って読み取り agent 6体で
仕様書き起こし(色・寸法・文言・lucide 名まで逐語)→ vanilla 翻訳で ADE 画面を全面再実装。
workbench.html 直書きをやめ、配信時展開モジュール群(templates/ade-screen-*.js + ade-icons.js)に切り出した。
headless Chrome 実 DOM で検証済み(w1 の実 transcript が chat 面に出るまで3周)。

## 何が動くか(実ブラウザ検証済み)
- ADE 画面(orca renderer 写し): titlebar 36px(Workspace/Tasks/Automations/Agents 切替)・
  左 sidebar(repo→worktree カード→agent 行・状態 dot は orca 逐語)・中央=二分木ペイン分割+タブ帯32px
  (DnD 移動/分割・⌘T/⌘W/⌘D/⌘⇧D/⌘][)・native chat(transcript+composer+permission カード ↵123esc)・
  右 sidebar(Explorer Names/Contents・Source Control・Agents)・statusbar 24px・⌘J palette・Landing・
  composer モーダル(spawn)・deep-link #ade=<worktreePath>。
- daemon 口(拡張): /gitops(status/commit/push/diff/stage/unstage/discard/log)・/search(grep)・
  /file(read/write 登録 root 限定)── 全て curl 実測済み。台帳駆動 fan-out(task→run→DAG→採用→回収)は前波のまま green。
- 注記(lavish 代替): 刺し層 gen=12。ADE 中は footer/pill を body.ade-on で隠す。
- 決定面(ivy 固有・不変): grill 木・凍結・decisions/TODO 同期。

## 次(TODO 参照)
- ADE 残在庫: タブ DnD の磨き(ゴースト)・ports 検出・agent 設定(model/effort)・floating panel 移動。
- P0 review genre 実装(akatsuki 本丸4問への owner の刺し待ち)。
- P1 専用シェル(中身の後)・P1 複数 repo 並行の残り。

## 器の実装
templates/{ivy-serve.py〔口一覧は冒頭・ade-screen 連結展開〕・workbench.html〔shell のみ・契約=window.AdeScreen〕・
ade-icons.js+ade-screen-{00..40}-*.js〔ADE UI 本体〕・strike-layer.js〔gen=12〕}
+ ade/{server,runtime,stores,cli,paths}.ts + ade/vendor/(orca 逐語)+ scripts/{vendor_orca,vendor_lucide}.py。
設計=_dev/architecture.md「ADE の殻」。運用注意=ade/ 編集時は daemon を kill(常駐が古いコードを握る)。

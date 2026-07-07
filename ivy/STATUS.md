# STATUS — Ivy

## 現在地(2026-07-08 夜間 yolo v2 完了)
ivy は lavish/orca/ivy を1本で代替する ADE web app(:8090)になった。owner 追認待ち(1日 dogfood して「見る場所の多さ」の痛みが消えたか体で判定)。

## 何が動くか(全て実ブラウザ e2e 済み・スクショ scratchpad/e2e-*.png)
- agent 管制(orca 代替): 左バー Agents 節で claude agent を spawn/steer/kill・状態3層検出(タイトル分類→claude agents --json→静穏)・agent ごとの git diff タブ。真実は tmux(host-owned)・ttyd で表示。worktree 隔離オプション。
- 注記(lavish 代替): 刺し層 gen=4 = text-range 刺し・layout 監査(/api/layoutreport)・live reload(SSE・scroll 復元)。lavish 同居口も残置。
- 決定面(ivy 固有・不変): grill 木・凍結・decisions/TODO 同期。ADE と同居=orca/lavish が持たない組合せ。
- 資料表示: xlsx(stdlib→表)・pdf(iframe)・csv・md/code・画像。端末タブ・Cmd+数字切替・presence/genre チップ。
- token 帰属: scripts/token_ledger.py(能動・作業単位)+ token_report.py(受動・全体)。

## 次(TODO 参照)
- P0 owner の朝の追認。削る/直す枝は grill 木「根:lavish取り込み」に刺し1つ。
- 開いた問い: Q-review-genre(review genre を ADE とどう差別化するか)。

## 器の実装
templates/{ivy-serve.py〔口一覧は冒頭〕・workbench.html・strike-layer.js〔gen=4〕}+ scripts/{xlsx_to_json,token_ledger,playbook,rebake,token_report}.py。設計=_dev/architecture.md、解析=_dev/shell-analysis-2026-07-08.md。

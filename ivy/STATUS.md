# STATUS — Ivy

## 現在地(2026-07-08 朝 ── owner 追認済み・strikes 一括畳み完了)
ivy は lavish/orca/ivy を1本で代替する ADE web app(:8090)。owner「P0~P1についても完全に動かして問題ない」で v2/v3 追認済み。朝の刺し(木4件+workbench 3件)を畳み、gen=6+workbench 4修正まで実装済み。

## 何が動くか(実ブラウザ e2e 済み)
- agent 管制(orca 代替): Agents 節で spawn/steer/kill・fan-out(orchestrate→compare→merge/cleanup)・状態3層検出・agent diff。許可待ち行に ↵/1/2/3/esc クイックキー(面から答える)。真実は tmux・ttyd で表示。
- 注記(lavish 代替): 刺し層 gen=6 = lavish chrome(Annotate/Explore・注記カード・pill・Conversation)+ Conversation 開閉(💬・狭幅は既定閉)+ chat clear(archive 退避)。text-range・layout 監査・live reload は gen=4 から継続。lavish-axi 委譲口は完全退役。
- 決定面(ivy 固有・不変): grill 木・凍結・decisions/TODO 同期。
- 資料表示: xlsx(原型維持)・pdf・csv・md/code・画像。端末タブ・Cmd+数字。D&D はどこに落としても自由記述への添付(遷移事故封じ)。自由記述は単独送信可。
- token 帰属: scripts/token_ledger.py + token_report.py。

## 次(TODO 参照)
- P0 review genre 実装(owner 設計確定: 理由類似グルーピング・自由記述主体・diff+描画並置)。
- P1 multisession 設計 / fold-worker 計画(どちらも owner 解禁 2026-07-08)。

## 器の実装
templates/{ivy-serve.py〔口一覧は冒頭〕・workbench.html・strike-layer.js〔gen=6〕}+ scripts/{xlsx_to_json,token_ledger,playbook,rebake,token_report}.py。設計=_dev/architecture.md。

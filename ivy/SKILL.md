---
name: ivy
description: 人が意思決定を行う単一の HTML ワークベンチ ── agent が生成した view(いま動く仕組みの図・進行中の決定ブリーフィング・判定レビュー)を1箇所で開き・レンダリングし、ページ上の刺し→送信で agent を起こして畳む poll 会話で駆動する。IDE 形式(左フォルダ / 中タブ / 右 grill)+ 全 repo の view server を lsof スキャンで集約する global workspace。throughline/grill-me/.lavish と reviewserver を1つに畳んだ後継。P1 実装済み ── `sh ~/.claude/skills/ivy/.ivy/serve.sh` で :8090 に立つ。トリガ = Ivy ワークベンチを起動・利用・拡張する、統合後の genre・集約・命名を扱う時。単発の logic 図を焼くのは throughline、単発の決定ブリーフィングを焼くのは grill-me(どちらも Ivy 上で開ける)。
---

Ivy は「1つになった後」の器。今どう動くかの図(logic)・進行中の決定(decision)・判定レビュー(review)・エディタ・prompts を、pluggable な genre として1つの HTML ワークベンチに同居させ、全 repo の view server をその上に集約する。

## 使う
- 起動: `sh ~/.claude/skills/ivy/.ivy/serve.sh [port]` → http://localhost:8090/(既定)。cwd を .ivy に固定してから立てること(ROOT ずれ防止)。8076 は集約 home 専用、8077〜8082 は各 repo の view server が使用中。
- 形: 中:右 = 1:2 固定(右=grill 常設)。左バーは overlay(左上 ☰ で開閉・中身の上に被さる)、ヘッダの repo 選択に同期(既定 = ivy 自身・dogfooding 中)── 中身は repo 状態 notice(view ゼロなら生成促しボタン・server 停止中なら起動ヒント)+ Files ツリーのみ。repo の view はタブに開かず右ペインの選択 box に入る(decision-* 優先・⚠旧世代付き)。中 = タブ(Files から開いた md/code/画像・html=iframe・その他=外部アプリで開くボタン)。
- 送信 = 各 view の右下1個。view の送信成功が親へ 'ivy:sent' → workbench の自由記述(⌥クリック刺し含む)が相乗りで流れる(空なら黙る)。workbench の strikes = .ivy/workbench.strikes.md。添付3経路 = Files ツリーから D&D / OS ファイル D&D / 📎 ボタン。grill はフォーカス復帰で自動リフレッシュ。
- queue の木(TODO の面): dogfooding の木は ivy/TODO.md と同期する ── root = TODO 項目、青 = この phase の開いた問い、橙 = Deferred(トリガ明記)、緑 = 決着の履歴(畳まない)。真実は TODO.md で、木上の回答は畳み時に TODO/decisions へ書き戻す。完了したら次の root を開く。作業中に浮上した問いは root 下に追加し、作業項目なら TODO へも起票する。この木は凍結しない(凍結は単発の決定ブリーフィングの終端)。全緑で放置は木の失敗 ── 畳むたびに「実態に対して開くべき問いが残っていないか」を検める。
- 生成促しボタンで起きたら: その場で勝手に焼かず、相手 repo の TODO.md に1行起票する(無ければ TODO.md を作る)。畳みの返答にその旨を書く ── 冗長な代行より相手 stream の queue に残すのが正(owner 刺し 2026-07-07)。
- workbench を焼いた/立てたら watcher を background で起動する: repo ルートで `while [ ! -s .ivy/workbench.strikes.md ]; do sleep 2; done`(非空= exit =起床)。起きたら刺しを畳み、strikes を 0 バイトに戻す(1 バイトの改行残りでも watcher が誤起床する)。

## 実装(作る/拡張する前に読む)
- _dev/architecture.md ── 器の確定設計(IDE 3領域・genre 群・レンダ対象・集約・北極星)。
- _dev/decisions.md ── founding + 配線採用 + P1 実装時判断(器=集約シェル・per-view 配線・⌥クリック・lavish-axi 不採用・.ivy/:8090)。
- 実体: templates/ivy-serve.py(9口の API、冒頭コメントが契約の一次記述)+ templates/workbench.html(単一HTML)。刺し層の canonical = throughline/templates/strike-layer.js(gen 管理・マーカー展開・手写しコピー禁止。genre 差は <main> の data 属性)。

## 確定制約(実装時に従う)
- 相互作用面は poll 送信のみ。読み取り専用 / file:// フォールバックは持たない ── view は「編集できる真実」で、ただ開くだけの HTML は作らない。
- 単一 HTML・外部依存ゼロ(CDN/<link>/<script src> 禁止)・stdlib のみ。
- genre は後から型を足せる第一級の拡張枠。第一陣 = logic / decision / review / editor / prompts(editor/prompts は P1 では読み取り専用)。
- reviewserver は廃し poll 機構へ一本化。判定レビューは genre の1つとして吸収する。
- 集約は「シェルが発見して iframe」── 既存 skill のコード移設はしない(配線決定)。per-repo server は温存。

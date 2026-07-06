---
name: ivy
description: 人が意思決定を行う単一の HTML ワークベンチ ── agent が生成した view(いま動く仕組みの図・進行中の決定ブリーフィング・判定レビュー)を1箇所で開き・レンダリングし、ページ上のクリック→送信で agent を起こして畳む poll 会話で駆動する。IDE 形式(左フォルダ / 中タブ / 右 grill)+ 全 repo の view を集約する global workspace。throughline/grill-me/.lavish と reviewserver を1つに畳んだ後継。まだ未実装 ── 今は決定と設計の集約先で、poll/serve 機構の実体は throughline(serve.py + logic.html の note-layer)と grill-me(briefing.html)にある。トリガ = Ivy ワークベンチ本体を作る/拡張する、統合後の genre・集約・命名を扱う時。単発の logic 図は throughline、単発の決定ブリーフィングは grill-me を今は使う。
---

Ivy は「1つになった後」の器。今どう動くかの図(logic)・進行中の決定(decision)・判定レビュー(review)・エディタ・prompts を、pluggable な genre として1つの HTML ワークベンチに同居させ、全 repo の view server をその上に集約する。

作る/拡張する前に読む:
- _dev/architecture.md ── 器の確定設計(IDE 3領域・genre 群・レンダ対象・集約・北極星)。
- _dev/decisions.md ── founding の決定(命名 Ivy・単一 skill・集約・reviewserver 廃止・file:// 廃止の段・順序)。
- TODO.md ── 実行キュー(P1 thin-slice app が次)。

いま実装するとき従う確定制約:
- 相互作用面は poll 送信のみ。読み取り専用 / file:// フォールバックは持たない ── view は「編集できる真実」で、ただ開くだけの HTML は作らない。
- 統合後は単一 skill。全 repo の view はローカルの serve 機構(現 throughline/templates/serve.py)を基盤に、1つの global workspace へ集約する。
- genre は後から型を足せる第一級の拡張枠。第一陣 = logic / decision / review / editor / prompts。
- reviewserver は廃し poll 機構へ一本化。判定レビューは genre の1つとして吸収する。

未実装の間、logic 図と決定ブリーフィングの実体は throughline / grill-me に置いたまま。Ivy はその決定と設計の集約点であって、両 skill のコード移設と `.lavish→.ivy` 改名は P1 の移行作業(clean tree + ripple-check + owner ratify を要する)。

# catchup — decisions(append-only)

## 2026-07-10 — 専用実行体 agents/catchup.md を新設(第3陣)
- 保守/定型走行系 skill の agent 化第3陣(owner 承認)。薄い定義: skills preload+tools 縛り+model routing。設計根拠 = ivy _dev/decisions.md 2026-07-10。
- 固有判断: memory フィールドを付けない ── 継続性は story ledger 自身が持つ設計(擬似状態)で、「保存も学習もしない」が skill の原則。agent memory は台帳の二重化+嗜好学習の混入になるため明示的に不使用。tools に WebFetch/WebSearch を付与。

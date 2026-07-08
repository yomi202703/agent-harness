# ADE poll の catch が render 例外を握り潰し「画面が空のまま沈黙」

- 症状: /state に terminals が居るのに sidebar は「No workspaces found」のまま。console にも何も出ない。
- 機構: `api('state').then(render).catch(function(){})` ── catch は「daemon 落ち」用に黙らせていたが、
  .then 内の render 例外まで同じ catch に吸われた。実際の例外は lineage の型ズレ(下記)。
- 直接原因: daemon /state の lineage は dict(worktreeId → WorktreeLineage)なのに、UI が配列前提で
  `.forEach` を呼んで TypeError。
- 修正: (1) render を try/catch で分離し console.error で必ず出す(2026-07-08 実測で「握り潰し=空のまま沈黙」)。
  (2) lineage は Object.keys で回す。ade-screen-00-core.js。
- 教訓: ネットワーク用の「黙る catch」と描画例外を同じ Promise チェーンに同居させない。
  握り潰しは TDZ 死(2026-07-08_ade-screen-restore-tdz.md)と同じ「静かな空画面」を再生産する。

# 端末ポート枠(8091-8099)が死んだ tmux session 向け ttyd で満杯になる

- 発見: 2026-07-10 昼(owner スクショ「端末ポート(8091-8099)が満杯」── ADE で w4 の実画面が開けない)
- 症状: ADE の端末面が新しい worker に窓を割り当てられない。lsof 実測で 9枠中5本
  (8093/8094/8096/8097/8098)が、もう存在しない tmux session(ivy-mmd1 / ivy-mmd2 /
  ivy-adesh495 / ivy-adesh517 / ivy-ade-sh-3edpu)を待つ ttyd 残骸だった。
- 根因(推定): ttyd を立てる側(ivy-serve.py / ade)がポート割当時に「既存 ttyd の対象 session が
  まだ生きているか」を突合しない+session 終了時に対応する ttyd を落とす経路が無い。
  /api/ade/state の亡霊 handle(bugs/2026-07-10_ade-state-retains-dead-tmux-ghosts.md)と同根の
  「死んだ tmux の掃除漏れ」クラス。
- 当日の手当て: 残骸5本を手で kill(owner 実行 ── main の kill は auto mode classifier が
  「自分が作っていない process」として拒否)。
- 恒久修正の候補(未実装): ポート割当前に各 ttyd の `-s <session>` を tmux has-session で突合し、
  死んでいれば その ttyd を落として枠を回収する(ivy-serve.py の端末口)。cleanup 経路でも
  worker の ttyd を対で落とす。

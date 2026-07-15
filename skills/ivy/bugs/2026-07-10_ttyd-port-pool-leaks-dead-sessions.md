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
- 恒久修正(実装 2026-07-10 昼、owner「着手して」):
  - 自己修復(割当側・本命): ivy-serve.py `reap_dead_ttyd()` を `_ensure_term` の port 割当直前に
    呼ぶ。`pgrep -fl ttyd` の各 `-s ivy-<name>` を `tmux has-session` で突合し、死んでいれば
    その pid を SIGTERM して枠を回収 → 再 term_registry。どの cleanup 経路が ttyd を落とし
    損ねても、次に窓を割る時に枠が詰まらない。
  - 対で落とす(cleanup 側): ade/runtime.ts `cleanup()` は session kill 後に `reapTtyd(session)`
    (`pkill -f "ttyd.*-s <session>$"` ── 末尾 $ で w1↔w10 の巻き込み防止)。
  - 兄弟漏れ(worker が worktree 内に立てた ivy-serve.py): worktree remove の前に、その配下に
    cwd を張った process を落とす。ade/runtime.ts `reapUnderCwd()`(lsof `-a -d cwd +D <wt>`)+
    ivy-serve.py `reap_under_cwd()` を `_api_agentcleanup` の remove 前に。囮プロセスで
    end-to-end 実証済み(worktree 深部に cwd を張った process を拾って SIGTERM)。
- 兄弟症状の実例: 2026-07-10 昼、終了済み worker(ade-w2-4 / ade-w3-3)が worktree 内で
  `sh .ivy/serve.sh` で立てた ivy-serve.py 3本が、worktree 削除後も 18091-18093 で消えた
  ディレクトリを配信し続けていた(owner が手 kill)。上記「兄弟漏れ」修正が対象。
- 反映運用: ade/ 編集は daemon kill で常駐が拾い直す・ivy-serve.py 編集は :8090 再起動が要る。

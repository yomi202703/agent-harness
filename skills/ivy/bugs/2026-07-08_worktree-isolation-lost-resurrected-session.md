# fan-out の worktree 隔離が静かに失われ、2体が main に直接 commit(2026-07-08)

## 症状
orchestrate(worktree fan-out)で spawn した mmd1/mmd2 が、worktree でなく
元 repo(~/.claude/skills/ivy)で作業し、main に直接 commit(d1e09c0・aa810ea)。
2体は同じ checkout を共有し、後発 agent が「52秒前に同名 commit がある・隔離されていない」
と自己申告。/api/agents の cwd 表示は worktree のままで、面からはずれが見えなかった。
owner「果たして動いているのかこれは一体」で精査して発覚。

## 原因(連鎖)
1. 1巡目の agent を kill 後、workbench の端末タブ(復元 tab / UI の /api/term 呼び)が
   session を「cwd 指定なし」で再確保 ── _ensure_term(cwd=None) は tmux new-session を
   cwd=ROOT(=元 repo)で作る。
2. 2巡目 spawn の _ensure_term は `tmux new-session -Ad -c <worktree>` だが、-A は
   「既存 session があれば付くだけ」で -c を無視 ── ROOT cwd の復活 session をそのまま使い、
   claude 起動コマンドがそこへ流れた。
3. 検証が無く、ずれは沈黙。

## 修正
- _spawn_agent: _ensure_term 後に pane_current_path を実測し、指定 cwd と不一致なら
  kill-session→作り直しを1回だけ試み、それでも不一致なら「隔離できない」と明示エラー。

## 教訓
- 「あれば再利用」(-A/-Ad)系の冪等化は、再利用条件(cwd 等)の検証とセットでないと
  静かな取り違えになる。隔離は作った後に実測で確かめる。
- 面の表示(/api/agents の cwd)を保存値でなく実測値にする改善も候補(残課題)。

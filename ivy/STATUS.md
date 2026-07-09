# STATUS — Ivy

## 現在地(2026-07-09 午後 ── 全 repo 展開完了+UI 刷新 案A 採用)
UI A/B/C(worker 3体並走: claude/orca/bridgespace)から owner が案A(冷 zinc+accent #4c6ef5・
機械値等幅)を採用(c19c213)。比較 view は narrative/ へ凍結、変種 server 3口と worktree は撤収済み。
フォント specimen(.ivy/ivy-review-fonts-20260709.html・内蔵書体 A〜F)が owner の刺し待ち。
覗き窓の実戦で出た不具合3件(タブ切替の全ペイン頭出し/pruneSel の一時空 state 破壊=reload 全消え/
registry の worktree 汚染)を修正・bugs/ 記録(8b6ac05)。

owner 号令で ivy を全 repo に展開した。`.lavish`→`.ivy` の一斉改名・過渡期残骸の一掃(旧 serve.sh/
lavish kernel/:8076 home 残骸)・配線(server/watcher/各 repo CLAUDE.md)・global CLAUDE.md の
ivy 前提化まで完了。ivy 活性 repo = akatsuki(:8078)/ agentic-engineering(:8077)/ hotaru(:8081)/
consult-cockpit(:8080)/ ivy 本体(:8090)。休眠 repo は global CLAUDE.md + reference/onboarding.md
が番が来た時にカバーする。詳細 = _dev/decisions.md 2026-07-09 午後。

## 何が動くか
- ADE 画面(orca renderer 写し・操作者は AI): sidebar は agent フラット行が既定(データ階層は repo→worktree→agent・
  2体以上同居の worktree だけ入れ子)・クリック=今のタブ空間にタブ追加/フォーカス(VSCode 流)・ドラッグでも
  開ける(5ゾーン分割・⌘クリックで複製)・タブ木は scope に1本(どの worktree の agent も同居)・右パネルは
  active タブの worktree に追従・native chat(permission カード)・Explorer/検索・Source Control・diff(行注記→
  steer)・⌘J・Ports(statusbar 🔌+右バー)・floating terminal。deep-link #ade=<worktreePath>。
- gate triage(是正 2026-07-09 夕3): worker ask(宛先常に main・木/escalate は知らない)→ watch_gates が全 pending gate で
  main を起こす → 既定は main が /gate/resolve で即答、真に owner 枠なら main が decision 木を育て owner 刺しを畳んで
  resolve。v2/v3 の自動転記系(escalate・escalated.json・gate-bridge.js・/save 自動 resolve・rebake step)は retire。
  worker prompt は薄化 ── 定型枠は templates/worker-preamble.md を /spawn が自動前置(spec→taskId 起票)。worker 既定モデル = opus。
- 注記画面(lavish 代替): 刺し層 gen=14(Conversation=repo 横断1枚)・中:右 1:1 既定・
  中タブは ADE 同型の二分木(タブ DnD 5ゾーンで合流/分割)・木(decision-ivy-dogfooding)・チャット面。
- daemon 口: state/spawn(preamble 自動前置・spec→taskId)/steer/gates/gate/resolve/gitops(diff/stage 系)/search/file/ports/adopt(3経路)/cleanup。
- 展開の器: reference/onboarding.md(新規 repo bootstrap 5手)+ reference/aggregation.md のポート台帳
  (8077/8078/8080/8081/8090・8079 は cockpit アプリの口で欠番)。
- 全 repo 分の暫定 watcher を ivy session が保持(相手 repo の session が立ったら手を引く ── TODO Deferred)。
- ADE 委譲の見分け基準を SKILL.md に追加(untracked 資材・生きたサービス・枠に近い判定 → main 直)。
  owner の刺し「ADE で作業させないのは bug か」への回答 = チャット面 2026-07-09。

## 次(TODO 参照)
- P0 review genre の凍結(owner の刺し待ち・経路 gate は木の A-review-impl)。
- P1 dogfooding-2 の常用化(次の tracked な分解可能在庫から ADE 既定 ── global CLAUDE.md にも敷いた)。
- P1 専用シェル(app モード試行の gate が木に)・P2 ADE 残在庫。

## 器の実装
templates/(canonical 単一ソース群・契約は ivy-serve.py 冒頭)+ ade/(daemon・vendor は改変禁止)+
scripts/(watcher 2本・rebake・vendoring)+ tests/(e2e)+ reference/(genre doctrine+onboarding)。
運用注意 = CLAUDE.md「器の不変条件」。

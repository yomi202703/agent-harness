# STATUS — Ivy

## 現在地(2026-07-10 昼2 ── ADE harness 機械化・harness engineering 導入1周)
owner 依頼の harness engineering 調査(deep-strict・要約 = チャット面 dea28b4)から、/implement
(踏査 Explore 4体 → implementer 4体並列 → main 検算)で ADE harness を機械化:
- 禁止線の二層化: preamble 文言 + PreToolUse guard(templates/worker-guard.sh・exit 2 block・tests/guard_fake.ts)。
- 起床の二種: idle に加え stall(working のまま STALL_MIN 分無イベント・既定30・watch_idle.sh)。
- 回収の前段 gate: scripts/triage_gate.sh(repo の .ivy/gate.sh を流し GATE: pass/fail/none を添付)。
- worker 台帳: ~/.ivy-ade/worker-ledger.jsonl(spawn/adopt/cleanup・model 永続化は初)。
- /state の亡霊掃除(P1 消化): 台帳無し handle 即 drop + has-session(=)突合。実運用でも亡霊12 handle の
  偽起床が起きており実測で裏付け(実在は w4 のみ = デザインハーネス側 session の worker・触らず)。
並列 main の worker 所有(owner tag)も導入 ── spawn の body.owner + `OWNER=<tag>` watcher で
自分の worker だけ起床(実測の他家起床が契機・昼3)。運用規約3点(scar→preamble 蒸留・doc-drift worker・反肥大 gate)を SKILL.md に敷設。e2e 3本+HTTP 実経路の
台帳実射 green。残検算は消化済み ── 保守走行(昼4)の aftercare worker が実 worker として guard に block され実測完了。
保守走行3本(aftercare/repo-shape/claude-md・owner 名指し)も完了: gate に guard_fake 追加、木は settle 判定、
reference/ の doc-drift 5点追従(adopt 89c04e3・26bdbc8)。詳細 = decisions 2026-07-10 昼〜昼4。

## 現在地(2026-07-10 昼 ── デザインハーネス導入)
view 様式の4層機構を導入(owner 裁定: 用途別2 template+フル4層+workbench も磨く)。
制約層 = view-style.css の部品 kit+見本2枚(templates/view-editorial.html=読む資料 / view-deck.html=会議資料・
新規 view は必ずコピーから)/ コンテキスト層 = reference/design.md(原則+蓄積禁則・playbook `design`)/
検証層 = rebake step6 様式 lint / フィードバック層 = 見た目への刺しは同 commit で禁則に般化。
logic-ivy.html を editorial で焼き直し実証(旧・濃紺報告様式は退役)。lint が初日に rebake の実バグ2件を
検出・修正(marker regex の早期終了で二重焼き破壊 / 鮮度ハッシュ regex 不発 ── bugs/2026-07-10)。
workbench chrome の磨きは ADE worker へ。詳細 = decisions 2026-07-10 昼。

## 前回(2026-07-09 午後 ── 全 repo 展開完了+UI 刷新 案A 採用)
UI A/B/C(worker 3体並走: claude/orca/bridgespace)から owner が案A(冷 zinc+accent #4c6ef5・
機械値等幅)を採用(c19c213)。比較 view は narrative/ へ凍結、変種 server 3口と worktree は撤収済み。
フォント specimen(.ivy/ivy-review-fonts-20260709.html・内蔵書体 A〜F)が owner の刺し待ち。
覗き窓の実戦で出た不具合3件(タブ切替の全ペイン頭出し/pruneSel の一時空 state 破壊=reload 全消え/
registry の worktree 汚染)を修正・bugs/ 記録(8b6ac05)。

owner 号令で ivy を全 repo に展開した。`.lavish`→`.ivy` の一斉改名・過渡期残骸の一掃(旧 serve.sh/
lavish kernel/:8076 home 残骸)・配線(server/watcher/各 repo CLAUDE.md)・global CLAUDE.md の
ivy 前提化まで完了。ivy 活性 repo = akatsuki(:8078)/ agentic-engineering(:8077)/
consult-cockpit(:8080)/ ivy 本体(:8090)(hotaru〔:8081〕は 2026-07-10 に repo ごと削除)。休眠 repo は global CLAUDE.md + reference/onboarding.md
が番が来た時にカバーする。詳細 = _dev/decisions.md 2026-07-09 午後。

## 何が動くか
- ADE 画面(orca renderer 写し・操作者は AI): sidebar は agent フラット行が既定(データ階層は repo→worktree→agent・
  2体以上同居の worktree だけ入れ子)・クリック=今のタブ空間にタブ追加/フォーカス(VSCode 流)・ドラッグでも
  開ける(5ゾーン分割・⌘クリックで複製)・タブ木は scope に1本(どの worktree の agent も同居)・右パネルは
  active タブの worktree に追従・native chat(permission カード)・Explorer/検索・Source Control・diff(行注記→
  steer)・⌘J・Ports(statusbar 🔌+右バー)・floating terminal。deep-link #ade=<worktreePath>。
- 回収の起床(idle-trigger・2026-07-09 夜5): worker は完了/質問の protocol(worker_done/ask)を持たず、普段の Claude として
  ターンを終えるだけ。Claude Code の Stop hook が worker を 'waiting' にし、watch_idle.sh がそれで main を起こす → main が
  transcript(/api/ade/transcript)と worktree 差分(/api/ade/agentdiff)を読み、三択(adopt / 追加指示 /steer / 質問に回答)で捌く。
  真に owner 枠なら decision 木を育て owner 刺しを畳んで返す。preamble は「worktree 規約+生きたサービス禁止線」だけに痩せた
  (templates/worker-preamble.md・/spawn が自動前置)。ask/worker_done/gate 自動生成の配線と watch_gates.sh は撤去。worker 既定モデル = opus。
- 注記画面(lavish 代替): 刺し層 gen=14(Conversation=repo 横断1枚)・中:右 1:1 既定・
  中タブは ADE 同型の二分木(タブ DnD 5ゾーンで合流/分割)・木(decision-ivy-dogfooding)・チャット面。
- daemon 口: state/spawn(preamble 自動前置・spec→taskId)/steer/gates/gate/resolve/gitops(diff/stage 系)/search/file/ports/adopt(3経路)/cleanup。
- 展開の器: reference/onboarding.md(新規 repo bootstrap 5手)+ reference/aggregation.md のポート台帳
  (8077/8078/8080/8081/8090・8079 は cockpit アプリの口で欠番)。
- 全 repo 分の暫定 watcher を ivy session が保持(相手 repo の session が立ったら手を引く ── TODO Deferred)。
- ADE 委譲の見分け基準を SKILL.md に追加(untracked 資材・生きたサービス・枠に近い判定 → main 直)。
  owner の刺し「ADE で作業させないのは bug か」への回答 = チャット面 2026-07-09。

## idle-trigger 実射(2026-07-10 朝・全周初通し)
夜5 で残した検算を消化。worker w4 に bug 記録タスクを spawn → worker は普段の Claude としてターンを終え →
watch_idle が起床 → main が transcript+diff 現物読み → adopt(2197059)→ cleanup、の全周が設計どおり green。
副産物2件: 実バグ発見(bugs/2026-07-10_ade-state-retains-dead-tmux-ghosts.md ── /state が死んだ tmux の
handle を permission のまま残す。TODO P1 へ)+ 運用の踏み石2点(daemon の handle 再利用 / parent dirty=
owner の settings.json model 変更で adopt 500 → settings のみ一時 stash で温存)。詳細 = decisions 2026-07-10 朝。

## 次(TODO 参照)
- P0 review genre の凍結(owner の刺し待ち・経路 gate は木の A-review-impl)。
- P1 dogfooding-2 の常用化(次の tracked な分解可能在庫から ADE 既定 ── global CLAUDE.md にも敷いた・実射で1周実証)。
- P1 専用シェル(app モード試行の gate が木に)・P2 ADE 残在庫。

## 器の実装
templates/(canonical 単一ソース群・契約は ivy-serve.py 冒頭)+ ade/(daemon・vendor は改変禁止)+
scripts/(watcher 2本・rebake・vendoring)+ tests/(e2e)+ reference/(genre doctrine+onboarding)。
運用注意 = CLAUDE.md「器の不変条件」。

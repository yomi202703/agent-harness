# STATUS — Ivy

## 現在地(2026-07-11)
ivy = 単体完結の統合ワークベンチ(:8090)、dogfooding 中。到達点:
- ADE 画面の簡素化(owner 2026-07-11)── 「走る worker を見る覗き窓」へ絞り込み: 右サイドバー(Explorer/検索/
  Source Control/Ports パネル/Agents)撤去・画面分割の完全廃止(タブのみ・常に全画面の単一 leaf・flattenLayout が
  旧分割木も畳む)・通知/未読/attention glow/activity view 撤去・IVY↔ADE 同一ページトグル廃止で /ade 独立 URL 化
  (端末は macOS クリップボード連携 = tmux mouse on + pbcopy copy-pipe-no-clear)。撤去に伴う死にコード
  (renderRightbar/renderSourceControl/renderPortsPanel・split-tree の eachLeaf/replaceLeaf/renderNode split 分岐・
  no-op の A.unread 散在・dead CSS〔rb-/ex-/sr-/ac-/screen-tab〕)は rika-chan 到達性/残骸パスで掃いた(decisions 参照)。
- test-forge harness の試作(2026-07-11・bug-hunt の構造的双子)── owner「世の中の色々なハーネスから次に足すべきは」を /implement で現状把握 →/deep-strict で harness の地形を一次資料で精査(6候補を ivy 不変条件で足切り)。生き残り筆頭 = テスト生成×変異オラクル。芯は bug-hunt と同じ「値打ちは書く側でなく殺す側(filter)に宿る」── LLM 生成テストは現挙動を写して欠陥を検出しない(TOGA で assertion 47%/exception 81% 偽陽性)。gap = テスト領域のオラクル(変異スコア)。実装 = scripts/mutate_gate.sh(repro_gate の反転・二相・stdlib python 最小変異器・mutmut 非依存で単体完結・4判定 oracle-strong/vacuous/fails-on-correct/error)+ templates/mutant-adversary-prompt.md(反証専任)+ tests/mutate_gate_fake.ts(実射で4判定)を .ivy/gate.sh 連結 + SKILL/architecture/decisions + logic-testforge view。daemon 無改変。却下候補と 2位 behavior-lock は decisions 2026-07-11。未検証 = 実 ADE の writer→mutate_gate→adversary→adopt 全周(ivy 自身の tests/ を的に)。
- bug-hunt harness の試作(昼14・ivy 未経験の「研究→機構+view」試作)── owner 提示の Cloudflare 記事を /deep-strict で一次資料8系統に広げ best-practice 8原則を導出、ivy の gap = ground-truth オラクルと反証専任検証の2つを最小実装。scripts/repro_gate.sh(未改変 base で PoC 再現するかの機械オラクル・3判定・実 git worktree で実射確認・gate 連結)+ templates/verifier-prompt.md(反証専任 verifier 定型)+ SKILL/architecture/decisions + logic-bughunt view。daemon 無改変。live 全周 dogfooding も実射で完走(2026-07-11 未明・合成 target で hunter→repro_gate=fix-confirmed→反証 verifier=upheld→adopt→cleanup を実 ADE で1本・decisions 参照)。
- ADE harness の機械化1周完了 ── 禁止線の二層(preamble 文言+PreToolUse guard・templates/worker-guard.sh)・
  起床の二種(idle + working のまま無イベントの stall)・回収前段の triage_gate・worker-ledger・/state の亡霊掃除・
  並列 main の owner-tag 所有。回収は idle-trigger(worker は普段の Claude としてターンを終え、Stop hook→watch_idle で
  main が起き、transcript+worktree 差分を現物読みして adopt / steer / 質問に回答)。
- デザインハーネス(view 様式4層)導入 ── view-style.css の部品 kit+見本2枚(view-editorial=読む / view-deck=会議)+
  design.md の原則/蓄積禁則+rebake の様式 lint。logic-ivy / logic-ade は editorial で焼き直し済み(旧・濃紺報告様式は退役)。
- 読む面の禁則を機械可読 registry へ(2026-07-11)── design.md 禁則台帳の detector 化できる分を templates/view-rules.json
  (id/severity/detector/alternative)へ外出しし rebake 步6 の検証層が dispatch。melta-ui(AI-Ready DS)の rules.json パターンを
  ivy idiom へ翻訳(単体完結は維持・依存にしない)。新 detector COLOR_NO_LITERAL(warn)が既存 live view 3枚の background:#fff を surface。
  tests/rebake_lint_fake.ts を gate 配線。html-deck skill は owner 判断で削除・deliverable genre 吸収計画は撤回(decisions 2026-07-11)。
- 全 repo 展開完了 ── 活性 = akatsuki:8078 / agentic-engineering:8077 / consult-cockpit:8080 / ivy 本体:8090。
  休眠 repo は global CLAUDE.md + reference/onboarding.md が番の来た時にカバー。
- 直近の owner 覗き窓刺し(昼8–11): 入れ子 repo(~/.claude 内の skills/ivy)の worker 二重計上を最長一致で修正・
  中/右ペインの開閉トグル・workbench 本体に Conversation overlay(💬・repo 横断ログ)・Files ツリーから DnD で開く(5ゾーン相乗り)。
詳細な why は全て _dev/decisions.md(2026-07-10 昼〜昼11)。

## 何が動くか
- ADE 画面(orca renderer 写し・操作者は AI・/ade 独立 URL で全画面): sidebar は走る worker の agent フラット行
  (データ階層は repo→worktree→agent・2体以上同居の worktree だけ入れ子)・クリック=今のタブ空間にタブ追加/
  フォーカス(VSCode 流・⌘クリックで複製)・タブは常に全画面の単一グループ(画面分割は廃止)・active タブの
  worktree に A.sel が追従・native chat(permission カード)・diff タブ(行注記→steer・renderDiffView)・⌘J palette・
  floating terminal・statusbar に worker 状態カウント+Ports 数(count 表示のみ)。右サイドバー・通知/未読・activity は
  撤去済み(上「現在地」)。deep-link #ade=<worktreePath>。
- 回収の起床(idle-trigger・2026-07-09 夜5): worker は完了/質問の protocol(worker_done/ask)を持たず、普段の Claude として
  ターンを終えるだけ。Claude Code の Stop hook が worker を 'waiting' にし、watch_idle.sh がそれで main を起こす → main が
  transcript(/api/ade/transcript)と worktree 差分(/api/ade/agentdiff)を読み、三択(adopt / 追加指示 /steer / 質問に回答)で捌く。
  真に owner 枠なら decision 木を育て owner 刺しを畳んで返す。preamble は「worktree 規約+生きたサービス禁止線」だけに痩せた
  (templates/worker-preamble.md・/spawn が自動前置)。ask/worker_done/gate 自動生成の配線と watch_gates.sh は撤去。worker 既定モデル = opus。
- 注記画面(lavish 代替): 刺し層 gen=14(Conversation=repo 横断1枚)・中:右 1:1 既定・
  中タブは ADE 同型の二分木(タブ DnD 5ゾーンで合流/分割)・木(decision-ivy-dogfooding)・チャット面。
- daemon 口: state/spawn(preamble 自動前置・spec→taskId)/steer/gates/gate/resolve/gitops(diff/stage 系)/search/file/ports/adopt(3経路)/cleanup。
- 展開の器: reference/onboarding.md(新規 repo bootstrap 5手)+ reference/aggregation.md のポート台帳
  (8077/8078/8080/8090・8079〔cockpit アプリの口〕/8081〔hotaru 削除〕は欠番)。
- 全 repo 分の暫定 watcher を ivy session が保持(相手 repo の session が立ったら手を引く ── TODO Deferred)。
- ADE 委譲の見分け基準を SKILL.md に追加(untracked 資材・生きたサービス・枠に近い判定 → main 直)。
  owner の刺し「ADE で作業させないのは bug か」への回答 = チャット面 2026-07-09。

## 次(TODO 参照)
- P0 review genre の凍結(owner の刺し待ち・経路 gate は木の A-review-impl)。
- P1 dogfooding-2 の常用化(次の tracked な分解可能在庫から ADE 既定 ── global CLAUDE.md にも敷いた・実射で1周実証)。
- P1 専用シェル(app モード試行の gate が木に)・P2 ADE 残在庫。

## 器の実装
templates/(canonical 単一ソース群・契約は ivy-serve.py 冒頭)+ ade/(daemon・vendor は改変禁止)+
scripts/(watcher 2本・rebake・vendoring)+ tests/(e2e)+ reference/(genre doctrine+onboarding)。
運用注意 = CLAUDE.md「器の不変条件」。

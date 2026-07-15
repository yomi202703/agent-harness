---
name: ivy
description: 人の意思決定面+AI の実行プールを1窓(localhost:8090)に同居させた常駐 workbench。2画面 ── 注記(agent が焼いた view を人がページ上で刺し、送信が agent を起こして畳む poll 会話。html genre = logic〔いま動く仕組みの図〕/ review〔判定結果の一覧〕。作る前に決める問い木の grill は独立 skill〔md 出力〕へ分離)と ADE(git worktree に worker agent を並列 spawn して回収するIDE。操作者は main の AI・人は覗き窓)。全 repo の view server を lsof で集約。単体完結(render/serve/刺し層/rebake を自前で持つ)。
---

Ivy は人の意思決定面(注記画面)と AI の実行プール(ADE 画面)。人の操作は「view を開く・刺す・送信」だけで、agent の spawn・worktree・回収は main の AI が API で行う。

## 起動
- `sh ~/.claude/skills/ivy/.ivy/serve.sh [port]` → http://localhost:8090/。serve.sh が cwd を .ivy に固定してから立てる(ROOT がずれると /file 404 で poll が立たない)。server と ADE daemon(:8123)は session を跨いで生きる ── 既に立っていれば立て直さない。

## genre と参照(必要な時に開く)
- 先に索引だけ見る: `python3 ~/.claude/skills/ivy/scripts/playbook.py`(1行/id)→ 該当 id の本文だけ開く(`playbook.py grill` 等)。全 reference を常時読み込まない。
- 新規 repo を初めて ivy に載せる(.ivy 作成→自 repo の view server→初 view→自 repo watcher→集約確認)→ reference/onboarding.md
- 決めごとを問いの木にする(gate 先行・履歴つき・推し禁止)→ 独立 skill `skills/grill/`(md 出力・`_dev/grill/`)。ivy の html grill genre は 2026-07-14 撤去(reference/grill-genre.md は pointer)。
- いま動く仕組みを1枚の図にする(実構造の図法・逐語プロンプト・平易語)→ reference/logic-genre.md
- 判定結果を1ページにする(html 問い木に判定の傾向を gate 化して載せる)→ 作法は暫定で reference/grill-genre.md の「問い木の作法」節(review-genre.md 凍結まで)・配信は reference/poll-mechanism.md
- 配信・刺し・watcher・畳み・3点検証(全 genre 共通)→ reference/poll-mechanism.md
- 全 repo の view server を lsof で寄せる(scan・ポート規約・gen_ok)→ reference/aggregation.md
- API 契約の一次記述 → templates/ivy-serve.py 冒頭コメント。ADE の一次記述 → ade/README.md。器の確定設計 → _dev/architecture.md。判断の経緯 → _dev/decisions.md。

## 注記画面(人が刺す面)
- 形: 中:右 = 1:1 既定(gutter で可変)。左 explorer は docked・既定表示(⌘B 開閉・左上は「📂 Finderを開く」1本)。repo の view(logic/review)はタブでなく右ペインの選択 box(⚠旧世代付き)。中タブは ADE と同型の二分木 ── タブをドラッグして5ゾーン(中央=合流・上下左右=分割)で移動/分割できる。view 内 Conversation は本文に被さる overlay(潰さない)。
- 中タブの xlsx は見た目最忠実の readonly 1画面。LibreOffice で print 矯正 PDF 化(変換前に worksheet XML へ グリッド線+行番号/列名ヘッダ+幅フィット を注入・force_print_layout)→ poppler(pdftoppm)で各ページを PNG 化し、workbench が <img width:100%> で縦に積む(/api/xlsximg)。<img> なのでブラウザ PDF viewer の fit 依存を排し確実にペイン幅へ同期する(#view=FitH を無視する viewer 対策)。fallback は自動: poppler 不在 → PDF iframe(#view=FitH)、soffice 不在 → HTML グリッド(/api/xlsx→renderGridTable)。いずれも読取専用。
- 送信 = 各 view の右下1個。workbench の ⌥クリック刺しは view の送信に相乗り。pill への添付機能は無い ── 画像等を渡す時は view 内 Conversation の composer に落とす。
- 実行キューは md(html の常設木は 2026-07-14 撤去)。真実は `_dev/TODO.md`、作る前に決める問いの深掘りは独立 skill grill の `_dev/grill/` へ。owner は ivy の IDE で md を直接開いて刺す/編集する。旧 live view は narrative/2026-07-14_decision-ivy-dogfooding.html に凍結。
- 生成促しで起きたら: その場で焼かず、相手 repo の TODO(_dev/TODO.md 等)に1行起票する。
- watcher: `scripts/watch_strikes.sh [workspace]` を harness 追跡の background task で(nohup 切り離しは exit が通知されず沈黙する)。自 workspace 1ディレクトリだけを見張る ── 他 repo を見張ると poll を横取りする。
- Conversation は repo 横断の1枚 = agent-chat.md(strikes と同じディレクトリ)── 全 view の Conversation パネルが同じログを映すので、view を切り替えても会話は消えない。追記のみ: 人の送信は composer(strikes への /save+/api/chatappend 'you')、agent の返答は `## agent` を末尾に追記 ── 過去を書き換えない。

## ADE 画面(AI が worker に配る面)
- 操作者は main の AI。人は覗き窓(状態ドット)だけ見る ── 人向け操作 UI に投資しない。
- 配る: POST /api/ade/spawn {repoRoot, prompt, permissionMode, model?, worktreePath?, spec?, taskId?, owner?} ── 隔離 worktree+tmux に worker が立つ。owner = 配り主 main の tag(並列 main 時の起床フィルタ键・/run も同じ body.owner を受ける・未指定 = unowned)。既定モデルは opus。worker preamble は無い ── worker に回収の台本・自意識を与えない。main が書く prompt は タスク固有の目的・対象・固有の縛り・受入条件 だけで、main 主語の未来叙述(「adopt 後に main が〜」)は書かず範囲宣言(「〜はこの task の範囲外」)にする。worktree に無い gitignored 資材(.env・_data)等の地の事実も、必要な task の prompt にだけ書く。実装計画は書かない(worker が立てる)。worker は普段どおり仕事を進めてターンを終えるだけで、完了/質問を専用コマンドで報せる protocol は持たない ── worker を普段の Claude のように動かす。禁止線は PreToolUse hook の機械層のみ(canonical: templates/worker-guard.sh・daemon 生成の hook-settings.json が全 worker に配線・kill/再起動/ポート奪取系の Bash を exit 2 で block)。spec を渡すと daemon が task を起票してレスポンスに taskId を返す(台帳の紐づけ用・taskId 明示指定でも可)。収束型タスク(総数不明の探索 ── bug hunt・doc-drift 突合・sweep 等)を配る時は、完了条件の上限句を必ず task 固有の spec に書く(「2連続で新規ゼロなら完了、または N ラウンドで打ち切り」)。上限句が無いと worker はターンを任意に終え、main は差分から「枯渇して完了」と「諦めて中断」を見分けられず、productively 回り続ける worker は watch_idle の wall-clock stall(既定30分)で hung と誤検知される。上限句は「条件側」に属すので preamble に常設せず per-task spec に置く(反肥大 gate ── task の形の指示で preamble を肥大させない)。
- 回収の起床(idle-trigger): worker のターン終端は Claude Code の Stop hook が 'waiting' 状態にする ── これが「出力が終わった所」= 完了信号。scripts/watch_idle.sh を background task で張ると、新たに waiting へ落ちた worker で main が起きる(worker_done も ask も不要 ── ターンの終わりそのものが信号)。main は起きて、その worker の transcript(/api/ade/transcript = 会話)と worktree 差分(/api/ade/agentdiff)を読み、三択で捌く: 成果を採る(adopt へ)/ 追加指示を出す(/steer で working へ戻す)/ 出力の最後に worker が書いた詰まり・質問に答える。真に owner 枠の判断なら main が問いを md 問い木(独立 skill grill の作法で文脈・選択肢を編み `_dev/grill/` へ)に育て、owner が ivy の IDE で md を開いて答えを書き戻す ── main はそれを読んで畳んでから worker へ返す(md 編集は html strike-layer の watch_strikes 起床を経ない ── owner が在席する ADE 運用での in-session 応答が前提。自動起床の要否は TODO の open item)。watch_idle は stall でも起きる: working のまま STALL_MIN 分(既定30)hook イベントが無い worker は「ターンが終わらない詰まり(loop/長考)」として別文面で通知される。main が2 session 以上並走する時は、spawn の body.owner に自分の tag を入れ watcher を `OWNER=<tag> sh scripts/watch_idle.sh` で張る ── 自分の worker だけで起きる(OWNER 未設定 = 全 worker・unowned はこちらが拾う)。
- 回収: diff を読む前に `sh scripts/triage_gate.sh <worktreePath>` で repo 定義の green gate(worktree の .ivy/gate.sh・無ければ none)を流し、機械の判定を判断材料に添える。その上で diff を現物で読んでから POST /api/ade/adopt {handle|worktreePath|taskId}(parent へ no-ff merge)→ POST /api/ade/cleanup {handle}。採用時の統合テストは main の仕事(worker には生きたサービスを触らせない)。spawn/adopt/cleanup は ~/.ivy-ade/worker-ledger.jsonl に1行 JSONL で自動記録される(model×harness の効果測定用)。
- bug-hunt を配る時(回収に2つの関所を足す): 素の LLM のバグ発見は誤検知が多く、値打ちは finder でなく filter に宿る。①PoC オラクル gate: 発見には「未改変 base で走る PoC(バグが在れば非0で終わる test)」を必須にし、回収前に `sh scripts/repro_gate.sh <worktree> <poc相対path> "<実行cmd>" [base_ref]` を triage_gate と AND で流す ── 未改変 base で再現しなければ自作/幻覚として弾く(worker がソースを編集してバグを捏造するのを止める最後のオラクル)。fix-confirmed(base 再現→HEAD 解消)/ repro-only(再現・未修正)/ not-reproduced(fail)の3判定。②反証専任 verifier: 発見した hunter とは別の worker(opus)を隔離 worktree に立て、canonical `templates/verifier-prompt.md`(main が発見・poc path・cmd を埋める)を配る ── その worker の職務は確認でなく反証だけ、疑わしきは refuted に倒す。verdict が upheld かつ PoC オラクルが pass の時だけ adopt する。収束の上限句は既存規約(上の「配る」の bug hunt 名指し)がそのまま効く。daemon は無改変 ── どちらも既存の spawn/回収の上に main が重ねる運用作法。
- test-forge を配る時(bug-hunt の構造的双子・回収に2つの関所を足す): LLM 生成テストは現在の挙動をそのまま assert してカバレッジは稼ぐが欠陥を検出しない ── 値打ちは書く側でなく殺す側に宿る。①変異オラクル gate: 提出テストには「未変異で pass・わざと1箇所壊した source で fail(=変異体を殺す)」を必須にし、回収前に `sh scripts/mutate_gate.sh <worktree> <target相対path> "<テスト実行cmd>" [min_kills]` を triage_gate と AND で流す ── 変異体を1つも殺せないテストは何も検証しない空虚(過学習)として弾く。oracle-strong(未変異 pass→変異体 kill≥min_kills)/ vacuous(未変異 pass だが kill 0)/ fails-on-correct(未変異で落ちる=破損)の判定。repro_gate の反転(あちらは「base で PoC が再現するか」・こちらは「変異させた source でテストが落ちるか」)で二相機構が同型・stdlib python の自前最小変異演算子のみ(mutmut/cosmic-ray に依存しない=単体完結)。②反証専任 mutant-adversary: 書いた worker とは別の worker(opus)を隔離 worktree に立て、canonical `templates/mutant-adversary-prompt.md`(main が target・test・cmd を埋める)を配る ── その worker の職務は確認でなく反証だけ、機械変異が届かない改変(境界・戻り値・状態・分岐落とし)を手で1箇所加えてテストが落ちるか・生存変異体が等価かを崩しに行く。verdict が upheld かつ変異オラクルが pass の時だけ adopt する。daemon は無改変 ── どちらも既存の spawn/回収の上に main が重ねる運用作法(bug-hunt と同じ設計判断)。
- 並列の使い分け: ①互いに素な別作業の分解並行 ②A/B 検証(変数だけ変えて並走・diff で判定)③観点分担の調査(書かない仕事は worktree 不要・会話内 subagent で足りる)。同一課題の競争は例外。
- 既定は配る(過程を覗き窓で見せる ── 可視性それ自体が価値)。main 直に残すのは3つだけ: 生きたサービスの操作(kill/立て直しは worker 禁止線)・owner の枠に近い判定(PII 等)・adopt/統合。「資材が untracked」は main 直の理由にしない ── 先に commit してから worktree で配る(view は元々 commit する規約)。
- skill 実行も配れる(worker の claude は同じ user skills を読む)── 純機械/fan-out の skill 走行に限る。判断が一次資料に根ざす skill は main 直: rika-chan は main の loop で回す(掃除/repo-shape/claude-md/skill-shape の判断を worker の要約に落とさない)、会話文脈が種の skill(handoff 起草等)も main 直。
- harness 運用規約: ①worker 起因の bug を bugs/ に畳んだら、再発防止を harness の機械層(guard hook・回収側の検算手順)か、その形の task の prompt 作法へ工学する(指示文の常設層は持たない)。②junctures では doc-drift 突合(STATUS↔TODO↔decisions↔code)を worker に配ってよい(entropy 管理)。③反肥大 gate: harness への追加は「モデルが賢くなったら消せるか」を自問 ── protocol の再導入・preamble の指示肥大はしない。
- ade/ を編集したら daemon を kill する(常駐が古いコードを握る): `kill $(cat ~/.ivy-ade/daemon.pid)` ── 次の /api/ade/* が自動で立て直す。

## 確定制約(実装時に従う)
- 相互作用面は poll 送信のみ。読み取り専用 / file:// フォールバックは持たない ── view は「編集できる真実」で、ただ開くだけの HTML は作らない。
- 単一 HTML・外部依存ゼロ(CDN/<link>/<script src> 禁止)・stdlib のみ。刺し層は canonical 単一ソース templates/strike-layer.js の配信時展開(手写しコピー禁止)。ADE 画面も同型: templates/ade-icons.js + ade-screen-*.js を ivy-serve が連結展開(shell との契約は window.AdeScreen のみ)。
- 読む面(view)の design token+基礎様式も canonical 単一ソース templates/view-style.css ── <!-- ivy:view-style --> マーカーへ rebake が焼き込む(strike-layer と同型・手写しコピー禁止・詳細 reference/view-style.md)。読む面の禁則は機械可読 registry templates/view-rules.json(rebake 步6 の検証層が data-style 宣言 view の page CSS に照合・詳細 reference/design.md)。
- 生成状態(*.seen.html / *.layout.json / attachments)は version control に入れない(.gitignore 済み)。
- genre は後から型を足せる第一級の拡張枠。新規 view の名前は `<repo>-<genre>-<yyyymmdd>`。既存 live view のファイル名は識別子 ── 改名しない。
- ivy は単体完結する ── 他 skill を実行時に参照しない。外部を使う所: 人間端末(main/ws-*)= in-process PTY(templates/terminal.py・tmux 退役 2026-07-15)、ADE worker 端末(ade-*)= tmux(daemon 所有・Task#8 まで延命)、worker = `claude` CLI、orca 実行系 = ade/vendor/ の逐語 vendoring(改変禁止・翻訳は vendor の外)。外部 repo の view は各 repo の server が配信し、ivy は lsof 集約で載せる。
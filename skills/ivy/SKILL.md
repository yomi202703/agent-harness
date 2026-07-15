---
name: ivy
description: 人の意思決定面を1窓(localhost:8090)に集めた常駐 workbench 兼 IDE。agent が焼いた view を人がページ上で刺し、送信が agent を起こして畳む poll 会話(html genre = logic〔いま動く仕組みの図〕/ review〔判定結果の一覧〕。作る前に決める問い木の grill は独立 skill〔md 出力〕へ分離)。ファイル編集(Monaco)・端末(in-process PTY)・全 repo の view server を lsof で集約。単体完結(render/serve/刺し層/rebake を自前で持つ)。
---

Ivy は人の意思決定面。人の操作は「view を開く・刺す・送信」と、IDE としてのファイル編集・端末。実装を worker へ配る仕事は main の AI が Claude Code 標準の subagent で行う(AI の実行プール = ADE 画面は 2026-07-15 に退役 ── 下記「実装の配り方」)。

## 起動
- `sh ~/.claude/skills/ivy/.ivy/serve.sh [port]` → http://localhost:8090/。serve.sh が cwd を .ivy に固定してから立てる(ROOT がずれると /file 404 で poll が立たない)。server は session を跨いで生きる ── 既に立っていれば立て直さない。ivy が立てる常駐は :8090 だけ。

## genre と参照(必要な時に開く)
- 先に索引だけ見る: `python3 ~/.claude/skills/ivy/scripts/playbook.py`(1行/id)→ 該当 id の本文だけ開く(`playbook.py grill` 等)。全 reference を常時読み込まない。
- 新規 repo を初めて ivy に載せる(.ivy 作成→自 repo の view server→初 view→自 repo watcher→集約確認)→ reference/onboarding.md
- 決めごとを問いの木にする(gate 先行・履歴つき・推し禁止)→ 独立 skill `skills/grill/`(md 出力・`_dev/grill/`)。ivy の html grill genre は 2026-07-14 撤去(reference/grill-genre.md は pointer)。
- いま動く仕組みを1枚の図にする(実構造の図法・逐語プロンプト・平易語)→ reference/logic-genre.md
- 判定結果を1ページにする(html 問い木に判定の傾向を gate 化して載せる)→ 作法は暫定で reference/grill-genre.md の「問い木の作法」節(review-genre.md 凍結まで)・配信は reference/poll-mechanism.md
- 配信・刺し・watcher・畳み・3点検証(全 genre 共通)→ reference/poll-mechanism.md
- 全 repo の view server を lsof で寄せる(scan・ポート規約・gen_ok)→ reference/aggregation.md
- API 契約の一次記述 → templates/ivy-serve.py 冒頭コメント。器の確定設計 → _dev/architecture.md。判断の経緯 → _dev/decisions.md。

## 注記画面(人が刺す面)
- 形: 中:右 = 1:1 既定(gutter で可変)。左 explorer は docked・既定表示(⌘B 開閉・左上は「📂 Finderを開く」1本)。repo の view(logic/review)はタブでなく右ペインの選択 box(⚠旧世代付き)。中タブは二分木 ── タブをドラッグして5ゾーン(中央=合流・上下左右=分割)で移動/分割できる。端末は下部パネル(Cmd+J)に開き、editor 領域へも移せる。view 内 Conversation は本文に被さる overlay(潰さない)。
- 中タブの xlsx は見た目最忠実の readonly 1画面。LibreOffice で print 矯正 PDF 化(変換前に worksheet XML へ グリッド線+行番号/列名ヘッダ+幅フィット を注入・force_print_layout)→ poppler(pdftoppm)で各ページを PNG 化し、workbench が <img width:100%> で縦に積む(/api/xlsximg)。<img> なのでブラウザ PDF viewer の fit 依存を排し確実にペイン幅へ同期する(#view=FitH を無視する viewer 対策)。fallback は自動: poppler 不在 → PDF iframe(#view=FitH)、soffice 不在 → HTML グリッド(/api/xlsx→renderGridTable)。いずれも読取専用。
- 送信 = 各 view の右下1個。workbench の ⌥クリック刺しは view の送信に相乗り。pill への添付機能は無い ── 画像等を渡す時は view 内 Conversation の composer に落とす。
- 実行キューは md(html の常設木は 2026-07-14 撤去)。真実は `_dev/TODO.md`、作る前に決める問いの深掘りは独立 skill grill の `_dev/grill/` へ。owner は ivy の IDE で md を直接開いて刺す/編集する。旧 live view は narrative/2026-07-14_decision-ivy-dogfooding.html に凍結。
- 生成促しで起きたら: その場で焼かず、相手 repo の TODO(_dev/TODO.md 等)に1行起票する。
- watcher: `scripts/watch_strikes.sh [workspace]` を harness 追跡の background task で(nohup 切り離しは exit が通知されず沈黙する)。自 workspace 1ディレクトリだけを見張る ── 他 repo を見張ると poll を横取りする。
- Conversation は repo 横断の1枚 = agent-chat.md(strikes と同じディレクトリ)── 全 view の Conversation パネルが同じログを映すので、view を切り替えても会話は消えない。追記のみ: 人の送信は composer(strikes への /save+/api/chatappend 'you')、agent の返答は `## agent` を末尾に追記 ── 過去を書き換えない。

## 実装の配り方(ADE は 2026-07-15 に退役 ── 標準 subagent へ)
- 配る先 = Claude Code 標準の subagent(Agent tool・`isolation: "worktree"`・model は opus/sonnet を明示。判断を含む仕事は opus)。直接 spawn なのでレースが無く、完了は harness が自動通知する(watcher も台帳も要らない)。依存グラフ(A が済んだら B)が要る時は Workflow の素の JS で書く。
- prompt の作法(ADE 時代からの資産・そのまま効く): タスク固有の目的・対象・固有の縛り・受入条件 だけを書く。main 主語の未来叙述(「adopt 後に main が〜」)は書かず範囲宣言(「〜はこの task の範囲外」)にする。worktree に無い gitignored 資材(.env・_data)等の地の事実は必要な task にだけ書く。実装計画は書かない(worker が立てる)。常設の指示層(preamble)は持たない。
- 収束型タスク(総数不明の探索 ── bug hunt・doc-drift 突合・sweep 等)には完了条件の上限句を必ず task ごとに書く(「2連続で新規ゼロなら完了、または N ラウンドで打ち切り」)。上限句が無いと worker はターンを任意に終え、main は差分から「枯渇して完了」と「諦めて中断」を見分けられない。上限句は条件側に属すので常設せず per-task に置く(反肥大 gate)。
- 回収: worker が返したら要約でなく現物 diff を読む。repo の green gate(`sh .ivy/gate.sh`)を worktree で流して機械の判定を判断材料に添える。採用時の統合テストは main の仕事(worker には生きたサービスを触らせない)。
- bug-hunt を配る時(回収に2つの関所を足す): 素の LLM のバグ発見は誤検知が多く、値打ちは finder でなく filter に宿る。①PoC オラクル gate: 発見には「未改変 base で走る PoC(バグが在れば非0で終わる test)」を必須にし、回収前に `sh scripts/repro_gate.sh <worktree> <poc相対path> "<実行cmd>" [base_ref]` を green gate と AND で流す ── 未改変 base で再現しなければ自作/幻覚として弾く(worker がソースを編集してバグを捏造するのを止める最後のオラクル)。fix-confirmed(base 再現→HEAD 解消)/ repro-only(再現・未修正)/ not-reproduced(fail)の3判定。②反証専任 verifier: 発見した hunter とは別の subagent(opus・別 worktree)に canonical `templates/verifier-prompt.md`(main が発見・poc path・cmd を埋める)を配る ── その職務は確認でなく反証だけ、疑わしきは refuted に倒す。verdict が upheld かつ PoC オラクルが pass の時だけ採る。
- test-forge を配る時(bug-hunt の構造的双子・回収に2つの関所を足す): LLM 生成テストは現在の挙動をそのまま assert してカバレッジは稼ぐが欠陥を検出しない ── 値打ちは書く側でなく殺す側に宿る。①変異オラクル gate: 提出テストには「未変異で pass・わざと1箇所壊した source で fail(=変異体を殺す)」を必須にし、回収前に `sh scripts/mutate_gate.sh <worktree> <target相対path> "<テスト実行cmd>" [min_kills]` を green gate と AND で流す ── 変異体を1つも殺せないテストは何も検証しない空虚(過学習)として弾く。oracle-strong / vacuous(kill 0)/ fails-on-correct の判定。repro_gate の反転(あちらは「base で PoC が再現するか」・こちらは「変異させた source でテストが落ちるか」)で二相機構が同型・stdlib python の自前最小変異演算子のみ(mutmut/cosmic-ray に依存しない=単体完結)。②反証専任 mutant-adversary: 書いた worker とは別の subagent(opus)に canonical `templates/mutant-adversary-prompt.md` を配る ── 機械変異が届かない改変(境界・戻り値・状態・分岐落とし)を手で加えてテストが落ちるか・生存変異体が等価かを崩しに行く。verdict が upheld かつ変異オラクルが pass の時だけ採る。
- 並列の使い分け: ①互いに素な別作業の分解並行 ②A/B 検証(変数だけ変えて並走・diff で判定)③観点分担の調査(書かない仕事は worktree 不要・会話内 subagent で足りる)。同一課題の競争は例外。
- 既定は配る。main 直に残すのは3つだけ: 生きたサービスの操作・owner の枠に近い判定(PII 等)・adopt/統合。「資材が untracked」は main 直の理由にしない ── 先に commit してから worktree で配る(view は元々 commit する規約)。
- skill 実行も配れる(worker の claude は同じ user skills を読む)── 純機械/fan-out の skill 走行に限る。判断が一次資料に根ざす skill は main 直: rika-chan は main の loop で回す(掃除/repo-shape/claude-md/skill-shape の判断を worker の要約に落とさない)、会話文脈が種の skill(handoff 起草等)も main 直。
- harness 運用規約: ①worker 起因の bug を bugs/ に畳んだら、再発防止を回収側の検算手順か、その形の task の prompt 作法へ工学する(指示文の常設層は持たない)。②junctures では doc-drift 突合(STATUS↔TODO↔decisions↔code)を配ってよい(entropy 管理)。③反肥大 gate: harness への追加は「モデルが賢くなったら消せるか」を自問 ── protocol の再導入・preamble の指示肥大はしない。

## 確定制約(実装時に従う)
- 相互作用面は poll 送信のみ。読み取り専用 / file:// フォールバックは持たない ── view は「編集できる真実」で、ただ開くだけの HTML は作らない。
- 単一 HTML・外部依存ゼロ(CDN/<link>/<script src> 禁止)・stdlib のみ。刺し層は canonical 単一ソース templates/strike-layer.js の配信時展開(手写しコピー禁止)。Monaco ローダー(monaco-loader.js = window.IvyMonaco)と端末(ivy-term.js = window.IvyTerm)も同型のマーカー展開。
- 読む面(view)の design token+基礎様式も canonical 単一ソース templates/view-style.css ── <!-- ivy:view-style --> マーカーへ rebake が焼き込む(strike-layer と同型・手写しコピー禁止・詳細 reference/view-style.md)。読む面の禁則は機械可読 registry templates/view-rules.json(rebake 步6 の検証層が data-style 宣言 view の page CSS に照合・詳細 reference/design.md)。
- 生成状態(*.seen.html / *.layout.json / attachments)は version control に入れない(.gitignore 済み)。
- genre は後から型を足せる第一級の拡張枠。新規 view の名前は `<repo>-<genre>-<yyyymmdd>`。既存 live view のファイル名は識別子 ── 改名しない。
- ivy は単体完結する ── 他 skill を実行時に参照しない。外部を使う所: 端末 = in-process PTY(templates/terminal.py ── tmux/ttyd 依存はゼロ)、worker = `claude` CLI、刺し loop = lavish-axi。外部 repo の view は各 repo の server が配信し、ivy は lsof 集約で載せる。
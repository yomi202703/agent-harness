---
name: ivy
description: 人が意思決定を行う単一の HTML ワークベンチ。agent が生成した view を1箇所で開き、ページ上の刺し→送信で agent を起こして畳む poll 会話で駆動する。3つの genre を同居させる ── いま動く仕組みの図(logic)・作る前に決める問いの木(grill)・判定結果の一覧(review)。IDE 形式(左フォルダ / 中タブ / 右 grill)+ 全 repo の view server を lsof で集約。単体完結 skill(render/serve/刺し層を自前で持つ)。判定の GT 背骨 review-server skill とは別物(あれは判定台帳・ivy は意思決定面)。トリガ = ワークベンチを起動・利用・拡張する / 仕組みを1枚の図に起こす・最新化する(旧 throughline)/ 設計をストレステストする・grill する・step back する・「そもそも要るのか」を問う(旧 grill-me)/ 判定結果を一覧で見せる。`sh ~/.claude/skills/ivy/.ivy/serve.sh` で :8090 に立つ。
---

Ivy は人の意思決定面。agent が焼いた view を開き、人がページ上で刺して送ると agent が起きて畳む。器の操作(開く・クリックで刺す・右下で送信)は全 genre 共通で、genre ごとに違うのは中身の見せ方と畳み方だけ。

## genre と参照(必要な時に開く)

- 先に索引だけ見る: `python3 ~/.claude/skills/ivy/scripts/playbook.py`(1行/id)→ 該当 id の本文だけ開く(`playbook.py grill` 等・全 reference の常時読み込みをしない ── Q-lv-playbook (b) 2026-07-08)。
- 決めごとを問いの木にする(gate 先行・履歴つき・推し禁止・settle で凍結)→ reference/grill-genre.md
- いま動く仕組みを1枚の図にする(実構造の図法・逐語プロンプト・平易語)→ reference/logic-genre.md
- 判定結果を1ページの一覧にする(未実装・設計 grill は TODO Deferred)→ grill genre と同じ配線に乗る
- 配信・刺し・watcher・畳み・3点検証(全 genre 共通の仕組み)→ reference/poll-mechanism.md
- 全 repo の view server を lsof で寄せる(scan・ポート規約・旧世代 gen_ok)→ reference/aggregation.md
- 9口の API 契約 → templates/ivy-serve.py 冒頭コメント(一次記述)。器の確定設計 → _dev/architecture.md。判断の経緯 → _dev/decisions.md。

## 使う

- 起動: `sh ~/.claude/skills/ivy/.ivy/serve.sh [port]` → http://localhost:8090/。serve.sh が cwd を .ivy に固定してから立てる(ROOT ずれ防止)。server は session を跨いで生きる。
- 形: 中:右 = 1:2 固定(右 = grill 常設)。左バーは overlay(左上 ☰ で開閉)── repo 状態 notice + Files ツリー。repo の view はタブに開かず右ペインの選択 box に入る(decision-* 優先・⚠旧世代付き)。中タブ = Files から開いた md/code/画像・html=iframe・その他=外部アプリで開くボタン。
- 送信 = 各 view の右下1個。view の送信成功が親へ 'ivy:sent' → workbench の自由記述(⌥クリック刺し含む)が相乗りで流れる(空なら黙る)。workbench の strikes = .ivy/workbench.strikes.md。添付3経路 = Files ツリー D&D / OS ファイル D&D / 📎 ボタン。
- 実行キューの木(.ivy/decision-ivy-dogfooding.html): ivy/TODO.md と同期する常設の面。真実は TODO.md、木上の回答は畳み時に TODO/decisions へ書き戻す。凍結しない ── 全緑放置は木の失敗。TODO の鏡にしない ── 各項目に本物の疑問(gate)をぶら下げる。疑問符付きの言い換えだけは焼き直しで失敗(reference/grill-genre.md「実行キューの木」)。
- 生成促しで起きたら: その場で焼かず、相手 repo の TODO.md に1行起票する(冗長な代行より相手 stream の queue に残す)。
- watcher: `scripts/watch_strikes.sh` を harness 追跡の background task で起動する。自 workspace「1ディレクトリだけ」を見張る(スコープはコードに固定)── HOME 横断で列挙しない。他 repo を見張ると poll を横取りする(bugs/2026-07-07_cross-repo-watcher-wake.md)。nohup 切り離しは exit が通知されず沈黙する(bugs/2026-07-07_watcher-wake-silent.md)。
- agent チャット面(.ivy/agent-chat.md)は追記のみ。人の送信は POST /api/chatappend(read-modify-write は競合で取りこぼす)、agent の返答も `## agent` を末尾に追記するだけ ── 過去を書き換えない/並べ替えない。送信は .ivy/agent-chat.strikes.md を起こす。差分は各 view の `<name>.seen.html`(前回見た版)と今を比べる(commit 基準にしない)。

## 確定制約(実装時に従う)

- 相互作用面は poll 送信のみ。読み取り専用 / file:// フォールバックは持たない ── view は「編集できる真実」で、ただ開くだけの HTML は作らない。
- 単一 HTML・外部依存ゼロ(CDN/<link>/<script src> 禁止)・stdlib のみ。刺し層は canonical 単一ソース ivy/templates/strike-layer.js を配信時展開(手写しコピー禁止・genre 差は `<main>` の data 属性)。
- genre は後から型を足せる第一級の拡張枠。第一陣 = grill / logic / review。
- 新規 view の名前は `<repo>-<genre>-<yyyymmdd>`(genre ∈ grill/logic/review・日付は作成時に固定)。既存 live view のファイル名は識別子なので改名しない。
- 判定レビューは案件ごとの bespoke UI を作らず、この poll 機構に1 genre として吸収する(review-server の GT 台帳とは別系統)。
- ivy は lavish/orca/ivy の代替 web app(owner 号令 2026-07-08・ADE=Agent Development Environment)。agent 管制(tmux 群を Agents 節で spawn/steer/kill・状態3層検出・worktree・git diff)+ 注記(刺し層 gen=4 の text-range/layout 監査/live reload)+ 決定面(木・凍結・台帳)を :8090 の1窓に同居。Electron 不要・パッケージ化しない。対象外: orca の mobile/SSH/GitHub・Linear、lavish の share。
- ivy の殻と第2層は単体完結する ── render/serve/刺し層/rebake を自前で持ち、他 skill を実行時に参照しない。第1層の器で外部を使う所: 端末/agent は ttyd+tmux(brew・真実は tmux session)、claude agent の spawn は `claude` CLI(送信は tmux send-keys)、状態は公式 `claude agents --json`+タイトル分類、旧 lavish 同居口(lavish-axi npx)は残置 ── workbench 右ペインの「lavish」ボタン(GET /api/lavish?name=)が session を立てて右ペインに載せ、agent は `npx -y lavish-axi poll <view 絶対パス>` を background で張り、届いた feedback(CSS selector+選択文字列)を木に畳んで `--agent-reply` で返す(作法は reference/poll-mechanism.md)。殻(workbench・集約・差分・チャット面)と第2層(木・凍結・台帳)は自前を保つ。外部 repo の view は各 repo の server が配信し、ivy は lsof 集約で載せる。

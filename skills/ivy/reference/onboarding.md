# 新規 repo を ivy に載せる — AI 向け bootstrap 手順

対象読者は各 repo の main(AI)。「ivy 自身」ではなく別の repo で初めて view を焼き、:8090 の workbench に載せるまでの一次記述。定常運用の形(各 repo が自分の server を持ち :8090 が lsof で寄せる)は reference/aggregation.md、genre の作法は grill/logic 各 doctrine、刺し loop の仕組みは reference/poll-mechanism.md。ここは「その定常形にどう到達するか」だけを扱う。

機構は汎用で、この手順は新しい発明を要しない ── serve.sh は自 `.ivy` を ROOT に固定してから ivy-serve.py を叩く構造なので、コピーして別ポートで立てれば任意の repo で動く。実証は akatsuki pilot(decisions 2026-07-08「review genre 実証1号」〜2026-07-09)。当時は手順書が無く ad-hoc に立てたので、ここに形式知として畳む。

## 前提の確認
- その repo は git repo(`.git` を持つ)。`/api/repos` の台帳は HOME 配下 depth<=4 の `.git`/`.ivy`/`.lavish` 持ちを拾う ── HOME から深すぎる場所は集約に出ない。
- ivy の workbench(:8090)と ADE daemon(:8123)は別途生きている前提(落ちていれば CLAUDE.md「セッション開始時に必ず」に従って立てる)。この手順は「載せる側 repo」の話で、:8090 は触らない。
- 一般開放そのものは TODO で Deferred(「別 repo への開放」)。この手順は開放の号令ではなく、載せる番が来た repo の main が踏む段取り。

## 手順(5手)

### ① workspace を作る
- repo ルートに `.ivy/` を作る。`.lavish/`→`.ivy/` の一斉改名は 2026-07-09 に完了済み ── もし `.lavish/` を見つけたらそれは異常で、この手順で `.ivy/` に直す(git mv・view 内 data-strikes 等のパス追従・serve 立て直しまで)。
- `.gitignore` に生成状態を除外する行を入れる ── `*.seen.html` / `*.layout.json` / `attachments/` / `__pycache__/` / `.watch-snap`。view 本体(`.ivy/*.html`)は commit する(人の面・意図的例外)。ivy 自身の `.gitignore` が雛形。

### ② その repo の view server を立てる
- ivy の `.ivy/serve.sh` をその repo の `.ivy/serve.sh` にコピーする。serve.sh は `cd $(dirname $0)` で cwd=自 `.ivy` に固定してから `ivy-serve.py <port>` を exec するので、置いた場所がそのまま ROOT になる ── 中身の書き換えは不要。
- ポートを採番する。規約と現在の割当は reference/aggregation.md のポート台帳が一次記述(採番したら台帳に追記)。判断ポイントは2つ: 既に別 repo の view server が使っている番号を踏まない(`lsof -nP -iTCP -sTCP:LISTEN` で実測)、かつ「その repo 自身のアプリが使う口」を踏まない(実例: consult-cockpit のアプリ本体は :8079 ── ここに view server を置くと共倒れ)。
- `sh <repo>/.ivy/serve.sh <port>` を起動する。session を跨いで生きてよい server なので harness 追跡 background でなくてよいが、落ちたら poll が死ぬので生死は `/api/scan` で確認する。
- 確認: `curl -s localhost:8090/api/scan` にその server と repo が出れば集約成功。dir 名(.ivy/.lavish)には非依存 ── 走っている server を lsof で拾うだけ。

### ③ 最初の view を焼く
- genre を選ぶ。html genre は logic(いま動く仕組みの図)と review(判定結果の一覧)の2つ。見本をコピーして中身を差し替える ── logic は templates/view-editorial.html(会議用は view-deck.html)、review も同型の editorial(様式の原則と禁則 = reference/design.md)。CSS の token/部品と末尾の刺し層 script は触らない。決めごとの問い木(grill)は html genre でなく独立 skill `skills/grill/` の md 出力(`_dev/grill/`)── ここでは焼かない。
- 命名は `<repo>-<genre>-<yyyymmdd>`(例 `myrepo-logic-20260709`)。既存 live view のファイル名は識別子なので後で改名しない。
- `<main data-strikes="...">` を、その view の repo ルート相対 strikes パスに合わせる。
- 空の `.strikes.md` を必ず用意する ── 無いと /file 404 で poll が立たない(ここを落とすのが最頻の初手ミス)。
- 刺し層 gen・鮮度ハッシュ・日付を機械で焼き直す: `python3 ~/.claude/skills/ivy/scripts/rebake.py <view.html>`。rebake は stamp/rev/pr が無い view でも刺し層だけ焼き直して通る。gen が canonical(templates/strike-layer.js 冒頭)と一致していれば workbench の選択 box に ⚠(旧世代)が付かない。

### ④ その repo の watcher を張る
- `sh ~/.claude/skills/ivy/scripts/watch_strikes.sh <repo>`(ルート or `.ivy` パスを渡す)を harness 追跡の background task(Bash run_in_background)で起動する。nohup 切り離しは exit=起床が session に通知されず沈黙する。
- 引数は必ず自 repo を渡す。引数なしは ivy 自身の `.ivy` を見張る形なので、別 repo の session が引数なしで立てると repo 境界を越えて横取りになる(bugs/2026-07-07_cross-repo-watcher-wake.md)。watcher のスコープは単一ディレクトリ maxdepth 1 に構造で固定されている ── 各 repo の session が自分の分を1本張れば完全独立。
- 開始時点で非空の strikes があれば startup で畳む(watcher は既存内容を watch しない): 読む → 畳む → 0 バイトに戻す → watcher 再起動。
- ADE(worker への配り)を使うなら `sh ~/.claude/skills/ivy/scripts/watch_idle.sh` も同様に background で張る(worker のターン終端/stall で main を起こす・並走 main が居る時は spawn の body.owner + `OWNER=<tag>` で自分の worker だけ拾う)。使わないなら不要。

### ⑤ 集約と刺し loop の確認(3点検証)
- workbench(:8090)を開き、header の repo 選択にその repo が出る/選ぶと右ペインに焼いた view が出ることを確認。
- 3点検証(配信・刺し・畳みが繋がっているか)は reference/poll-mechanism.md の手順に従う ── view に1つ刺して送信 → watcher が main を起こす → 畳んで書き戻す、まで一巡させて初めて「載った」と言える。ただ表示されるだけの HTML は ivy の view ではない。

## repo をまたぐ時の不変条件(踏み外しやすい所)
- watcher は自 repo だけ。他 repo の workspace を見張らない(絶対)。owner 不在の repo を暫定で覗く必要が出たら、pilot 限定・明示引数・owner に開示・相手 session が立てば即撤退(akatsuki pilot の例外運用: decisions 2026-07-08「越境 watcher の明示例外」)。
- view の write-back は相対 POST が配信元 server に戻り、その server の ROOT 配下しか書けない ── view と write-back は server 分離で既に repo に閉じている。閉じ切れていないのは wake(watcher)だけなので、そこだけ④で自 repo に閉じる。
- 生成促しで起きた時(view ゼロ repo のボタン)は、その場で焼かず相手 repo の TODO.md に1行起票する ── 焼くのはその repo の番が来た session の仕事。

## やらないこと
- 新規 repo 一括セットアップスクリプトは作らない。手数が少なく判断(ポート採番・genre 選択・repo 境界)が各回で要るので、手順の形式知(この .md)で足りる。
- ivy-serve.py に init/create-workspace 系の API 口は足さない ── server は steady-state 運用の口だけを持つ設計(契約一覧 = templates/ivy-serve.py 冒頭)。

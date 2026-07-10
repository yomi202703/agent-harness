# 集約 — 全 repo の view server を1つのワークベンチに寄せる

ivy は自分で全 repo の view を持たない。各 repo が自分の server で view を配信し、ivy がそれを発見して iframe で載せる。ivy 自身の view は :8090 が兼ねて配信する。

- 発見: ivy-serve.py の `/api/scan` が lsof で稼働中の localhost view server(LISTEN しているポート)を走査し、各 server の cwd から repo と view 群を拾う。dir 名(.ivy / .lavish)には非依存 ── 走っている server を拾うだけ。`/api/repos` は HOME 配下 depth<=4 の repo(.git/.ivy/.lavish 持ち)を台帳化する。
- ポート規約: :8090 = ivy(自身の view も兼ねる)。:8077〜 = 各 repo の view server。番号は「他の view server」と「その repo 自身のアプリの口」の両方と衝突しない値を選ぶ(実例: consult-cockpit はアプリ本体が :8079 を使うため view server は :8080 ── 2026-07-09 の付け替え教訓)。:8076 の横断集約 home は退役(:8090 が置換)。
- ポート台帳(2026-07-09 全 repo 展開時点・変えたらここを更新):
  - 8077 = agentic-engineering / 8078 = lab_akatsuki_pipeline / 8080 = consult-cockpit / 8081 = 欠番(旧 hotaru・repo 削除済み 2026-07-10)/ 8082 = teardown skill(休眠・立てるのは番が来た時)/ 8090 = ivy 本体 / 8091〜8099 = ttyd(端末)/ 8123 = ADE daemon。8079 は欠番(cockpit アプリの口)。
- 旧世代検出: 各 view に gen_ok を付ける ── その view に焼き込まれた刺し層マーカー(`<!-- ivy:strike-layer gen=N -->`)の N が canonical(ivy/templates/strike-layer.js 冒頭の gen)と一致するか。ずれた古い焼きは workbench の選択 box で ⚠ が付く。canonical の gen が読めない時は fail-open(True)。
- 右ペイン: 選択中の repo の live view だけを選択 box に入れる(decision-* を既定に優先)。view はタブに開かない ── 読む場所は右ペイン一本。

# foundation — poll/server 機構の堅牢化(統合ワークベンチ P0)

引き継ぐ内容: throughline を「poll 会話前提」にする /grill-me セッションが「統合ワークベンチ(完全新規の集約構造)」構想へ発散して settle した。その **P0 =「今の server/poll 機構をまず完全にする」** を実行する。owner の順序判断「この server 上でまず洗練されたものを作れねば良い app は作れない」。

## まず読む(正典・ここに写さない)
- `throughline/_dev/decisions.md` の **2026-07-06(続3)** ── 決定7本 + 再発バグの根本原因診断 + トライアル成果物。P0 の中身 (a)(b)(c) の一次記述はここ。
- `grill-me/_dev/decisions.md` の **2026-07-06** ── anchor-bias 緩和・複数root標準化。**これらは P1/P2 の話で P0 では触らない**。
- `throughline/narrative/2026-07-06_decision-poll-conversation.html` ── 凍結ブリーフィング(5 root の問いの木 + タブ/split の trial UI)。file:// で開く読み取り専用。P1 の app はこの trial を種にする。

## 会話にしか無い branch-point context(以下を authoritative とする)

### P0 のスコープは狭い ── 誘惑に乗らないこと
poll を「毎回確実に立つ」ようにするだけ。次は **全部 P1/P2 で、P0 では一切実装しない**: readonly 完全廃止 / view≠真実 の撤去 / reviewserver 廃止・poll 一本化 / anchor-bias 緩和 / 新 app / IDE 3領域レイアウト / md·html·code レンダ / 画像 D&D / アプリ内 skill。P0 が終わって初めて P1 に入る。

### P0 の直しは3つ(根本原因は decisions を参照・ここで再掲しない)
- (a) **無音失敗の明示化**: note-layer は `/file` 取得失敗時に小さな「読むだけ」バッジを出して静かに read-only へ落ちる ── これが「poll 非対応」の正体。これを「poll 不能=大きく明示的に警告」へ変える。canonical 実装 = `throughline/templates/logic.html` の note-layer(2本目の `<script>`、`fetch('/file?src=...')` の `.catch` 分岐と、protocol チェックの早期 return)。`grill-me/templates/briefing.html` に同じ層のコピーがあるので **両方**直す(または共通化)。
- (b) **標準起動**: この repo に `serve.sh` が無い(serve.py は今 :8079 で手起動されているのが不在の実例そのもの)。各 `.lavish` に `serve.sh`(cwd を `.lavish` に固定して `throughline/templates/serve.py` を呼ぶ)を必ず置き、起動ワンコマンドを SKILL の焼き手順に固定する。要件: `ROOT`(=`.lavish` の親)が `data-strikes` の repo-root 相対パスと一致すること ── ここがズレると `/file` 404 で無音死。
- (c) **焼き前検証**: view を焼いたら人に渡す前に「空 strikes 作成済み + serve 越しに `/file` が 200 + 送信ボタンが DOM に出る」を機械確認する受け入れを焼き手順に織り込む。owner「検証ゲートを別に作るより最初から正確なものを作る方が良い」 ── 後付けの別ゲートでなく **焼き手順自体**に織り込む形にする。

### P0 で触るファイル
- `throughline/templates/serve.py`(配信 + `/file` + `/save`。口の制約は冒頭コメント)
- `throughline/templates/logic.html`(note-layer script = canonical)
- `grill-me/templates/briefing.html`(同層のコピー)
- `throughline/scripts/rebake.py`(逐語 + ハッシュ + 日付の機械焼き直し。図・散文は LLM の線を守る)
- 各 SKILL.md の「焼き手順 / 出力先 / serve 規約」節

### 環境事実
- `serve.py` が :8079 で稼働中(手起動・私が止めていない)。live 決定ページは settle で削除済みなので今は `.lavish` の静的配信のみ。次セッションは serve.sh 経由で立て直す前提。
- `~/.lavish/home.sh`(:8076)は **今 生きている** localhost view-server を走査する集約。落ちた view の durable な記録は無い(横断発見の gap ── これは P2/別途)。

### done の定義
poll が (a)file:// (b)serve 未起動/cwd 違い (c)strikes 欠落 のどれでも **無音で死なず明示警告が出る**、かつ serve.sh 標準起動で正しく立てば送信ボタンが確実に出る、かつ焼き手順が焼き前検証を含む。E2E で `serve → /file 200 → 送信 → strikes 書込 → watcher 起床` を1本通して検算する。

## 出力先
server/poll 堅牢化の変更 = `throughline/templates/*`, `grill-me/templates/briefing.html`, 各 SKILL の焼き手順。判断・決定は `throughline/_dev/decisions.md` へ追記(この stream の判断もそこへ集約してよい)。

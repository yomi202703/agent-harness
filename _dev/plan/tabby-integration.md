# 計画: tabby 系を agent-harness に統合

問い木: `_dev/archive/grill/tabby-integration.md`(決着済み)。

## 目的(生む変化)

agent-harness を clone した先が、Tabby グローのフック登録・フック本体・自作 Tabby プラグイン5つのソースを1つの repo で全部持つ。今は3箇所にバラけ、hook 本体はどの repo にも無い。相互依存を解き、secret 走査を通して将来 public に踏める土台にする。

## スコープ確定(問い木より)

- monorepo 丸ごと(5プラグイン)を `packages/tabby-claude-status/` へ flat copy。元 repo は履歴凍結先として残し、稼働の source of truth は agent-harness へ移す。
- harnessctl は node/npm を持ち込まない(ソース同梱のみ)。hook 登録は既存 hooks.toml レーンのまま。
- hook 本体を agent-harness 所有にし、install が `$HOME/.local/bin/tabby-claude-hook` へ配置(登録先パス不変)。

## 触ってはいけない線

- 今 live のグローを落とさない。settings.json の3登録(`$HOME/.local/bin/tabby-claude-hook`)と `~/.tabby-claude-state` 書き込みは、統合中も同じパスで生かしたまま切り替える。
- transplant の capture/restore を壊したまま放置しない(参照先パス更新を同じ変更に含める)。
- 他人の未 commit WIP を巻き込まない。現在 `packages/personal-ops-skill/.../self_model_automation.py` と `skills/pdf-to-md/MEMORY.md` が dirty。これは別作業。統合の commit に混ぜない(自分のハンクだけ stage)。
- node_modules / dist を追跡に入れない(173M。.gitignore で除外)。
- public を選んだので、secret を1つでも repo ツリーに残さない(Phase 4 のゲートを通すまで公開しない)。

## 受け入れ基準(目に見える形)

- `packages/tabby-claude-status/` に5プラグインの生ソースが在り、`git status` に node_modules/dist が出ない。
- `packages/tabby-claude-status/src` で `npm install && npm run build`(またはリポジトリ既定のビルド)が通り、dist が生成できる。
- グローが生きている: 新規セッションで許可プロンプト/Stop 時に該当ペインが光り、入力送信で消える(`~/.tabby-claude-state` に旗が出て消えるのを確認)。
- `harnessctl install` 後、`$HOME/.local/bin/tabby-claude-hook` が agent-harness 由来の内容になっている(source of truth 移管の確認)。
- `harnessctl probe` が tabby hook を missing と報告しない。
- transplant の `capture.sh` を回すと新パスから tabby ソースが tarball に入る(旧 `~/Projects/tabby-claude-status` 参照が残っていない)。
- secret 走査(Phase 4)が clean。
- Tabby プラグインのビルド/配置手順が README(と OS 差は WINDOWS.md)に載っている ── `npm install` → 既定ビルド → OS 別 Tabby プラグイン dir(Mac `~/Library/Application Support/tabby/plugins` / Windows `%AppData%\tabby`)への配置。harnessctl がここを面倒見ない代わりのドキュメント化。これが Q3(harness を node-free に保つ)を成立させる受け入れ条件(2026-07-17 人が承認: 「ドキュメントに記載するのであれば問題ない」)。
- `_dev/plan/tabby-integration.md` から TODO へ次段が切り出され、決着は decisions に1本入る。

## 段階

### Phase 0: チェックポイントと下ごしらえ
- すること: 自分の作業前に、統合と無関係な dirty(self_model_automation.py / pdf-to-md MEMORY.md)は触らず、統合用の作業ブランチ確認(現 `migrate-agent-skills`)。tabby-claude-status の現ツリーを確定(`git -C ~/Projects/tabby-claude-status status` が clean か・未 commit があれば先に元 repo でコミット)。
- 確かめ方: agent-harness の `git status` に自分が作る予定の無い変更が増えていない。tabby repo が clean。
- うまくいかない時の代替: tabby repo に未 commit があれば、元 repo 側で先に commit してから import(WIP を巻き込まない)。ブランチが混雑していれば統合用に新ブランチを切る。

### Phase 1: monorepo ソースを import
- すること: `~/Projects/tabby-claude-status` の追跡ファイルのみを `packages/tabby-claude-status/` へ flat copy(`.git` は持ち込まない・node_modules/dist は除外)。元 repo の `.gitignore`(341B)を配置先へ持ち込み、agent-harness の `.gitignore` に `packages/tabby-claude-status/**/node_modules/` と `.../dist/` を追加。`_dev/sources.md` に出自1行(borrowed from private repo yomi202703/tabby-claude-status, 履歴は元 repo に凍結)。
- 確かめ方: `git status` に5プラグインのソースが追跡候補で出て、node_modules/dist は出ない。`packages/tabby-claude-status/src/index.ts` が在る。
- うまくいかない時の代替: `git ls-files` で追跡ファイル一覧を取り、それだけを rsync/cp する(手動の除外ミスを防ぐ)。サイズが想定より大きければ何が入ったか `du` で確認し node_modules 混入を除去。

### Phase 2: ビルドが通ることを確認
- すること: `packages/tabby-claude-status/` で依存を入れ(`npm install`)、既定ビルド(webpack.config.js / 各プラグインの build)を1回通して dist が出ることを確認。dist は追跡に入れない。
- 確かめ方: 各プラグインで `dist/index.js` が生成される。ビルドエラーゼロ。
- うまくいかない時の代替: `file:` の相対 dep が新パスで解決しなければ、`package.json` の `file:` を新配置の相対パスへ直す(transplant の Windows 書き換えと同じ論点)。node バージョン差で失敗するなら元 repo で通っていた node を使う。ビルドがこの段で通らなくても、ソース保管という主目的は達成済み ── ビルド修正は TODO に切り出して先へ進む(グロー稼働は既存 dist と live hook で維持されているため止まらない)。

### Phase 3: hook 本体を agent-harness 所有へ
- すること: `$HOME/.local/bin/tabby-claude-hook` の中身を agent-harness 内(例 `harness/scripts/tabby-claude-hook` か `packages/tabby-claude-status/hooks/`)へ source of truth として置く。install 時に `$HOME/.local/bin/tabby-claude-hook` へ配置(symlink か copy)する経路を用意。settings.json の登録先パスは変えない。
- 確かめ方: 配置後、`~/.local/bin/tabby-claude-hook` が repo 由来の内容と一致。新セッションでグローが従来どおり光って消える。
- うまくいかない時の代替(判断が要る所・選択肢と条件):
  - (a) harnessctl に「$HOME/.local/bin へスクリプトを配置する」install ステップを足す ── harnessctl が既にファイル配置/symlink を transactional に扱える作りなら、その仕組みに1エントリ足すだけで済む場合に選ぶ。
  - (b) hooks.toml の external_script のまま、hook 本体は repo 保管 + 配置は transplant/手動 symlink ── harnessctl に $HOME/bin 配置レーンが無く、足すと transactional 設計に穴が空く場合に選ぶ。probe は live HOME で照合する現設計のままで整合。
  - 選ぶ条件: `scripts/harnessctl.py` に「HOME 配下へファイルを配置し rollback できる」既存機構があるか。有れば (a)、無ければ (b)。まず grep で確認してから決める(元に戻せる調査なので止まらない)。

### Phase 4: secret 走査ゲート(public 前提の受け入れ関門)
- すること: import した `packages/tabby-claude-status/` ツリー全体に secret 走査(API key / token / SSH 鍵 / .env / Tabby config の資格情報)。ai-assistant はプロバイダ設定を扱うので重点。ヒットしたら repo ツリーから除去し、`.gitignore` かローカル config へ退避。
- 確かめ方: 走査 clean。追跡ファイルに鍵・トークン・秘密が無い。
- うまくいかない時の代替: 走査ツール(gitleaks 等)が無ければ rg で高エントロピー/既知プレフィクス(`sk-`, `ghp_`, `-----BEGIN`)を掃く。secret を含むファイルが機能上要るなら、値を外出しして参照だけ残す。1つでも残る限り public には進めない(関門を立てて人へ)。

### Phase 5: ドキュメント化・transplant 更新・旧 repo の始末
- すること:
  - README(と OS 差は WINDOWS.md)に Tabby プラグインのビルド/配置手順を追記 ── `npm install` → 既定ビルド → OS 別 Tabby プラグイン dir へ配置。harnessctl がビルドを持たない前提を明記し、clone 後にこの手順が要ることを書く(Q3 の受け入れ条件)。
  - transplant の `capture.sh` / `restore_mac.sh` / `restore_win.ps1` / reference/windows.md / SKILL.md / CLAUDE.md の `~/Projects/tabby-claude-status` 参照を、統合後の `packages/tabby-claude-status/`(agent-harness 内)へ更新。旧 `~/Projects/tabby-claude-status` は履歴凍結先として残す(消さない)が、稼働 source は agent-harness である旨を明記。
  - decisions に統合の判断を1本(Q1-Q4 の決着 + Q3 を node-free に保つ判断とドキュメント化条件)、STATUS を更新、TODO へ残タスク(ビルド修正が Phase 2 で出た場合等)を切り出す。問い木は `_dev/archive/grill/` へ移動済み。
- 確かめ方: README に Tabby ビルド/配置手順が在る。transplant 内に旧パス参照が grep で残らない。`capture.sh` の tarball に新パスの tabby ソースが入る。四役ドキュメントが更新済み。
- うまくいかない時の代替: transplant のパス書き換えでテストがあれば通す。無ければ `--dry-run` で手順列挙が新パスを指すことを確認。旧 repo を残すか消すかは戻せない操作(消せば履歴喪失)なので、消す判断は人へ ── 既定は残す。

## 順序と並行
- Phase 0 → 1 → 2 は直列(import してからビルド確認)。
- Phase 3(hook)は Phase 1 と独立、並行可。
- Phase 4(secret 走査)は Phase 1 の後(import 済みツリーが対象)。
- Phase 5 は最後(全部の参照が確定してから transplant とドキュメント)。

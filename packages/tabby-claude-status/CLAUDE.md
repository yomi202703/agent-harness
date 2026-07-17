# tabby-claude-status

Tabby(ターミナル)用の自作プラグイン。メインは src/index.ts(workspace タブ=1 cwd+ペイン切替バー、表示は常に1枚全幅・他は全幅 parking / Cmd+D 分割は opt-in / 完了でタブヘッダとボタンが glow)。完了検知は zsh フック ~/.local/bin/tabby-claude-hook が状態ファイルを書き、プラグインがポーリングして描画する。設計の経緯・転換は docs/decisions.md を見る(ここには履歴を書かない)。
この repo が版管理するのは メイン(ルート)と tabby-ime-fix(日本語IME二重入力 fix)のみ。tabby-scroll-fix / tabby-ai-assistant / tabby-ssh-button-bar は外部 upstream の clone で、live symlink で走らせるが .gitignore 除外(独立 repo・非 vendor)。

グローバルの working preferences / ドキュメント governance はそのまま適用。ここは repo 固有を足すだけ(衝突する上書きは現状なし)。

## 変更したら必ずやること(最優先)

- 修正・ロジック変更を「完了」と判断する前に、必ず docs/bugs/README.md(再発防止レジストリ)を引く。その変更が過去バグの形を復活させていないか確認する。触ったサブシステムに紐づくバグファイルの「再発チェック」を読み、抵触していないことを確かめてから完了とする。これは任意でなく必須。
- 併せて ripple-check の観点を回す: 変わった前提 → 呼び出し側・重複ロジック・テスト・doc・永続化への波及 → 変更が残した残骸。
- 新しいバグを直したら、その場で2つ書く: (1) docs/decisions.md に経緯(なぜ/原因/ガード)を append、(2) docs/bugs/ に1ファイル＋ README 索引に1行。ナラティブは decisions のみ、docs/bugs/ はポインタに徹する(重複させない)。

## 踏みやすい地雷(変更時に特に確認)

- glow/既読の判定で pid(litPids / 既読 activePids=主経路)と cwd(litCwds / 既読 activeCwds=env 無い旧端末の legacy fallback)を混ぜない。fallback の cwd 既読化を pid 側へ広げると glow が一瞬で消える旧バグが再発する。numeric(pid)フラグを litCwds に混ぜると同 cwd の別タブ・素タブが漏れる。詳細 docs/bugs/04, docs/bugs/09, docs/bugs/13。
- クロスファイル契約: `TABBY_PANE_PID` という env 名と `~/.tabby-claude-state` というパスを、プラグイン(TS, src/index.ts)とフック(zsh, ~/.local/bin/tabby-claude-hook)が別々のリテラルで二重定義している。片方だけ変えると無言で壊れる。必ず両方を同時に直す。詳細 docs/bugs/README「要注意」。
- 自作プラグインの package.json は name / author / keywords:["tabby-plugin"] / main が必須。欠けるとローダに弾かれてプラグインごとロードされない。詳細 docs/bugs/01。

## メモリの役割

メモリ層(governance)は `docs/` 配下: `docs/decisions.md` / `docs/TODO.md` / `docs/bugs/`。CLAUDE.md だけルート据え置き(ツールが探す場所)。空スロット: `docs/archive/`(凍結履歴)、`.ivy/`(再生成ビュー、ivy 所有 ── 旧 .lavish・2026-07-09 改名。立てる時の手順は ivy の reference/onboarding.md)、`narrative/`(第5役、append-only)— 中身はまだ無い。別の場所に同役割を作らない。

- 役割定義はグローバル governance のとおり。repo 固有の追加役は docs/bugs/ = 再発防止レジストリ(症状/ガード/所在/再発チェック/→decisions。decisions の派生索引で、ナラティブは持たない)。
- docs/STATUS.md はまだ無い(必要になったら作る)。自作エミュレーター関連の一次は ~/Projects/hotaru へ移管済み(本 repo の decisions に探索の生ログが残る)。

## ビルドと反映(再導出しないための事実)

- live install は symlink。`~/Library/Application Support/tabby/plugins/node_modules/` 配下から本 repo(ルート=tabby-ivymee-claude-status、サブ dir=tabby-ime-fix)へ symlink されている。よって webpack ビルド＝live 更新で、手動コピーは不要。外部 clone(tabby-scroll-fix 等)も同様に symlink 起動するが版管理外なので本 repo のビルド対象ではない。
- リビルド ≠ 反映。Tabby は起動時ロードなので、反映には Tabby の再起動が要る。リビルド自体は走行中 Tabby に無害(次回起動で乗る)。
- ビルド: 各プラグインのディレクトリで `node ./node_modules/webpack/bin/webpack.js`(node は /opt/homebrew/bin)。
- フック(~/.local/bin/tabby-claude-hook)はビルド対象外。プラグインと別管理で、上のクロスファイル契約だけで結合している。
- config.yaml を直接編集して反映させたいとき(例 vibrancy): 走行中 Tabby は次の config 保存で in-memory を書き戻し編集を消すことがある。編集は Tabby を落とした状態で行うか、UI 経由で store を更新する。

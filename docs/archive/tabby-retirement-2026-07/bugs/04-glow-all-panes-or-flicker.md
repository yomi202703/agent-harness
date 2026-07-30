# B04 — glow が同 cwd 全体で点灯 / クリック前に一瞬で消える

- 症状: 同 cwd を共有する端末が一斉に光る、または見る前に glow が即消灯。
- 原因(要約): 状態キーが cwd だけだと、同 cwd を共有する端末(旧: グリッド複製ペイン / 現: 同 repo の複数タブ)で(1)1つ完了で全部点灯、(2)同 cwd の別を focus/アクティブにしただけで即既読、が起きる。詳細は decisions。
- ガード: 端末 pty の pid を join キーにする。`export TABBY_PANE_PID=$$` を起動コマンドに焼き(全タブ)、hook が pid をファイル名に、tick は `litPids`(pid 一致)で点灯、既読化は アクティブタブの pid(`activePids`)一致のフラグ「だけ」削除。
- 所在: buildPlainProfile(env 焼き=ENV_PRELUDE) / tabby-claude-hook(pid キー) / tick の litPids・activePids。
- 再発チェック: glow の点灯/既読を cwd 一致で判定するコードを主経路に足したら再発。glow は必ず pid(litPids/activePids)経由であること。cwd(litCwds/activeCwds)は env 無い旧端末の legacy fallback 限定(別系統)。
- decisions: 2026-06-28「glow を真にペイン単位化」「pid join 実装の外部レビュー反映」/ 2026-07-01「大改修: full-tab + タブヘッダ glow」(pane→tab へ、readPid→activePids)。
- 関連: B05, B06, B09, 要注意(クロスファイル契約)。
